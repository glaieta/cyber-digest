"""Rendering HTML del digest (Jinja2 con escaping automatico)."""

from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_TEMPLATES = Path(__file__).parent / "templates"

SEVERITY_COLORS = {"Critica": "#dc2626", "Alta": "#ea580c", "Media": "#d97706", "Bassa": "#16a34a"}


def _safe_url(value) -> str:
    """Solo link http(s): blocca javascript: e simili eventualmente prodotti dal modello."""
    value = str(value or "")
    return value if re.match(r"^https?://", value, re.IGNORECASE) else "#"


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(_TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    env.filters["safe_url"] = _safe_url
    env.filters["severity_color"] = lambda s: SEVERITY_COLORS.get(s, "#6b7280")
    return env


def render_html(**context) -> str:
    return _env().get_template("digest.html.j2").render(**context)
