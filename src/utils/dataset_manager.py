import os
import json
import random
from typing import Dict, List
from pathlib import Path

# Global variable to prevent multiple initializations
_initialized = False

class MusicDatasetManager:
    """
    Manages music datasets for enhanced song generation.
    Provides reference patterns, styles, and musical elements from curated datasets.
    """
    
    def __init__(self, datasets_dir: str = None):
        global _initialized
        if datasets_dir is None:
            # Use the repo's src/datasets directory relative to this file
            base_dir = Path(__file__).resolve().parents[1]
            self.datasets_dir = str(base_dir / "datasets")
        else:
            self.datasets_dir = datasets_dir
        
        # Load data first
        self.genre_patterns = self._load_genre_patterns()
        self.emotion_mappings = self._load_emotion_mappings()
        self.instrument_combinations = self._load_instrument_combinations()
        # Optional Indian classical datasets (non-breaking)
        self.raga_db = self._safe_load_json(os.path.join(self.datasets_dir, 'ragas.json'))
        self.tala_db = self._safe_load_json(os.path.join(self.datasets_dir, 'talas.json'))
        
        # Only initialize once to prevent reloading loops
        if not _initialized:
            # Create datasets directory if it doesn't exist
            os.makedirs(os.path.join(self.datasets_dir, "genre_patterns"), exist_ok=True)
            os.makedirs(os.path.join(self.datasets_dir, "emotion_mappings"), exist_ok=True)
            os.makedirs(os.path.join(self.datasets_dir, "instrument_combinations"), exist_ok=True)
            
            # Initialize with default datasets if none exist
            self._initialize_default_datasets()
            _initialized = True

    def _safe_load_json(self, path: str) -> Dict:
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Warning: failed to load dataset {path}: {e}")
        return {}
    
    def _load_genre_patterns(self) -> Dict:
        """Load genre patterns from dataset files"""
        patterns = {}
        genre_dir = os.path.join(self.datasets_dir, "genre_patterns")
        
        if os.path.exists(genre_dir):
            for filename in os.listdir(genre_dir):
                if filename.endswith(".json"):
                    try:
                        with open(os.path.join(genre_dir, filename), 'r') as f:
                            genre_data = json.load(f)
                            patterns.update(genre_data)
                    except Exception as e:
                        print(f"Error loading genre pattern {filename}: {e}")
        
        return patterns
    
    def _load_emotion_mappings(self) -> Dict:
        """Load emotion mappings from dataset files"""
        mappings = {}
        emotion_dir = os.path.join(self.datasets_dir, "emotion_mappings")
        
        if os.path.exists(emotion_dir):
            for filename in os.listdir(emotion_dir):
                if filename.endswith(".json"):
                    try:
                        with open(os.path.join(emotion_dir, filename), 'r') as f:
                            emotion_data = json.load(f)
                            mappings.update(emotion_data)
                    except Exception as e:
                        print(f"Error loading emotion mapping {filename}: {e}")
        
        return mappings
    
    def _load_instrument_combinations(self) -> Dict:
        """Load instrument combinations from dataset files"""
        combinations = {}
        instrument_dir = os.path.join(self.datasets_dir, "instrument_combinations")
        
        if os.path.exists(instrument_dir):
            for filename in os.listdir(instrument_dir):
                if filename.endswith(".json"):
                    try:
                        with open(os.path.join(instrument_dir, filename), 'r') as f:
                            instrument_data = json.load(f)
                            combinations.update(instrument_data)
                    except Exception as e:
                        print(f"Error loading instrument combination {filename}: {e}")
        
        return combinations
    
    def _initialize_default_datasets(self):
        """Initialize default datasets if none exist"""
        # Create default genre patterns
        if not self.genre_patterns:
            default_genres = {
                "romantic ballad": {
                    "tempo_range": [60, 85],
                    "key_preferences": ["E♭ major", "A major", "D major"],
                    "rhythm_patterns": ["4/4 with gentle arpeggios", "3/4 waltz-like"],
                    "typical_instruments": ["piano", "strings", "acoustic guitar"]
                },
                "melancholic ballad": {
                    "tempo_range": [55, 75],
                    "key_preferences": ["A minor", "D minor", "G minor"],
                    "rhythm_patterns": ["4/4 with sparse notes", "6/8 flowing"],
                    "typical_instruments": ["piano", "cello", "acoustic guitar"]
                },
                "upbeat pop": {
                    "tempo_range": [100, 130],
                    "key_preferences": ["C major", "G major", "F major"],
                    "rhythm_patterns": ["4/4 with syncopation", "4/4 with driving beat"],
                    "typical_instruments": ["electric guitar", "drums", "synth"]
                },
                "electronic dance": {
                    "tempo_range": [120, 140],
                    "key_preferences": ["F minor", "C minor", "G minor"],
                    "rhythm_patterns": ["4/4 with four-on-floor", "4/4 with breakbeats"],
                    "typical_instruments": ["synth", "drums", "bass"]
                },
                "ambient": {
                    "tempo_range": [60, 90],
                    "key_preferences": ["E minor", "B minor", "D major"],
                    "rhythm_patterns": ["free-flowing", "subtle pulse"],
                    "typical_instruments": ["synth pads", "piano", "atmospheric sounds"]
                }
            }
            
            with open(os.path.join(self.datasets_dir, "genre_patterns", "default_genres.json"), 'w') as f:
                json.dump(default_genres, f, indent=2)
            
            self.genre_patterns = default_genres
        
        # Create default emotion mappings
        if not self.emotion_mappings:
            default_emotions = {
                "joy": {
                    "tempo_range": [90, 140],
                    "key_preferences": ["C major", "D major", "A major"],
                    "dynamics": "forte",
                    "typical_genres": ["upbeat pop", "electronic dance"],
                    "instrumentation": ["piano", "strings", "drums"]
                },
                "sadness": {
                    "tempo_range": [55, 80],
                    "key_preferences": ["A minor", "D minor", "G minor"],
                    "dynamics": "piano",
                    "typical_genres": ["melancholic ballad", "ambient"],
                    "instrumentation": ["piano", "cello", "acoustic guitar"]
                },
                "love": {
                    "tempo_range": [65, 95],
                    "key_preferences": ["E♭ major", "A major", "F major"],
                    "dynamics": "mezzo-forte",
                    "typical_genres": ["romantic ballad", "pop ballad"],
                    "instrumentation": ["piano", "strings", "acoustic guitar"]
                },
                "anger": {
                    "tempo_range": [100, 160],
                    "key_preferences": ["E minor", "A minor", "D minor"],
                    "dynamics": "fortissimo",
                    "typical_genres": ["rock", "metal"],
                    "instrumentation": ["electric guitar", "drums", "bass"]
                },
                "calm": {
                    "tempo_range": [60, 85],
                    "key_preferences": ["G major", "D major", "E minor"],
                    "dynamics": "piano",
                    "typical_genres": ["ambient", "new age"],
                    "instrumentation": ["piano", "synth pads", "acoustic guitar"]
                }
            }
            
            with open(os.path.join(self.datasets_dir, "emotion_mappings", "default_emotions.json"), 'w') as f:
                json.dump(default_emotions, f, indent=2)
            
            self.emotion_mappings = default_emotions
        
        # Create default instrument combinations
        if not self.instrument_combinations:
            default_combinations = {
                "orchestral": [
                    ["strings", "brass", "woodwinds", "percussion"],
                    ["strings", "piano", "harp"],
                    ["solo violin", "strings", "timpani"]
                ],
                "band": [
                    ["electric guitar", "bass", "drums"],
                    ["acoustic guitar", "bass", "drums", "piano"],
                    ["piano", "bass", "drums", "saxophone"]
                ],
                "electronic": [
                    ["synth", "drums", "bass"],
                    ["synth pads", "synth lead", "drums"],
                    ["piano", "synth pads", "electronic drums"]
                ],
                "acoustic": [
                    ["acoustic guitar", "piano", "upright bass"],
                    ["piano", "cello", "acoustic guitar"],
                    ["solo piano"]
                ]
            }
            
            with open(os.path.join(self.datasets_dir, "instrument_combinations", "default_combinations.json"), 'w') as f:
                json.dump(default_combinations, f, indent=2)
            
            self.instrument_combinations = default_combinations
    
    def get_genre_pattern(self, genre: str) -> Dict:
        """Get pattern data for a specific genre"""
        return self.genre_patterns.get(genre.lower(), {})
    
    def get_emotion_mapping(self, emotion: str) -> Dict:
        """Get mapping data for a specific emotion"""
        return self.emotion_mappings.get(emotion.lower(), {})
    
    def get_instrument_combination(self, style: str) -> List[str]:
        """Get instrument combination for a specific style"""
        combinations = self.instrument_combinations.get(style.lower(), [])
        if combinations:
            return random.choice(combinations)
        return []
    
    def enhance_control_signals(self, control_signals: Dict, poem_text: str = "") -> Dict:
        """Enhance control signals with dataset knowledge"""
        enhanced = control_signals.copy()
        
        # Get emotion mapping
        emotion = control_signals.get('emotion', 'calm').lower()
        emotion_data = self.get_emotion_mapping(emotion)
        
        # Get genre pattern
        genre = control_signals.get('genre', '')
        if not genre and emotion_data:
            # If no genre specified, pick one from emotion's typical genres
            typical_genres = emotion_data.get('typical_genres', [])
            if typical_genres:
                genre = random.choice(typical_genres)
                enhanced['genre'] = genre
        
        genre_data = self.get_genre_pattern(genre)
        
        # If user refined parameters, do not override core musical intents
        user_refined = bool(enhanced.get('refined'))

        # Enhance tempo only if not user-refined and outside reasonable range
        if not user_refined and genre_data and 'tempo_range' in genre_data:
            current_tempo = enhanced.get('tempo_bpm', 0)
            min_tempo, max_tempo = genre_data['tempo_range']
            if current_tempo < min_tempo or current_tempo > max_tempo:
                enhanced['tempo_bpm'] = random.randint(min_tempo, max_tempo)
        
        # Enhance key only if not user-refined and not specified
        if not user_refined and genre_data and 'key_preferences' in genre_data and not enhanced.get('key'):
            enhanced['key'] = random.choice(genre_data['key_preferences'])
        
        # Enhance instrumentation; if refined, only augment without removing
        if genre_data and 'typical_instruments' in genre_data:
            # If no instrumentation or limited instrumentation, enhance it
            current_instruments = enhanced.get('instrumentation', [])
            if len(current_instruments) < 2:
                # Get typical instruments for this genre
                typical_instruments = genre_data['typical_instruments']
                
                # Add some typical instruments if not already present
                for instrument in typical_instruments:
                    if instrument not in current_instruments:
                        current_instruments.append(instrument)
                # When refined, do not delete existing user-chosen instruments; just cap length
                enhanced['instrumentation'] = current_instruments[:4]
                enhanced['primary_instrument'] = current_instruments[0]
        
        # Add rhythm pattern information if available
        if genre_data and 'rhythm_patterns' in genre_data:
            enhanced['rhythm_pattern'] = random.choice(genre_data['rhythm_patterns'])
        
        # Raga-aware enhancement: detect some common ragas and switch to Indian classical palette
        try:
            text = (poem_text or "")
            text_l = text.lower()
            # Prefer external raga_db if available; fallback to a minimal inline map
            inline_raga = {'yaman': {}, 'bhairav': {}, 'bhupali': {}, 'kafi': {}}
            raga_names = set(self.raga_db.keys()) if self.raga_db else set(inline_raga.keys())
            detected = None
            for name in raga_names:
                if name in text_l or f"raga {name}" in text_l or f"raag {name}" in text_l:
                    detected = name
                    break
            if detected:
                # Source info from db if available
                info = None
                if self.raga_db and detected in self.raga_db:
                    info = self.raga_db[detected]
                # Build fields
                enhanced['genre'] = 'indian classical'
                enhanced['mode'] = f"raga {detected.capitalize()}"
                # keep user tempo if reasonable, else use suggested
                suggested_tempo = (info.get('default_tempo_bpm') if info else None) or enhanced.get('tempo_bpm', 72)
                t = int(suggested_tempo)
                enhanced['tempo_bpm'] = max(50, min(120, t))
                # Instruments
                insts = (info.get('instruments') if info else ['sitar','tabla','tanpura','bansuri'])
                enhanced['instrumentation'] = insts
                enhanced['primary_instrument'] = insts[0]
                # Key/svara scale metadata for downstream melodic shaping (non-breaking)
                aro = info.get('arohana') if info else None
                ava = info.get('avarohana') if info else None
                if aro or ava:
                    enhanced['svara_scale'] = {
                        'raga': detected,
                        'arohana': aro or [],
                        'avarohana': ava or [],
                        'vadi': info.get('vadi') if info else None,
                        'samvadi': info.get('samvadi') if info else None
                    }
                # Tala: default to teentaal if present in tala db
                tala_name = 'teentaal' if ('teentaal' in (self.tala_db or {})) else None
                if tala_name:
                    beats = int(self.tala_db[tala_name]['beats'])
                    enhanced['tala'] = {'name': tala_name, 'beats': beats, 'sam_index': int(self.tala_db[tala_name].get('sam_index', 0))}
                    enhanced['rhythm_pattern'] = f"{tala_name} ({beats}-beat cycle)"
        except Exception:
            pass

        return enhanced
    
    def get_musicgen_prompt_enhancement(self, control_signals: Dict, poem_text: str = "") -> str:
        """Get enhanced prompt for MusicGen based on dataset knowledge"""
        genre = control_signals.get('genre', '')
        genre_data = self.get_genre_pattern(genre)
        
        enhancement = ""
        
        # Add rhythm pattern information if available
        if genre_data and 'rhythm_patterns' in genre_data:
            rhythm = random.choice(genre_data['rhythm_patterns'])
            enhancement += f" with {rhythm} rhythm"
        
        return enhancement

# Example usage
if __name__ == "__main__":
    dataset_manager = MusicDatasetManager()
    
    test_controls = {
        'emotion': 'Sadness',
        'tempo_bpm': 70,
        'key': 'A minor',
        'primary_instrument': 'solo piano',
        'instrumentation': ['solo piano'],
        'genre': 'melancholic ballad',
        'dynamics': 'piano'
    }
    
    enhanced_controls = dataset_manager.enhance_control_signals(test_controls)
    print("Enhanced controls:")
    print(json.dumps(enhanced_controls, indent=2))
    
    prompt_enhancement = dataset_manager.get_musicgen_prompt_enhancement(enhanced_controls)
    print(f"\nPrompt enhancement: {prompt_enhancement}")