"""Caricamento della configurazione (config.yaml) con valori di default.

I secret NON stanno nel file di configurazione: il file indica solo il nome
della variabile d'ambiente da cui leggerli (es. api_key_env: LLM_API_KEY).
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "timezone": "Europe/Rome",
    "state_file": "./data/state.json",
    "email": {
        "from": None,
        "to": [],
        "subject_prefix": "[CYBER DIGEST]",
        "send_when_empty": True,
    },
    "llm": {
        "provider": "openai",          # openai = qualsiasi API compatibile OpenAI | bedrock
        "base_url": None,
        "model": None,
        "api_key_env": "LLM_API_KEY",
        "temperature": 0.2,
        "max_tokens": 12000,
        "json_mode": True,             # response_format = json_object, se il provider lo supporta
        "timeout": 300,
        "retries": 2,
        "extra_body": {},              # parametri extra specifici del provider
        "region": None,                # solo per bedrock
        "price_input_per_mtok": None,  # prezzi per 1M token: se impostati, il log riporta il costo
        "price_output_per_mtok": None,
        "price_currency": "EUR",
    },
    "nvd": {
        "enabled": True,
        "api_key_env": "NVD_API_KEY",
        "timeout": 20,
    },
    "ntfy": {
        "enabled": False,
        "url_env": "NTFY_URL",
        "token_env": "NTFY_TOKEN",
        "on_alerts": True,
        "on_error": True,
    },
    "http": {
        "timeout": 20,
        "user_agent": "Mozilla/5.0 (compatible; cyber-digest/1.0; +https://github.com/)",
    },
    "daily": {
        "window_hours": 36,
        "monday_window_hours": 72,     # il lunedì copre anche il weekend
        "max_articles": 120,
        "max_undated": 15,
        "max_news": 10,
        "max_cves": 20,
        "summary_chars": 600,
        "dedup": True,                 # non riproporre notizie già inviate
        "dedup_days": 7,
    },
    "weekly": {
        "window_hours": 168,
        "max_articles": 150,
        "max_undated": 15,
        "max_news": 5,
        "max_cves": 12,
        "summary_chars": 500,
        "dedup": False,                # il weekly vuole tutta la settimana
    },
    "feeds": [],
    "watchlist": [],
}


class ConfigError(ValueError):
    pass


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"File di configurazione non trovato: {path}")
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = _merge(DEFAULTS, raw)
    # nel container lo stato va sul volume /data (vedi Dockerfile)
    if os.environ.get("CYBER_DIGEST_STATE_FILE"):
        cfg["state_file"] = os.environ["CYBER_DIGEST_STATE_FILE"]
    validate(cfg)
    return cfg


def validate(cfg: dict[str, Any]) -> None:
    errors = []
    if not cfg["feeds"]:
        errors.append("nessun feed configurato (feeds)")
    for i, feed in enumerate(cfg["feeds"]):
        if not feed.get("url") or not feed.get("source"):
            errors.append(f"feeds[{i}]: servono 'url' e 'source'")
    if not cfg["watchlist"]:
        errors.append("watchlist vuota: elenca almeno un prodotto")
    for i, product in enumerate(cfg["watchlist"]):
        if not product.get("name"):
            errors.append(f"watchlist[{i}]: manca 'name'")
        if not isinstance(product.get("keywords", []), list):
            errors.append(f"watchlist[{i}]: 'keywords' deve essere una lista")
    llm = cfg["llm"]
    if llm["provider"] not in ("openai", "bedrock"):
        errors.append("llm.provider deve essere 'openai' o 'bedrock'")
    if not llm.get("model"):
        errors.append("llm.model mancante")
    if llm["provider"] == "openai" and not llm.get("base_url"):
        errors.append("llm.base_url mancante (endpoint compatibile OpenAI)")
    if not cfg["email"].get("from") or not cfg["email"].get("to"):
        errors.append("email.from e email.to sono obbligatori")
    if errors:
        raise ConfigError("Configurazione non valida:\n  - " + "\n  - ".join(errors))


def secret(env_name: str | None, required: bool = False) -> str | None:
    """Legge un secret dall'ambiente. Supporta anche <NOME>_FILE (es. Docker secrets)."""
    if not env_name:
        return None
    value = os.environ.get(env_name)
    file_path = os.environ.get(f"{env_name}_FILE")
    if not value and file_path and Path(file_path).exists():
        value = Path(file_path).read_text(encoding="utf-8").strip()
    if required and not value:
        raise ConfigError(f"Variabile d'ambiente obbligatoria non impostata: {env_name}")
    return value or None
