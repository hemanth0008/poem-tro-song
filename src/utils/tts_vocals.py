import asyncio
import os
from typing import Optional
import multiprocessing as mp
import subprocess

try:
    import edge_tts
    EDGE_TTS_AVAILABLE = True
except Exception:
    EDGE_TTS_AVAILABLE = False

DEFAULT_VOICE = "en-US-JennyNeural"

def _ssml_with_prosody(text: str, emotion: Optional[str]) -> str:
    import config
    emo = (emotion or '').strip().lower()
    # Default neutral prosody
    prosody = {"rate": "0%", "pitch": "0st", "volume": "+0dB", "pause_ms": 350}
    for e, p in config.EMOTION_PROSODY.items():
        if e in emo:
            prosody = p
            break
    rate = prosody['rate']
    pitch = prosody['pitch']
    volume = prosody['volume']
    pause_ms = prosody['pause_ms']

    def _escape(s: str) -> str:
        return (s.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'))

    lines = [ln.strip() for ln in (text or '').split('\n') if ln.strip()]
    # Build SSML with per-line sentences and small pauses
    body = []
    for ln in lines:
        body.append(f"<s>{_escape(ln)}</s>")
        body.append(f"<break time='{pause_ms}ms'/>")
    body_ssml = "\n      ".join(body) if body else _escape(text or '')
    ssml = f"""
    <speak version='1.0' xml:lang='en-US'>
      <prosody rate='{rate}' pitch='{pitch}' volume='{volume}'>
        {body_ssml}
      </prosody>
    </speak>
    """.strip()
    return ssml

async def _synthesize_async(text: str, out_path: str, voice: str, emotion: Optional[str]) -> None:
    ssml = _ssml_with_prosody(text, emotion)
    # Use proper SSML input to avoid tags being spoken; fallback to plain text
    try:
        communicate = edge_tts.Communicate(ssml=ssml, voice=voice)
    except TypeError:
        # Older versions may not support ssml=; use plain text without tags
        communicate = edge_tts.Communicate(text=text, voice=voice)
    try:
        await asyncio.wait_for(communicate.save(out_path), timeout=30)
    except asyncio.TimeoutError:
        raise RuntimeError("Edge TTS timed out")

def _ffmpeg_normalize(in_path: str, out_path: str) -> bool:
    import config
    if config.FFMPEG_PATH and os.path.exists(config.FFMPEG_PATH):
        os.environ['PATH'] = os.path.dirname(config.FFMPEG_PATH) + os.pathsep + os.environ.get('PATH', '')
    try:
        # Normalize loudness and resample to 44.1k for consistency
        tmp_out = out_path + ".tmp.mp3" if out_path.lower().endswith('.mp3') else out_path + ".tmp.wav"
        cmd = [
            'ffmpeg','-y','-hide_banner','-loglevel','error',
            '-i', in_path,
            '-ar','44100',
            '-filter:a','loudnorm=I=-16:TP=-1.5:LRA=11',
            tmp_out
        ]
        subprocess.run(cmd, check=True, timeout=15)
        try:
            os.replace(tmp_out, out_path)
        except Exception:
            # If atomic replace not available, copy
            import shutil
            shutil.copyfile(tmp_out, out_path)
            os.remove(tmp_out)
        return True
    except Exception:
        return False

def _pyttsx3_worker(text: str, tmp_wav: str, voice: Optional[str], emotion: Optional[str]):
    try:
        import pyttsx3
        import logging
        engine = pyttsx3.init()
        emo = (emotion or '').lower()
        rate = 180
        if emo in ("calm", "calmness", "serene", "peaceful"): rate = 150
        if emo in ("sad", "sadness", "melancholy", "melancholic"): rate = 155
        if emo in ("hope", "motivational", "motivation", "inspired"): rate = 190
        if emo in ("love", "romantic", "self love", "self-love", "selflove"): rate = 170
        engine.setProperty('rate', rate)
        engine.setProperty('volume', 1.0)
        try:
            import config
            req = (voice or '').lower()
            voices = engine.getProperty('voices')
            chosen = None
            prefer_male = any(k in req for k in config.VOICE_PREFERENCES['male'])
            prefer_female = any(k in req for k in config.VOICE_PREFERENCES['female'])

            log = logging.getLogger(__name__)
            try:
                log.debug("Available pyttsx3 voices:")
                for v in voices:
                    log.debug("  id=%s name=%s gender=%s", getattr(v, 'id', ''), getattr(v, 'name', ''), getattr(v, 'gender', ''))
            except Exception:
                pass

            if prefer_male:
                for v in voices:
                    name = (getattr(v, 'name', '') or '').lower()
                    gender = (getattr(v, 'gender', '') or '').lower()
                    if 'male' in gender or 'david' in name or any(k in name for k in config.VOICE_PREFERENCES['male']):
                        chosen = v.id
                        break
            if chosen is None and prefer_female:
                for v in voices:
                    name = (getattr(v, 'name', '') or '').lower()
                    gender = (getattr(v, 'gender', '') or '').lower()
                    if 'female' in gender or 'zira' in name or any(k in name for k in config.VOICE_PREFERENCES['female']):
                        chosen = v.id
                        break
            if chosen is None and voices:
                # Fallback to first available voice but log that we could not
                # honor the gender preference.
                chosen = voices[0].id
                log.warning("Could not find a specific %s voice; using default engine voice.", "female" if prefer_female and not prefer_male else "male" if prefer_male else "neutral")
            if chosen:
                engine.setProperty('voice', chosen)
                log.info("Using pyttsx3 voice id=%s for requested voice '%s'", chosen, voice)
        except Exception:
            pass
        engine.save_to_file(text, tmp_wav)
        engine.runAndWait()
    except Exception:
        pass


def synthesize_vocals(text: str, out_path: str, voice: Optional[str] = None, emotion: Optional[str] = None, prefer_offline: bool = False) -> Optional[str]:
    """
    Generate a spoken/sung voice file from text using Edge TTS.
    Returns the output path on success, None if TTS is unavailable or fails.
    """
    # The offline path has a hard timeout (~15s) via a subprocess, so it won't block
    # the Flask request for minutes even if online services are slow or unavailable.
    # prefer_offline = True
    if not EDGE_TTS_AVAILABLE:
        prefer_offline = True
    voice = voice or DEFAULT_VOICE
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    try:
        if not prefer_offline and EDGE_TTS_AVAILABLE:
            # Normally we would use Edge TTS here, but since we force prefer_offline=True
            # above, this branch is effectively disabled to keep calls fast and reliable.
            asyncio.run(_synthesize_async(text, out_path, voice, emotion))
            try:
                _ffmpeg_normalize(out_path, out_path)
            except Exception:
                pass
            return out_path
        raise Exception("Forced offline TTS or Edge TTS unavailable")
    except Exception:
        # Fallback to offline TTS via pyttsx3 with hard timeout
        try:
            tmp_wav = out_path if out_path.lower().endswith('.wav') else out_path.replace('.mp3', '.wav')
            os.makedirs(os.path.dirname(tmp_wav), exist_ok=True)
            p = mp.Process(target=_pyttsx3_worker, args=(text, tmp_wav, voice, emotion))
            p.start()

            # Dynamic timeout based on poem length so long texts are not
            # cut mid-way, while still keeping a hard upper bound to avoid
            # hangs. Rough heuristic: small base plus a bit per non-empty line.
            try:
                lines = [ln for ln in (text or '').split('\n') if ln.strip()]
                base_timeout = 12.0
                per_line = 3.0
                timeout = base_timeout + per_line * len(lines)
                # Keep within a safe envelope for long poems
                timeout = max(18.0, min(85.0, timeout))
            except Exception:
                timeout = 25.0

            p.join(timeout)
            if p.is_alive():
                p.terminate()
                p.join(2)
                return None
            if not os.path.exists(tmp_wav):
                return None
            if out_path.lower().endswith('.mp3'):
                import config
                if config.FFMPEG_PATH and os.path.exists(config.FFMPEG_PATH):
                    os.environ['PATH'] = os.path.dirname(config.FFMPEG_PATH) + os.pathsep + os.environ.get('PATH', '')
                # Normalize and convert to mp3 44.1k
                cmd = ['ffmpeg','-y','-hide_banner','-loglevel','error','-i', tmp_wav, '-ar','44100','-filter:a','loudnorm=I=-16:TP=-1.5:LRA=11', out_path]
                try:
                    subprocess.run(cmd, check=True, timeout=10)
                except Exception:
                    # If conversion fails or times out, fall back to WAV path
                    return tmp_wav if os.path.exists(tmp_wav) else None
            return out_path if os.path.exists(out_path) else tmp_wav
        except Exception:
            return None
