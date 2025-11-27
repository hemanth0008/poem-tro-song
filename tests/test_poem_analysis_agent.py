import unittest
import sys
from pathlib import Path

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from agents.poem_analysis_agent import PoemAnalysisAgent

class TestPoemAnalysisAgent(unittest.TestCase):

    def test_sentiment_analyzer_initialization(self):
        """
        Tests that the sentiment_analyzer is initialized correctly.
        """
        agent = PoemAnalysisAgent()
        # This test will fail if nltk is not installed, which is the desired behavior
        # as it indicates a missing optional dependency.
        self.assertIsNotNone(agent.sentiment_analyzer)

    def test_emotion_classification_without_ml_model(self):
        """
        Tests the keyword-based emotion classification.
        """
        agent = PoemAnalysisAgent(use_trained_model=False)
        poem = "I feel so happy and full of joy."
        emotion, confidence = agent.classify_emotion(poem)
        self.assertEqual(emotion, "joy")
        self.assertGreater(confidence, 0.5)

    def test_emotion_classification_with_sad_poem(self):
        """
        Tests the keyword-based emotion classification with a sad poem.
        """
        agent = PoemAnalysisAgent(use_trained_model=False)
        poem = "Tears fall like rain, a sad and lonely day."
        emotion, confidence = agent.classify_emotion(poem)
        self.assertEqual(emotion, "sadness")
        self.assertGreater(confidence, 0.5)

if __name__ == '__main__':
    unittest.main()
