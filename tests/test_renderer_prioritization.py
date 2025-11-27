
import unittest
from unittest import mock
import sys
import os
from pathlib import Path

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from agents.renderer_agent import RendererAgent
from agents.musicgen_agent import MusicGenerationAgent

class TestRendererPrioritization(unittest.TestCase):

    @mock.patch('pydub.AudioSegment')
    @mock.patch('agents.renderer_agent.os.path.exists')
    def test_renderer_prioritizes_musicgen_output(self, mock_exists, mock_audio_segment):
        """
        Tests that the RendererAgent prioritizes audio_path/audio_file from generation_metadata.
        """
        # Mock os.path.exists to return True for our dummy audio path
        mock_exists.return_value = True

        # Mock AudioSegment to prevent actual file operations
        mock_audio_segment.from_file.return_value = mock.Mock(export=mock.Mock())

        renderer = RendererAgent()

        # Simulate output from MusicGenerationAgent
        dummy_audio_path = "/tmp/musicgen_output.wav"
        dummy_audio_file = "musicgen_output.wav"

        generation_metadata = {
            'audio_path': dummy_audio_path,
            'audio_file': dummy_audio_file,
            'poem': "test poem",
            'include_vocals': False
        }
        control_signals = {
            'emotion': 'Joy',
            'tempo_bpm': 120,
            'key': 'C major',
            'mode': 'major',
            'instrumentation': ['piano'],
            'genre': 'uplifting orchestral',
            'dynamics': 'forte',
            'structure': {'duration_seconds': 20}
        }

        result = renderer.render_final_output(generation_metadata, control_signals)

        # Assert that AudioSegment.from_file was called with the dummy audio path
        mock_audio_segment.from_file.assert_called_with(dummy_audio_path)
        
        # Assert that the result indicates success and contains the correct audio file
        self.assertTrue(result['success'])
        self.assertIn('song_joy', result['audio_file']) # Check for base filename in path
        self.assertIn('song_joy', result['audio_path']) # Check for base filename in path

    @mock.patch('pydub.AudioSegment')
    @mock.patch('agents.renderer_agent.os.path.exists')
    @mock.patch('agents.renderer_agent.build_index')
    def test_renderer_falls_back_to_samples(self, mock_build_index, mock_exists, mock_audio_segment):
        """
        Tests that the RendererAgent falls back to sample-based rendering if no
        audio_path/audio_file is provided in generation_metadata.
        """
        # Mock os.path.exists to return False for any audio_path, simulating no pre-generated audio
        mock_exists.return_value = False
        
        # Mock AudioSegment to prevent actual file operations
        mock_audio_segment.from_file.return_value = mock.Mock(export=mock.Mock(), __len__=mock.Mock(return_value=1000))
        mock_audio_segment.silent.return_value = mock.Mock(overlay=mock.Mock(return_value=mock.Mock(export=mock.Mock(), __len__=mock.Mock(return_value=1000))))

        # Mock build_index to return a dummy index
        mock_sample_index = mock.Mock()
        mock_sample_index.find_best_sample.return_value = "/dummy/sample.wav"
        mock_build_index.return_value = mock_sample_index

        renderer = RendererAgent()

        generation_metadata = {
            'poem': "test poem",
            'include_vocals': False
        }
        control_signals = {
            'emotion': 'Joy',
            'tempo_bpm': 120,
            'key': 'C major',
            'mode': 'major',
            'instrumentation': ['piano'],
            'genre': 'uplifting orchestral',
            'dynamics': 'forte',
            'structure': {'duration_seconds': 20}
        }

        result = renderer.render_final_output(generation_metadata, control_signals)

        # Assert that build_index was called (indicating sample-based rendering was attempted)
        mock_build_index.assert_called_once()
        mock_sample_index.find_best_sample.assert_called_with('piano')
        
        # Assert that the result indicates success and contains an audio file
        self.assertTrue(result['success'])
        self.assertIn('song_joy', result['audio_file'])
        self.assertIn('song_joy', result['audio_path'])
        mock_audio_segment.from_file.assert_called_with("/dummy/sample.wav")
