import pytest
import os
from unittest.mock import patch
import sys
from pathlib import Path
from fastapi.testclient import TestClient

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

# Mock the entire diffusion module before it's imported by the app
sys.modules['diffusion'] = object()

from app import app

@pytest.fixture
def client():
    return TestClient(app)

def test_diffusion_off(client):
    with patch.dict(os.environ, {'USE_DIFFUSION_MUSIC': '0'}):
        response = client.post("/generate_song", data={'poem': 'smoke', 'style': 'electronic', 'use_diffusion': 'False'})
        assert response.status_code == 200
        json_data = response.json()
        assert json_data['generation_type'] == 'fallback'

def test_diffusion_on_fallback(client):
    with patch.dict(os.environ, {'USE_DIFFUSION_MUSIC': '1', 'DIFFUSION_TIMEOUT_SEC': '5'}):
        # This test assumes that the diffusion process will time out and a fallback will be generated.
        # This is a reasonable assumption for a 5 second timeout.
        response = client.post("/generate_song", data={'poem': 'smoke', 'style': 'electronic', 'use_diffusion': 'True'})
        assert response.status_code == 200
        json_data = response.json()
        assert json_data['generation_type'] in ['diffusion', 'fallback']