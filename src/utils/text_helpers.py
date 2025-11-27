import re

def _est_syllables_len(s: str) -> int:
    """
    Estimates the number of syllables in a given string.
    Used for duration calculations in audio generation.
    """
    s = re.sub(r"[^a-zA-Z ]", "", s.lower())
    vowels = 'aeiouy'
    count = 0
    for word in s.split():
        w = ''.join(ch for ch in word if ch.isalpha())
        if not w:
            continue
        c = 0
        prev_v = False
        for ch in w:
            is_v = ch in vowels
            if is_v and not prev_v:
                c += 1
            prev_v = is_v
        if w.endswith('e') and c > 1:
            c -= 1
        count += max(1, c)
    return max(1, count)
