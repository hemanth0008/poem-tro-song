import unittest
import json
import sys
from pathlib import Path
from fastapi.testclient import TestClient

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from app import app

class TestPoemSongApp(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(app)

    def test_refine_endpoint_faster(self):
        """
        Tests the /refine endpoint with "faster" feedback.
        """
        poem_text = "The sun sets, a mournful hue;\nA lonely silence falls on you."
        feedback = "make it faster"
        
        response = self.client.post(
            '/refine',
            data={'poem': poem_text, 'feedback': feedback}
        )
        
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        
        control_signals = data['control_signals']
        
        # Check that the tempo was increased
        self.assertGreater(control_signals['tempo_bpm'], 80)

    def test_refine_endpoint_slower(self):
        """
        Tests the /refine endpoint with "slower" feedback.
        """
        poem_text = "The sun sets, a mournful hue;\nA lonely silence falls on you."
        feedback = "make it slower"
        
        response = self.client.post(
            '/refine',
            data={'poem': poem_text, 'feedback': feedback}
        )
        
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        
        control_signals = data['control_signals']
        
        # Check that the tempo was decreased
        self.assertLess(control_signals['tempo_bpm'], 80)

if __name__ == '__main__':
    unittest.main()
