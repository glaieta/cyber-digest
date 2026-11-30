"""Genera cyber_digest_daily.json e cyber_digest_weekly.json dai sorgenti in n8n/src/.

I due workflow hanno gli stessi nodi e lo stesso codice: cambiano solo pianificazione
e valori del nodo "Config". Modifica i file .js e rilancia:

    python n8n/build_workflows.py
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "src"
REPLACE_ME = {"id": "REPLACE_ME", "name": "REPLACE_ME"}

MODES = {
    "daily": {
        "name": "cyber_digest_daily",
        "trigger": ("Schedule Trigger (Lun-Sab 7:30)", "30 7 * * 1-6"),
        "config": {"__MODE__": "daily", "__TITLE__": "Cyber Digest giornaliero", "__WINDOW_HOURS__": "36",
                   "__MONDAY_WINDOW_HOURS__": "72", "__MAX_ARTICLES__": "120", "__MAX_NEWS__": "10",
                   "__MAX_CVES__": "20", "__SUMMARY_CHARS__": "600", "__DEDUP__": "true"},
    },
    "weekly": {
        "name": "cyber_digest_weekly",
        "trigger": ("Schedule Trigger (Domenica 7:30)", "30 7 * * 0"),
        "config": {"__MODE__": "weekly", "__TITLE__": "Cyber Digest settimanale", "__WINDOW_HOURS__": "168",
                   "__MONDAY_WINDOW_HOURS__": "0", "__MAX_ARTICLES__": "150", "__MAX_NEWS__": "5",
                   "__MAX_CVES__": "12", "__SUMMARY_CHARS__": "500", "__DEDUP__": "false"},
    },
}

STICKY = """## cyber-digest ({mode})
Porting della versione Python (cartella principale del repository).

**Da configurare**
1. Nodo **Config**: prodotti (watchlist), fonti, modello e limiti.
2. Nodo **Call LLM**: credenziale *Header Auth* con
   nome `Authorization` e valore `Bearer <chiave API>`.
3. Nodi **Send …**: credenziale Mailjet, mittente (verificato
   in Mailjet) e destinatari.

Token e costo di ogni chiamata: campo `llm_usage` nell'output
di *Parse AI Response*. Un errore ferma l'esecuzione con
*Stop and Error*: collega un Error Workflow per le notifiche."""


def code(name: str, filename: str, replacements: dict | None = None) -> dict:
    js = (SRC / filename).read_text(encoding="utf-8")
    for key, value in (replacements or {}).items():
        js = js.replace(key, value)
    leftover = re.findall(r"__[A-Z_]+__", js)
    assert not leftover, f"{filename}: segnaposto non sostituiti {leftover}"
    return {"name": name, "type": "n8n-nodes-base.code", "typeVersion": 2, "parameters": {"jsCode": js}}


def if_true(name: str, expression: str) -> dict:
    return {
        "name": name, "type": "n8n-nodes-base.if", "typeVersion": 2.2,
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{
                    "id": str(uuid.uuid5(uuid.NAMESPACE_URL, name)), "leftValue": expression, "rightValue": True,
                    "operator": {"type": "boolean", "operation": "true", "singleValue": True},
                }],
                "combinator": "and",
            },
            "looseTypeValidation": True, "options": {},
        },
    }


def stop(name: str, message: str) -> dict:
    return {"name": name, "type": "n8n-nodes-base.stopAndError", "typeVersion": 1,
            "parameters": {"errorMessage": message}}


def mailjet(name: str, **params) -> dict:
    return {"name": name, "type": "n8n-nodes-base.mailjet", "typeVersion": 1,
            "parameters": {"fromEmail": "digest@example.com", "toEmail": "security@example.com", **params,
                           "additionalFields": {}},
            "credentials": {"mailjetEmailApi": REPLACE_ME}, "retryOnFail": True}


def build(mode: str) -> dict:
    m = MODES[mode]
    trigger_name, cron = m["trigger"]
    cfg = "$('Config').first().json"
    nodes = [
        {"name": trigger_name, "type": "n8n-nodes-base.scheduleTrigger", "typeVersion": 1.2,
         "parameters": {"rule": {"interval": [{"field": "cronExpression", "expression": cron}]}}},
        {"name": "Esegui ora", "type": "n8n-nodes-base.manualTrigger", "typeVersion": 1, "parameters": {}},
        code("Config", "config.js", m["config"]),
        code("Split Feeds", "split_feeds.js"),
        {"name": "Fetch RSS Feed", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
         "parameters": {
             "url": "={{ $json.url }}", "sendHeaders": True,
             "headerParameters": {"parameters": [
                 {"name": "User-Agent", "value": "Mozilla/5.0 (compatible; n8n-cyber-digest/1.1)"},
                 {"name": "Accept", "value": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8"},
             ]},
             "options": {"response": {"response": {"responseFormat": "text"}}, "timeout": 20000},
         },
         "retryOnFail": True, "maxTries": 2, "waitBetweenTries": 3000, "onError": "continueRegularOutput"},
        code("Parse RSS Feeds", "parse_rss_feeds.js"),
        {"name": "Aggregate All Articles", "type": "n8n-nodes-base.aggregate", "typeVersion": 1,
         "parameters": {"aggregate": "aggregateAllItemData", "destinationFieldName": "all_articles", "options": {}}},
        code("Select Articles", "select_articles.js"),
        if_true("Nessun articolo?", "={{ $json._empty === true }}"),
        mailjet("Send Empty Email",
                subject=f"={{{{ {cfg}.subjectPrefix + ' ' + $json.periodLabel + ($json.allFailed ? ' - ERRORE: nessuna fonte raggiungibile' : ' - nessuna novità') }}}}",
                text="=Nessun nuovo articolo nel periodo.{{ $json.failedFeeds.length ? '\\nFonti non raggiungibili: ' + $json.failedFeeds.join(', ') : '' }}"),
        if_true("Tutte le fonti KO?", "={{ $('Select Articles').first().json.allFailed === true }}"),
        stop("Errore: nessuna fonte", "Nessuna fonte raggiungibile"),
        code("Build Prompt", "build_prompt.js"),
        {"name": "Call LLM", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
         "parameters": {
             "method": "POST",
             "url": f"={{{{ {cfg}.llm.baseUrl.replace(/\\/+$/, '') + '/chat/completions' }}}}",
             "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
             "sendBody": True, "specifyBody": "json", "jsonBody": "={{ JSON.stringify($json.requestBody) }}",
             "options": {"timeout": f"={{{{ {cfg}.llm.timeoutSeconds * 1000 }}}}"},
         },
         "credentials": {"httpHeaderAuth": REPLACE_ME},
         # errori di rete e HTTP: 3 tentativi; poi l'errore prosegue e diventa l'email di errore
         "retryOnFail": True, "maxTries": 3, "waitBetweenTries": 5000, "onError": "continueRegularOutput"},
        code("Parse AI Response", "parse_ai_response.js"),
        code("Enrich CVEs with NVD", "enrich_cves_nvd.js"),
        code("Build Email HTML", "build_email_html.js"),
        mailjet("Send Digest Email", subject="={{ $json.subject }}", html="={{ $json.html }}"),
        if_true("Digest non generato?", "={{ $('Build Email HTML').first().json.parse_error === true }}"),
        stop("Errore: digest non generato", "Digest AI non generato: inviata l'email di errore, verificare manualmente"),
        code("Mark Seen URLs", "mark_seen_urls.js"),
    ]

    chain = [trigger_name, "Config", "Split Feeds", "Fetch RSS Feed", "Parse RSS Feeds",
             "Aggregate All Articles", "Select Articles", "Nessun articolo?"]
    connections: dict[str, dict] = {}

    def link(src: str, dst: str, output: int = 0) -> None:
        outs = connections.setdefault(src, {"main": []})["main"]
        while len(outs) <= output:
            outs.append([])
        outs[output].append({"node": dst, "type": "main", "index": 0})

    for a, b in zip(chain, chain[1:]):
        link(a, b)
    link("Esegui ora", "Config")  # avvio manuale, anche da CLI: n8n execute --id <id>
    link("Nessun articolo?", "Send Empty Email", 0)
    link("Nessun articolo?", "Build Prompt", 1)
    link("Send Empty Email", "Tutte le fonti KO?")
    link("Tutte le fonti KO?", "Errore: nessuna fonte", 0)
    for a, b in zip(["Build Prompt", "Call LLM", "Parse AI Response", "Enrich CVEs with NVD",
                     "Build Email HTML", "Send Digest Email"],
                    ["Call LLM", "Parse AI Response", "Enrich CVEs with NVD", "Build Email HTML",
                     "Send Digest Email", "Digest non generato?"]):
        link(a, b)
    link("Digest non generato?", "Errore: digest non generato", 0)
    link("Digest non generato?", "Mark Seen URLs", 1)

    # posizioni: riga principale, ramo "nessun articolo" sotto
    positions = {name: (i * 220, 300) for i, name in enumerate(chain)}
    x = positions["Nessun articolo?"][0] + 220
    for i, name in enumerate(["Build Prompt", "Call LLM", "Parse AI Response", "Enrich CVEs with NVD",
                              "Build Email HTML", "Send Digest Email", "Digest non generato?"]):
        positions[name] = (x + i * 220, 200)
    positions["Errore: digest non generato"] = (x + 7 * 220, 100)
    positions["Mark Seen URLs"] = (x + 7 * 220, 300)
    positions["Send Empty Email"] = (x, 460)
    positions["Tutte le fonti KO?"] = (x + 220, 460)
    positions["Errore: nessuna fonte"] = (x + 440, 460)
    positions["Esegui ora"] = (0, 460)
    for node in nodes:
        node["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cyber-digest/{mode}/{node['name']}"))
        node["position"] = list(positions[node["name"]])
    nodes.append({
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"cyber-digest/{mode}/note")),
        "name": "Istruzioni", "type": "n8n-nodes-base.stickyNote", "typeVersion": 1, "position": [0, -120],
        "parameters": {"content": STICKY.format(mode=mode), "height": 340, "width": 460},
    })
    return {"name": m["name"], "nodes": nodes, "pinData": {}, "connections": connections, "active": False,
            "settings": {"executionOrder": "v1", "timezone": "Europe/Rome"}, "tags": []}


if __name__ == "__main__":
    for mode in MODES:
        out = HERE / f"cyber_digest_{mode}.json"
        out.write_text(json.dumps(build(mode), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"scritto {out}")
