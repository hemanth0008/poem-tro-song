import os
from pathlib import Path
import json
import time
from typing import Dict, Optional
import numpy as np
from scipy.io.wavfile import write as wavfile_write
import concurrent.futures

import config

# Import dataset manager
try:
    from utils.dataset_manager import MusicDatasetManager
except ImportError:
    print("Dataset manager not found. Will create default datasets...")
    import sys
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from utils.dataset_manager import MusicDatasetManager

class MusicGenerationAgent:
    def __init__(self, output_dir: str = None):
        base_dir = Path(__file__).resolve().parents[1]
        audio_dir = base_dir / 'static' / 'audio'
        self.output_dir = str(
            audio_dir if output_dir is None else Path(output_dir)
        )
        os.makedirs(self.output_dir, exist_ok=True)

        # Initialize dataset manager
        self.dataset_manager = MusicDatasetManager()
        print("Music datasets loaded successfully")

        self.musicgen_model = None

        # Configuration from config
        self.use_musicgen = config.USE_MUSICGEN
        self.use_diffusion_music = config.USE_DIFFUSION_MUSIC
        self.force_full_song_sec = config.FORCE_FULL_SONG_SEC

        self._diffusion_pipeline = None

        # Only load MusicGen if explicitly requested and diffusion is off.
        if (not self.use_diffusion_music) and self.use_musicgen:
            try:
                from audiocraft.models import MusicGen
                print("Loading MusicGen model (USE_MUSICGEN=1)...")
                self.musicgen_model = MusicGen.get_pretrained(
                    "facebook/musicgen-small"
                )
                self.musicgen_model.set_generation_params(duration=60)
                print("MusicGen model loaded successfully")
            except ImportError:
                print(
                    "audiocraft not installed. Install with: pip install audiocraft"
                )
                print("Falling back to procedural audio generation.")
                self.musicgen_model = None
            except Exception as e:
                print(f"Warning: Could not load MusicGen: {e}")
                print("Falling back to procedural audio generation.")
                self.musicgen_model = None

    def generate_music(self, control_signals: Dict, poem_text: str) -> Dict:
        # Enhance control signals with dataset knowledge
        enhanced_signals = self.dataset_manager.enhance_control_signals(
            control_signals, poem_text
        )

        emotion = enhanced_signals['emotion'].lower()
        tempo = enhanced_signals['tempo_bpm']
        key = enhanced_signals['key']
        instrumentation = enhanced_signals['primary_instrument']

        timestamp = int(time.time())
        base_filename = f"{emotion}_{timestamp}"

        prompt = self._create_musicgen_prompt(enhanced_signals, poem_text)

        generation_metadata = {
            'status': 'generated',
            'emotion': enhanced_signals['emotion'],
            'tempo': tempo,
            'key': key,
            'instrumentation': instrumentation,
            'genre': enhanced_signals['genre'],
            'duration': self._estimate_duration(poem_text),
            'generated_at': timestamp,
            'format': 'audio_metadata',
            'description': self._create_description(enhanced_signals),
            'prompt': prompt,
            'dataset_enhanced': True,
            'vocal_echo_boost': control_signals.get('vocal_echo_boost', False)
        }
        result = {
            'success': True,
            'generation_info': generation_metadata,
        }
        # 1) Try optional diffusion path if enabled
        if self.use_diffusion_music:
            diff_ok, diff_audio_path, diff_audio_file, diff_msg = \
                self._try_diffusion_generate(
                    prompt=prompt,
                    duration_sec=max(
                        8, min(20, self._estimate_duration(poem_text))
                    ),
                    sample_rate=44100
                )
            if diff_ok and diff_audio_path:
                result['audio_file'] = diff_audio_file
                result['audio_path'] = diff_audio_path
                result['generation_info']['format'] = 'wav'
                result['generation_info']['audio_file'] = diff_audio_file
                result['generation_info']['audio_path'] = diff_audio_path
                result['generation_info']['diffusion_used'] = True
                result['generation_info']['diffusion_model'] = \
                    self.diffusion_model_name
                result['message'] = \
                    diff_msg or 'Diffusion audio generated successfully'
                return result
            else:
                # mark fallback for transparency
                result['generation_info']['diffusion_used'] = False
                result['generation_info']['diffusion_fallback'] = True

        # 2) Try MusicGen if available
        if self.musicgen_model is not None:
            try:
                print("Using MusicGen for audio generation.")
                print(f"Generating audio with MusicGen: {prompt[:100]}...")
                audio_output = self.musicgen_model.generate([prompt])

                audio_filename = f"{base_filename}.wav"
                audio_path = os.path.join(self.output_dir, audio_filename)

                audio_array = audio_output[0].cpu().numpy()
                wavfile_write(audio_path, rate=32000, data=audio_array.T)

                result['audio_file'] = audio_filename
                result['audio_path'] = audio_path
                result['generation_info']['format'] = 'wav'
                # Expose audio file info in generation metadata
                result['generation_info']['audio_file'] = audio_filename
                result['generation_info']['audio_path'] = audio_path
                result['message'] = \
                    'Real audio generated successfully with MusicGen'
                print(f"Audio saved to: {audio_path}")
                return result
            except Exception as e:
                print(f"Error during audio generation: {e}")
                result['error'] = str(e)
                result['message'] = f'Audio generation failed: {e}'

        # 3) Procedural audio fallback
        # Ensure metadata generation works properly
        metadata_filename = f"{base_filename}.json"
        metadata_path = os.path.join(self.output_dir, metadata_filename)
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(generation_metadata, f, indent=2, ensure_ascii=False)
        result['metadata_file'] = metadata_filename
        result['metadata_path'] = metadata_path
        result['message'] = \
            'Procedural audio generated (model path unavailable or failed)'
        print(f"Metadata saved to: {metadata_path}")

        try:
            print("Using procedural audio fallback for audio generation.")
            sr = 32000
            forced = int(self.force_full_song_sec) if getattr(
                self, 'force_full_song_sec', 0
            ) > 0 else 0
            cs_struct = enhanced_signals.get('structure', {})
            duration_sec = int(cs_struct.get('duration_seconds', 0))
            if duration_sec <= 0:
                duration_sec = forced if forced > 0 else max(
                    8, min(14, self._estimate_duration(poem_text))
                )
            t = np.linspace(
                0, duration_sec, int(sr * duration_sec), endpoint=False
            )

            # --- Harmonic bed tied to key ---
            key_note = key.split()[0] if key else 'C'
            note_freqs = {
                'C': 261.63, 'C#': 277.18, 'Db': 277.18, 'D': 293.66,
                'D#': 311.13, 'Eb': 311.13, 'E': 329.63, 'F': 349.23,
                'F#': 369.99, 'Gb': 369.99, 'G': 392.00, 'G#': 415.30,
                'Ab': 415.30, 'A': 440.00, 'A#': 466.16, 'Bb': 466.16,
                'B': 493.88
            }
            base_f = note_freqs.get(
                key_note.replace('♭', 'b').replace('♯', '#'), 261.63
            )
            chord = (
                np.sin(2*np.pi*base_f*t) +
                0.5*np.sin(2*np.pi*base_f*5/4*t) +
                0.5*np.sin(2*np.pi*base_f*3/2*t)
            )

            # --- Tempo-driven envelope (audible change when tempo changes) ---
            bpm = max(40, min(180, tempo))
            beat_sec = 60.0 / bpm
            # Slow pulsating pad at half-note rate
            pad_env = 0.5 * (
                1 + np.sin(2 * np.pi * (1 / (2 * beat_sec)) * t)
            )

            # --- Simple drum layer when drums requested ---
            inst_list = [
                i.lower() for i in enhanced_signals.get('instrumentation', [])
            ]
            has_drums = any('drum' in i for i in inst_list)
            drum_layer = np.zeros_like(t, dtype=np.float32)
            if has_drums:
                # Clicky kick every beat using short decays
                beat_positions = np.arange(0, duration_sec, beat_sec)
                for bp in beat_positions:
                    idx = int(bp * sr)
                    if idx >= len(drum_layer):
                        break
                    decay_len = int(0.08 * sr)  # 80 ms kick
                    end_idx = min(len(drum_layer), idx + decay_len)
                    env_kick = np.linspace(1.0, 0.0, end_idx - idx)
                    drum_layer[idx:end_idx] += 0.9 * env_kick * np.sin(
                        2 * np.pi * 60 * np.linspace(
                            0, (end_idx - idx) / sr, end_idx - idx,
                            endpoint=False
                        )
                    )

            # --- Simple bass layer when bass requested ---
            has_bass = any('bass' in i for i in inst_list)
            bass_layer = np.zeros_like(t, dtype=np.float32)
            if has_bass:
                bass_f = base_f / 2.0
                # Bass notes on every quarter note with shorter sustain
                for bp in np.arange(0, duration_sec, beat_sec):
                    idx = int(bp * sr)
                    if idx >= len(bass_layer):
                        break
                    note_len = int(min(0.35 * sr, (duration_sec - bp) * sr))
                    end_idx = idx + note_len
                    if end_idx <= idx:
                        continue
                    env_note = np.linspace(1.0, 0.2, note_len)
                    tt = np.linspace(
                        0, note_len / sr, note_len, endpoint=False
                    )
                    bass_layer[idx:end_idx] += \
                        0.6 * env_note * np.sin(2 * np.pi * bass_f * tt)

            # Mix layers with conservative levels
            audio = (
                chord * pad_env + drum_layer + bass_layer
            ).astype(np.float32)
            audio = audio / max(1e-6, np.max(np.abs(audio))) * 0.6
            audio_stereo = np.stack([audio, audio], axis=-1)
            audio_filename = f"{base_filename}.wav"
            audio_path = os.path.join(self.output_dir, audio_filename)
            try:
                wavfile_write(
                    audio_path,
                    rate=sr,
                    data=(audio_stereo * 32767).astype(np.int16)
                )
            except Exception:
                import wave
                with wave.open(audio_path, 'wb') as wf:
                    wf.setnchannels(2)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(
                        (audio_stereo * 32767).astype('<i2').tobytes()
                    )
            result['audio_file'] = audio_filename
            result['audio_path'] = audio_path
            result['generation_info']['format'] = 'wav'
            result['generation_info']['audio_file'] = audio_filename
            result['generation_info']['audio_path'] = audio_path
            print(f"Procedural audio saved to: {audio_path}")
        except Exception as e:
            result['error'] = f'Procedural synthesis failed: {e}'
            print(f"Procedural synthesis failed: {e}")

        return result

    def _try_diffusion_generate(
            self, prompt: str, duration_sec: int, sample_rate: int = 44100
    ) -> (bool, Optional[str], Optional[str], Optional[str]):
        """
        Attempt to generate audio using a diffusion model with strict timeout.
        Returns (ok, path, file, message).
        """
        if self.diffusion_model_name not in ('audioldm2', 'riffusion'):
            return False, None, None, 'Unknown diffusion model'

        def _worker():
            # Import inside worker to avoid blocking main if missing
            import numpy as _np
            try:
                if self.diffusion_model_name == 'audioldm2':
                    import torch
                    from diffusers import AudioLDM2Pipeline
                    device = 'cuda' if torch.cuda.is_available() else 'cpu'
                    dtype = torch.float16 if (device == 'cuda') \
                        else torch.float32
                    pipe = AudioLDM2Pipeline.from_pretrained(
                        "cvssp/audioldm2", torch_dtype=dtype
                    )
                    pipe = pipe.to(device)

                    # The explicit loading of GPT2LMHeadModel has been removed.
                    # This was likely a workaround for a previous version of
                    # the diffusers library.
                    # The pipeline should handle the loading of all necessary
                    # components automatically.
                    # If diffusion-based generation fails, this may be the
                    # cause.
                    # Lighter settings on CPU to fit within timeout;
                    # allow env overrides
                    steps = 20
                    target_len = int(duration_sec)
                    if device == 'cpu':
                        if self.cpu_diffusion_steps > 0:
                            steps = self.cpu_diffusion_steps
                        else:
                            steps = 8 if self.cpu_diffusion_profile != \
                                'aggressive' else 12
                        if self.cpu_diffusion_seconds > 0:
                            target_len = min(
                                self.cpu_diffusion_seconds, int(duration_sec)
                            )
                        else:
                            target_len = min(
                                6 if self.cpu_diffusion_profile !=
                                'aggressive' else 10, int(duration_sec)
                            )
                    else:
                        # On GPU/MPS, allow forced full length
                        if getattr(self, 'force_full_song_sec', 0) > 0:
                            target_len = min(
                                int(self.force_full_song_sec),
                                int(duration_sec)
                            )
                    out = pipe(
                        prompt,
                        num_inference_steps=steps,
                        audio_length_in_s=target_len,
                        guidance_scale=3.0
                    )
                    audio = out.audios[0]  # shape [samples]
                    sr = out.sample_rate if hasattr(out, 'sample_rate') \
                        else sample_rate
                else:
                    # Minimal Riffusion-style fallback: if actual pipeline not
                    # present, raise to trigger fallback
                    # A full Riffusion integration (spectrogram diffusion +
                    # inversion) is heavier; prefer AudioLDM2.
                    raise ImportError(
                        'Riffusion pipeline not integrated; prefer AudioLDM2'
                    )

                # Ensure stereo shape and normalization
                a = audio.astype(_np.float32)
                a = a / max(1e-6, _np.max(_np.abs(a))) * 0.7
                stereo = _np.stack([a, a], axis=-1)
                ts = int(time.time())
                fname = f"diff_{ts}.wav"
                fpath = os.path.join(self.output_dir, fname)
                wavfile_write(
                    fpath,
                    rate=sr,
                    data=(stereo * 32767).astype(_np.int16)
                )
                return (
                    True, fpath, fname,
                    f'Diffusion (AudioLDM2) audio generated: steps={steps}, '
                    f'seconds={target_len}, device={device}'
                )
            except Exception as e:
                import traceback as _tb
                _msg = f"Diffusion generation failed: {e}\n{_tb.format_exc()}"
                print(_msg)
                return False, None, None, _msg

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(_worker)
                ok, path, fname, msg = fut.result(
                    timeout=max(5, self.diffusion_timeout_sec)
                )
                return ok, path, fname, msg
        except concurrent.futures.TimeoutError:
            print('Diffusion generation timed out')
            return False, None, None, 'Diffusion generation timed out'
        except Exception as e:
            return False, None, None, f'Diffusion error: {e}'

    def _create_musicgen_prompt(
            self, control_signals: Dict, poem_text: str
    ) -> str:
        """Create optimized prompt for MusicGen with dataset enhancements"""
        # Get dataset-based prompt enhancement
        enhancement = self.dataset_manager.get_musicgen_prompt_enhancement(
            control_signals, poem_text
        )

        prompt = (
            f"Generate a {control_signals['genre']} composition "
            f"in {control_signals['key']} at "
            f"{control_signals['tempo_bpm']} BPM, "
            f"featuring {control_signals['primary_instrument']}, "
            f"expressing {control_signals['emotion'].lower()}, "
            f"with {control_signals['dynamics']} dynamics"
            f"{enhancement}"
        )
        return prompt

    def _estimate_duration(self, poem_text: str) -> int:
        lines = len(poem_text.strip().split('\n'))
        base_duration = 30
        duration = base_duration + (lines * 5)
        return min(duration, 180)

    def _create_description(self, control_signals: Dict) -> str:
        description = (
            f"This is a {control_signals['genre']} piece designed to evoke a "
            f"feeling of {control_signals['emotion'].lower()}. "
            "It is composed in the key of {control_signals['key']} with a "
            f"tempo of {control_signals['tempo_bpm']} BPM. "
            f"The primary instrument is the "
            f"{control_signals['primary_instrument']}, supported by "
            f"{', '.join(control_signals['instrumentation'][1:])}. "
            f"The piece follows a {control_signals['structure']['form']} "
            f"structure, with an estimated duration of "
            f"{control_signals['structure']['estimated_duration']}."
        )
        return description


if __name__ == "__main__":
    # Example usage with diffusion enabled
    os.environ['USE_DIFFUSION_MUSIC'] = '1'
    os.environ['DIFFUSION_TIMEOUT_SEC'] = '5'  # Set a short timeout for testing

    agent = MusicGenerationAgent()

    test_controls = {
        'emotion': 'Sadness',
        'tempo_bpm': 70,
        'key': 'A minor',
        'primary_instrument': 'solo piano',
        'instrumentation': ['solo piano', 'cello'],
        'genre': 'melancholic ballad',
        'structure': {
            'form': 'short verse',
            'estimated_duration': '60 seconds'
        },
        'dynamics': 'piano'
    }

    test_poem = "The sun sets, a mournful hue; " \
                "A lonely silence falls on you."

    result = agent.generate_music(test_controls, test_poem)
    print(json.dumps(result, indent=2))
    # Example usage with diffusion disabled (MusicGen or procedural)
    os.environ['USE_DIFFUSION_MUSIC'] = '0'
    agent_no_diffusion = MusicGenerationAgent()
    result_no_diffusion = agent_no_diffusion.generate_music(
        test_controls, test_poem
    )
    print(json.dumps(result_no_diffusion, indent=2))
