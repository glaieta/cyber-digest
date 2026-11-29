"""Chiamata al modello: qualsiasi API compatibile OpenAI (OVHcloud AI Endpoints,
regolo.ai, vLLM, Ollama, OpenAI...) oppure AWS Bedrock."""

from __future__ import annotations

import json
import logging
import re
import time

import requests

from .config import secret

log = logging.getLogger(__name__)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?", re.IGNORECASE)


class LLMError(RuntimeError):
    """Errore di chiamata o risposta non utilizzabile. raw contiene la risposta, se c'è."""

    def __init__(self, message: str, raw: str = ""):
        super().__init__(message)
        self.raw = raw


def extract_json(text: str) -> dict:
    """Estrae l'oggetto JSON dalla risposta, tollerando ragionamento (<think>), backtick e testo extra."""
    cleaned = _THINK_RE.sub("", text or "")
    # ragionamento non chiuso (risposta troncata durante il <think>)
    if "<think>" in cleaned.lower():
        cleaned = cleaned[: cleaned.lower().index("<think>")]
    cleaned = _FENCE_RE.sub("", cleaned).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise LLMError(f"Nessun oggetto JSON nella risposta ({len(text)} caratteri, probabile troncamento)", text)
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"JSON non valido: {exc} ({len(text)} caratteri, probabile troncamento)", text) from exc
    if not isinstance(data, dict):
        raise LLMError("La risposta JSON non è un oggetto", text)
    return data


def _openai_compatible(prompt: str, cfg: dict) -> str:
    api_key = secret(cfg["api_key_env"])
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": cfg["temperature"],
        "max_tokens": cfg["max_tokens"],
    }
    if cfg.get("json_mode"):
        body["response_format"] = {"type": "json_object"}
    body.update(cfg.get("extra_body") or {})
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    resp = requests.post(url, headers=headers, json=body, timeout=cfg["timeout"])
    if resp.status_code >= 400:
        raise LLMError(f"HTTP {resp.status_code} dall'endpoint LLM: {resp.text[:300]}")
    data = resp.json()
    choice = (data.get("choices") or [{}])[0]
    if choice.get("finish_reason") == "length":
        log.warning("Risposta troncata per limite di token (max_tokens=%s)", cfg["max_tokens"])
    return (choice.get("message") or {}).get("content") or ""


def _bedrock(prompt: str, cfg: dict) -> str:
    try:
        import boto3  # opzionale: pip install boto3
    except ImportError as exc:
        raise LLMError("Per provider 'bedrock' installa boto3") from exc
    client = boto3.client("bedrock-runtime", region_name=cfg.get("region"))
    resp = client.converse(
        modelId=cfg["model"],
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": cfg["max_tokens"], "temperature": cfg["temperature"]},
    )
    if resp.get("stopReason") == "max_tokens":
        log.warning("Risposta troncata per limite di token (max_tokens=%s)", cfg["max_tokens"])
    return "".join(part.get("text", "") for part in resp["output"]["message"]["content"])


def generate_json(prompt: str, cfg: dict) -> dict:
    """Chiama il modello e restituisce il JSON. Riprova su errori di rete e risposte non valide."""
    call = _bedrock if cfg["provider"] == "bedrock" else _openai_compatible
    attempts = 1 + int(cfg.get("retries", 0))
    last_error: LLMError | None = None
    for attempt in range(1, attempts + 1):
        try:
            started = time.monotonic()
            text = call(prompt, cfg)
            log.info("Risposta LLM in %.1fs (%d caratteri)", time.monotonic() - started, len(text))
            return extract_json(text)
        except LLMError as exc:
            last_error = exc
        except (requests.RequestException, ValueError) as exc:
            last_error = LLMError(f"Errore di chiamata al modello: {exc}")
        except Exception as exc:  # errori boto3 e simili
            last_error = LLMError(f"Errore di chiamata al modello: {exc}")
        log.warning("Tentativo %d/%d fallito: %s", attempt, attempts, last_error)
        if attempt < attempts:
            time.sleep(5 * attempt)
    assert last_error is not None
    raise last_error
