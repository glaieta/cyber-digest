"""Download e parsing dei feed RSS/Atom."""

from __future__ import annotations

import calendar
import html
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import feedparser
import requests

log = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@dataclass
class Article:
    title: str
    link: str
    summary: str
    source: str
    published: datetime | None = None

    def text(self) -> str:
        return f"{self.title} {self.summary}"


@dataclass
class FetchResult:
    articles: list[Article] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)
    total_sources: int = 0


def clean_text(value: str | None, max_chars: int | None = None) -> str:
    """Rimuove HTML ed entità, comprime gli spazi e tronca."""
    text = html.unescape(_TAG_RE.sub(" ", value or ""))
    text = _TAG_RE.sub(" ", text)  # tag che erano codificati come entità
    text = _WS_RE.sub(" ", text).strip()
    if max_chars and len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + "…"
    return text


def _entry_date(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        parsed = entry.get(key)
        if parsed:
            try:
                return datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
            except (OverflowError, ValueError):
                continue
    return None


def _entry_summary(entry) -> str:
    if entry.get("summary"):
        return entry["summary"]
    for content in entry.get("content") or []:
        if content.get("value"):
            return content["value"]
    return ""


def parse_feed(content: bytes | str, source: str, summary_chars: int = 600) -> list[Article]:
    parsed = feedparser.parse(content)
    articles = []
    for entry in parsed.entries:
        title = clean_text(entry.get("title"), 300)
        link = (entry.get("link") or "").strip()
        if not title and not link:
            continue
        articles.append(
            Article(
                title=title or "(senza titolo)",
                link=link,
                summary=clean_text(_entry_summary(entry), summary_chars),
                source=source,
                published=_entry_date(entry),
            )
        )
    return articles


def fetch_feeds(feeds: list[dict], http_cfg: dict, summary_chars: int = 600) -> FetchResult:
    result = FetchResult(total_sources=len(feeds))
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": http_cfg["user_agent"],
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        }
    )
    for feed in feeds:
        source = feed["source"]
        content = None
        for attempt in (1, 2):
            try:
                resp = session.get(feed["url"], timeout=http_cfg["timeout"])
                resp.raise_for_status()
                content = resp.content
                break
            except requests.RequestException as exc:
                log.warning("Feed %s non raggiungibile (tentativo %d): %s", source, attempt, exc)
        if content is None:
            result.failed_sources.append(source)
            continue
        articles = parse_feed(content, source, summary_chars)
        if not articles:
            log.warning("Feed %s: nessun articolo trovato nel contenuto", source)
            result.failed_sources.append(source)
            continue
        log.info("Feed %s: %d articoli", source, len(articles))
        result.articles.extend(articles)
    return result
