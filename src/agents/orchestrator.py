from typing import Dict
from .refinement_agent import RefinementAgent


class GenerativeOrchestrator:
    def __init__(self):
        import config
        self.refinement_agent = RefinementAgent()
        self.emotion_mappings = config.EMOTION_MAPPINGS

    def generate_control_signals(self, emotion: str, confidence: float = 0.8, poem_text: str = "") -> Dict:
        emotion_lower = emotion.lower()
        if emotion_lower not in self.emotion_mappings:
            emotion_lower = "calm"

        base_config = self.emotion_mappings[emotion_lower].copy()
        control_signals = {
            "emotion": emotion,
            "confidence": confidence,
            "tempo_bpm": base_config["tempo_bpm"],
            "tempo_marking": base_config["tempo_range"],
            "key": base_config["key"],
            "mode": base_config["mode"],
            "instrumentation": base_config["instrumentation"],
            "primary_instrument": base_config["instrumentation"][0],
            "dynamics": base_config["dynamics"],
            "genre": base_config["genre"],
            "structure": self._determine_structure(poem_text),
            "poem_excerpt": poem_text[:100] + "..." if len(poem_text) > 100 else poem_text,
        }
        self._validate_controls(control_signals)
        return control_signals

    def _determine_structure(self, poem_text: str) -> Dict:
        lines = poem_text.strip().split("\n")
        line_count = len([line for line in lines if line.strip()])

        if line_count <= 4:
            structure = {
                "form": "short verse",
                "sections": ["intro", "verse", "outro"],
                "estimated_duration": "12-18 seconds",
                "duration_seconds": 15,
            }
        elif line_count <= 8:
            structure = {
                "form": "medium verse",
                "sections": ["intro", "verse", "chorus", "outro"],
                "estimated_duration": "40-55 seconds",
                "duration_seconds": 45,
            }
        else:
            structure = {
                "form": "extended composition",
                "sections": ["intro", "verse", "chorus", "bridge", "outro"],
                "estimated_duration": "110-130 seconds",
                "duration_seconds": 120,
            }

        return structure

    def _validate_controls(self, cs: Dict) -> None:
        """Non-raising guardrails: fix types/ranges silently when possible."""
        try:
            if not isinstance(cs.get("tempo_bpm"), int):
                cs["tempo_bpm"] = int(cs.get("tempo_bpm", 80))
            cs["tempo_bpm"] = max(40, min(180, cs["tempo_bpm"]))
            if not isinstance(cs.get("instrumentation"), list) or not cs["instrumentation"]:
                cs["instrumentation"] = [cs.get("primary_instrument") or "piano"]
            if not cs.get("primary_instrument"):
                cs["primary_instrument"] = cs["instrumentation"][0]
            if not isinstance(cs.get("structure"), dict):
                cs["structure"] = {
                    "form": "short verse",
                    "sections": ["intro", "verse", "outro"],
                    "estimated_duration": "12-18 seconds",
                    "duration_seconds": 15,
                }
            if "duration_seconds" not in cs["structure"]:
                cs["structure"]["duration_seconds"] = 15
            if not cs.get("genre"):
                cs["genre"] = "ambient"
            if not cs.get("mode"):
                cs["mode"] = "major"
            if not cs.get("key"):
                cs["key"] = "C major"
        except Exception as e:
            # Silent guardrail: never break generation because of bad controls
            import logging
            logging.getLogger(__name__).warning(f"Error during control signal validation: {e}")
            pass

    def refine_controls(self, original_controls: Dict, user_feedback) -> Dict:
        """Refine control signals either from raw feedback text or a pre-parsed adjustments dict.

        - If user_feedback is a string, parse it via RefinementAgent.
        - If it is already a dict, use it directly.
        """

        if isinstance(user_feedback, dict):
            adjustments = user_feedback
        else:
            adjustments = self.refinement_agent.parse_user_feedback(
                user_feedback, original_controls
            )

        refined = original_controls.copy()
        refined.update(adjustments)
        refined["refined"] = True
        refined["adjustment_count"] = len(adjustments)
        return refined

    def get_music_prompt(self, control_signals: Dict) -> str:
        prompt = (
            f"Generate a {control_signals['genre']} composition "
            f"in {control_signals['key']} at {control_signals['tempo_bpm']} BPM, "
            f"featuring {', '.join(control_signals['instrumentation'][:3])}, "
            f"expressing {control_signals['emotion'].lower()}, "
            f"with {control_signals['dynamics']} dynamics. "
            f"Inspired by the poem: {control_signals['poem_excerpt']}"
        )
        return prompt


if __name__ == "__main__":
    orchestrator = GenerativeOrchestrator()

    test_poem = "The sun sets, a mournful hue; A lonely silence falls on you."
    controls = orchestrator.generate_control_signals("Sadness", 0.92, test_poem)

    print("Control Signals:")
    for key, value in controls.items():
        print(f"  {key}: {value}")
    print("\nMusic Generation Prompt:")
    print(orchestrator.get_music_prompt(controls))

