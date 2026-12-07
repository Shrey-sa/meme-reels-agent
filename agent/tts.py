"""
Text-to-speech for character voices, Hindi and Indian English.

Default engine: Microsoft Edge neural voices via the free `edge-tts`
package (no key needed): hi-IN Madhur/Swara and en-IN Prabhat/Neerja.
Optional: ElevenLabs (set ELEVENLABS_API_KEY) for more expressive voices.
If no engine works, the reel is still made, just without a voiceover.
"""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import requests

import config

from .audio import SR, read_audio
from .settings import env

EDGE_VOICES = {
    ("male", "hi"): "hi-IN-MadhurNeural",
    ("female", "hi"): "hi-IN-SwaraNeural",
    ("male", "en"): "en-IN-PrabhatNeural",
    ("female", "en"): "en-IN-NeerjaNeural",
}


def _edge(text: str, gender: str, lang: str, pitch: int, rate: int, out: Path) -> bool:
    import edge_tts

    voice = config.VOICE_OVERRIDES.get((gender, lang)) or EDGE_VOICES[(gender, lang)]

    async def run():
        c = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz")
        await c.save(str(out))

    asyncio.run(run())
    return out.exists() and out.stat().st_size > 1000


def _eleven(text: str, gender: str, out: Path) -> bool:
    key = env("ELEVENLABS_API_KEY")
    voice_id = env("ELEVENLABS_VOICE_FEMALE" if gender == "female" else "ELEVENLABS_VOICE_MALE")
    if not key or not voice_id:
        return False
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                      headers={"xi-api-key": key, "accept": "audio/mpeg"},
                      json={"text": text, "model_id": "eleven_multilingual_v2"}, timeout=120)
    if r.status_code != 200:
        print("  ! ElevenLabs error:", r.status_code, r.text[:200])
        return False
    out.write_bytes(r.content)
    return True


_warned = False


def speak(text: str, gender: str = "male", lang: str = "hi", pitch: int = 0, rate: int = 0) -> np.ndarray | None:
    """Returns mono float32 audio at SR, or None if no TTS engine is available."""
    global _warned
    text = (text or "").strip()
    if not text or config.VOICEOVER is False:
        return None
    lang = "en" if lang == "en" else "hi"
    gender = "female" if gender == "female" else "male"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "line.mp3"
        try:
            ok = _eleven(text, gender, out) if env("ELEVENLABS_API_KEY") else False
            if not ok:
                ok = _edge(text, gender, lang, pitch, rate + config.VOICE_SPEED, out)
            if ok:
                audio = read_audio(out)
                # trim leading/trailing silence
                idx = np.where(np.abs(audio) > 0.02)[0]
                if idx.size:
                    audio = audio[max(0, idx[0] - SR // 50): idx[-1] + SR // 20]
                return audio
        except Exception as exc:
            if not _warned:
                print(f"  ! voiceover unavailable ({exc}); making the reel without voice")
                _warned = True
    return None
