import unittest
import sys
from pathlib import Path
from PIL import Image

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from agents.ocr_agent import OCRAgent

class TestOCRAgent(unittest.TestCase):

    def setUp(self):
        self.agent = OCRAgent()
        self.test_image_path = Path(__file__).resolve().parents[1] / 'test_ocr.png'

    def test_extract_text_from_image(self):
        """
        Tests that the OCRAgent can extract text from a simple test image.
        """
        with open(self.test_image_path, 'rb') as f:
            image_bytes = f.read()
        
        extracted_text = self.agent.extract_text_from_image(image_bytes)
        
        # The expected text is "Smoke across the river\nwhispers in twilight"
        # We'll check if the extracted text contains the key words,
        # as OCR can sometimes have minor variations.
        extracted_text_lower = extracted_text.lower()
        self.assertIn("smoke", extracted_text_lower)
        self.assertIn("whispers", extracted_text_lower)

if __name__ == '__main__':
    unittest.main()