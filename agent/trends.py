"""
"What's trending right now" signals, fed to the writer so it picks hot topics.

- YouTube "Trending in India" (free, needs YOUTUBE_API_KEY)
- X/Twitter trends for India (needs X_BEARER_TOKEN; X API is pay-per-use)
- Google Trends India is already one of the news feeds (config.FEEDS["viral"]).

Instagram and Facebook don't offer a trending-topics API, so they can't be used here.
Every source is optional: missing keys or errors are skipped quietly.
"""
from __future__ import annotations

import requests

import config

from .news import is_blocked
from .settings import env


def youtube() -> list[str]:
    key = env("YOUTUBE_API_KEY")
    if not key:
        return []
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=20, params={
        "part": "snippet", "chart": "mostPopular", "regionCode": "IN", "maxResults": 25, "key": key})
    r.raise_for_status()
    return [f"YouTube trending: {v['snippet']['title']} ({v['snippet']['channelTitle']})"
            for v in r.json().get("items", [])]


def x_trends() -> list[str]:
    token = env("X_BEARER_TOKEN")
    if not token:
        return []
    r = requests.get(f"https://api.x.com/2/trends/by/woeid/{config.X_TRENDS_WOEID}", timeout=20,
                     headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    out = []
    for t in r.json().get("data", [])[:30]:
        name = t.get("trend_name") or t.get("name") or ""
        count = t.get("tweet_count")
        out.append(f"X trending: {name}" + (f" ({count} posts)" if count else ""))
    return out


def signals() -> list[str]:
    found = []
    for name, fn in (("YouTube", youtube), ("X", x_trends)):
        try:
            items = fn()
            if items:
                print(f"  {len(items)} trending signals from {name}")
            found += items
        except Exception as exc:
            print(f"  ! {name} trends unavailable: {exc}")
    return [s for s in found if not is_blocked(s)]
