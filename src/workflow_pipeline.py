
import uuid
import time
from typing import Optional, Dict

from agents.poem_analysis_agent import PoemAnalysisAgent
from agents.orchestrator import GenerativeOrchestrator
from agents.musicgen_agent import MusicGenerationAgent
from agents.refinement_agent import RefinementAgent
from agents.renderer_agent import RendererAgent
from utils.provenance_tracker import ProvenanceTracker

# Initialize agents
poem_agent = PoemAnalysisAgent()
orchestrator = GenerativeOrchestrator()
music_gen_agent = MusicGenerationAgent()
refinement_agent = RefinementAgent()
renderer_agent = RendererAgent()
provenance_tracker = ProvenanceTracker()

def run_generation_pipeline(
    poem_text: str,
    user_style: Optional[str] = None,
    pre_analysis: Optional[Dict] = None,
    include_vocals: bool = True,
    voice_id: str = 'en-US-JennyNeural',
    control_signals: Optional[Dict] = None,
    prefer_offline: bool = False,
    vocal_echo_boost: bool = False
) -> Dict:
    """
    Runs the full poem-to-song generation pipeline.
    """
    session_id = str(uuid.uuid4())
    req_start = time.time()
    timing = {}

    # Initialize result dictionary early
    result = {
        'success': False, # Default to False, set to True at the end if successful
        'generation_id': None,
        'session_id': session_id,
        'analysis': {},
        'control_signals': {},
        'evaluation': {},
        'refinement_report': None,
        'metadata': {},
        'output': {},
        'lineage': {},
        'timing': timing
    }

    analysis = pre_analysis
    if analysis is None:
        t0 = time.time()
        analysis = poem_agent.analyze_poem(poem_text, user_style or None)
        timing['analyze_poem_ms'] = int((time.time() - t0) * 1000)

    if control_signals is None:
        t1 = time.time()
        control_signals = orchestrator.generate_control_signals(
            analysis['emotion'],
            analysis['confidence'],
            poem_text
        )
        timing['orchestrate_ms'] = int((time.time() - t1) * 1000)


    generation_id = provenance_tracker.start_generation(
        session_id=session_id,
        poem_text=poem_text,
        emotion=analysis['emotion'],
        confidence=float(analysis.get('confidence', 1.0) or 1.0),
        control_signals=control_signals,
        user_style=user_style
    )

    agent_to_use = music_gen_agent

    t2 = time.time()
    generation_result = agent_to_use.generate_music(
        control_signals,
        poem_text
    )
    timing['music_gen_ms'] = int((time.time() - t2) * 1000)

    # Propagate message and error from music_gen_agent to top-level result
    if 'message' in generation_result:
        result['message'] = generation_result['message']
    if 'error' in generation_result:
        result['error'] = generation_result['error']

    # Add vocal info and audio path/file to generation_info for the renderer
    generation_result['generation_info']['poem'] = poem_text
    generation_result['generation_info']['include_vocals'] = include_vocals
    generation_result['generation_info']['voice_id'] = voice_id
    generation_result['generation_info']['prefer_offline'] = prefer_offline
    generation_result['generation_info']['vocal_echo_boost'] = bool(vocal_echo_boost)
    # Explicitly pass audio_path and audio_file from MusicGenerationAgent result
    if 'audio_path' in generation_result:
        generation_result['generation_info']['audio_path'] = generation_result['audio_path']
    if 'audio_file' in generation_result:
        generation_result['generation_info']['audio_file'] = generation_result['audio_file']

    t3 = time.time()
    evaluation = refinement_agent.evaluate_alignment(
        control_signals,
        generation_result['generation_info']
    )
    timing['evaluate_ms'] = int((time.time() - t3) * 1000)

    refinement_report = None
    final_controls = control_signals

    # Only run auto-refinement if the controls are not already refined
    if 'refined' not in control_signals and not evaluation['is_aligned'] and evaluation['suggestions']:
        t4 = time.time()
        refined_controls, refinement_history = refinement_agent.apply_refinements(
            control_signals,
            evaluation,
            max_iterations=3
        )
        for ref in refinement_history:
            provenance_tracker.log_refinement(
                generation_id=generation_id,
                iteration=ref['iteration'],
                adjustments=ref['adjustments'],
                previous_score=ref['previous_score'],
                new_score=evaluation['alignment_score']
            )
        refinement_report = refinement_agent.generate_feedback_report(
            control_signals,
            refined_controls,
            refinement_history
        )
        final_controls = refined_controls
        timing['refine_ms'] = int((time.time() - t4) * 1000)

        # BUGFIX: Re-run music generation with refined controls
        t2_refined = time.time()
        generation_result = agent_to_use.generate_music(
            final_controls,
            poem_text
        )
        timing['music_gen_refined_ms'] = int((time.time() - t2_refined) * 1000)

        # Propagate message and error from music_gen_agent to top-level result
        if 'message' in generation_result:
            result['message'] = generation_result['message']
        if 'error' in generation_result:
            result['error'] = generation_result['error']
        
        # Update generation_info for the renderer
        generation_result['generation_info']['poem'] = poem_text
        generation_result['generation_info']['include_vocals'] = include_vocals
        generation_result['generation_info']['voice_id'] = voice_id
        generation_result['generation_info']['prefer_offline'] = prefer_offline
        generation_result['generation_info']['vocal_echo_boost'] = bool(vocal_echo_boost)
        if 'audio_path' in generation_result:
            generation_result['generation_info']['audio_path'] = generation_result['audio_path']
        if 'audio_file' in generation_result:
            generation_result['generation_info']['audio_file'] = generation_result['audio_file']

    # Determine generation_type for UI badges
    gen_info = generation_result.get('generation_info', {})
    gen_type = 'diffusion' if gen_info.get('diffusion_used') else 'fallback'
    gen_info['generation_type'] = gen_type

    t5 = time.time()
    final_output = renderer_agent.render_final_output(
        gen_info,
        final_controls,
        refinement_report
    )
    timing['render_ms'] = int((time.time() - t5) * 1000)

    provenance_tracker.complete_generation(
        generation_id=generation_id,
        final_alignment_score=final_controls.get('final_alignment_score', evaluation['alignment_score']),
        output_file=final_output['audio_file'],
        metadata_file=final_output['metadata_file']
    )

    lineage = provenance_tracker.get_generation_lineage(generation_id)
    timing['total_ms'] = int((time.time() - req_start) * 1000)

    result['success'] = True
    result['generation_id'] = generation_id
    result['generation_type'] = gen_type
    result['analysis'] = analysis
    result['control_signals'] = final_controls
    result['evaluation'] = evaluation
    result['refinement_report'] = refinement_report
    result['metadata'] = generation_result.get('generation_info', {})
    result['output'] = final_output
    result['lineage'] = lineage
    result['timing'] = timing

    return result
