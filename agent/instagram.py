"""
Publishes a local MP4 as an Instagram Reel through the official Instagram API
(Instagram API with Facebook Login). Uses the resumable upload host so the video
doesn't need to be hosted at a public URL first.

Flow: create REELS container (upload_type=resumable) -> upload bytes to
rupload.facebook.com -> poll status_code until FINISHED -> media_publish.
"""
from __future__ import annotations

import os
import time

import requests

import config

from .settings import GRAPH_API_VERSION, require

GRAPH = "https://graph.facebook.com"


def _check(r: requests.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        r.raise_for_status()
        raise
    if r.status_code >= 400 or "error" in data:
        raise RuntimeError(f"Instagram API error ({r.status_code}): {data.get('error', data)}")
    return data


def account_info() -> dict:
    token, ig = require("IG_ACCESS_TOKEN"), require("IG_USER_ID")
    r = requests.get(f"{GRAPH}/{GRAPH_API_VERSION}/{ig}",
                     params={"fields": "username,name,followers_count", "access_token": token}, timeout=30)
    return _check(r)


def publishing_limit() -> dict:
    token, ig = require("IG_ACCESS_TOKEN"), require("IG_USER_ID")
    r = requests.get(f"{GRAPH}/{GRAPH_API_VERSION}/{ig}/content_publishing_limit",
                     params={"fields": "config,quota_usage", "access_token": token}, timeout=30)
    return _check(r)


def publish_reel(video_path: str, caption: str, thumb_offset_ms: int | None = None,
                 ai_label: bool = False) -> dict:
    token, ig = require("IG_ACCESS_TOKEN"), require("IG_USER_ID")
    base = f"{GRAPH}/{GRAPH_API_VERSION}"

    # 1) container
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
              "access_token": token}
    if thumb_offset_ms:
        params["thumb_offset"] = str(thumb_offset_ms)
    if config.LABEL_AS_AI_GENERATED or ai_label:
        params["is_ai_generated"] = "true"
    container = _check(requests.post(f"{base}/{ig}/media", data=params, timeout=60))
    cid = container["id"]
    upload_uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GRAPH_API_VERSION}/{cid}"
    print(f"  container {cid}")

    # 2) upload the file bytes
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as fh:
        r = requests.post(upload_uri, data=fh, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    up = _check(r)
    if not up.get("success", True):
        raise RuntimeError(f"Upload failed: {up}")

    # 3) wait for Instagram to process it
    status = ""
    for _ in range(40):  # up to ~10 minutes
        time.sleep(15)
        info = _check(requests.get(f"{base}/{cid}", params={
            "fields": "status_code,status", "access_token": token}, timeout=30))
        status = info.get("status_code", "")
        print(f"  processing: {status}")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {info}")
    else:
        raise RuntimeError(f"Timed out waiting for Instagram to process the video (last: {status})")

    # 4) publish
    pub = _check(requests.post(f"{base}/{ig}/media_publish",
                               data={"creation_id": cid, "access_token": token}, timeout=60))
    media_id = pub["id"]
    permalink = ""
    try:
        permalink = _check(requests.get(f"{base}/{media_id}", params={
            "fields": "permalink", "access_token": token}, timeout=30)).get("permalink", "")
    except RuntimeError:
        pass
    return {"id": media_id, "permalink": permalink}
