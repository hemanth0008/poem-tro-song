import re
import os
from typing import Dict, List, Tuple, Optional
import numpy as np
from agents.ocr_agent import OCRAgent

class PoemAnalysisAgent:
    def __init__(self, use_trained_model=True, model_path="models/emotion_classifier"):
        self.use_trained_model = use_trained_model
        self.model_path = model_path
        self.ml_classifier = None
        self.ocr_agent = OCRAgent()
        # Sentiment is optional; try to import nltk for fallback sentiment analysis.
        # We catch any exception here (not just ImportError) so that binary
        # incompatibilities in sklearn/numpy or other NLTK dependencies do
        # not crash the whole app.
        try:
            from nltk.sentiment.vader import SentimentIntensityAnalyzer
            import nltk
            try:
                nltk.data.find('sentiment/vader_lexicon.zip')
            except Exception:
                try:
                    print("Downloading vader_lexicon for sentiment analysis...")
                    nltk.download('vader_lexicon')
                except Exception:
                    pass
            self.sentiment_analyzer = SentimentIntensityAnalyzer()
        except Exception as e:
            print("Warning: NLTK sentiment analyzer unavailable; proceeding without it.")
            print(f"Details: {e}")
            self.sentiment_analyzer = None
        self._yake_extractor = None
        self._analysis_cache = {}
        if use_trained_model and os.path.exists(model_path):
            try:
                from transformers import pipeline
                print(f"Loading trained emotion classifier from {model_path}")
                self.ml_classifier = pipeline(
                    "text-classification",
                    model=model_path,
                    top_k=3,
                    device=-1
                )
                print("✓ Trained emotion classifier loaded successfully")
            except Exception as e:
                print(f"Warning: Could not load trained model: {e}")
                print("Falling back to lightweight keyword-based classification")
                self.ml_classifier = None
        
        self.emotion_keywords = {
            'joy': ['happy','joy','delight','cheer','bright','smile','laugh','sunshine','love','wonderful','glad','bliss'],
            'sadness': ['sad','sorrow','tears','cry','lonely','grief','melancholy','mournful','despair','blue','regret','remorse','lament'],
            'anger': ['angry','rage','fury','mad','hate','bitter','wrath','fierce','violent','storm','resentment','spite','contempt'],
            'fear': ['fear','afraid','terror','scared','anxiety','worry','dread','panic','nervous','tremb'],
            'calm': ['calm','peace','serene','tranquil','quiet','still','gentle','soft','ease','rest'],
            'hope': ['hope','dream','wish','aspire','believe','faith','light','dawn','tomorrow','future'],
            'nostalgia': ['memory','remember','past','yesterday','once','used to','long ago','forget','recall'],
            'love': ['love','heart','dear','beloved','cherish','adore','tender','sweet','kiss','embrace'],
            'excitement': ['excite','thrill','ecstatic','hype','rush','buzz','euphoric','electric','can\'t wait','can not wait','energized'],
            'resentment': ['resent','resentment','bitterness','grudge','spiteful','simmering','begrudge'],
            'regret': ['regret','remorse','sorry','lament','wish I had','should have','if only'],
            'realization': ['realize','realization','epiphany','suddenly','it dawned','awakening','now I see','I see now']
        }
        
    def preprocess_text(self, text: str) -> str:
        text = text.lower()
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def extract_features(self, text: str) -> Dict[str, float]:
        preprocessed = self.preprocess_text(text)
        words = preprocessed.split()
        
        features = {}
        for emotion, keywords in self.emotion_keywords.items():
            score = sum(1 for word in words if any(kw in word for kw in keywords))
            features[emotion] = score
        
        features['poem_length'] = len(words)
        features['unique_words'] = len(set(words))
        features['avg_word_length'] = np.mean([len(w) for w in words]) if words else 0
        
        return features
    def _extract_keyphrases(self, text: str) -> List[str]:
        try:
            if self._yake_extractor is None:
                import yake
                self._yake_extractor = yake.KeywordExtractor(lan='en', n=1, top=8)
            keywords = self._yake_extractor.extract_keywords(text)
            phrases = [k for k, _ in sorted(keywords, key=lambda x: -x[1])]  # highest scores first
            # If extractor returns too few, fallback to simple nouns/unique tokens
            if len(phrases) < 3:
                tokens = [w for w in self.preprocess_text(text).split() if len(w) > 3]
                uniq_tokens = list(dict.fromkeys(tokens))  # preserve order
                return uniq_tokens[:5]
            return phrases[:8]
        except Exception:
            tokens = [w for w in self.preprocess_text(text).split() if len(w) > 3]
            uniq_tokens = list(dict.fromkeys(tokens))  # preserve order
            return uniq_tokens[:5]

    def _structure_cues(self, text: str) -> Dict[str, float]:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if not lines:
            return {'avg_line_len': 0, 'line_len_var': 0, 'stanzas': 0, 'rhyme_density': 0}
        avg_len = float(np.mean([len(line) for line in lines]))
        var_len = float(np.var([len(line) for line in lines]))
        stanzas = text.count('\n\n') + 1

        def last_sound(s: str) -> str:
            s = re.sub(r"[^a-zA-Z]", "", s.lower())
            return s[-3:] if len(s) >= 3 else s

        endings = [last_sound(line) for line in lines]
        rhyme_pairs = 0
        total_pairs = max(1, len(endings) - 1)
        for i in range(len(endings) - 1):
            if endings[i] and endings[i] == endings[i + 1]:
                rhyme_pairs += 1
        rhyme_density = rhyme_pairs / total_pairs
        return {
            'avg_line_len': round(avg_len, 2),
            'line_len_var': round(var_len, 2),
            'stanzas': stanzas,
            'rhyme_density': round(float(rhyme_density), 2)
        }
    
    def classify_emotion(self, text: str) -> Tuple[str, float]:
        if self.ml_classifier is not None:
            try:
                results = self.ml_classifier(text)
                emotion = results[0][0]['label'].lower()
                confidence = results[0][0]['score']
                return emotion, confidence
            except Exception as e:
                print(f"ML classification error: {e}, falling back to keywords")
        
        features = self.extract_features(text)
        emotion_scores = {emotion: features[emotion] for emotion in self.emotion_keywords.keys()}
        total_keywords = sum(emotion_scores.values())
        if total_keywords == 0:
            compound = 0.0
            if self.sentiment_analyzer is not None:
                try:
                    sentiment = self.sentiment_analyzer.polarity_scores(text)
                    compound = sentiment.get('compound', 0.0)
                except Exception:
                    compound = 0.0
            if compound >= 0.3:
                return 'joy', 0.6
            if compound <= -0.3:
                return 'sadness', 0.6
            return 'calm', 0.5
        dominant_emotion = max(emotion_scores.items(), key=lambda x: x[1])[0]
        compound = 0.0
        if self.sentiment_analyzer is not None:
            try:
                sentiment = self.sentiment_analyzer.polarity_scores(text)
                compound = sentiment.get('compound', 0.0)
            except Exception:
                compound = 0.0
        if compound >= 0.5:
            positive_candidates = ['joy', 'love', 'hope']
            best = max(positive_candidates, key=lambda e: emotion_scores.get(e, 0))
            final_emotion = best if emotion_scores.get(best, 0) > 0 else 'joy'
            base_conf = 0.65
        elif compound <= -0.5:
            negative_candidates = ['sadness', 'anger', 'fear']
            best = max(negative_candidates, key=lambda e: emotion_scores.get(e, 0))
            final_emotion = best if emotion_scores.get(best, 0) > 0 else 'sadness'
            base_conf = 0.65
        else:
            final_emotion = dominant_emotion
            base_conf = 0.55
        kw_conf = emotion_scores.get(final_emotion, 0) / max(1, total_keywords)
        confidence = min(max((base_conf + kw_conf) / 2.0, 0.3), 0.95)
        return final_emotion, confidence    
    def analyze_poem(self, poem_text: str, user_style: Optional[str] = None) -> Dict:
        key = (poem_text or "") + "\n--style--\n" + (user_style or "")
        import hashlib
        h = hashlib.sha256(key.encode('utf-8')).hexdigest()
        if h in self._analysis_cache:
            return self._analysis_cache[h]
        emotion, confidence = self.classify_emotion(poem_text)
        
        # Map style hints to canonical emotions (override if provided)
        if user_style:
            style = user_style.strip().lower()
            style_map = {
                'melancholy': 'sadness',
                'melancholic': 'sadness',
                'romantic': 'love',
                'energetic': 'joy',
                'peaceful': 'calm',
                'serene': 'calm',
                'anxious': 'fear',
                'nostalgic': 'nostalgia',
                'angry': 'anger',
                'joyful': 'joy',
                'calmness': 'calm',
                'calming': 'calm',
                'relaxed': 'calm',
                'tranquil': 'calm',
                'motivation': 'hope',
                'motivational': 'hope',
                'determined': 'hope',
                'awe': 'hope',
                'inspired': 'hope',
                'excitement': 'excitement',
                'excited': 'excitement'
            }
            # additional multi-word variants
            if style in ['self love', 'self-love', 'selflove', 'self compassion', 'self-compassion']:
                mapped = 'love'
            else:
                mapped = style_map.get(style, style)
            if mapped in self.emotion_keywords:
                emotion = mapped
                confidence = 0.9
        
        features = self.extract_features(poem_text)
        keyphrases = self._extract_keyphrases(poem_text)
        structure = self._structure_cues(poem_text)
        
        analysis = {
            'poem': poem_text,
            'emotion': emotion.capitalize(),
            'confidence': round(confidence, 2),
            'word_count': features['poem_length'],
            'unique_words': features['unique_words'],
            'detected_themes': self._get_top_themes(features),
            'keyphrases': keyphrases,
            'structure_cues': structure,
            'classification_method': 'ml_model' if self.ml_classifier else 'keyword_based'
        }
        self._analysis_cache[h] = analysis
        return analysis

    def analyze_image(self, image_bytes: bytes, user_style: Optional[str] = None) -> Dict:
        poem_text = self.ocr_agent.extract_and_process_poem(image_bytes)
        return self.analyze_poem(poem_text, user_style)
    def _get_top_themes(self, features: Dict[str, float]) -> List[str]:
        emotion_scores = {
            emotion: features[emotion] 
            for emotion in self.emotion_keywords.keys()
            if features[emotion] > 0
        }
        
        sorted_emotions = sorted(
            emotion_scores.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        return [emotion.capitalize() for emotion, _ in sorted_emotions[:3]]


if __name__ == "__main__":
    agent = PoemAnalysisAgent()
    
    test_poem = """    The sun sets, a mournful hue;
    A lonely silence falls on you.
        Shadows dance in twilight's embrace,    Memories linger in this quiet place.
    """
    
    result = agent.analyze_poem(test_poem)
    print("Poem Analysis Result:")
    print(f"Emotion: {result['emotion']}")
    print(f"Confidence: {result['confidence']}")
    print(f"Themes: {result['detected_themes']}")
