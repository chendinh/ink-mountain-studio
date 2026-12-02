"""YouTube research tools: keyword autocomplete (free), channel stats + competitor/outlier tracking (API key)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import requests

API = "https://www.googleapis.com/youtube/v3"


def suggest(query: str, lang: str = "vi") -> list[str]:
    """YouTube search autocomplete – what people actually type. No key needed."""
    gl = "VN" if lang == "vi" else "US"
    r = requests.get("https://suggestqueries.google.com/complete/search",
                     params={"client": "firefox", "ds": "yt", "q": query, "hl": lang, "gl": gl}, timeout=10)
    r.raise_for_status()
    return r.json()[1]


def suggest_expand(seed: str, lang: str = "vi") -> dict[str, list[str]]:
    """Alphabet-soup expansion: seed + a..z → long-tail keyword list."""
    letters = "abcdeghiklmnopqrstuvxy" if lang == "vi" else "abcdefghijklmnopqrstuvwxyz"
    out = {seed: suggest(seed, lang)}
    for ch in letters[:12]:
        try:
            out[f"{seed} {ch}"] = suggest(f"{seed} {ch}", lang)
        except requests.RequestException:
            pass
    return out


def _key() -> str:
    k = os.getenv("YOUTUBE_API_KEY")
    if not k:
        raise RuntimeError("Cần YOUTUBE_API_KEY trong .env (Google Cloud → YouTube Data API v3)")
    return k


def channel_stats(channel_ids: list[str]) -> list[dict]:
    ids = [c for c in channel_ids if c]
    if not ids:
        return []
    r = requests.get(f"{API}/channels", params={"part": "snippet,statistics,contentDetails",
                                                "id": ",".join(ids), "key": _key()}, timeout=15)
    r.raise_for_status()
    return [{"id": it["id"], "title": it["snippet"]["title"],
             "thumb": it["snippet"]["thumbnails"]["default"]["url"],
             "subs": int(it["statistics"].get("subscriberCount", 0)),
             "views": int(it["statistics"].get("viewCount", 0)),
             "videos": int(it["statistics"].get("videoCount", 0)),
             "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"]} for it in r.json().get("items", [])]


def latest_videos(channel_ids: list[str], per_channel: int = 8) -> list[dict]:
    """Recent uploads with views/day and an 'outlier' score vs the channel's median (1 quota unit per call)."""
    vids = []
    for ch in channel_stats(channel_ids):
        r = requests.get(f"{API}/playlistItems", params={"part": "contentDetails", "playlistId": ch["uploads"],
                                                         "maxResults": per_channel, "key": _key()}, timeout=15)
        r.raise_for_status()
        ids = [i["contentDetails"]["videoId"] for i in r.json().get("items", [])]
        if not ids:
            continue
        v = requests.get(f"{API}/videos", params={"part": "snippet,statistics,contentDetails", "id": ",".join(ids),
                                                  "key": _key()}, timeout=15).json().get("items", [])
        rows = []
        for it in v:
            pub = datetime.fromisoformat(it["snippet"]["publishedAt"].replace("Z", "+00:00"))
            days = max((datetime.now(timezone.utc) - pub).total_seconds() / 86400, 0.5)
            views = int(it["statistics"].get("viewCount", 0))
            rows.append({"channel": ch["title"], "id": it["id"], "title": it["snippet"]["title"],
                         "thumb": it["snippet"]["thumbnails"].get("medium", {}).get("url"),
                         "published": pub.strftime("%Y-%m-%d"), "views": views,
                         "views_per_day": round(views / days), "duration": it["contentDetails"]["duration"]})
        med = sorted(r_["views"] for r_ in rows)[len(rows) // 2] or 1
        for r_ in rows:
            r_["outlier"] = round(r_["views"] / med, 2)
        vids += rows
    return sorted(vids, key=lambda x: -x["outlier"])


def search_outliers(query: str, lang: str = "vi", days: int = 30) -> list[dict]:
    """Top videos for a keyword in the last N days (costs 100 quota units – use sparingly)."""
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = requests.get(f"{API}/search", params={"part": "snippet", "q": query, "type": "video", "order": "viewCount",
                                              "publishedAfter": after, "relevanceLanguage": lang, "maxResults": 15,
                                              "regionCode": "VN" if lang == "vi" else "US", "key": _key()},
                     timeout=15)
    r.raise_for_status()
    ids = [i["id"]["videoId"] for i in r.json().get("items", [])]
    if not ids:
        return []
    v = requests.get(f"{API}/videos", params={"part": "snippet,statistics", "id": ",".join(ids), "key": _key()},
                     timeout=15).json().get("items", [])
    return [{"id": it["id"], "title": it["snippet"]["title"], "channel": it["snippet"]["channelTitle"],
             "thumb": it["snippet"]["thumbnails"].get("medium", {}).get("url"),
             "published": it["snippet"]["publishedAt"][:10],
             "views": int(it["statistics"].get("viewCount", 0))} for it in v]
