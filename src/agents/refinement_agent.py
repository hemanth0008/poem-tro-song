from typing import Dict, List, Tuple
import json

class RefinementAgent:
    def __init__(self):
        import config
        self.emotion_tempo_ranges = config.EMOTION_TEMPO_RANGES
        self.emotion_key_preferences = config.EMOTION_KEY_PREFERENCES

        self.feedback_commands = [
            # Tempo
            {'intent': 'set_tempo_bpm', 'pattern': r'([+-])?(\d+)\s*bpm', 'action': self._set_tempo_bpm},
            {'intent': 'change_tempo_relative_bpm', 'pattern': r'(faster|slower)\s*(?:by\s*)?(\d+)\s*bpm', 'action': self._change_tempo_relative_bpm},
            {'intent': 'change_tempo', 'keywords': {'much faster': 40, 'very fast': 40, 'way faster': 40, 'faster': 20, 'much slower': -30, 'way slower': -30, 'slower': -15}, 'action': self._change_tempo},

            # Instrumentation
            {'intent': 'add_instrument', 'keywords': {
                'add drums': 'drums',
                'add a drum': 'drums',
                'add drum': 'drums',
                'add a drum base': 'drums',
                'add a drum bass': 'drums',
                'add drum base': 'drums',
                'add drum bass': 'drums',
                'add drum beat': 'drums',
                'add a drum beat': 'drums',
                'drums': 'drums',
                'strong drums': 'drums',
                'strong drum': 'drums',
                'strong drum beat': 'drums',
                'more drums': 'drums',
                'add bass': 'bass',
                'add a bass': 'bass',
                'bass': 'bass',
                'tabla': 'tabla',
                'flute': 'flute',
                'bansuri': 'bansuri',
                'sitar': 'sitar',
                'tanpura': 'tanpura',
                'tambura': 'tanpura',
                'violin': 'violin',
                'strings': 'strings',
                'piano': 'piano',
                'guitar': 'guitar'
            }, 'action': self._add_instrument},
            {'intent': 'change_instrumentation_complexity', 'keywords': {'more instruments': 'increase', 'fewer instruments': 'decrease'}, 'action': self._change_instrumentation_complexity},

            # Genre
            {'intent': 'set_genre', 'keywords': ['drum and bass', 'rock', 'ballad', 'orchestral', 'cinematic', 'ambient', 'folk', 'jazz', 'blues', 'electronic', 'hip hop', 'classical', 'indian classical', 'raga', 'raag'], 'action': self._set_genre},

            # Panning
            {'intent': 'pan_instrument', 'pattern': r'pan\s+([a-zA-Z0-9_]+)\s+(left|right)\s*(\d*)', 'action': self._pan_instrument},
            {'intent': 'pan_instrument_simple', 'pattern': r'\b(piano|guitar|strings?|violin|bass|flute)\b\s+(left|right)\s*(\d*)', 'action': self._pan_instrument},

            # Dynamics
            {'intent': 'change_dynamics', 'keywords': {'softer': 'softer', 'louder': 'louder'}, 'action': self._change_dynamics},
            {'intent': 'change_vocals_volume', 'keywords': {
                'louder vocals': 'louder',
                'softer vocals': 'softer',
                'vocals louder': 'louder',
                'vocals softer': 'softer',
                'voice louder': 'louder',
                'voice softer': 'softer'
            }, 'action': self._change_vocals_volume},

            # Rhythm
            {'intent': 'change_rhythm_intensity', 'keywords': {'more rhythmic': 'increase', 'less rhythmic': 'decrease'}, 'action': self._change_rhythm_intensity},
        ]

    def evaluate_alignment(self, control_signals: Dict, generation_metadata: Dict) -> Dict:
        emotion = control_signals.get('emotion', '').lower()
        tempo = self._get_tempo(control_signals)
        key = control_signals.get('key', '')
        mode = control_signals.get('mode', '')

        alignment_score = 1.0
        issues = []
        suggestions = []

        if emotion in self.emotion_tempo_ranges:
            min_tempo, max_tempo = self.emotion_tempo_ranges[emotion]
            if not min_tempo <= tempo <= max_tempo:
                alignment_score -= 0.3
                issues.append(f"Tempo {tempo} BPM is outside optimal range for emotion.")
                optimal_tempo = (min_tempo + max_tempo) // 2
                suggestions.append({
                    'parameter': 'tempo',
                    'current': tempo,
                    'suggested': optimal_tempo,
                    'reason': f"Better matches emotion's typical range."
                })

        if emotion in self.emotion_key_preferences:
            preferred_modes = self.emotion_key_preferences[emotion]
            if mode not in preferred_modes:
                alignment_score -= 0.2
                issues.append(f"Key mode '{mode}' may not ideally match emotion.")
                suggestions.append({
                    'parameter': 'key_mode',
                    'current': mode,
                    'suggested': preferred_modes[0],
                    'reason': f"Emotion '{emotion.capitalize()}' typically works better in {preferred_modes[0]} keys."
                })

        alignment_score = max(0.0, min(1.0, alignment_score))

        evaluation = {
            'alignment_score': round(alignment_score, 2),
            'is_aligned': len(issues) == 0,
            'issues': issues,
            'suggestions': suggestions,
            'emotion': emotion.capitalize(),
            'evaluation_timestamp': generation_metadata.get('generated_at', 0)
        }

        return evaluation

    def apply_refinements(
        self,
        control_signals: Dict,
        evaluation: Dict,
        max_iterations: int = 3
    ) -> Tuple[Dict, List[Dict]]:
        refined_controls = control_signals.copy()
        refinement_history = []

        iteration = 0
        while not evaluation['is_aligned'] and iteration < max_iterations:
            iteration += 1
            adjustments = {}

            for suggestion in evaluation['suggestions']:
                param = suggestion['parameter']

                if param == 'tempo':
                    adjustments['tempo'] = suggestion['suggested']
                    adjustments['tempo_bpm'] = suggestion['suggested']
                elif param == 'key_mode':
                    key_note = refined_controls.get('key', 'C major').split(' ')[0]
                    adjustments['mode'] = suggestion['suggested']
                    adjustments['key'] = f"{key_note} {suggestion['suggested']}"

            if adjustments:
                for key, value in adjustments.items():
                    refined_controls[key] = value

                refinement_history.append({
                    'iteration': iteration,
                    'adjustments': adjustments,
                    'previous_score': evaluation['alignment_score']
                })

                evaluation = self._quick_evaluate(refined_controls)
            else:
                break

        refined_controls['refinement_iterations'] = iteration
        refined_controls['final_alignment_score'] = evaluation['alignment_score']

        return refined_controls, refinement_history

    def _quick_evaluate(self, control_signals: Dict) -> Dict:
        emotion = control_signals.get('emotion', '').lower()
        tempo = self._get_tempo(control_signals)
        mode = control_signals.get('mode', '')

        score = 1.0
        is_aligned = True

        if emotion in self.emotion_tempo_ranges:
            min_tempo, max_tempo = self.emotion_tempo_ranges[emotion]
            if not min_tempo <= tempo <= max_tempo:
                score -= 0.3
                is_aligned = False

        if emotion in self.emotion_key_preferences:
            preferred_modes = self.emotion_key_preferences[emotion]
            if mode not in preferred_modes:
                score -= 0.2
                is_aligned = False
                import logging
                logging.getLogger(__name__).warning(f"Alignment issue: Key mode '{mode}' does not match preferred modes {preferred_modes} for emotion '{emotion}'.")

        return {
            'alignment_score': max(0.0, min(1.0, score)),
            'is_aligned': is_aligned,
            'issues': [],
            'suggestions': []
        }

    def parse_user_feedback(self, feedback: str, base_controls: Dict) -> Dict:
        """
        Parses free-text user feedback to generate control signal adjustments.
        """
        adjustments = {}
        fb = feedback.lower()
        adjustments['user_refined'] = True

        for command in self.feedback_commands:
            if 'pattern' in command:
                import re
                matches = re.finditer(command['pattern'], fb)
                for match in matches:
                    command['action'](adjustments, base_controls, match, fb)
            elif 'keywords' in command:
                if isinstance(command['keywords'], dict):
                    for keyword, value in command['keywords'].items():
                        if keyword in fb:
                            command['action'](adjustments, base_controls, keyword, value, fb)
                else: # list of keywords
                    for keyword in command['keywords']:
                        if keyword in fb:
                            command['action'](adjustments, base_controls, keyword, fb)

        # Clamp tempo into a sensible musical range
        if 'tempo_bpm' in adjustments:
            t = int(adjustments['tempo_bpm'])
            adjustments['tempo_bpm'] = max(40, min(180, t))

        return adjustments

    def _set_tempo_bpm(self, adjustments, base_controls, match, fb):
        current_tempo = int(base_controls.get('tempo_bpm', 120))
        sign, value = match.groups()
        value = int(value)
        if sign == '+':
            new_tempo = current_tempo + value
        elif sign == '-':
            new_tempo = current_tempo - value
        else:
            new_tempo = value
        adjustments['tempo_bpm'] = new_tempo

    def _change_tempo_relative_bpm(self, adjustments, base_controls, match, fb):
        current_tempo = int(base_controls.get('tempo_bpm', 120))
        direction, amount = match.groups()
        amount = int(amount)
        new_tempo = current_tempo + amount if direction == 'faster' else current_tempo - amount
        adjustments['tempo_bpm'] = new_tempo

    def _change_tempo(self, adjustments, base_controls, keyword, value, fb):
        current_tempo = int(base_controls.get('tempo_bpm', 120))
        adjustments['tempo_bpm'] = current_tempo + value

    def _add_instrument(self, adjustments, base_controls, keyword, value, fb):
        instrumentation = adjustments.get('instrumentation', base_controls.get('instrumentation', [])).copy()
        if value not in instrumentation:
            instrumentation.append(value)
            adjustments['instrumentation'] = instrumentation

    def _change_instrumentation_complexity(self, adjustments, base_controls, keyword, value, fb):
        instrumentation = base_controls.get('instrumentation', []).copy()
        if value == 'increase':
            if 'strings' not in instrumentation: # Simple addition
                instrumentation.append('strings')
        elif value == 'decrease':
            if len(instrumentation) > 1: # Simple removal
                instrumentation.pop()
        adjustments['instrumentation'] = instrumentation
        adjustments['instrumentation_complexity'] = value

    def _set_genre(self, adjustments, base_controls, keyword, fb):
        adjustments['genre'] = keyword

    def _pan_instrument(self, adjustments, base_controls, match, fb):
        if 'mix_overrides' not in adjustments:
            adjustments['mix_overrides'] = {}
        panning_overrides = adjustments['mix_overrides'].get('panning', base_controls.get('mix_overrides', {}).get('panning', {})).copy()
        instrument, direction, value = match.groups()
        name = instrument.lower()
        # Normalize common plurals
        if name == 'string':
            name = 'strings'
        pan_value = float(value) / 100.0 if value else 1.0
        pan_value = max(0.0, min(1.0, pan_value))
        panning_overrides[name] = -pan_value if direction == 'left' else pan_value

        adjustments['mix_overrides']['panning'] = panning_overrides

    def _change_dynamics(self, adjustments, base_controls, keyword, value, fb):
        if 'vocals' not in fb: # General dynamics
            adjustments['dynamics'] = value

    def _change_vocals_volume(self, adjustments, base_controls, keyword, value, fb):
        adjustments['vocals_volume'] = value

    def _change_rhythm_intensity(self, adjustments, base_controls, keyword, value, fb):
        adjustments['rhythm_intensity'] = value


    def _get_tempo(self, control_signals: Dict) -> int:
        """Extract a tempo value in BPM from control signals.

        Accepts either a 'tempo' string like '120BPM' or a numeric 'tempo_bpm'.
        """
        value = control_signals.get('tempo')
        if value is None:
            value = control_signals.get('tempo_bpm')
        if isinstance(value, str):
            digits = "".join(c for c in value if c.isdigit())
            return int(digits) if digits else 0
        return int(value) if value is not None else 0

    def generate_feedback_report(
        self,
        original_controls: Dict,
        refined_controls: Dict,
        history: List[Dict]
    ) -> Dict:
        report = {
            'refinement_applied': len(history) > 0,
            'total_iterations': len(history),
            'original_alignment': original_controls.get('alignment_score', 'N/A'),
            'final_alignment': refined_controls.get('final_alignment_score', 'N/A'),
            'improvements': [],
            'history': history
        }

        for key in ['tempo', 'key', 'mode']:
            if original_controls.get(key) != refined_controls.get(key):
                report['improvements'].append({
                    'parameter': key,
                    'from': original_controls.get(key),
                    'to': refined_controls.get(key)
                })

        return report

if __name__ == '__main__':
    agent = RefinementAgent()

    test_controls = {
        'emotion': 'Sadness',
        'tempo': 120,
        'key': 'C major',
        'mode': 'major',
        'tempo_bpm': '120BPM'
    }

    test_metadata = {
        'generated_at': 1234567890
    }

    evaluation = agent.evaluate_alignment(test_controls, test_metadata)
    print("Alignment Evaluation:")
    print(json.dumps(evaluation, indent=2))

    if not evaluation['is_aligned']:
        refined, history = agent.apply_refinements(test_controls, evaluation)
        print("\nRefined Controls:")
        print(json.dumps(refined, indent=2))

        report = agent.generate_feedback_report(test_controls, refined, history)
        print("\nRefinement Report:")
        print(json.dumps(report, indent=2))
