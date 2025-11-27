
import unittest
import os
import sys
from pathlib import Path
import numpy as np
from pydub import AudioSegment

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from alignment.lyrics_aligner import align_lines_to_audio, _estimate_syllables

class TestLyricsAligner(unittest.TestCase):

    def setUp(self):
        """Set up a dummy audio file for testing."""
        self.sr = 22050
        self.duration_sec = 5
        self.test_audio_path = "test_aligner_audio.wav"
        
        # Create a simple audio signal with clear onsets
        # Pulses at 1s, 2s, 3s, 4s
        y = np.zeros(self.sr * self.duration_sec)
        for i in range(1, 5):
            y[i * self.sr : i * self.sr + 100] = 1
        
        # Convert to pydub AudioSegment and export
        y_int = (y * 32767).astype(np.int16)
        audio_segment = AudioSegment(
            y_int.tobytes(), 
            frame_rate=self.sr,
            sample_width=y_int.dtype.itemsize, 
            channels=1
        )
        audio_segment.export(self.test_audio_path, format="wav")

    def tearDown(self):
        """Clean up the dummy audio file."""
        if os.path.exists(self.test_audio_path):
            os.remove(self.test_audio_path)

    def test_estimate_syllables(self):
        """Tests the syllable estimation heuristic."""
        self.assertEqual(_estimate_syllables("Hello world"), 3)
        self.assertEqual(_estimate_syllables("This is a test"), 4)
        self.assertEqual(_estimate_syllables("Syllable"), 3)
        self.assertEqual(_estimate_syllables("Fire"), 1)

    def test_align_lines_to_audio(self):
        """Tests the main alignment function with a dummy audio file."""
        poem_text = """Line one is here
Line two is there
A third line appears
The final line"""

        alignments = align_lines_to_audio(poem_text, self.test_audio_path, tempo_bpm=120)

        # 1. Check basic structure
        self.assertIsInstance(alignments, list)
        self.assertEqual(len(alignments), 4)

        # 2. Check item structure and types
        for item in alignments:
            self.assertIn("line", item)
            self.assertIn("start", item)
            self.assertIn("end", item)
            self.assertIsInstance(item["line"], str)
            self.assertIsInstance(item["start"], float)
            self.assertIsInstance(item["end"], float)

        # 3. Check for plausible timings
        last_end_time = -1.0
        for i, item in enumerate(alignments):
            self.assertGreater(item["end"], item["start"], f"Line {i}: end time should be after start time")
            self.assertGreaterEqual(item["start"], last_end_time, f"Line {i}: start time should not be before previous end time")
            last_end_time = item["end"]
        
        # Check that the last line ends near the end of the audio
        self.assertGreater(alignments[-1]["end"], self.duration_sec - 1.5, "The last line should end near the end of the audio")

    def test_align_lines_no_text(self):
        """Tests that the function handles empty text gracefully."""
        poem_text = ""
        alignments = align_lines_to_audio(poem_text, self.test_audio_path, tempo_bpm=120)
        self.assertEqual(alignments, [])

if __name__ == '__main__':
    unittest.main()
