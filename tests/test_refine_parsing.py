import pytest
import sys
from pathlib import Path

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

from agents.refinement_agent import RefinementAgent

@pytest.fixture
def refinement_agent():
    return RefinementAgent()

def test_parse_tempo(refinement_agent):
    feedback = "faster by 20 bpm"
    base_controls = {'tempo_bpm': 120}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert adjustments['tempo_bpm'] == 140

def test_parse_panning(refinement_agent):
    feedback = "pan guitar left 40; pan piano right 30"
    base_controls = {}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert adjustments['mix_overrides']['panning']['guitar'] == -0.4
    assert adjustments['mix_overrides']['panning']['piano'] == 0.3

def test_parse_tempo_qualitative(refinement_agent):
    feedback = "make it a bit faster"
    base_controls = {'tempo_bpm': 100}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert adjustments['tempo_bpm'] > 100

def test_parse_panning_qualitative(refinement_agent):
    feedback = "bass left"
    base_controls = {}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert adjustments['mix_overrides']['panning']['bass'] < 0

def test_parse_genre_replacement(refinement_agent):
    feedback = "make it fully cinematic"
    base_controls = {'genre': 'rock'}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert adjustments['genre'] == 'cinematic'

def test_parse_instrumentation(refinement_agent):
    feedback = "add drums and sitar"
    base_controls = {'instrumentation': ['piano']}
    adjustments = refinement_agent.parse_user_feedback(feedback, base_controls)
    assert 'drums' in adjustments['instrumentation']
    assert 'sitar' in adjustments['instrumentation']
    assert 'piano' in adjustments['instrumentation']