"""Fetches current headlines from RSS feeds and filters out unsafe stories."""
from __future__ import annotations

import calendar
import html
import re
import time
from dataclasses import dataclass

import feedparser

import config

# English words match whole words; Hindi words match anywhere (word
# boundaries don't work reliably with Devanagari vowel signs).
_ASCII = [w for w in config.BLOCKED_WORDS if w.isascii()]
_OTHER = [w for w in config.BLOCKED_WORDS if not w.isascii()]
_BLOCK_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in _ASCII) + r")\b", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class Story:
    title: str
    summary: str
    link: str
    source: str
    published: float  # unix time
    category: str


def _clean(text: str) -> str:
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def is_blocked(text: str) -> bool:
    return bool(_BLOCK_RE.search(text)) or any(w in text for w in _OTHER)


def fetch_category(category: str, used_links: set[str]) -> list[Story]:
    cutoff = time.time() - config.MAX_STORY_AGE_HOURS * 3600
    stories: list[Story] = []
    seen_titles: set[str] = set()

    for url in config.FEEDS.get(category, []):
        try:
            feed = feedparser.parse(url, agent="Mozilla/5.0 (meme-reels-agent)")
        except Exception as exc:  # network hiccup on one feed shouldn't stop the run
            print(f"  ! feed failed: {url}: {exc}")
            continue
        feed_name = _clean(feed.feed.get("title", "")) or url.split("/")[2]

        for e in feed.entries[:40]:
            title = _clean(e.get("title", ""))
            link = e.get("link", "")
            summary = _clean(e.get("summary", ""))[:400]

            # Google Trends items: the title is just the search term; the
            # news story behind it is in ht:news_item_* fields.
            if "trends.google" in url:
                news_title = _clean(e.get("ht_news_item_title", ""))
                if not news_title:
                    continue  # no context = nothing safe to joke about
                traffic = e.get("ht_approx_traffic", "")
                summary = f"Trending search in India ({traffic} searches): '{title}'. Related news: {news_title}"
                link = e.get("ht_news_item_url") or f"trend:{title.lower()}"
                title = f"{title}: {news_title}"
                src_name = _clean(e.get("ht_news_item_source", ""))
                if src_name:
                    e["source"] = {"title": src_name}

            if not title or not link or link in used_links:
                continue

            # Google News titles look like "Headline - Source"
            source = feed_name
            src = e.get("source")
            if src and src.get("title"):
                source = _clean(src["title"])
                if title.endswith(" - " + source):
                    title = title[: -len(" - " + source)]
            if "news.google.com" in url and " - " in title and not src:
                title, _, source = title.rpartition(" - ")

            parsed = e.get("published_parsed") or e.get("updated_parsed")
            published = calendar.timegm(parsed) if parsed else time.time()
            if published < cutoff:
                continue

            if is_blocked(title) or is_blocked(summary):
                continue

            key = re.sub(r"\W+", "", title.lower())[:60]
            if key in seen_titles:
                continue
            seen_titles.add(key)

            stories.append(Story(title, summary, link, source, published, category))

    stories.sort(key=lambda s: s.published, reverse=True)
    return stories[:30]
