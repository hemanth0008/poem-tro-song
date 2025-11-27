import re
import numpy as np
from typing import List, Dict, Optional

def _estimate_syllables(line: str) -> int:
    """A simple heuristic to estimate syllables in a line."""
    line = line.lower()
    line = re.sub(r'[^a-z\s]', '', line)
    words = line.split()
    
    syllable_count = 0
    for word in words:
        vowel_groups = re.findall(r'[aeiouy]+', word)
        count = len(vowel_groups)
        if word.endswith('e') and not word.endswith('le') and count > 1:
            count -= 1
        syllable_count += max(1, count)
        
    return max(1, syllable_count)

def align_lines_to_audio(
    poem_text: str, 
    vocal_audio_path: str, 
    tempo_bpm: int
) -> Optional[List[Dict]]:
    """
    Aligns lyrics to an audio file using a simple dynamic programming approach
    with a more robust cost function based on harmonic energy.

    Args:
        poem_text: The text of the poem.
        vocal_audio_path: The path to the vocal audio file.
        tempo_bpm: The tempo of the music in beats per minute.

    Returns:
        A list of dictionaries, where each dictionary contains a line of the poem
        and its start and end times in seconds. Returns None if alignment fails.
    """
    try:
        import librosa
    except ImportError:
        print("Warning: librosa not found. Cannot perform lyrics alignment.")
        return None

    try:
        # 1. Load audio and extract features
        y, sr = librosa.load(vocal_audio_path, sr=None)
        
        # Separate harmonic component to better isolate vocals
        y_harmonic, _ = librosa.effects.hpss(y)
        # Use RMS energy of the harmonic component as a feature for vocal presence
        rms_harmonic = librosa.feature.rms(y=y_harmonic)[0]
        
        # 2. Prepare lyrics
        lines = [line.strip() for line in poem_text.strip().split('\n') if line.strip()]
        if not lines:
            return []

        # 3. Estimate line durations (in frames) using a syllable-based heuristic
        total_syllables = sum(_estimate_syllables(line) for line in lines)
        audio_duration = librosa.get_duration(y=y, sr=sr)
        avg_time_per_syllable = audio_duration / total_syllables if total_syllables > 0 else 0.5

        line_durations_frames = []
        for line in lines:
            syllables = _estimate_syllables(line)
            duration_sec = syllables * avg_time_per_syllable
            # Convert duration to frames, ensuring it's at least 1
            duration_frames = int(librosa.time_to_frames(duration_sec, sr=sr, hop_length=512))
            line_durations_frames.append(max(1, duration_frames))

        # 4. Dynamic Programming for alignment.
        #    This is similar in spirit to a Viterbi path search over
        #    monotonic segments, but kept lightweight for this project.
        num_lines = len(lines)
        num_frames = len(rms_harmonic)

        # Precompute cumulative energy for O(1) segment mean queries
        # small epsilon to avoid division by zero when normalizing
        eps = 1e-9
        rms = rms_harmonic.astype(float)
        cum_energy = np.cumsum(rms)
        global_mean_energy = float(cum_energy[-1] / (num_frames + eps)) if num_frames > 0 else 0.0

        cost_matrix = np.full((num_lines, num_frames), np.inf)
        path_matrix = np.zeros((num_lines, num_frames), dtype=int)

        # Helper to get mean energy on (start, end] frames
        def segment_mean_energy(start_idx: int, end_idx: int) -> float:
            if end_idx <= start_idx:
                return 0.0
            seg_sum = float(cum_energy[end_idx] - (cum_energy[start_idx] if start_idx >= 0 else 0.0))
            length = (end_idx - start_idx)
            return seg_sum / (length + eps)

        # We allow some flexibility around the heuristic duration for each line
        # but penalize segments that are extremely long or short.
        duration_soft_margin = 0.5  # 50% deviation allowed before stronger penalty
        energy_weight = 2.0         # weight for energy term

        # Initialize first line: it must start at frame 0 and end at j
        for j in range(num_frames):
            seg_len = j + 1
            expected = line_durations_frames[0]
            # Quadratic duration penalty (relative to expected)
            rel_diff = (seg_len - expected) / max(1.0, expected)
            if abs(rel_diff) > duration_soft_margin:
                duration_cost = (rel_diff ** 2) * expected
            else:
                duration_cost = abs(seg_len - expected)

            mean_e = segment_mean_energy(-1, j)  # frames [0..j]
            # Encourage aligning to higher-than-average energy segments
            energy_cost = -energy_weight * (mean_e - global_mean_energy)

            cost_matrix[0, j] = duration_cost + energy_cost

        # Fill DP table (Viterbi-like): each line i ends at frame j and starts at k < j
        for i in range(1, num_lines):
            expected = line_durations_frames[i]
            # Limit search window for better speed: a line is unlikely
            # to span more than ~3x its expected duration.
            max_span = max(2, 3 * expected)
            for j in range(1, num_frames):
                min_cost = np.inf
                best_k = 0

                k_min = max(0, j - max_span)
                for k in range(k_min, j):
                    seg_len = j - k
                    rel_diff = (seg_len - expected) / max(1.0, expected)
                    if abs(rel_diff) > duration_soft_margin:
                        duration_cost = (rel_diff ** 2) * expected
                    else:
                        duration_cost = abs(seg_len - expected)

                    mean_e = segment_mean_energy(k, j)
                    energy_cost = -energy_weight * (mean_e - global_mean_energy)

                    prev_cost = cost_matrix[i-1, k]
                    cost = prev_cost + duration_cost + energy_cost
                    if cost < min_cost:
                        min_cost = cost
                        best_k = k

                cost_matrix[i, j] = min_cost
                path_matrix[i, j] = best_k

        # 5. Backtrack to find alignment
        alignment = []
        end_frame = np.argmin(cost_matrix[num_lines-1])
        
        for i in range(num_lines - 1, -1, -1):
            start_frame = path_matrix[i, end_frame]
            
            start_time = librosa.frames_to_time(start_frame, sr=sr, hop_length=512)
            end_time = librosa.frames_to_time(end_frame, sr=sr, hop_length=512)
            
            alignment.append({
                "line": lines[i],
                "start": round(start_time, 2),
                "end": round(end_time, 2)
            })
            end_frame = start_frame

        alignment.reverse()
        
        return alignment

    except Exception as e:
        print(f"Error during lyrics alignment: {e}")
        return None