"""
Google Gemini: photoreal character images (Nano Banana) and talking video
clips (Gemini Omni Flash) through the Interactions API (`google-genai` SDK).

Characters are always FICTIONAL people. Every prompt says so, and Google's
own filters block recognisable real people as well.
"""
from __future__ import annotations

import base64
import io
import json
import os
import tempfile
import time

import requests
from PIL import Image

import config

from .settings import env, require

FICTIONAL = ("This is an original, fictional adult person. They must not resemble any real "
             "celebrity, politician, athlete, influencer or other public figure.")

_client = None
spent = {"images": 0, "video_seconds": 0.0}


def use_vertex() -> bool:
    """Vertex AI (Google Cloud) is used when a project is configured. This is the route
    that Google Cloud's $300 free-trial credit can pay for; the AI Studio API key can't."""
    return bool(env("GCP_PROJECT") or env("GOOGLE_CLOUD_PROJECT"))


def available() -> bool:
    return use_vertex() or bool(env("GEMINI_API_KEY"))


def _vertex_credentials():
    """GCP_SA_KEY may hold the service-account JSON itself (handy for GitHub Secrets)."""
    raw = env("GCP_SA_KEY")
    if raw and not env("GOOGLE_APPLICATION_CREDENTIALS"):
        json.loads(raw)  # fail early with a clear error if it was pasted wrongly
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            fh.write(raw)
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = path


def image_model() -> str:
    return config.AI_IMAGE_MODEL_VERTEX if use_vertex() else config.AI_IMAGE_MODEL


def client():
    global _client
    if _client is None:
        from google import genai
        if use_vertex():
            _vertex_credentials()
            _client = genai.Client(vertexai=True, project=env("GCP_PROJECT") or env("GOOGLE_CLOUD_PROJECT"),
                                   location=env("GCP_LOCATION", config.VERTEX_LOCATION))
        else:
            _client = genai.Client(api_key=require("GEMINI_API_KEY"))
    return _client


def _bytes(data) -> bytes:
    """SDK may hand back base64 text or raw bytes."""
    if data is None:
        return b""
    if isinstance(data, str):
        return base64.b64decode(data)
    raw = bytes(data)
    if raw[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\xff\xd8\xff\xdb") or raw[4:8] == b"ftyp":
        return raw
    try:
        return base64.b64decode(raw, validate=True)
    except Exception:
        return raw


def _img_part(img: Image.Image) -> dict:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return {"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}


def _retry(fn, what: str, attempts: int = 2):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last = exc
            msg = str(exc).lower()
            if any(k in msg for k in ("safety", "blocked", "prohibited", "recognizable", "invalid argument")):
                break  # retrying won't help
            print(f"  ! {what} failed (attempt {i + 1}): {exc}")
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{what} failed: {last}")


def image(prompt: str, refs: list[Image.Image] | None = None, aspect: str = "9:16") -> Image.Image:
    def go():
        parts = [_img_part(r) for r in (refs or [])] + [{"type": "text", "text": prompt}]
        it = client().interactions.create(
            model=image_model(), input=parts, store=False,
            response_format={"type": "image", "aspect_ratio": aspect, "image_size": "2K"})
        out = getattr(it, "output_image", None)
        data = _bytes(getattr(out, "data", None))
        if not data:
            raise RuntimeError(f"no image returned ({getattr(it, 'output_text', '')[:200]})")
        spent["images"] += 1
        return Image.open(io.BytesIO(data)).convert("RGB")
    return _retry(go, "image generation")


def _download(uri: str) -> bytes:
    try:
        data = client().files.download(file=uri)
        if data:
            return bytes(data)
    except Exception:
        pass
    if use_vertex():
        raise RuntimeError("video came back as a link; set VERTEX_GCS_URI (see README) or lower the resolution")
    key = require("GEMINI_API_KEY")
    for url in (uri, uri + (":download?alt=media" if "/files/" in uri and ":download" not in uri else "")):
        r = requests.get(url, headers={"x-goog-api-key": key}, timeout=300)
        if r.ok and r.content[4:8] == b"ftyp":
            return r.content
    raise RuntimeError("could not download video from " + uri)


def video(start_frame: Image.Image, prompt: str, seconds: int) -> bytes:
    """Image-to-video with native speech. Returns MP4 bytes."""
    seconds = max(4, min(int(config.AI_MAX_CLIP_SECONDS), int(round(seconds))))

    def go(with_duration=True, delivery="inline"):
        fmt = {"type": "video", "aspect_ratio": "9:16", "resolution": config.AI_VIDEO_RESOLUTION,
               "delivery": delivery}
        if with_duration:
            fmt["duration"] = f"{seconds}s"
        if delivery == "uri" and use_vertex() and env("VERTEX_GCS_URI"):
            fmt["gcs_uri"] = env("VERTEX_GCS_URI")
        it = client().interactions.create(
            model=config.AI_VIDEO_MODEL, store=(delivery == "uri"), timeout=900,
            input=[_img_part(start_frame), {"type": "text", "text": prompt}],
            response_format=fmt)
        out = getattr(it, "output_video", None)
        data = _bytes(getattr(out, "data", None))
        if not data and getattr(out, "uri", None):
            data = _download(out.uri)
        if not data and getattr(it, "id", None):  # GET returns inline data
            got = client().interactions.get(it.id)
            data = _bytes(getattr(getattr(got, "output_video", None), "data", None))
        if not data:
            raise RuntimeError(f"no video returned ({getattr(it, 'output_text', '')[:200]})")
        spent["video_seconds"] += seconds
        return data

    def attempt():
        try:
            return go()
        except Exception as exc:
            msg = str(exc).lower()
            if "duration" in msg:
                return go(with_duration=False)
            if "4mb" in msg or "too large" in msg or "size" in msg:
                return go(delivery="uri")
            raise
    return _retry(attempt, "video generation")


def cost_estimate() -> float:
    return spent["images"] * config.AI_COST_PER_IMAGE + spent["video_seconds"] * config.AI_COST_PER_VIDEO_SECOND
