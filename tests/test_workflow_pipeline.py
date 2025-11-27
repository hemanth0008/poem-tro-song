
import unittest
import sys
import os
from pathlib import Path

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from workflow_pipeline import run_generation_pipeline

class TestWorkflowPipeline(unittest.TestCase):

    def test_run_generation_pipeline_success(self):
        """
        Tests that the generation pipeline runs successfully and returns the expected output structure.
        """
        poem_text = """The sun sets, a mournful hue;
A lonely silence falls on you."""
        user_style = "melancholy"

        # Run the pipeline
        result = run_generation_pipeline(poem_text, user_style)

        # Assert that the pipeline reports success
        self.assertTrue(result.get('success'))

        # Assert that the main keys are present in the result
        self.assertIn('generation_id', result)
        self.assertIn('analysis', result)
        self.assertIn('control_signals', result)
        self.assertIn('output', result)
        self.assertIn('lineage', result)

        # Assert that the output contains an audio file
        output = result.get('output', {})
        self.assertIn('audio_file', output)
        self.assertIsNotNone(output.get('audio_file'))

        # Assert that the analysis reflects the input
        analysis = result.get('analysis', {})
        self.assertEqual(analysis.get('emotion'), 'Sadness')

        # Assert that lyric alignment is present when vocals are included (default)
        self.assertIn('lyric_alignment', result.get('output', {}).get('complete_metadata', {}).get('generation_info', {}))
        self.assertIsInstance(result['output']['complete_metadata']['generation_info']['lyric_alignment'], list)

if __name__ == '__main__':
    unittest.main()
