
import unittest
import sys
from pathlib import Path

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from agents.refinement_agent import RefinementAgent

class TestRefinementAgent(unittest.TestCase):

    def setUp(self):
        self.agent = RefinementAgent()

    def test_evaluate_alignment_aligned(self):
        """
        Tests that alignment is reported as aligned when controls are within optimal ranges.
        """
        control_signals = {
            'emotion': 'Joy',
            'tempo_bpm': 120,
            'key': 'C major',
            'mode': 'major'
        }
        generation_metadata = {'generated_at': 12345}
        
        evaluation = self.agent.evaluate_alignment(control_signals, generation_metadata)
        
        self.assertTrue(evaluation['is_aligned'])
        self.assertGreaterEqual(evaluation['alignment_score'], 0.7)
        self.assertEqual(len(evaluation['issues']), 0)
        self.assertEqual(len(evaluation['suggestions']), 0)

    def test_evaluate_alignment_not_aligned_tempo(self):
        """
        Tests that alignment is reported as not aligned when tempo is outside optimal range.
        """
        control_signals = {
            'emotion': 'Sadness',
            'tempo_bpm': 150, # Too fast for sadness
            'key': 'A minor',
            'mode': 'minor'
        }
        generation_metadata = {'generated_at': 12345}
        
        evaluation = self.agent.evaluate_alignment(control_signals, generation_metadata)
        
        self.assertFalse(evaluation['is_aligned'])
        self.assertLessEqual(evaluation['alignment_score'], 0.7)
        self.assertIn('Tempo 150 BPM is outside optimal range for emotion.', evaluation['issues'])
        self.assertEqual(len(evaluation['suggestions']), 1)
        self.assertEqual(evaluation['suggestions'][0]['parameter'], 'tempo')

    def test_evaluate_alignment_not_aligned_mode(self):
        """
        Tests that alignment is reported as not aligned when key mode is suboptimal.
        """
        control_signals = {
            'emotion': 'Sadness',
            'tempo_bpm': 70,
            'key': 'C major', # Suboptimal for sadness
            'mode': 'major'
        }
        generation_metadata = {'generated_at': 12345}
        
        evaluation = self.agent.evaluate_alignment(control_signals, generation_metadata)
        
        self.assertFalse(evaluation['is_aligned'])
        self.assertLessEqual(evaluation['alignment_score'], 0.8)
        self.assertEqual(len(evaluation['suggestions']), 1)
        self.assertEqual(evaluation['suggestions'][0]['parameter'], 'key_mode')

    def test_apply_refinements(self):
        """
        Tests that refinements are applied correctly and improve alignment.
        """
        control_signals = {
            'emotion': 'Sadness',
            'tempo_bpm': 150,
            'key': 'C major',
            'mode': 'major'
        }
        generation_metadata = {'generated_at': 12345}
        
        initial_evaluation = self.agent.evaluate_alignment(control_signals, generation_metadata)
        self.assertFalse(initial_evaluation['is_aligned'])
        
        refined_controls, refinement_history = self.agent.apply_refinements(
            control_signals, initial_evaluation
        )
        
        self.assertTrue(refined_controls['refinement_iterations'] > 0)
        self.assertIn('final_alignment_score', refined_controls)
        self.assertGreater(refined_controls['final_alignment_score'], initial_evaluation['alignment_score'])
        
        # Verify that tempo and mode were adjusted
        self.assertNotEqual(refined_controls['tempo_bpm'], control_signals['tempo_bpm'])
        self.assertNotEqual(refined_controls['mode'], control_signals['mode'])
        self.assertEqual(refined_controls['mode'], 'minor') # Sadness prefers minor

    def test_generate_feedback_report(self):
        """
        Tests that a feedback report is generated correctly.
        """
        original_controls = {
            'emotion': 'Sadness',
            'tempo': 150,
            'key': 'C major',
            'mode': 'major'
        }
        refined_controls = {
            'emotion': 'Sadness',
            'tempo': 70,
            'key': 'A minor',
            'mode': 'minor',
            'final_alignment_score': 0.9
        }
        history = [
            {
                'iteration': 1,
                'adjustments': {'tempo': 70},
                'previous_score': 0.5,
                'new_score': 0.7
            }
        ]
        
        report = self.agent.generate_feedback_report(original_controls, refined_controls, history)
        
        self.assertTrue(report['refinement_applied'])
        self.assertEqual(report['total_iterations'], 1)
        self.assertEqual(len(report['improvements']), 3) # tempo, key, mode
        self.assertEqual(report['improvements'][0]['parameter'], 'tempo')
        self.assertEqual(report['improvements'][0]['from'], 150)
        self.assertEqual(report['improvements'][0]['to'], 70)

if __name__ == '__main__':
    unittest.main()
