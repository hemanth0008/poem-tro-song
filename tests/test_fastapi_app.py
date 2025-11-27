import pytest
from fastapi.testclient import TestClient
from pathlib import Path
import sys
import os

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(_SRC_DIR))

# Ensure config is loaded first to set up environment variables for modules
# This is a workaround for how some modules might load config at import time.
# In a real app, this would be handled by a proper app startup sequence.
import config

# Temporarily set some config values for testing to ensure models don't fail to load
# or timeouts are reasonable. These are not permanent changes.
os.environ['TESSERACT_CMD'] = 'tesseract' # Assuming tesseract is in PATH for CI
os.environ['FFMPEG_PATH'] = 'ffmpeg' # Assuming ffmpeg is in PATH for CI
os.environ['USE_MUSICGEN'] = '0' # Force procedural for faster tests if musicgen is slow
os.environ['USE_DIFFUSION_MUSIC'] = '0' # Force procedural
os.environ['VOCAL_MAX_SEC'] = '10' # Shorten vocals for testing
os.environ['PROVENANCE_DB_PATH'] = str(Path(__file__).resolve().parent / "test_provenance.db")

from app import app
from workflow_pipeline import provenance_tracker # Explicitly import the global instance

# Ensure the test database is clean before each run
@pytest.fixture(autouse=True)
def clean_test_db():
    db_path = os.environ.get('PROVENANCE_DB_PATH')
    if db_path and os.path.exists(db_path):
        os.remove(db_path)
    # Ensure the globally instantiated tracker is using the test db path and re-initializes
    provenance_tracker.db_path = db_path
    provenance_tracker._init_database() # Re-initialize with the clean DB

    yield
    # Cleanup after test
    if db_path and os.path.exists(db_path):
        os.remove(db_path)

@pytest.fixture
def client():
    # Use the TestClient from FastAPI for testing
    return TestClient(app)

def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_generate_song_from_text(client):
    poem_text = "The sun sets, a mournful hue; A lonely silence falls on you."
    response = client.post(
        "/generate_song",
        data={"poem": poem_text, "style": "melancholy", "include_vocals": "true", "use_diffusion": "false"}
    )
    assert response.status_code == 200
    json_response = response.json()
    assert json_response["success"] is True
    assert "audio_file" in json_response["output"]
    assert "generation_id" in json_response
    assert json_response["analysis"]["emotion"] == "Sadness"

def test_generate_song_from_text_no_poem(client):
    response = client.post("/generate_song", data={"poem": "", "style": "calm"})
    assert response.status_code == 400
    assert response.json()["error"] == "Provide poem text or image."

def test_refine_song_tempo(client):
    poem_text = "A simple tune, so gentle and low."
    # First generate a song
    initial_response = client.post(
        "/generate_song",
        data={"poem": poem_text, "style": "calm", "include_vocals": "false", "use_diffusion": "false"}
    )
    assert initial_response.status_code == 200
    
    # Now refine it, making it faster
    response = client.post(
        "/refine",
        data={"poem": poem_text, "feedback": "make it faster by 20 bpm", "include_vocals": "false", "use_diffusion": "false"}
    )
    assert response.status_code == 200
    json_response = response.json()
    assert json_response["success"] is True
    assert json_response["control_signals"]["tempo_bpm"] == initial_response.json()["control_signals"]["tempo_bpm"] + 20

def test_get_statistics_empty(client):
    response = client.get("/api/statistics")
    assert response.status_code == 200
    json_response = response.json()
    assert json_response["success"] is True
    assert json_response["statistics"]["total_generations"] == 0

def test_get_statistics_after_generation(client):
    poem_text = "Test poem for statistics."
    client.post("/generate_song", data={"poem": poem_text, "style": "joy"})
    response = client.get("/api/statistics")
    assert response.status_code == 200
    json_response = response.json()
    assert json_response["success"] is True
    assert json_response["statistics"]["total_generations"] == 1
    assert json_response["statistics"]["emotion_distribution"]["Joy"] == 1

def test_get_lineage_after_generation(client):
    poem_text = "Another poem for lineage."
    gen_response = client.post("/generate_song", data={"poem": poem_text, "style": "hope"})
    assert gen_response.status_code == 200
    generation_id = gen_response.json()["generation_id"]

    response = client.get(f"/api/results/{generation_id}")
    assert response.status_code == 200
    json_response = response.json()
    assert json_response["success"] is True
    assert json_response["lineage"]["id"] == generation_id
    assert json_response["lineage"]["poem_text"] == poem_text
