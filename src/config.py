# src/config.py

import os
from pathlib import Path

# Tesseract configuration
TESSERACT_CMD = os.environ.get("TESSERACT_CMD")

# Music generation configuration
USE_MUSICGEN = os.environ.get('USE_MUSICGEN', '0') in ['1', 'true', 'True']
USE_DIFFUSION_MUSIC = os.environ.get('USE_DIFFUSION_MUSIC', '0') in ['1', 'true', 'True']
DIFFUSION_MODEL = os.environ.get('DIFFUSION_MODEL', 'audioldm2').lower()
try:
    DIFFUSION_TIMEOUT_SEC = int(os.environ.get('DIFFUSION_TIMEOUT_SEC', '20'))
except (ValueError, TypeError):
    DIFFUSION_TIMEOUT_SEC = 20

try:
    FORCE_FULL_SONG_SEC = int(os.environ.get('FORCE_FULL_SONG_SEC', '0'))
except (ValueError, TypeError):
    FORCE_FULL_SONG_SEC = 0

CPU_DIFFUSION_PROFILE = os.environ.get('CPU_DIFFUSION_PROFILE', 'conservative').lower()
try:
    DIFFUSION_CPU_STEPS = int(os.environ.get('DIFFUSION_CPU_STEPS', '').strip() or 0)
except (ValueError, TypeError):
    DIFFUSION_CPU_STEPS = 0
try:
    DIFFUSION_CPU_SECONDS = int(os.environ.get('DIFFUSION_CPU_SECONDS', '').strip() or 0)
except (ValueError, TypeError):
    DIFFUSION_CPU_SECONDS = 0

# Refinement agent configuration
EMOTION_TEMPO_RANGES = {
    'joy': (100, 140),
    'sadness': (50, 80),
    'anger': (120, 160),
    'fear': (90, 120),
    'calm': (50, 70),
    'hope': (80, 100),
    'nostalgia': (60, 85),
    'love': (70, 90)
}

EMOTION_KEY_PREFERENCES = {
    'joy': ['major'],
    'sadness': ['minor'],
    'anger': ['minor'],
    'fear': ['minor'],
    'calm': ['major'],
    'hope': ['major'],
    'nostalgia': ['major', 'minor'],
    'love': ['major']
}

# Orchestrator configuration
EMOTION_MAPPINGS = {
    'joy': {
        'tempo_bpm': 120,
        'tempo_range': 'Allegro',
        'key': 'C major',
        'mode': 'major',
        'instrumentation': ['piano', 'strings', 'flute'],
        'dynamics': 'forte',
        'genre': 'uplifting orchestral'
    },
    'sadness': {
        'tempo_bpm': 70,
        'tempo_range': 'Adagio',
        'key': 'A minor',
        'mode': 'minor',
        'instrumentation': ['solo piano', 'cello'],
        'dynamics': 'piano',
        'genre': 'melancholic ballad'
    },
    'anger': {
        'tempo_bpm': 140,
        'tempo_range': 'Presto',
        'key': 'D minor',
        'mode': 'minor',
        'instrumentation': ['drums', 'electric guitar', 'bass'],
        'dynamics': 'fortissimo',
        'genre': 'aggressive rock'
    },
    'fear': {
        'tempo_bpm': 100,
        'tempo_range': 'Moderato',
        'key': 'E minor',
        'mode': 'minor',
        'instrumentation': ['strings', 'synthesizer', 'timpani'],
        'dynamics': 'mezzo-forte',
        'genre': 'suspenseful cinematic'
    },
    'calm': {
        'tempo_bpm': 60,
        'tempo_range': 'Lento',
        'key': 'F major',
        'mode': 'major',
        'instrumentation': ['acoustic guitar', 'harp', 'soft strings'],
        'dynamics': 'pianissimo',
        'genre': 'ambient meditation'
    },
    'hope': {
        'tempo_bpm': 90,
        'tempo_range': 'Andante',
        'key': 'G major',
        'mode': 'major',
        'instrumentation': ['piano', 'violin', 'choir'],
        'dynamics': 'mezzo-forte',
        'genre': 'inspirational orchestral'
    },
    'nostalgia': {
        'tempo_bpm': 75,
        'tempo_range': 'Andante',
        'key': 'B♭ major',
        'mode': 'major',
        'instrumentation': ['acoustic guitar', 'piano', 'clarinet'],
        'dynamics': 'mezzo-piano',
        'genre': 'folk ballad'
    },
    'love': {
        'tempo_bpm': 80,
        'tempo_range': 'Andante',
        'key': 'E♭ major',
        'mode': 'major',
        'instrumentation': ['piano', 'strings', 'saxophone'],
        'dynamics': 'mezzo-forte',
        'genre': 'romantic ballad'
    }
}

# Renderer agent configuration
FFMPEG_PATH = os.environ.get("FFMPEG_PATH")
SOUNDFONT_PATH = os.environ.get("SOUNDFONT_PATH")
try:
    VOCAL_SEC_PER_LINE = float(os.environ.get('VOCAL_SEC_PER_LINE', '8.0'))
except (ValueError, TypeError):
    VOCAL_SEC_PER_LINE = 8.0
try:
    VOCAL_MAX_SEC = int(os.environ.get('VOCAL_MAX_SEC', '120'))
except (ValueError, TypeError):
    VOCAL_MAX_SEC = 120
PREFER_OFFLINE_VOICES = os.environ.get('PREFER_OFFLINE_VOICES', '0') in ['1', 'true', 'True']
USE_MELODY_SINGER = os.environ.get('USE_MELODY_SINGER', '0') in ['1', 'true', 'True']

# Melody singer configuration
EMOTION_CONTOURS = {
    "calm": [0, 1, 0, -1, 0],
    "sad": [0, -1, -2, -1, 0],
    "hope": [0, 2, 4, 2, 0],
    "love": [0, 1, 2, 1, 0],
}

# Provenance tracker configuration
PROVENANCE_DB_PATH = os.environ.get("PROVENANCE_DB_PATH", str(Path(__file__).resolve().parents[1] / "data" / "provenance.db"))

# Sample indexer configuration
SUPPORTED_EXTS = {".wav", ".mp3", ".flac", ".ogg"}

# TTS Vocals configuration
EMOTION_PROSODY = {
    "calm": {"rate": "-10%", "pitch": "-2st", "volume": "-1dB", "pause_ms": 450},
    "sad": {"rate": "-12%", "pitch": "-2st", "volume": "-1dB", "pause_ms": 550},
    "hope": {"rate": "+6%", "pitch": "+1st", "volume": "+0dB", "pause_ms": 280},
    "love": {"rate": "-2%", "pitch": "+0st", "volume": "+0dB", "pause_ms": 320},
}
VOICE_PREFERENCES = {
    "male": ["guy", "male", "baritone"],
    "female": ["jenny", "aria", "female", "soprano"],
}