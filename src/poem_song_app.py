import os
from flask import Flask, request, jsonify, send_from_directory, render_template

from agents.poem_analysis_agent import PoemAnalysisAgent
from agents.orchestrator import GenerativeOrchestrator
from agents.refinement_agent import RefinementAgent
from workflow_pipeline import run_generation_pipeline

app = Flask(__name__, static_folder="static", static_url_path="/static", template_folder="templates")

# Reuse the same agents the pipeline uses for analysis and refinement helpers
poem_agent = PoemAnalysisAgent()
orchestrator = GenerativeOrchestrator()
refinement_agent = RefinementAgent()


@app.route("/")
def index():
    """Serve the main UI template."""
    # If a static index.html was generated, serve that; otherwise use templates/index.html
    static_index = os.path.join(app.static_folder, "index.html")
    if os.path.exists(static_index):
        return send_from_directory(app.static_folder, "index.html")
    return render_template("index.html")


@app.route("/api/generate_song_from_text", methods=["POST"])
def generate_song_from_text():
    poem = (request.form.get("poem") or "").strip()
    style = (request.form.get("style") or "").strip() or None
    include_vocals = request.form.get("include_vocals", "1") == "1"
    voice_id = request.form.get("voice_id") or "en-US-JennyNeural"
    # UI sends use_diffusion but current backend uses fast fallback only
    prefer_offline = request.form.get("prefer_offline", "0") == "1"
    vocal_echo_boost = request.form.get("vocal_echo_boost", "0") == "1"

    if not poem:
        return jsonify({"error": "Poem text is required."}), 400

    try:
        result = run_generation_pipeline(
            poem_text=poem,
            user_style=style,
            include_vocals=include_vocals,
            voice_id=voice_id,
            prefer_offline=prefer_offline,
            vocal_echo_boost=vocal_echo_boost,
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate_song_from_image", methods=["POST"])
def generate_song_from_image():
    if "image" not in request.files:
        return jsonify({"error": "Image file is required."}), 400
    image_file = request.files["image"]
    if not image_file or image_file.filename == "":
        return jsonify({"error": "Image file is required."}), 400

    style = (request.form.get("style") or "").strip() or None
    include_vocals = request.form.get("include_vocals", "1") == "1"
    voice_id = request.form.get("voice_id") or "en-US-JennyNeural"
    prefer_offline = request.form.get("prefer_offline", "0") == "1"
    vocal_echo_boost = request.form.get("vocal_echo_boost", "0") == "1"

    try:
        image_bytes = image_file.read()
        analysis = poem_agent.analyze_image(image_bytes, style)
        poem_text = analysis.get("poem", "")

        result = run_generation_pipeline(
            poem_text=poem_text,
            user_style=style,
            pre_analysis=analysis,
            include_vocals=include_vocals,
            voice_id=voice_id,
            prefer_offline=prefer_offline,
            vocal_echo_boost=vocal_echo_boost,
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/refine", methods=["POST"])
def refine():
    payload = request.get_json(force=True, silent=True) or {}
    poem = (payload.get("poem") or "").strip()
    style = (payload.get("style") or "").strip() or None
    feedback = (payload.get("feedback") or "").strip()
    include_vocals = bool(payload.get("include_vocals", True))
    voice_id = payload.get("voice_id") or "en-US-JennyNeural"
    prefer_offline = bool(payload.get("prefer_offline", False))
    vocal_echo_boost = bool(payload.get("vocal_echo_boost", False))

    if not poem:
        return jsonify({"error": "Poem text is required for refinement."}), 400

    try:
        # Fresh analysis and base controls
        analysis = poem_agent.analyze_poem(poem, style)
        base_controls = orchestrator.generate_control_signals(
            analysis["emotion"], analysis["confidence"], poem
        )

        adjustments = {}
        if feedback:
            adjustments = refinement_agent.parse_user_feedback(feedback, base_controls) or {}

        refined_controls = orchestrator.refine_controls(base_controls, adjustments) if adjustments else base_controls

        result = run_generation_pipeline(
            poem_text=poem,
            user_style=style,
            pre_analysis=analysis,
            control_signals=refined_controls,
            include_vocals=include_vocals,
            voice_id=voice_id,
            prefer_offline=prefer_offline,
            vocal_echo_boost=vocal_echo_boost,
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
