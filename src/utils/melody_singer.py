import os
import re
from typing import List, Tuple, Optional, Dict

import numpy as np
import soundfile as sf

try:
    import pyrubberband as pyrb  # requires Rubber Band CLI installed on system
    RUBBERBAND_AVAILABLE = True
except Exception:
    RUBBERBAND_AVAILABLE = False

from pydub import AudioSegment

import config
from utils.text_helpers import _est_syllables_len # Moved here


# Simple emotion -> contour presets (in semitones relative to spoken pitch)
EMOTION_CONTOURS = config.EMOTION_CONTOURS


def _pick_contour(emotion: str) -> List[int]:
    e = (emotion or "").lower()
    if "calm" in e:
        return EMOTION_CONTOURS["calm"]
    if "sad" in e or "melanch" in e:
        return EMOTION_CONTOURS["sad"]
    if "hope" in e or "motivat" in e or "awe" in e or "inspir" in e:
        return EMOTION_CONTOURS["hope"]
    if "love" in e:
        return EMOTION_CONTOURS["love"]
    return [0, 1, 0]


def _phrase_to_notes(phrase: str, contour: List[int]) -> Tuple[List[int], List[float]]:
    """
    Map a phrase to a sequence of notes expressed as semitone offsets and relative durations (sums to 1.0).
    """
    # Heuristic syllable count for duration shaping
    syllables = _est_syllables_len(phrase) # Use imported function
    n_notes = min(max(3, syllables // 2), 8)
    # Choose from contour
    notes = [contour[i % len(contour)] for i in range(n_notes)]
    # Duration profile: longer at start/end
    base = np.ones(n_notes, dtype=np.float32)
    if n_notes >= 3:
        base[0] *= 1.3
        base[-1] *= 1.3
    durs = base / base.sum()
    return notes, durs.tolist()


def _ensure_tmp(base_out: str, suffix: str) -> str:
    root, _ = os.path.splitext(base_out)
    return f"{root}{suffix}"


SVARA_TO_ST = {
    'S': 0, 'r': 1, 'R': 2, 'g': 3, 'G': 4, 'M': 5, 'M#': 6, 'P': 7,
    'd': 8, 'D': 9, 'n': 10, 'N': 11, "S'": 12
}

def _snap_to_svara(semitone: int, allowed: List[int]) -> int:
    if not allowed:
        return semitone
    # Snap to nearest allowed step
    return min(allowed, key=lambda a: abs(a - semitone))


def process_phrase_with_melody(tts_path: str, phrase_text: str, emotion: str, tempo_bpm: int = 80, svara_scale: Optional[Dict] = None) -> AudioSegment:
    """
    Convert a spoken TTS phrase into a lightly melodic phrase using Rubber Band (if available).
    Returns a pydub AudioSegment. Falls back to the original audio if processing is unavailable.
    """
    try:
        seg = AudioSegment.from_file(tts_path)
        if not RUBBERBAND_AVAILABLE:
            return seg
        # Load raw audio
        wav_path = tts_path
        if not tts_path.lower().endswith('.wav'):
            wav_path = _ensure_tmp(tts_path, "_in.wav")
            seg.export(wav_path, format="wav")
        y, sr = sf.read(wav_path, always_2d=False)
        if y.ndim > 1:
            y = y[:, 0]
        # Build melody
        contour = _pick_contour(emotion)
        notes, dur_profile = _phrase_to_notes(phrase_text, contour)
        # If a svara scale (arohana/avarohana) is provided, build allowed semitone set
        allowed = []
        vadi_target = None
        try:
            if isinstance(svara_scale, dict):
                seq = (svara_scale.get('arohana') or []) + (svara_scale.get('avarohana') or [])
                allowed = [SVARA_TO_ST[s] for s in seq if s in SVARA_TO_ST]
                # Ensure within +/- 12 window
                allowed = [x for x in allowed if -12 <= x <= 12]
                v = svara_scale.get('vadi')
                if v in SVARA_TO_ST:
                    vadi_target = SVARA_TO_ST[v]
        except Exception:
            allowed = []
        total_sec = len(seg) / 1000.0
        note_durs = [max(0.08, d * total_sec) for d in dur_profile]
        # Split into contiguous chunks by time proportion
        out_chunks = []
        start = 0
        for idx, st in enumerate(notes):
            dur = note_durs[len(out_chunks)]
            end = min(len(y), int((start / total_sec + dur) * sr)) if total_sec > 0 else len(y)
            end = int(min(len(y), start + dur * sr))
            y_chunk = y[int(start):int(end)]
            # Limit semitone shift to +/- 3 for quality
            st = max(-3, min(3, st))
            # Snap to nearest allowed svara if provided
            if allowed:
                st = _snap_to_svara(st, allowed)
            # For final chunk, bias towards vadi if available
            if vadi_target is not None and idx == len(notes) - 1:
                st = _snap_to_svara(vadi_target, allowed or [vadi_target])
            if len(y_chunk) == 0:
                continue
            # Pitch shift without changing overall duration
            y_ps = pyrb.pitch_shift(y_chunk, sr, n_steps=st)
            out_chunks.append(y_ps)
            start = end
        if not out_chunks:
            return seg
        y_out = np.concatenate(out_chunks)
        out_wav = _ensure_tmp(tts_path, "_mel.wav")
        sf.write(out_wav, y_out, sr)
        return AudioSegment.from_file(out_wav)
    except Exception:
        return AudioSegment.from_file(tts_path)