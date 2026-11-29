"""Arricchimento delle CVE con i dati ufficiali NVD (CVSS, descrizione, KEV CISA)."""

from __future__ import annotations

import logging
import time

import requests

from .config import secret

log = logging.getLogger(__name__)

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"


def severity_from_score(score: float) -> str:
    if score >= 9:
        return "Critica"
    if score >= 7:
        return "Alta"
    if score >= 4:
        return "Media"
    return "Bassa"


def _best_metric(metrics: dict) -> dict | None:
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        if metrics.get(key):
            return metrics[key][0].get("cvssData")
    return None


def enrich(cves: list[dict], nvd_cfg: dict, user_agent: str) -> dict:
    """Arricchisce le CVE in place. Senza API key NVD consente ~5 richieste ogni 30 secondi."""
    api_key = secret(nvd_cfg.get("api_key_env"))
    delay = 0.7 if api_key else 6.5
    headers = {"User-Agent": user_agent}
    if api_key:
        headers["apiKey"] = api_key

    stats = {"ok": 0, "not_found": 0, "failed": 0}
    first = True
    consecutive_failures = 0
    for cve in cves:
        if not cve.get("valid_id"):
            continue
        if consecutive_failures >= 3:  # NVD irraggiungibile: inutile insistere
            stats["failed"] += 1
            continue
        if not first:
            time.sleep(delay)
        first = False
        try:
            resp = requests.get(NVD_URL, params={"cveId": cve["id"]}, headers=headers, timeout=nvd_cfg["timeout"])
            resp.raise_for_status()
            vulns = resp.json().get("vulnerabilities") or []
        except (requests.RequestException, ValueError) as exc:
            log.warning("NVD non disponibile per %s: %s", cve["id"], exc)
            stats["failed"] += 1
            consecutive_failures += 1
            continue
        consecutive_failures = 0
        if not vulns:
            cve["nvd_found"] = False
            stats["not_found"] += 1
            continue
        data = vulns[0].get("cve", {})
        metric = _best_metric(data.get("metrics") or {})
        cve["nvd_found"] = True
        cve["nvd_kev"] = bool(data.get("cisaExploitAdd"))
        cve["nvd_description"] = next(
            (d.get("value", "") for d in data.get("descriptions") or [] if d.get("lang") == "en"), ""
        )
        if metric and metric.get("baseScore") is not None:
            cve["nvd_score"] = float(metric["baseScore"])
            cve["nvd_vector"] = metric.get("vectorString")
            # la gravità ufficiale prevale sulla stima del modello
            cve["severity"] = severity_from_score(cve["nvd_score"])
        stats["ok"] += 1
    log.info("NVD: %s", stats)
    return stats
