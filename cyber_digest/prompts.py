"""Costruzione del prompt per il modello.

Il prompt è in italiano e chiede una risposta JSON. Le regole di impatto
sono quelle che, nei test, hanno ridotto di più gli errori del modello.
"""

from __future__ import annotations

import json

IMPACT_RULES = """REGOLE DI VALUTAZIONE DELL'IMPATTO:
- Considera impattato un prodotto anche quando la vulnerabilità colpisce il suo runtime o componente sottostante (i termini tra parentesi includono questi componenti, es. Python per Django, runc/containerd per Docker, Chromium per Chrome).
- Segna safe=false solo se un articolo cita esplicitamente il prodotto o uno dei suoi termini; non estendere notizie generiche (es. "bug nei motori SQL") a più prodotti senza un riferimento specifico.
- NON sono vulnerabilità: disservizi/outage, notizie generiche di settore, breach interni del fornitore senza una falla o un'azione richiesta ai clienti. In questi casi safe=true.
- Coerenza: se un prodotto compare in impacted_products di una CVE o di una notizia, deve avere safe=false in production_status.
- Riporta solo ID CVE presenti testualmente negli articoli; se non c'è un ID lascia cve_ids vuoto, non inventarlo.
- Per ogni prodotto con safe=false compila source_url con l'URL dell'articolo che lo cita e, nella note, il componente coinvolto e le condizioni di applicabilità (es. "solo host AMD con nested virtualization")."""

FORMAT_RULES = """FORMATO RISPOSTA: rispondi ESCLUSIVAMENTE con un oggetto JSON valido, senza markdown, senza backtick, senza testo prima o dopo. Nelle stringhe non usare doppi apici non escapati né a capo letterali."""


def _product_list(watchlist: list[dict]) -> str:
    lines = []
    for p in watchlist:
        kw = ", ".join(p.get("keywords") or [])
        lines.append(f"- {p['name']}" + (f" (termini e componenti: {kw})" if kw else ""))
    return "\n".join(lines)


def _schema(mode: str) -> dict:
    news = {
        "rank": 1,
        "title": "<titolo>",
        "source": "<fonte>",
        "url": "<url dell'articolo>",
        "summary": "<riassunto>",
        "production_impact": False,
        "impacted_products": [],
    }
    cve = {
        "id": "CVE-XXXX-XXXXX",
        "affected": "<software/sistema>",
        "severity": "Critica|Alta|Media|Bassa",
        "description": "<descrizione breve, massimo 2 righe>",
        "production_impact": False,
        "impacted_products": [],
    }
    status = {
        "product": "<nome esatto dalla lista>",
        "safe": True,
        "cve_ids": [],
        "note": "",
        "source_url": "",
    }
    schema: dict = {}
    if mode == "weekly":
        schema["executive_summary"] = "<5-6 righe>"
    schema["top_news"] = [news]
    schema["cves"] = [cve]
    if mode == "weekly":
        schema["weekly_trends"] = [{"title": "<trend>", "description": "<2-3 righe>"}]
    schema["production_status"] = [status]
    return schema


def build_prompt(mode: str, articles_text: str, count: int, watchlist: list[dict],
                 mode_cfg: dict, period_label: str) -> str:
    max_news, max_cves = mode_cfg["max_news"], mode_cfg["max_cves"]
    if mode == "weekly":
        intro = (f"Sei un analista di cybersecurity senior. Hai {count} articoli della settimana "
                 f"({period_label}). Produci un DIGEST SETTIMANALE in italiano.")
        tasks = f"""COMPITI:
1. executive_summary: panoramica della settimana (5-6 righe): gravità complessiva, campagne e trend rilevanti.
2. top_news: le {max_news} notizie più significative, riassunto di 3-4 righe ciascuna, ordinate per impatto.
3. cves: solo CVE di gravità Critica o Alta citate negli articoli, MASSIMO {max_cves}. Priorità a quelle che impattano i prodotti in produzione e a quelle sfruttate attivamente.
4. weekly_trends: 3-5 trend (tipologie di attacco, settori colpiti, famiglie di malware).
5. production_status: valuta OGNI prodotto della lista."""
    else:
        intro = (f"Sei un analista di cybersecurity senior. Hai {count} articoli pubblicati nelle "
                 f"ultime ore (oggi: {period_label}). Produci un DIGEST GIORNALIERO in italiano.")
        tasks = f"""COMPITI:
1. top_news: fino a {max_news} notizie più rilevanti, riassunto di 2-3 righe ciascuna, ordinate per urgenza.
2. cves: le CVE citate negli articoli, MASSIMO {max_cves}. Priorità: (a) impatto sui prodotti in produzione, (b) sfruttate attivamente o in KEV CISA, (c) Critiche e Alte.
3. production_status: valuta OGNI prodotto della lista."""

    return f"""{intro}

{tasks}

PRODOTTI IN PRODUZIONE DA MONITORARE:
{_product_list(watchlist)}

{IMPACT_RULES}

VINCOLI DI LUNGHEZZA: resta sotto ~6000 token. production_status: note di massimo 1 riga; se safe=true lascia note, cve_ids e source_url vuoti.

{FORMAT_RULES}
Struttura:
{json.dumps(_schema(mode), ensure_ascii=False, indent=2)}

ARTICOLI:
{articles_text}"""
