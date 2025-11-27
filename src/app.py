import sys
from pathlib import Path
import os
import uuid
import re
import traceback
from typing import Optional

# Add src directory to path to allow imports
_SRC_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SRC_DIR))

from fastapi import FastAPI, UploadFile, File, Form, Request
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Import the centralized pipeline and agents
from workflow_pipeline import run_generation_pipeline, poem_agent, provenance_tracker
from agents.orchestrator import GenerativeOrchestrator
from agents.refinement_agent import RefinementAgent

def _parse_bool(value: any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ['1', 'true', 'yes', 'on']
    if isinstance(value, int):
        return value == 1
    return False

# Instantiate agents
orchestrator = GenerativeOrchestrator()
refinement_agent = RefinementAgent()

BASE_DIR = Path(__file__).resolve().parent
STATIC_AUDIO_DIR = BASE_DIR / 'static' / 'audio'
UPLOADS_DIR = BASE_DIR / 'uploads'
TEMPLATE_DIR = BASE_DIR / 'templates'

app = FastAPI(title="Poem-to-Song Generation System")

# Configure templates
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    # Check for a static index.html first (e.g., from a static build)
    static_index = BASE_DIR / "static" / "index.html"
    if static_index.exists():
        return FileResponse(static_index)
    # Otherwise, render the dynamic template
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/results/{generation_id}")
async def get_results(generation_id: int):
    try:
        lineage = provenance_tracker.get_generation_lineage(generation_id)
        if not lineage:
            return JSONResponse({'error': 'Generation not found'}, status_code=404)
        return JSONResponse({'success': True, 'lineage': lineage})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'error': str(e)}, status_code=500)

@app.get("/api/statistics")
async def get_statistics():
    try:
        stats = provenance_tracker.get_statistics()
        recent = provenance_tracker.get_recent_generations(limit=5)
        return JSONResponse({'success': True, 'statistics': stats, 'recent_generations': recent})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'error': str(e)}, status_code=500)


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_FOLDER = str(UPLOADS_DIR)
os.makedirs(STATIC_AUDIO_DIR, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def _run_text_pipeline(poem: str,
                      style: Optional[str],
                      include_vocals: bool,
                      voice_id: str,
                      prefer_offline: bool = False,
                      vocal_echo_boost: bool = False):
    """Helper to invoke run_generation_pipeline for text input."""
    return run_generation_pipeline(
        poem_text=poem.strip(),
        user_style=style,
        include_vocals=include_vocals,
        voice_id=voice_id,
        prefer_offline=prefer_offline,
        vocal_echo_boost=vocal_echo_boost,
    )


async def _run_image_pipeline(image: UploadFile,
                              style: Optional[str],
                              include_vocals: bool,
                              voice_id: str,
                              prefer_offline: bool = False,
                              vocal_echo_boost: bool = False):
    """Helper to handle image uploads and OCR before running the pipeline."""
    # Sanitize filename to prevent path traversal attacks
    original_filename = Path(image.filename).name
    safe_basename = re.sub(r'[^a-zA-Z0-9._-]', '', original_filename)
    unique_filename = f"{uuid.uuid4()}_{safe_basename}"
    filepath = os.path.join(UPLOAD_FOLDER, unique_filename)

    content = await image.read()
    with open(filepath, 'wb') as f:
        f.write(content)

    analysis = poem_agent.analyze_image(content, style or None)
    poem_text = analysis.get('poem', '') or ''

    return run_generation_pipeline(
        poem_text,
        style,
        pre_analysis=analysis,
        include_vocals=include_vocals,
        voice_id=voice_id,
        prefer_offline=prefer_offline,
        vocal_echo_boost=vocal_echo_boost,
    )


@app.post("/generate_song")
async def generate_song(
    poem: Optional[str] = Form(None),
    style: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    include_vocals: bool = Form(True),
    voice_id: str = Form('en-US-JennyNeural'),
    use_diffusion: bool = Form(False),
    prefer_offline: bool = Form(False),
    vocal_echo_boost: bool = Form(False),
):
    """Legacy combined endpoint used by some clients. Text or image is required."""
    try:
        _include_vocals = _parse_bool(include_vocals)
        _ = _parse_bool(use_diffusion)  # currently unused
        _prefer_offline = _parse_bool(prefer_offline)
        _vocal_echo_boost = _parse_bool(vocal_echo_boost)

        if image is not None and image.filename:
            result = await _run_image_pipeline(
                image,
                style,
                _include_vocals,
                voice_id,
                _prefer_offline,
                _vocal_echo_boost,
            )
            return JSONResponse(result)

        if poem is None or not poem.strip():
            return JSONResponse({'status': 'error', 'error': 'Provide poem text or image.'}, status_code=400)

        result = _run_text_pipeline(
            poem,
            style,
            _include_vocals,
            voice_id,
            _prefer_offline,
            _vocal_echo_boost,
        )
        return JSONResponse(result)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'status': 'error', 'error': str(e)}, status_code=500)


@app.post("/api/generate_song_from_text")
async def api_generate_song_from_text(
    poem: str = Form(...),
    style: Optional[str] = Form(None),
    include_vocals: bool = Form(True),
    voice_id: str = Form('en-US-JennyNeural'),
    use_diffusion: bool = Form(False),
    prefer_offline: bool = Form(False),
    vocal_echo_boost: bool = Form(False),
):
    """Endpoint used by the frontend Text tab (matches static/script.js)."""
    try:
        _include_vocals = _parse_bool(include_vocals)
        _ = _parse_bool(use_diffusion)
        _prefer_offline = _parse_bool(prefer_offline)
        _vocal_echo_boost = _parse_bool(vocal_echo_boost)
        if not poem.strip():
            return JSONResponse({'error': 'Poem text is required.'}, status_code=400)
        result = _run_text_pipeline(
            poem,
            style,
            _include_vocals,
            voice_id,
            _prefer_offline,
            _vocal_echo_boost,
        )
        return JSONResponse(result)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'error': str(e)}, status_code=500)


@app.post("/api/generate_song_from_image")
async def api_generate_song_from_image(
    image: UploadFile = File(...),
    style: Optional[str] = Form(None),
    include_vocals: bool = Form(True),
    voice_id: str = Form('en-US-JennyNeural'),
    use_diffusion: bool = Form(False),
    prefer_offline: bool = Form(False),
    vocal_echo_boost: bool = Form(False),
):
    """Endpoint used by the frontend Image tab (matches static/script.js)."""
    try:
        _include_vocals = _parse_bool(include_vocals)
        _ = _parse_bool(use_diffusion)
        _prefer_offline = _parse_bool(prefer_offline)
        _vocal_echo_boost = _parse_bool(vocal_echo_boost)
        if image is None or not image.filename:
            return JSONResponse({'error': 'Image file is required.'}, status_code=400)
        result = await _run_image_pipeline(
            image,
            style,
            _include_vocals,
            voice_id,
            _prefer_offline,
            _vocal_echo_boost,
        )
        return JSONResponse(result)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'error': str(e)}, status_code=500)

@app.post("/refine")
async def refine_song(
    poem: str = Form(...),
    style: Optional[str] = Form(None),
    feedback: str = Form(...),
    include_vocals: bool = Form(True),
    voice_id: str = Form('en-US-JennyNeural'),
    use_diffusion: bool = Form(False)
):
    """Legacy form-based refine endpoint."""
    try:
        _include_vocals = _parse_bool(include_vocals)
        _ = _parse_bool(use_diffusion)

        analysis = poem_agent.analyze_poem(poem, style or None)
        base_controls = orchestrator.generate_control_signals(
            analysis['emotion'], analysis['confidence'], poem
        )

        adjustments = refinement_agent.parse_user_feedback(
            feedback, base_controls
        )

        refined_controls = orchestrator.refine_controls(base_controls, adjustments)

        result = run_generation_pipeline(
            poem,
            style,
            pre_analysis=analysis,
            control_signals=refined_controls,
            include_vocals=_include_vocals,
            voice_id=voice_id,
        )

        return JSONResponse(result)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'status': 'error', 'error': str(e)}, status_code=500)


@app.post("/api/refine")
async def api_refine(request: Request):
    """JSON-based refine endpoint used by the frontend refine button."""
    try:
        payload = await request.json()
        poem = (payload.get('poem') or '').strip()
        style = (payload.get('style') or '').strip() or None
        feedback = (payload.get('feedback') or '').strip()
        include_vocals = _parse_bool(payload.get('include_vocals', True))
        voice_id = payload.get('voice_id') or 'en-US-JennyNeural'
        prefer_offline = _parse_bool(payload.get('prefer_offline', False))
        vocal_echo_boost = _parse_bool(payload.get('vocal_echo_boost', False))

        if not poem:
            return JSONResponse({'error': 'Poem text is required for refinement.'}, status_code=400)

        analysis = poem_agent.analyze_poem(poem, style or None)
        base_controls = orchestrator.generate_control_signals(
            analysis['emotion'], analysis['confidence'], poem
        )

        adjustments = refinement_agent.parse_user_feedback(
            feedback, base_controls
        ) if feedback else {}

        refined_controls = orchestrator.refine_controls(base_controls, adjustments) if adjustments else base_controls

        result = run_generation_pipeline(
            poem,
            style,
            pre_analysis=analysis,
            control_signals=refined_controls,
            include_vocals=include_vocals,
            voice_id=voice_id,
            prefer_offline=prefer_offline,
            vocal_echo_boost=vocal_echo_boost,
        )
        return JSONResponse(result)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({'error': str(e)}, status_code=500)

@app.get("/health")
async def health():
    return {"status": "ok"}
