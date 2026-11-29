"""Controlli deterministici sulla risposta del modello.

Il modello sbaglia: inventa CVE, segnala prodotti per un disservizio, dimentica
che Python è impattato mentre segnala Django per la stessa CVE. Qui il codice
corregge e classifica, senza fidarsi del giudizio del modello:

  1. CVE: deduplica e segna quelle il cui ID non compare negli articoli.
  2. Coerenza: un prodotto citato come impattato da CVE o notizie diventa "a rischio".
  3. Conferma: "a rischio" solo se un articolo cita davvero il prodotto (o un suo componente).
  4. Senza CVE (outage, PoC generici, breach del fornitore) -> "da verificare".
"""

from __future__ import annotations

import re

from .feeds import Article

CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,}$")
OUTAGE_RE = re.compile(r"outage|disservizi|interruzion|downtime|non disponibil", re.IGNORECASE)

STATUS_AT_RISK = "at_risk"
STATUS_CHECK = "check"
STATUS_SAFE = "safe"


def _norm(value) -> str:
    return str(value or "").strip().lower()


def mentions(text: str, product: dict) -> bool:
    """True se il testo cita il prodotto o uno dei suoi termini come parola intera."""
    terms = [product["name"], *(product.get("keywords") or [])]
    for term in terms:
        term = _norm(term)
        if term and re.search(rf"(^|[^a-z0-9]){re.escape(term)}([^a-z0-9]|$)", text, re.IGNORECASE):
            return True
    return False


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def postprocess(digest: dict, articles: list[Article], watchlist: list[dict]) -> dict:
    digest["top_news"] = [n for n in _as_list(digest.get("top_news")) if isinstance(n, dict)]
    for news in digest["top_news"]:
        news["production_impact"] = news.get("production_impact") is True
        news["impacted_products"] = _as_list(news.get("impacted_products"))
    digest["weekly_trends"] = [t for t in _as_list(digest.get("weekly_trends")) if isinstance(t, dict)]

    # 1) CVE: normalizzazione, deduplica, presenza nelle fonti
    source_text = " ".join(a.text() for a in articles).upper()
    cves, seen_ids = [], set()
    for cve in _as_list(digest.get("cves")):
        if not isinstance(cve, dict) or not cve.get("id"):
            continue
        cve_id = str(cve["id"]).strip().upper()
        if cve_id in seen_ids:
            continue
        seen_ids.add(cve_id)
        cve["id"] = cve_id
        cve["valid_id"] = bool(CVE_RE.match(cve_id))
        cve["in_sources"] = cve_id in source_text
        cve["impacted_products"] = _as_list(cve.get("impacted_products"))
        cve["production_impact"] = cve.get("production_impact") is True
        cves.append(cve)
    digest["cves"] = cves

    # production_status: un elemento per ogni prodotto della watchlist, con il nome della watchlist
    by_name = {}
    for item in _as_list(digest.get("production_status")):
        if isinstance(item, dict) and item.get("product"):
            by_name[_norm(item["product"])] = item

    def find(name: str) -> dict | None:
        key = _norm(name)
        if key in by_name:
            return by_name[key]
        for k, v in by_name.items():
            if key and (key in k or k in key):
                return v
        return None

    status = []
    for product in watchlist:
        item = find(product["name"]) or {}
        status.append({
            "product": product["name"],
            "safe": item.get("safe") is not False,
            "cve_ids": [str(x).strip().upper() for x in _as_list(item.get("cve_ids")) if x],
            "note": str(item.get("note") or ""),
            "source_url": str(item.get("source_url") or ""),
            "auto_flagged": False,
        })
    status_by_name = {_norm(s["product"]): s for s in status}

    def status_for(name: str) -> dict | None:
        key = _norm(name)
        if key in status_by_name:
            return status_by_name[key]
        for k, v in status_by_name.items():
            if key and (key in k or k in key):
                return v
        return None

    # 2) Coerenza con CVE e notizie
    def flag(names, cve_id: str | None, note: str, url: str | None) -> None:
        for name in names or []:
            s = status_for(name)
            if s is None:
                continue
            if s["safe"]:
                s["safe"] = False
                s["note"] = note
                s["auto_flagged"] = True
            if cve_id and cve_id not in s["cve_ids"]:
                s["cve_ids"].append(cve_id)
            if url and not s["source_url"]:
                s["source_url"] = url

    for cve in cves:
        if cve.get("production_impact"):
            note = f"{cve.get('affected', '')}: {cve.get('description', '')}".strip(": ")[:180]
            flag(cve["impacted_products"], cve["id"], note, None)
    for news in digest["top_news"]:
        if news.get("production_impact"):
            flag(news["impacted_products"], None, str(news.get("title", ""))[:180], news.get("url"))

    # 3) e 4) Conferma sugli articoli e classificazione finale
    by_url = {a.link: a for a in articles}
    products = {_norm(p["name"]): p for p in watchlist}
    for s in status:
        if s["safe"]:
            s["status"] = STATUS_SAFE
            continue
        product = products[_norm(s["product"])]
        art = by_url.get(s["source_url"])
        confirmed = bool(art and mentions(art.text(), product))
        if not confirmed and s["cve_ids"]:
            confirmed = any(
                mentions(a.text(), product) and any(cid in a.text().upper() for cid in s["cve_ids"])
                for a in articles
            )
        if not confirmed:
            s["status"], s["check_reason"] = STATUS_CHECK, "nessun articolo conferma il coinvolgimento del prodotto"
        elif not s["cve_ids"] and OUTAGE_RE.search(s["note"]):
            s["status"], s["check_reason"] = STATUS_CHECK, "disservizio, non una vulnerabilità"
        elif not s["cve_ids"]:
            s["status"], s["check_reason"] = STATUS_CHECK, "nessuna CVE associata, valutare manualmente"
        else:
            s["status"] = STATUS_AT_RISK

    order = {STATUS_AT_RISK: 0, STATUS_CHECK: 1, STATUS_SAFE: 2}
    status.sort(key=lambda s: order[s["status"]])
    digest["production_status"] = status
    digest["alerts_count"] = sum(1 for s in status if s["status"] == STATUS_AT_RISK)
    digest["check_count"] = sum(1 for s in status if s["status"] == STATUS_CHECK)
    return digest


SEVERITY_ORDER = {"Critica": 0, "Alta": 1, "Media": 2, "Bassa": 3}


def sort_cves(cves: list[dict]) -> list[dict]:
    """Ordine: impatto sui prodotti, KEV CISA, punteggio CVSS, gravità, ID non verificati in fondo."""
    return sorted(cves, key=lambda c: (
        not c.get("production_impact"),
        not c.get("nvd_kev"),
        -(c.get("nvd_score") or 0),
        SEVERITY_ORDER.get(c.get("severity"), 9),
        not c.get("in_sources"),
    ))
