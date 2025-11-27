import os
import subprocess
from pathlib import Path
import json
import time
from typing import Dict, List, Optional
import logging
import traceback
from utils.sample_indexer import build_index
from utils.tts_vocals import synthesize_vocals
from utils.melody_singer import process_phrase_with_melody
from alignment.lyrics_aligner import align_lines_to_audio
import config
from utils.text_helpers import _est_syllables_len

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class RendererAgent:
    def __init__(self, output_dir: str = None):
        base_dir = Path(__file__).resolve().parents[1]
        audio_dir = base_dir / 'static' / 'audio'
        self.output_dir = str(audio_dir if output_dir is None else Path(output_dir))
        os.makedirs(self.output_dir, exist_ok=True)
        # Cache sample index and ffmpeg path to avoid repeated scans
        self._samples_root = os.path.join(os.path.dirname(self.output_dir), 'assets', 'samples')
        self._sample_index = None
        try:
            self._sample_index = build_index(self._samples_root)
        except Exception as e:
            logger.warning(f"Could not build sample index: {e}\n{traceback.format_exc()}")
            self._sample_index = None
        self._ffmpeg_path = config.FFMPEG_PATH
        if self._ffmpeg_path and os.path.exists(self._ffmpeg_path):
            os.environ['PATH'] = os.path.dirname(self._ffmpeg_path) + os.pathsep + os.environ.get('PATH', '')
            logger.info(f"Using ffmpeg from config: {self._ffmpeg_path}")
        else:
            logger.info("ffmpeg path not configured. Relying on PATH.")
        
    def render_final_output(
        self, 
        generation_metadata: Dict, 
        control_signals: Dict,
        refinement_report: Optional[Dict] = None
    ) -> Dict:
        timestamp = int(time.time())
        base_filename = f"song_{control_signals.get('emotion', 'unknown').lower()}_{timestamp}"
        
        metadata_filename = f"{base_filename}_complete.json"
        metadata_path = os.path.join(self.output_dir, metadata_filename)
        
        complete_metadata = {
            'title': f"{control_signals.get('emotion', 'Unknown')} Composition",
            'emotion': control_signals.get('emotion'),
            'musical_properties': {
                'tempo_bpm': control_signals.get('tempo_bpm'),
                'tempo_marking': control_signals.get('tempo_marking', ''),
                'key': control_signals.get('key'),
                'mode': control_signals.get('mode'),
                'instrumentation': control_signals.get('instrumentation'),
                'genre': control_signals.get('genre'),
                'dynamics': control_signals.get('dynamics')
            },
            'structure': control_signals.get('structure', {}),
            'generation_info': generation_metadata,
            'refinement_applied': refinement_report is not None,
            'refinement_report': refinement_report or {},
            'rendered_at': timestamp,
            'format': 'complete_song_metadata'
        }
        
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(complete_metadata, f, indent=2, ensure_ascii=False)
        
        audio_path = None
        audio_file = None
        vocal_echo_boost = bool(generation_metadata.get('vocal_echo_boost', False))  # from pipeline/frontend
        had_drum_layer = False # Initialize here to ensure it's always defined
        vocal_duration_ms: Optional[int] = None  # track actual synthesized vocal length
        logger.info("Starting audio rendering process...")
        force_full_song_sec = config.FORCE_FULL_SONG_SEC
        # Short-poem auto-length override (<=4 lines => ~15s) when not forced and no vocals
        try:
            poem_txt = (generation_metadata.get('poem') or '').strip()
            poem_lines = [line for line in poem_txt.split('\n') if line.strip()]
            include_vocals_flag = bool(generation_metadata.get('include_vocals', False))
            short_override_sec = 15 if (force_full_song_sec <= 0 and not include_vocals_flag and len(poem_lines) <= 4 and len(poem_lines) > 0) else 0
        except Exception:
            short_override_sec = 0

        # --- NEW PRIORITY: Try to convert any generated WAV to MP3 (from MusicGenerationAgent) ---
        try:
            src_audio_path = generation_metadata.get('audio_path') or generation_metadata.get('audio_file')
            if src_audio_path and os.path.exists(src_audio_path):
                logger.info(f"Converting source audio {src_audio_path} to MP3...")
                # Lazy import to avoid hard dependency at import time
                # Ensure ffmpeg is discoverable for pydub
                ffmpeg_path = self._ffmpeg_path
                from pydub import AudioSegment
                if ffmpeg_path:
                    try:
                        AudioSegment.converter = ffmpeg_path
                    except Exception:
                        pass
                # Ensure we can read wav and export mp3
                audio = AudioSegment.from_file(src_audio_path)
                mp3_filename = f"{base_filename}.mp3"
                mp3_path = os.path.join(self.output_dir, mp3_filename)
                audio.export(mp3_path, format="mp3")
                audio_path = mp3_path
                audio_file = mp3_filename
                logger.info(f"Successfully converted to MP3: {mp3_path}")
        except Exception as e:
            logger.error(f"Error converting source audio to MP3: {e}\n{traceback.format_exc()}")
            audio_path = None
            audio_file = None
        
        # First, try building audio from local samples if available
        if not audio_path: # Only attempt if source audio conversion didn't succeed
            try:
                logger.info("Attempting to render audio from samples...")
                sample_index = self._sample_index or build_index(self._samples_root)
                # select up to 4 instruments for richer mix
                instruments = control_signals.get('instrumentation', [])[:4]
                target_duration = int(control_signals.get('structure', {}).get('duration_seconds', 20))
                if force_full_song_sec > 0:
                    target_duration = force_full_song_sec
                elif short_override_sec > 0:
                    target_duration = short_override_sec
                if target_duration <= 0:
                    target_duration = 20
                if instruments:
                    from pydub import AudioSegment
                    # Ensure ffmpeg accessible
                    try:
                        if self._ffmpeg_path:
                            try:
                                AudioSegment.converter = self._ffmpeg_path
                            except Exception:
                                pass
                    except Exception:
                        pass
                    # Beat/measure grid
                    tempo = int(control_signals.get('tempo_bpm', 80))
                    beat_ms = int(60_000 / max(40, min(180, tempo)))
                    # Support teentaal (16-beat) if hinted
                    pattern = (control_signals.get('rhythm_pattern') or '').lower()
                    beats_per_cycle = 16 if ('teentaal' in pattern or 'teen' in pattern) else 4
                    measure_ms = beat_ms * beats_per_cycle
                    # If vocals are requested, ensure target duration can fit all poem lines
                    try:
                        if bool(generation_metadata.get('include_vocals', False)):
                            poem_txt__len = (generation_metadata.get('poem') or '').strip()
                            poem_lines__len = [line for line in poem_txt__len.split('\n') if line.strip()]
                            if poem_lines__len:
                                v_total = 0
                                for i_line in poem_lines__len:
                                    syl = _est_syllables_len(i_line)
                                    approx_ms = max(2 * beat_ms, int(syl * 350))
                                    beats = max(2, round(approx_ms / beat_ms))
                                    line_slot_ms = beats * beat_ms
                                    v_total += line_slot_ms
                                if v_total > 0:
                                    v_total = ((v_total + measure_ms - 1) // measure_ms) * measure_ms
                                    # If computed needed duration exceeds current plan, extend target_duration
                                    need_sec = int((v_total + 999) // 1000)
                                    if need_sec > target_duration:
                                        target_duration = need_sec
                            # Apply optional max cap for vocal generations (without overriding force)
                            try:
                                if force_full_song_sec <= 0:
                                    per_line_sec = config.VOCAL_SEC_PER_LINE
                                    max_cap = config.VOCAL_MAX_SEC
                                    import math
                                    dyn_cap = max(1, min(max_cap, int(math.ceil(len(poem_lines__len) * per_line_sec * 1.1))))
                                    if dyn_cap > 0 and target_duration > dyn_cap:
                                        target_duration = dyn_cap
                            except Exception:
                                pass
                    except Exception:
                        pass
                    # Quantize total duration to nearest measure
                    total_ms = target_duration * 1000
                    total_ms = ((total_ms + measure_ms - 1) // measure_ms) * measure_ms
                    mix = AudioSegment.silent(duration=total_ms)

                    # Instrument alias mapping to improve sample hit-rate
                    def inst_aliases(name: str):
                        n = (name or '').lower()
                        aliases = [n]
                        if 'solo piano' in n:
                            aliases += ['piano']
                        if 'bansuri' in n or 'flute' in n:
                            aliases += ['flute', 'bansuri']
                        if 'sitar' in n:
                            aliases += ['sitar', 'guitar']
                        if 'sarod' in n or 'sarangi' in n:
                            aliases += ['sarod', 'cello']
                        if 'tanpura' in n or 'tambura' in n or 'drone' in n:
                            aliases += ['tanpura', 'drone', 'strings']
                        if 'tabla' in n or 'drums' in n or 'percussion' in n:
                            aliases += ['tabla', 'drums', 'percussion']
                        if 'strings' in n:
                            aliases += ['violin', 'strings']
                        return list(dict.fromkeys(aliases))

                    crossfade_ms = max(20, min(120, beat_ms // 4))

                    # Track whether we actually placed any drum/percussion layer
                    had_drum_layer = False

                    # Panning overrides from control signals (e.g., from feedback)
                    try:
                        panning_overrides = (control_signals.get('mix_overrides', {}) or {}).get('panning', {}) or {}
                        # normalize keys to lowercase
                        panning_overrides = { (k or '').lower(): float(v) for k, v in panning_overrides.items() }
                    except Exception:
                        panning_overrides = {}

                    # Basic tone shaping + stereo placement
                    def place(seg: AudioSegment, name: str) -> AudioSegment:
                        try:
                            n = (name or '').lower()
                            # Tone filters (require ffmpeg via pydub)
                            try:
                                if 'tanpura' in n or 'tambura' in n or 'drone' in n:
                                    seg = seg.low_pass_filter(800)
                                    seg = seg - 10
                                    pan = -0.35
                                elif 'sitar' in n or 'guitar' in n:
                                    seg = seg.high_pass_filter(200)
                                    seg = seg.low_pass_filter(7000)
                                    seg = seg - 6
                                    pan = -0.15
                                elif 'bansuri' in n or 'flute' in n:
                                    seg = seg.high_pass_filter(300)
                                    seg = seg.low_pass_filter(8000)
                                    seg = seg - 4
                                    pan = 0.10
                                elif 'violin' in n or 'strings' in n:
                                    seg = seg.low_pass_filter(9000)
                                    seg = seg - 5
                                    pan = 0.05
                                elif 'tabla' in n or 'drums' in n or 'percussion' in n:
                                    seg = seg.high_pass_filter(80)
                                    seg = seg.low_pass_filter(9000)
                                    seg = seg - 3
                                    pan = 0.25
                                else:
                                    pan = 0.0
                            except Exception:
                                pan = 0.0
                            # Apply panning override if provided
                            try:
                                if 'piano' in n and 'piano' in panning_overrides:
                                    pan = float(panning_overrides['piano'])
                                elif ('guitar' in n or 'sitar' in n) and 'guitar' in panning_overrides:
                                    pan = float(panning_overrides['guitar'])
                                elif 'strings' in n and 'strings' in panning_overrides:
                                    pan = float(panning_overrides['strings'])
                            except Exception:
                                pass
                            return seg.pan(pan)
                        except Exception:
                            return seg

                    # Accent helper for percussion tracks: boost downbeats (sam) and mild vibhag accents
                    def accent_percussion(track: AudioSegment, beat_ms: int, beats_per_cycle: int) -> AudioSegment:
                        try:
                            if beat_ms <= 0 or len(track) == 0:
                                return track
                            out = track
                            cycle_ms = beat_ms * max(1, beats_per_cycle)
                            # Accent sam every cycle
                            pos = 0
                            while pos < len(out):
                                # strong accent at sam
                                start = pos
                                end = min(len(out), start + min(140, beat_ms // 2))
                                pre = out[:start]
                                win = (out[start:end] + 3)  # +3dB
                                post = out[end:]
                                out = pre + win + post
                                pos += cycle_ms
                            # Mild accents every 4 beats if cycle longer
                            if beats_per_cycle >= 8:
                                step = 4 * beat_ms
                                pos2 = step
                                while pos2 < len(out):
                                    start = pos2
                                    end = min(len(out), start + min(100, beat_ms // 3))
                                    pre = out[:start]
                                    win = (out[start:end] + 1.5)  # +1.5dB
                                    post = out[end:]
                                    out = pre + win + post
                                    pos2 += step
                            return out
                        except Exception:
                            return track

                    # Ensure a percussion bed for Indian classical genres when available
                    try:
                        if 'indian classical' in (control_signals.get('genre') or '').lower():
                            has_tabla = any(('tabla' in (i or '').lower()) for i in instruments)
                            if not has_tabla:
                                # Probe availability and prepend if found
                                test = sample_index.find_best_sample('tabla') if sample_index else None
                                if test:
                                    instruments = ['tabla'] + instruments
                    except Exception:
                        pass
                    for inst in instruments:
                        # resolve path via aliases
                        path = None
                        for alias in inst_aliases(inst):
                            path = sample_index.find_best_sample(alias)
                            if path:
                                break
                        if not path:
                            continue
                        seg = AudioSegment.from_file(path)
                        # Trim or pad a single loop unit to a whole number of beats
                        unit_ms = max(beat_ms, (len(seg) // beat_ms) * beat_ms)
                        if unit_ms <= 0:
                            unit_ms = beat_ms
                        unit = place(seg[:unit_ms], inst)
                        # Build looped track aligned to grid using crossfades
                        tiled = AudioSegment.silent(duration=0)
                        while len(tiled) + len(unit) - (crossfade_ms if len(tiled) > 0 else 0) < total_ms:
                            if len(tiled) == 0:
                                tiled = unit
                            else:
                                tiled = tiled.append(unit, crossfade=crossfade_ms)
                        if len(tiled) > total_ms:
                            tiled = tiled[:total_ms]
                        # Add downbeat accents for percussion-like instruments
                        inst_l = (inst or '').lower()
                        if any(k in inst_l for k in ['tabla', 'drum', 'percussion']):
                            tiled = accent_percussion(tiled, beat_ms, beats_per_cycle)
                            had_drum_layer = True
                        # reduce gain and overlay; tame if many layers
                        layer_pad = 6 + max(0, len(instruments) - 2) * 2
                        tiled = tiled - layer_pad
                        mix = mix.overlay(tiled)

                    # If user requested drums but we did not find any drum-like sample,
                    # synthesize a strong, bright beat on every beat so the change is clearly audible.
                    try:
                        wants_drums = any('drums' in (i or '').lower() for i in control_signals.get('instrumentation', []))
                        if wants_drums and not had_drum_layer and total_ms > 0:
                            from pydub.generators import Sine
                            drum_track = AudioSegment.silent(duration=total_ms)
                            # Low kick + higher click to cut through the mix
                            kick_dur = max(60, min(140, beat_ms // 2))
                            low = Sine(60).to_audio_segment(duration=kick_dur).apply_gain(+6)
                            click = Sine(2000).to_audio_segment(duration=int(kick_dur * 0.4)).apply_gain(+3)
                            kick = low.overlay(click)
                            # Place a hit on every beat
                            pos = 0
                            while pos < total_ms:
                                drum_track = drum_track.overlay(kick, position=pos)
                                pos += beat_ms
                            # Mix at only slight attenuation so it is very obvious
                            drum_track = drum_track - 1
                            mix = mix.overlay(drum_track)
                            had_drum_layer = True
                    except Exception:
                        pass
                    if len(mix) > 0:
                        mp3_filename = f"{base_filename}.mp3"
                        mp3_path = os.path.join(self.output_dir, mp3_filename)
                        mix.export(mp3_path, format='mp3')
                        audio_path = mp3_path
                        audio_file = mp3_filename
                        logger.info(f"Successfully rendered audio from samples to {mp3_path}")
                    else:
                        logger.info("Skipping sample-based rendering: No instruments provided.")
            except Exception as e:
                logger.error(f"Error during sample-based rendering: {e}\n{traceback.format_exc()}")
                audio_path = None
                audio_file = None
        
        # Optional: If a SoundFont is available, synthesize a quick MIDI based on control_signals and render via FluidSynth/FFmpeg
        if not audio_path:
            logger.info("Attempting to render audio from MIDI as a fallback...")
            try:
                sf_dir = Path(self.output_dir).parents[1] / 'assets' / 'soundfonts'
                os.makedirs(sf_dir, exist_ok=True)
                sf_path = config.SOUNDFONT_PATH
                if not sf_path or not os.path.exists(sf_path):
                    logger.info("SOUNDFONT_PATH not set or invalid, searching for a soundfont file in assets...")
                    default_sf_path = sf_dir / 'GM.sf2'
                    if default_sf_path.exists():
                        sf_path = str(default_sf_path)
                        logger.info(f"Found default soundfont: {sf_path}")
                    else:
                        sf_files = list(sf_dir.glob('**/*.sf2'))
                        if sf_files:
                            largest_sf = max(sf_files, key=lambda p: p.stat().st_size)
                            sf_path = str(largest_sf)
                            logger.info(f"Found fallback soundfont: {sf_path}")
                        else:
                            sf_path = None
                
                if sf_path and os.path.exists(sf_path):
                    mido = None
                    try:
                        import mido
                        logger.info("Successfully imported mido.")
                    except ImportError:
                        logger.warning("mido library not found. Cannot generate MIDI. Please install it using 'pip install mido'.")
                        mido = None

                    if mido is not None:
                        ppq = 480
                        tempo_bpm = int(control_signals.get('tempo_bpm', 90))
                        key_mode = (control_signals.get('mode') or 'major').lower()
                        duration_sec = int(control_signals.get('structure', {}).get('duration_seconds', 16))
                        if force_full_song_sec > 0:
                            duration_sec = force_full_song_sec
                        else:
                            # allow up to 60s for MIDI path to support medium cap (45s)
                            duration_sec = max(8, min(60, (short_override_sec or duration_sec)))
                        # If vocals are included, ensure MIDI duration fits poem lines within cap
                        try:
                            if bool(generation_metadata.get('include_vocals', False)) and force_full_song_sec <= 0:
                                txt = (generation_metadata.get('poem') or '').strip()
                                lines = [line for line in txt.split('\n') if line.strip()]
                                if lines:
                                    def _est_syllables_len(s: str) -> int:
                                        import re
                                        s = re.sub(r"[^a-zA-Z ]", "", s.lower())
                                        vowels = 'aeiouy'
                                        count = 0
                                        for word in s.split():
                                            w = ''.join(ch for ch in word if ch.isalpha())
                                            if not w:
                                                continue
                                            c = 0
                                            prev_v = False
                                            for ch in w:
                                                is_v = ch in vowels
                                                if is_v and not prev_v:
                                                    c += 1
                                                prev_v = is_v
                                            if w.endswith('e') and c > 1:
                                                c -= 1
                                            count += max(1, c)
                                        return max(1, count)
                                    beat_ticks = ppq
                                    beats_per_sec = max(1, int(tempo_bpm / 60))
                                    est_ms_total = 0
                                    for ln in lines:
                                        syl = _est_syllables_len(ln)
                                        approx_ms = max(int(120000 / max(50, min(160, tempo_bpm))), int(syl * 350))
                                        est_ms_total += approx_ms
                                    need_sec = int(((est_ms_total) + 999) // 1000)
                                    # Cap by dynamic per-line env if provided
                                    try:
                                        try:
                                            per_line_sec = float(os.environ.get('VOCAL_SEC_PER_LINE', '6') or 6)
                                        except Exception:
                                            per_line_sec = 6.0
                                        vocal_max_env = os.environ.get('VOCAL_MAX_SEC') or os.environ.get('MAX_VOCAL_DURATION_SEC') or '45'
                                        max_cap = int(vocal_max_env or 45)
                                        import math
                                        dyn_cap = max(1, min(max_cap, int(math.ceil(len(lines) * per_line_sec * 1.1))))
                                    except Exception:
                                        dyn_cap = int(os.environ.get('MAX_VOCAL_DURATION_SEC', '45') or 45)
                                    if dyn_cap > 0:
                                        need_sec = min(need_sec, dyn_cap)
                                    duration_sec = max(duration_sec, need_sec)
                        except Exception:
                            pass
                        instruments = control_signals.get('instrumentation', []) or ['piano']
                        # Map a few common names to GM programs
                        def gm_program(name: str) -> int:
                            n = (name or '').lower()
                            if 'piano' in n: return 0
                            if 'strings' in n or 'violin' in n: return 48
                            if 'flute' in n or 'bansuri' in n: return 73
                            if 'guitar' in n or 'sitar' in n: return 24
                            if 'bass' in n: return 32
                            if 'brass' in n or 'trumpet' in n: return 56
                            if 'sax' in n: return 64
                            if 'organ' in n: return 16
                            return 0
                        # Simple scale degrees
                        scale = [0,2,4,5,7,9,11] if 'major' in key_mode else [0,2,3,5,7,8,10]
                        ppq = 480
                        mid = mido.MidiFile(type=1)
                        tempo_meta = mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(max(50, min(160, tempo_bpm))))
                        # Drum channel 9 can add simple kick/snare pattern
                        tracks = []
                        # Add one track per instrument (max 3 for speed)
                        for idx, inst in enumerate(instruments[:3]):
                            t = mido.MidiTrack()
                            t.append(mido.MetaMessage('time_signature', numerator=4, denominator=4))
                            t.append(tempo_meta.copy())
                            program = gm_program(inst)
                            t.append(mido.Message('program_change', program=program, channel=idx % 8))
                            beat_ticks = ppq
                            total_beats = int(duration_sec * tempo_bpm / 60)
                            note = 60  # C4 base
                            step = 1
                            tick = 0
                            for b in range(total_beats):
                                degree = scale[(b // 2) % len(scale)]  # move every 2 beats
                                pitch = note + degree
                                vel = 80 if idx == 0 else 64
                                t.append(mido.Message('note_on', note=pitch, velocity=vel, time=0, channel=idx % 8))
                                t.append(mido.Message('note_off', note=pitch, velocity=0, time=beat_ticks, channel=idx % 8))
                                tick += beat_ticks
                            tracks.append(t)
                        # Simple drums
                        drum = mido.MidiTrack()
                        drum.append(tempo_meta.copy())
                        beat_ticks = ppq
                        total_beats = int(duration_sec * tempo_bpm / 60)
                        for b in range(total_beats):
                            # 36 kick on beat, 38 snare on 2 and 4
                            drum.append(mido.Message('note_on', note=36, velocity=70, time=0, channel=9))
                            drum.append(mido.Message('note_off', note=36, velocity=0, time=beat_ticks//2, channel=9))
                            if (b % 4) in (1,3):
                                drum.append(mido.Message('note_on', note=38, velocity=70, time=0, channel=9))
                                drum.append(mido.Message('note_off', note=38, velocity=0, time=beat_ticks//2, channel=9))
                        tracks.append(drum)
                        for t in tracks:
                            mid.tracks.append(t)
                        midi_path = os.path.join(self.output_dir, f"{base_filename}.mid")
                        mid.save(midi_path)
                        logger.info(f"Generated MIDI file: {midi_path}")
                        # Render to audio
                        wav_path = os.path.join(self.output_dir, f"{base_filename}.wav")
                        rendered = False
                        # Prefer fluidsynth CLI if present
                        fs_exe = None
                        for cand in ['fluidsynth.exe','fluidsynth']:
                            for p in os.environ.get('PATH','').split(os.pathsep):
                                c = os.path.join(p, cand)
                                if os.path.exists(c):
                                    fs_exe = c
                                    break
                            if fs_exe:
                                break
                        if fs_exe:
                            logger.info(f"Attempting to render MIDI with FluidSynth: {fs_exe}")
                            proc = subprocess.run([fs_exe, '-ni', sf_path, midi_path, '-F', wav_path, '-r', '44100'], timeout=300, capture_output=True, text=True)
                            if proc.returncode == 0 and os.path.exists(wav_path):
                                rendered = True
                                logger.info("Rendered MIDI to WAV using FluidSynth.")
                            else:
                                if proc.returncode != 0:
                                    logger.warning(f"FluidSynth failed: {proc.stderr}")
                                else:
                                    logger.warning(f"FluidSynth timed out. Forcing fast mode.")
                        else:
                            logger.info("FluidSynth executable not found in PATH.")

                        if not rendered:
                            # Try ffmpeg with -soundfont if available
                            logger.info("Attempting to render MIDI with FFmpeg...")
                            try:
                                cmd = ['ffmpeg','-y','-i', midi_path, '-soundfont', sf_path, wav_path]
                                proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300, capture_output=True, text=True)
                                if proc.returncode == 0 and os.path.exists(wav_path):
                                    rendered = True
                                    logger.info("Rendered MIDI to WAV using FFmpeg.")
                                else:
                                    if proc.returncode != 0:
                                        logger.warning(f"FFmpeg MIDI rendering failed: {proc.stderr}")
                                    else:
                                        logger.warning(f"FFmpeg MIDI rendering timed out. Forcing fast mode.")
                            except Exception as e:
                                logger.error(f"Error during FFmpeg MIDI rendering: {e}\n{traceback.format_exc()}")
                                rendered = False
                        if rendered:
                            # Convert to mp3 for consistency
                            from pydub import AudioSegment
                            mp3_filename = f"{base_filename}.mp3"
                            mp3_path = os.path.join(self.output_dir, mp3_filename)
                            AudioSegment.from_file(wav_path).export(mp3_path, format='mp3')
                            audio_path = mp3_path
                            audio_file = mp3_filename
                            logger.info(f"Converted rendered WAV to MP3: {mp3_path}")
                else:
                    logger.warning(f"SoundFont not found at {sf_path}. Skipping MIDI rendering.")
            except Exception as e:
                logger.error(f"Error during MIDI rendering: {e}\n{traceback.format_exc()}")
                pass

        
        # If vocals requested, synthesize them and overlay on the music bed.
        try:
            include_vocals = generation_metadata.get('include_vocals', False)
            poem_text = generation_metadata.get('poem')
            from pydub import AudioSegment

            # Prepare music bed first, so we know its duration
            if audio_path and os.path.exists(audio_path):
                bed = AudioSegment.from_file(audio_path)
            else:
                tempo = int(control_signals.get('tempo_bpm', 80))
                lines = [line.strip() for line in (poem_text or '').split('\n') if line.strip()]
                per_line_beats = 8
                total_beats = max(8, per_line_beats * max(1, len(lines)))
                total_ms = int((60_000 / max(40, min(180, tempo))) * total_beats)
                if force_full_song_sec > 0:
                    total_ms = force_full_song_sec * 1000
                bed = AudioSegment.silent(duration=total_ms)

            if include_vocals and poem_text:
                logger.info("Vocal synthesis requested. Proceeding with TTS.")
                # Build an output path for the vocal file
                vocal_path = os.path.join(self.output_dir, f"{base_filename}_vocals.mp3")
                # Use requested voice if provided in metadata
                voice_id = generation_metadata.get('voice_id', 'en-US-JennyNeural')
                # synthesize_vocals(text, out_path, voice=None, emotion=None, prefer_offline=False)
                v_out = synthesize_vocals(poem_text, vocal_path, voice_id, generation_metadata.get('emotion'), prefer_offline=False)

                if v_out and os.path.exists(v_out):
                    from pydub import AudioSegment as _AS
                    try:
                        v_seg = _AS.from_file(v_out)
                        logger.info(f"Synthesized vocal duration: {len(v_seg) / 1000.0:.2f}s")
                        logger.info(f"Instrumental bed duration: {len(bed) / 1000.0:.2f}s")
                        vocal_duration_ms = len(v_seg)
                        # Apply melody shaping if enabled
                        if config.USE_MELODY_SINGER:
                            logger.info("Applying melody shaping to vocals.")
                            svara_scale = control_signals.get('svara_scale')
                            v_seg = process_phrase_with_melody(
                                vocal_path,
                                poem_text,
                                generation_metadata.get('emotion'),
                                control_signals.get('tempo_bpm'),
                                svara_scale
                            )
                        # Make sure vocals are not longer than the bed; trim if necessary
                        if len(v_seg) > len(bed):
                            logger.warning(f"Vocal track is longer than instrumental bed. Trimming vocals to {len(bed) / 1000.0:.2f}s.")
                            v_seg = v_seg[:len(bed)].fade_out(150)
                            logger.info(f"Trimmed vocal duration: {len(v_seg) / 1000.0:.2f}s")
                        # update tracked duration after any trim
                        vocal_duration_ms = len(v_seg)
                        # Lower bed slightly and boost vocals a bit
                        bed_mix = bed - 5
                        # If echo/voice boost requested, lift vocals more aggressively
                        vocal_gain = 4
                        if vocal_echo_boost:
                            vocal_gain += 6  # noticeably louder when enabled
                        v_seg = v_seg + vocal_gain
                        # Overlay vocals starting shortly after the intro (0.5s)
                        final = bed_mix.overlay(v_seg, position=500)
                    except Exception:
                        logger.warning("Failed to load or mix vocal track. Falling back to instrumental-only mix.")
                        final = bed
                else:
                    logger.warning("Vocal synthesis failed or returned no file. Returning instrumental-only mix.")
                    final = bed
            else:
                final = bed

            # Add subtle percussive accents based on lyric alignment if available
            if had_drum_layer and 'lyric_alignment' in generation_metadata:
                try:
                    from pydub.generators import Sine
                    base = Sine(280).to_audio_segment(duration=40).apply_gain(-3)
                    high = Sine(2200).to_audio_segment(duration=20).apply_gain(-10)
                    accent_hit = base.overlay(high).fade_out(35)
                    accent_hit = accent_hit.low_pass_filter(6000)
                    alignments = generation_metadata['lyric_alignment'] or []
                    for line_info in alignments:
                        try:
                            start_sec = line_info.get('start') if isinstance(line_info, dict) else None
                            if start_sec is None:
                                continue
                            start_ms = int(float(start_sec) * 1000)
                        except Exception:
                            continue
                        if 0 <= start_ms < len(final):
                            final = final.overlay(accent_hit, position=start_ms)
                    logger.info("Added drum accents based on lyric alignment.")
                except Exception as e:
                    logger.warning(f"Could not add drum accents from alignment: {e}")

            # Add light room reverb / ambience
            try:
                from pydub import effects as _pfx
                vox_src = final
                # If vocal_echo_boost is enabled, make the ambience much more present
                if vocal_echo_boost:
                    base_drop = 6
                    second_drop = 2
                else:
                    base_drop = 14
                    second_drop = 6
                rv = (vox_src.low_pass_filter(4500) - base_drop)
                final = final.overlay(rv, position=80)
                final = final.overlay(rv - second_drop, position=180)
                if vocal_echo_boost:
                    # Add an extra, slightly later ambience layer when boosted
                    final = final.overlay(rv - (second_drop + 2), position=320)
                try:
                    final = _pfx.compress_dynamic_range(final, threshold=-18.0, ratio=2.5, attack=5, release=50)
                    final = _pfx.normalize(final)
                except Exception:
                    pass
            except Exception as e:
                logger.error(f"Error applying echo effect: {e}\n{traceback.format_exc()}")

            # Trim or enforce length and ensure consistent encode speed
            try:
                # If we have vocals and no hard force_full_song_sec, cap the
                # song to vocal duration + a short musical tail so music does
                # not continue far beyond the poem.
                vocal_capped = False
                if include_vocals and vocal_duration_ms is not None and force_full_song_sec <= 0:
                    vocal_tail_ms = vocal_duration_ms + 2000  # ~2s tail
                    if len(final) > vocal_tail_ms:
                        final = final[:vocal_tail_ms].fade_out(250)
                    vocal_capped = True

                if force_full_song_sec > 0:
                    target_ms = force_full_song_sec * 1000
                    if len(final) > target_ms:
                        final = final[:target_ms].fade_out(300)
                    elif len(final) < target_ms:
                        pad = AudioSegment.silent(duration=(target_ms - len(final)))
                        final = final + pad
                elif short_override_sec > 0:
                    target_ms = short_override_sec * 1000
                    if len(final) > target_ms:
                        final = final[:target_ms].fade_out(200)
                    elif len(final) < target_ms:
                        pad = AudioSegment.silent(duration=(target_ms - len(final)))
                        final = final + pad
                elif not vocal_capped:
                    try:
                        cs_dur = int(control_signals.get('structure', {}).get('duration_seconds', 0))
                    except Exception:
                        cs_dur = 0
                    if cs_dur > 0:
                        target_ms = cs_dur * 1000
                        if len(final) > target_ms:
                            final = final[:target_ms].fade_out(200)
                        elif len(final) < target_ms:
                            pad = AudioSegment.silent(duration=(target_ms - len(final)))
                            final = final + pad

                # As a final safeguard, trim any long silent tail at the end while
                # keeping a small 300ms tail for natural decay. Use poem length to
                # avoid cutting long poems too aggressively.
                try:
                    from pydub.silence import detect_nonsilent
                    # Estimate a reasonable minimum duration from poem length
                    poem_txt = (generation_metadata.get('poem') or '').strip()
                    poem_lines = [ln for ln in poem_txt.split('\n') if ln.strip()]
                    try:
                        per_line_sec = getattr(config, 'VOCAL_SEC_PER_LINE', 4)
                    except Exception:
                        per_line_sec = 4
                    est_sec = max(8, len(poem_lines) * per_line_sec)
                    # Clamp to avoid extreme values
                    est_sec = min(est_sec, 90)
                    min_len_ms = int(est_sec * 1000)

                    from pydub.silence import detect_nonsilent
                    # Use a conservative silence threshold relative to the mix
                    sil_thresh = final.dBFS - 14 if final.dBFS != float('-inf') else -36
                    nonsilent = detect_nonsilent(final, min_silence_len=700, silence_thresh=sil_thresh)
                    if nonsilent:
                        tail_end = nonsilent[-1][1] + 300  # keep a short tail
                        # Only trim if tail_end is beyond our poem-based minimum
                        if tail_end > min_len_ms and tail_end < len(final):
                            end_ms = max(min_len_ms, tail_end)
                            end_ms = min(end_ms, len(final))
                            final = final[:end_ms].fade_out(200)
                except Exception:
                    pass

                final = final.set_channels(1).set_frame_rate(44100)
            except Exception:
                pass

            mp3_filename = f"{base_filename}.mp3"
            mp3_path = os.path.join(self.output_dir, mp3_filename)
            try:
                final.export(mp3_path, format="mp3", bitrate="96k", parameters=["-ac","1","-ar","44100"]) 
            except Exception:
                # Fallback: export wav then rely on server to serve wav path
                try:
                    wav_path = os.path.join(self.output_dir, f"{base_filename}.wav")
                    final.export(wav_path, format="wav")
                    mp3_path = wav_path
                    mp3_filename = os.path.basename(wav_path)
                except Exception:
                    pass
            audio_path = mp3_path
            audio_file = mp3_filename
            logger.info(f"Rendering completed ({'instrumental-only' if not include_vocals else 'with vocals'}).")
        except Exception as e:
            logger.error(f"Instrumental rendering failed: {e}\n{traceback.format_exc()}")
            raise e

        if not audio_path:
            logger.warning("All audio generation methods failed. Creating a silent placeholder.")
            # Create a short silent MP3 placeholder so we always return MP3
            try:
                ffmpeg_path = None
                try:
                    base = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
                    for root, _, files in os.walk(base):
                        if 'ffmpeg.exe' in files:
                            ffmpeg_path = os.path.join(root, 'ffmpeg.exe')
                            os.environ['PATH'] = os.path.dirname(ffmpeg_path) + os.pathsep + os.environ.get('PATH', '')
                            break
                except Exception:
                    pass
                from pydub import AudioSegment
                if ffmpeg_path:
                    try:
                        AudioSegment.converter = ffmpeg_path
                    except Exception:
                        pass
                silent = AudioSegment.silent(duration=3000)  # 3 seconds
                mp3_filename = f"{base_filename}.mp3"
                mp3_path = os.path.join(self.output_dir, mp3_filename)
                silent.export(mp3_path, format="mp3")
                audio_path = mp3_path
                audio_file = mp3_filename
                logger.info(f"Created silent placeholder MP3: {mp3_path}")
            except Exception as e:
                logger.error(f"Could not create silent MP3 placeholder: {e}\n{traceback.format_exc()}")
                # If pydub/ffmpeg missing, fall back to informative text file
                audio_placeholder_filename = f"{base_filename}_audio.txt"
                audio_placeholder_path = os.path.join(self.output_dir, audio_placeholder_filename)
                with open(audio_placeholder_path, 'w', encoding='utf-8') as f:
                    f.write(f"Generated Music Composition\n")
                    f.write(f"{'='*50}\n\n")
                    f.write(f"Title: {complete_metadata['title']}\n")
                    f.write(f"Emotion: {complete_metadata['emotion']}\n")
                    f.write(f"Genre: {complete_metadata['musical_properties']['genre']}\n")
                    f.write(f"Key: {complete_metadata['musical_properties']['key']}\n")
                    f.write(f"Tempo: {complete_metadata['musical_properties']['tempo_bpm']} BPM\n")
                    f.write(f"Instrumentation: {', '.join(complete_metadata['musical_properties']['instrumentation'])}\n")
                    f.write(f"\nAudio generation not available. Install audiocraft and ffmpeg+pydub for MP3 output.\n")
                audio_path = audio_placeholder_path
                audio_file = audio_placeholder_filename
        
        result = {
            'success': True,
            'metadata_file': metadata_filename,
            'audio_file': audio_file,
            'metadata_path': metadata_path,
            'audio_path': audio_path,
            'title': complete_metadata['title'],
            'downloadable': True,
            'complete_metadata': complete_metadata,
            # lightweight metadata for UI badges
            'metadata': {
                'generation_type': generation_metadata.get('generation_type')
            }
        }
        logger.info(f"Final rendering result: {result}")
        return result
    
    def export_formats(self, base_filename: str, formats: Optional[List[str]] = None) -> Dict:
        if formats is None:
            formats = ['json', 'txt']
        
        exports = {}
        
        for fmt in formats:
            export_filename = f"{base_filename}.{fmt}"
            export_path = os.path.join(self.output_dir, export_filename)
            exports[fmt] = {
                'filename': export_filename,
                'path': export_path,
                'status': 'ready'
            }
        
        return exports
    
    def cleanup_temp_files(self, keep_final: bool = True) -> int:
        if not os.path.exists(self.output_dir):
            return 0
        
        cleaned = 0
        for filename in os.listdir(self.output_dir):
            if keep_final and 'complete' in filename:
                continue
            
            filepath = os.path.join(self.output_dir, filename)
            if os.path.isfile(filepath):
                try:
                    os.remove(filepath)
                    cleaned += 1
                except Exception:
                    pass
        
        return cleaned

if __name__ == "__main__":
    agent = RendererAgent()
    
    test_generation = {
        'status': 'generated',
        'duration': 60,
        'format': 'audio_metadata'
    }
    
    test_controls = {
        'emotion': 'Joy',
        'tempo_bpm': 120,
        'tempo_marking': 'Allegro',
        'key': 'C major',
        'mode': 'major',
        'instrumentation': ['piano', 'strings'],
        'genre': 'uplifting orchestral',
        'dynamics': 'forte',
        'structure': {
            'form': 'short verse',
            'estimated_duration': '60 seconds'
        }
    }
    
    result = agent.render_final_output(test_generation, test_controls)
    print("Render Result:")
    print(json.dumps(result, indent=2))

