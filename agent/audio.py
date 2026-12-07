"""
Audio for reels: sound effects, mood music and the final mix.

Music: if you put royalty-free tracks in assets/music/<mood>/ (e.g.
assets/music/comedy/track.mp3) one is picked for reels of that mood.
Otherwise a short original loop is generated for the mood, so every reel
still has music.
"""
from __future__ import annotations

import random
import subprocess
import wave
from pathlib import Path

import numpy as np

import config

from .settings import MUSIC_DIR

SR = 48000
MOODS = ["comedy", "dramatic", "suspense", "celebration", "sad_ironic", "swag"]


# ---------------------------------------------------------------------------
# WAV helpers
# ---------------------------------------------------------------------------
def write_wav(path: Path, mono: np.ndarray):
    pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())


def read_audio(path: Path, tempo: float = 1.0, start: float = 0.0, length: float | None = None) -> np.ndarray:
    """Decode any audio file to mono float32 at SR (optionally a slice, optionally sped up)."""
    af = ["-af", f"atempo={tempo:.3f}"] if abs(tempo - 1) > 0.01 else []
    seek = ["-ss", f"{start:.2f}"] if start > 0 else []
    dur = ["-t", f"{length:.2f}"] if length else []
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", *seek, *dur, "-i", str(path), *af,
                          "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def envelope(sig: np.ndarray, fps: int = 30) -> np.ndarray:
    """Loudness per video frame, 0..1 (drives lip-sync)."""
    hop = SR // fps
    n = max(1, len(sig) // hop)
    frames = sig[: n * hop].reshape(n, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    peak = np.percentile(rms, 95) if rms.size else 1
    env = np.clip(rms / (peak + 1e-6), 0, 1)
    # light smoothing so the mouth doesn't flicker
    return np.convolve(env, [0.25, 0.5, 0.25], mode="same")


# ---------------------------------------------------------------------------
# Sound effects (all synthesized, so no licensing issues)
# ---------------------------------------------------------------------------
def _t(sec):
    return np.arange(int(SR * sec)) / SR


def sfx(kind: str) -> np.ndarray:
    rng = np.random.default_rng(abs(hash(kind)) % 1000)
    if kind == "boom":
        t = _t(1.1)
        freq = 45 + 110 * np.exp(-t * 9)
        sig = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 3.2)
        sig += 0.35 * rng.standard_normal(len(t)) * np.exp(-t * 60)
        return np.tanh(sig * 2.2) * 0.7
    if kind == "whoosh":
        t = _t(0.45)
        noise = rng.standard_normal(len(t))
        # sweep a crude band-pass by mixing differently-smoothed noise
        k = np.convolve(noise, np.ones(12) / 12, mode="same")
        env = np.sin(np.pi * t / t[-1]) ** 2
        return (noise - k) * env * 0.25
    if kind == "ding":
        t = _t(0.9)
        return (np.sin(2 * np.pi * 1318 * t) + 0.4 * np.sin(2 * np.pi * 2637 * t)) * np.exp(-t * 5) * 0.3
    if kind == "pop":
        t = _t(0.08)
        return np.sin(2 * np.pi * (900 - 4000 * t) * t) * np.exp(-t * 50) * 0.35
    if kind == "scratch":
        t = _t(0.5)
        f = 300 + 900 * np.abs(np.sin(2 * np.pi * 4 * t))
        sig = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.5 + 0.3 * rng.standard_normal(len(t))
        return sig * np.exp(-t * 4) * 0.3
    if kind == "blip":
        t = _t(0.09)
        return np.sin(2 * np.pi * 1250 * t) * np.exp(-t * 55) * 0.22
    return np.zeros(1)


# ---------------------------------------------------------------------------
# Procedural music (fallback when no tracks are provided)
# ---------------------------------------------------------------------------
NOTE = lambda n: 440.0 * 2 ** ((n - 69) / 12)  # MIDI -> Hz

MOOD_SPEC = {
    #            bpm, root, scale (semitones), chord degrees per bar, style
    "comedy":      (124, 60, [0, 2, 4, 5, 7, 9, 11], [0, 3, 4, 0], "bouncy"),
    "celebration": (128, 62, [0, 2, 4, 5, 7, 9, 11], [0, 4, 5, 3], "dhol"),
    "dramatic":    (84, 50, [0, 2, 3, 5, 7, 8, 10], [0, 5, 3, 4], "epic"),
    "suspense":    (104, 52, [0, 1, 3, 5, 7, 8, 10], [0, 0, 1, 0], "pulse"),
    "sad_ironic":  (72, 57, [0, 2, 3, 5, 7, 8, 10], [0, 5, 2, 4], "piano"),
    "swag":        (92, 53, [0, 3, 5, 6, 7, 10], [0, 0, 3, 4], "hiphop"),
}


def _tone(freq, dur, kind="pluck", vol=0.3):
    t = _t(dur)
    if kind == "pluck":
        sig = (np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(4 * np.pi * freq * t)
               + 0.25 * np.sin(6 * np.pi * freq * t)) * np.exp(-t * 9)
    elif kind == "piano":
        sig = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t)
               + 0.12 * np.sin(6 * np.pi * freq * t)) * np.exp(-t * 2.6)
    elif kind == "bass":
        sig = np.tanh(2 * np.sin(2 * np.pi * freq * t)) * np.exp(-t * 4)
    elif kind == "pad":
        sig = sum(np.sin(2 * np.pi * freq * d * t) for d in (1, 1.003, 0.997)) / 3
        a = np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.4)
        sig *= np.clip(a, 0, 1)
    else:
        sig = np.sin(2 * np.pi * freq * t)
    return sig * vol


def _drum(kind):
    rng = np.random.default_rng(7)
    if kind == "kick":
        t = _t(0.35)
        return np.sin(2 * np.pi * np.cumsum(50 + 120 * np.exp(-t * 30)) / SR) * np.exp(-t * 9) * 0.8
    if kind == "snare":
        t = _t(0.25)
        return (0.6 * rng.standard_normal(len(t)) + 0.4 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 18) * 0.35
    if kind == "hat":
        t = _t(0.06)
        n = rng.standard_normal(len(t))
        return (n - np.convolve(n, np.ones(4) / 4, "same")) * np.exp(-t * 70) * 0.18
    if kind == "dhol_low":  # "dha"
        t = _t(0.4)
        return np.sin(2 * np.pi * np.cumsum(70 + 60 * np.exp(-t * 20)) / SR) * np.exp(-t * 7) * 0.7
    if kind == "dhol_high":  # "na"
        t = _t(0.15)
        return (np.sin(2 * np.pi * 420 * t) + 0.5 * rng.standard_normal(len(t))) * np.exp(-t * 30) * 0.3
    if kind == "timpani":
        t = _t(1.2)
        return np.sin(2 * np.pi * np.cumsum(65 + 20 * np.exp(-t * 6)) / SR) * np.exp(-t * 2.5) * 0.6
    return np.zeros(1)


def _place(buf, sig, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i]


def generate_music(mood: str, duration: float, seed: int = 0) -> np.ndarray:
    bpm, root, scale, prog, style = MOOD_SPEC.get(mood, MOOD_SPEC["comedy"])
    rng = random.Random(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(SR * (duration + 2)), dtype=np.float32)

    def deg(d, octave=0):
        return NOTE(root + scale[d % len(scale)] + 12 * (d // len(scale) + octave))

    melody_seed = [rng.choice([0, 2, 4, 4, 5, 7, 2]) for _ in range(8)]
    n_bars = int(duration / bar) + 2
    for b in range(n_bars):
        t0 = b * bar
        chord = prog[b % len(prog)]
        # harmony
        if style in ("epic", "pulse", "sad_ironic", "piano"):
            for d in (chord, chord + 2, chord + 4):
                _place(buf, _tone(deg(d), bar, "pad", 0.07), t0)
        # bass
        for i in range(4 if style != "pulse" else 8):
            step = beat if style != "pulse" else beat / 2
            if style == "hiphop" and i in (1, 3):
                continue
            _place(buf, _tone(deg(chord, -1), step * 0.9, "bass", 0.22), t0 + i * step)
        # drums
        for i in range(8):
            at = t0 + i * beat / 2
            if style == "dhol":
                pat = ["dhol_low", "dhol_high", "dhol_high", "dhol_low", "dhol_low", "dhol_high", "dhol_low", "dhol_high"]
                _place(buf, _drum(pat[i]), at)
            elif style in ("bouncy", "hiphop"):
                if i in (0, 5 if style == "hiphop" else 4):
                    _place(buf, _drum("kick"), at)
                if i in (2, 6):
                    _place(buf, _drum("snare"), at)
                _place(buf, _drum("hat"), at)
            elif style == "epic" and i == 0:
                _place(buf, _drum("timpani"), at)
            elif style == "pulse":
                _place(buf, _drum("hat"), at)
        # melody
        if style in ("bouncy", "dhol", "hiphop"):
            for i, d in enumerate(melody_seed):
                if rng.random() < 0.8:
                    kind = "pluck"
                    _place(buf, _tone(deg(chord + d, 1), beat * 0.45, kind, 0.12), t0 + i * beat / 2)
        elif style == "piano":
            for i, d in enumerate((0, 2, 4, 2)):
                _place(buf, _tone(deg(chord + d, 1), beat * 1.6, "piano", 0.12), t0 + i * beat)
    buf = buf[: int(SR * duration)]
    return buf / (np.abs(buf).max() + 1e-6) * 0.6


def _probe_seconds(path: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
        return float(out.strip())
    except (ValueError, OSError):
        return 0.0


def song_start(path: Path, rng: random.Random) -> float:
    """Where to start a song. Name a file like 'song@45.mp3' to start at 0:45 (the hook);
    otherwise long songs start somewhere past the intro."""
    import re
    m = re.search(r"@(\d+(?:\.\d+)?)$", path.stem)
    if m:
        return float(m.group(1))
    total = _probe_seconds(path)
    if total > 60:
        return rng.uniform(total * 0.2, total * 0.45)
    return 0.0


def music_for(mood: str, duration: float, seed: int = 0) -> np.ndarray:
    """A track from assets/music/<mood>/ (or assets/music/) if available, else generated."""
    rng = random.Random(seed)
    exts = (".mp3", ".m4a", ".wav", ".aac", ".ogg")
    candidates = sorted(p for p in (MUSIC_DIR / mood).glob("*") if p.suffix.lower() in exts) \
        if (MUSIC_DIR / mood).is_dir() else []
    if not candidates:
        candidates = sorted(p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in exts)
    if candidates:
        try:
            path = rng.choice(candidates)
            start = song_start(path, rng)
            track = read_audio(path, start=start, length=duration + 1)
            if len(track) < SR * duration * 0.8 and start > 0:   # slice ran past the end
                track = read_audio(path, length=duration + 1)
            if len(track) > SR * 4:
                reps = int(np.ceil(SR * duration / len(track)))
                track = np.tile(track, reps)[: int(SR * duration)]
                return track / (np.abs(track).max() + 1e-6) * 0.7
        except Exception as exc:
            print("  ! couldn't read music file, generating instead:", exc)
    return generate_music(mood, duration, seed)


# ---------------------------------------------------------------------------
# Final mix
# ---------------------------------------------------------------------------
def mix(duration: float, mood: str, events: list[tuple[str, float]],
        voice: np.ndarray | None = None, seed: int = 0) -> np.ndarray:
    n = int(SR * duration)
    out = np.zeros(n, dtype=np.float32)

    music = music_for(mood, duration, seed)[:n] * config.MUSIC_VOLUME
    music = np.pad(music, (0, n - len(music)))
    if voice is not None and len(voice):
        v = np.pad(voice[:n], (0, max(0, n - len(voice))))
        # duck the music while someone is talking
        env = np.abs(v)
        k = int(SR * 0.25)
        env = np.convolve(env, np.ones(k) / k, mode="same")
        talking = np.clip(env / (env.max() + 1e-6) * 6, 0, 1)
        music *= 1 - 0.65 * talking
        out += v * 0.95
    fade = int(SR * 0.8)
    music[-fade:] *= np.linspace(1, 0, fade)
    out += music

    if config.PUNCHLINE_SOUND:
        for kind, at in events:
            _place(out, sfx(kind) * 0.9, at)
    peak = np.abs(out).max()
    if peak > 0.98:
        out *= 0.98 / peak
    return out
