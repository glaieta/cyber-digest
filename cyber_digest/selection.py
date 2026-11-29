"""Selezione degli articoli: finestra temporale, deduplica e limiti di volume."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .feeds import Article
from .state import SeenStore


def window_hours(mode_cfg: dict, now_local: datetime) -> int:
    if now_local.weekday() == 0 and mode_cfg.get("monday_window_hours"):
        return int(mode_cfg["monday_window_hours"])
    return int(mode_cfg["window_hours"])


def select_articles(
    articles: list[Article],
    mode_cfg: dict,
    now: datetime,
    tz: str,
    seen: SeenStore | None = None,
) -> list[Article]:
    hours = window_hours(mode_cfg, now.astimezone(ZoneInfo(tz)))
    oldest = now - timedelta(hours=hours)
    newest = now + timedelta(days=1)  # tollera fusi orari sbagliati nei feed

    used: set[str] = set()
    dated: list[Article] = []
    undated: list[Article] = []
    for art in articles:
        if not art.link or art.link in used:
            continue
        if seen is not None and art.link in seen:
            continue
        used.add(art.link)
        if art.published is None:
            if len(undated) < mode_cfg["max_undated"]:
                undated.append(art)
            continue
        if oldest <= art.published <= newest:
            dated.append(art)

    dated.sort(key=lambda a: a.published, reverse=True)
    return (dated + undated)[: mode_cfg["max_articles"]]


def articles_as_text(articles: list[Article]) -> str:
    blocks = []
    for i, art in enumerate(articles, 1):
        date = art.published.isoformat() if art.published else "n/d"
        blocks.append(
            f"[{i}] TITOLO: {art.title}\nFONTE: {art.source}\nDATA: {date}\n"
            f"RIASSUNTO: {art.summary}\nURL: {art.link}"
        )
    return "\n\n---\n\n".join(blocks)
