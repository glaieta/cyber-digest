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


def _count(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def describe_usage(usage: dict, cfg: dict) -> str:
    """Token consumati (dati del provider) e costo, se in configurazione ci sono i prezzi."""
    if not usage:
        return "token non comunicati dal provider"
    text = f"token: {usage['input']} in ingresso, {usage['output']} in uscita"
    if usage.get("reasoning"):
        text += f" (di cui {usage['reasoning']} di ragionamento)"
    price_in, price_out = cfg.get("price_input_per_mtok"), cfg.get("price_output_per_mtok")
    if price_in is not None and price_out is not None:
        cost = (usage["input"] * float(price_in) + usage["output"] * float(price_out)) / 1_000_000
        text += f"; costo {cost:.4f} {cfg.get('price_currency') or ''}".rstrip()
    return text


def _openai_compatible(prompt: str, cfg: dict) -> tuple[str, dict]:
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
    raw_usage = data.get("usage") or {}
    usage = {
        "input": _count(raw_usage.get("prompt_tokens")),
        "output": _count(raw_usage.get("completion_tokens")),
        "reasoning": _count((raw_usage.get("completion_tokens_details") or {}).get("reasoning_tokens")),
    } if raw_usage else {}
    return (choice.get("message") or {}).get("content") or "", usage


def _bedrock(prompt: str, cfg: dict) -> tuple[str, dict]:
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
    raw_usage = resp.get("usage") or {}
    usage = {"input": _count(raw_usage.get("inputTokens")), "output": _count(raw_usage.get("outputTokens"))} if raw_usage else {}
    return "".join(part.get("text", "") for part in resp["output"]["message"]["content"]), usage


def generate_json(prompt: str, cfg: dict) -> dict:
    """Chiama il modello e restituisce il JSON. Riprova su errori di rete e risposte non valide."""
    call = _bedrock if cfg["provider"] == "bedrock" else _openai_compatible
    attempts = 1 + int(cfg.get("retries", 0))
    last_error: LLMError | None = None
    for attempt in range(1, attempts + 1):
        try:
            started = time.monotonic()
            text, usage = call(prompt, cfg)
            # registrato anche se poi il JSON non è valido: il tentativo si paga comunque
            log.info("Risposta LLM in %.1fs (%d caratteri) · %s",
                     time.monotonic() - started, len(text), describe_usage(usage, cfg))
            return extract_json(text)
        except LLMError as exc:
            last_error = exc
        except Exception as exc:  # rete, JSON della risposta, errori boto3 e simili
            last_error = LLMError(f"Errore di chiamata al modello: {exc}")
        log.warning("Tentativo %d/%d fallito: %s", attempt, attempts, last_error)
        if attempt < attempts:
            time.sleep(5 * attempt)
    assert last_error is not None
    raise last_error
