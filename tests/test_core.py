from datetime import datetime, timedelta, timezone

import pytest

from cyber_digest.feeds import Article, clean_text, parse_feed
from cyber_digest.llm import LLMError, describe_usage, extract_json
from cyber_digest.selection import select_articles
from cyber_digest.verify import mentions, postprocess

NOW = datetime(2026, 11, 24, 7, 30, tzinfo=timezone.utc)

WATCHLIST = [
    {"name": "Python", "keywords": ["python", "cpython"]},
    {"name": "Django", "keywords": ["django", "python"]},
    {"name": "MariaDB", "keywords": ["mariadb"]},
    {"name": "Google Workspace", "keywords": ["google workspace", "gmail"]},
    {"name": "Zoom Workplace", "keywords": ["zoom workplace"]},
    {"name": "Ruby on Rails", "keywords": ["rails", "ruby"]},
]

ARTICLES = [
    Article("PyHavoc (CVE-2026-114938) hits Airflow, Django", "https://x/python", "CPython flaw", "THN", NOW),
    Article("AI finds bugs in SQL engines", "https://x/sql", "PoC RCE from low-privilege accounts", "SANS", NOW),
    Article("Infocon", "https://x/sans", "Major Gmail outage this week", "SANS", NOW),
    Article("Ruby fixes CVE-2026-126714", "https://x/ruby", "session handling RCE", "THN", NOW),
    Article("Researchers zoom in on attacks", "https://x/zoom", "workplace devices targeted", "BC", NOW),
]


def test_extract_json_handles_think_fences_and_text():
    raw = '<think>ragiono {non json}</think>Ecco:\n```json\n{"a": 1}\n```'
    assert extract_json(raw) == {"a": 1}


def test_extract_json_truncated_raises():
    with pytest.raises(LLMError):
        extract_json('{"top_news": [{"title": "tronc')


def test_mentions_whole_words_only():
    assert mentions("PyHavoc in CPython", {"name": "Python", "keywords": ["cpython"]})
    assert not mentions("malicious pythonic payload", {"name": "Python", "keywords": []})
    assert not mentions("researchers zoom in on workplace attacks", {"name": "Zoom Workplace", "keywords": ["zoom workplace"]})


def test_postprocess_reproduces_real_cases():
    digest = {
        "top_news": [{"title": "PyHavoc", "url": "https://x/python", "production_impact": True,
                      "impacted_products": ["Python", "Django"]}],
        "cves": [
            {"id": "cve-2026-114938", "severity": "Alta", "production_impact": True, "impacted_products": ["Python", "Django"]},
            {"id": "CVE-2026-114938"},                       # duplicato
            {"id": "CVE-2026-999999", "severity": "Critica"},  # inventata
        ],
        "production_status": [
            {"product": "Django", "safe": False, "cve_ids": ["CVE-2026-114938"], "source_url": "https://x/python"},
            {"product": "Python", "safe": True},                                         # incoerente
            {"product": "MariaDB", "safe": False, "note": "PoC RCE motori SQL", "source_url": "https://x/sql"},
            {"product": "Google Workspace", "safe": False, "note": "Citato outage Gmail", "source_url": "https://x/sans"},
            {"product": "Zoom Workplace", "safe": False, "cve_ids": ["CVE-2026-1"], "source_url": "https://x/zoom"},
        ],
    }
    out = postprocess(digest, ARTICLES, WATCHLIST)
    st = {s["product"]: s for s in out["production_status"]}

    assert [c["id"] for c in out["cves"]] == ["CVE-2026-114938", "CVE-2026-999999"]
    assert out["cves"][0]["in_sources"] and not out["cves"][1]["in_sources"]
    assert st["Python"]["status"] == "at_risk" and st["Python"]["auto_flagged"]
    assert st["Django"]["status"] == "at_risk"
    assert st["MariaDB"]["status"] == "check"           # l'articolo non cita MariaDB
    assert st["Google Workspace"]["status"] == "check"
    assert "disservizio" in st["Google Workspace"]["check_reason"]
    assert st["Zoom Workplace"]["status"] == "check"    # "zoom in" + "workplace" separati non confermano
    assert st["Ruby on Rails"]["status"] == "safe"      # assente nella risposta -> aggiunto come safe
    assert out["alerts_count"] == 2 and out["check_count"] == 3
    assert out["production_status"][0]["status"] == "at_risk"


def test_selection_window_dedup_and_monday():
    cfg = {"window_hours": 36, "monday_window_hours": 72, "max_articles": 10, "max_undated": 1}
    arts = [
        Article("recente", "https://a/1", "", "S", NOW - timedelta(hours=10)),
        Article("sabato", "https://a/2", "", "S", NOW - timedelta(hours=50)),
        Article("vecchio", "https://a/3", "", "S", NOW - timedelta(days=5)),
        Article("dup", "https://a/1", "", "S", NOW),
        Article("senza data 1", "https://a/4", "", "S", None),
        Article("senza data 2", "https://a/5", "", "S", None),
    ]
    # 24/11/2026 è martedì: finestra di 36 ore. Il lunedì (23/11) la finestra è di 72 ore.
    monday = datetime(2026, 11, 23, 7, 30, tzinfo=timezone.utc)
    arts_mon = [Article(a.title, a.link, "", "S", a.published and a.published - timedelta(days=1)) for a in arts]
    got_mon = [a.title for a in select_articles(arts_mon, cfg, monday, "Europe/Rome")]
    assert got_mon == ["recente", "sabato", "senza data 1"]
    got_tue = [a.title for a in select_articles(arts, cfg, NOW, "Europe/Rome")]
    assert got_tue == ["recente", "senza data 1"]


def test_parse_feed_rss_with_feedburner_and_atom():
    rss = """<?xml version="1.0"?><rss version="2.0" xmlns:feedburner="http://rssnamespace.org/feedburner/ext/1.0">
    <channel><title>THN</title><feedburner:info uri="thn"/>
    <item><title><![CDATA[Critical &amp; urgent]]></title><link>https://thn/a</link>
    <description><![CDATA[<p>Big <b>bug</b></p>]]></description><pubDate>Tue, 24 Nov 2026 07:00:00 GMT</pubDate></item>
    </channel></rss>"""
    atom = """<feed xmlns="http://www.w3.org/2005/Atom"><title>X</title><entry><title>Atom news</title>
    <link rel="replies" href="https://x/r"/><link rel="alternate" href="https://x/a"/>
    <summary>sum</summary><updated>2026-11-24T07:00:00Z</updated></entry></feed>"""
    a = parse_feed(rss, "THN")[0]
    assert (a.title, a.link, a.summary) == ("Critical & urgent", "https://thn/a", "Big bug")
    assert a.published == datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc)
    b = parse_feed(atom, "X")[0]
    assert b.link == "https://x/a" and b.published is not None


def test_clean_text_truncates():
    assert clean_text("&lt;b&gt;ciao&lt;/b&gt; mondo", 100) == "ciao mondo"
    assert clean_text("parola " * 50, 20).endswith("…")


def test_nvd_enrich_parses_score_kev_and_handles_outage(monkeypatch):
    from cyber_digest import nvd

    class Resp:
        def __init__(self, payload): self.payload = payload
        def raise_for_status(self): pass
        def json(self): return self.payload

    payload = {"vulnerabilities": [{"cve": {
        "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 9.8, "vectorString": "CVSS:3.1/AV:N"}}]},
        "descriptions": [{"lang": "en", "value": "desc"}], "cisaExploitAdd": "2026-11-20"}}]}
    monkeypatch.setattr(nvd.time, "sleep", lambda s: None)
    monkeypatch.setattr(nvd.requests, "get", lambda *a, **k: Resp(payload))
    cves = [{"id": "CVE-2026-1111", "valid_id": True, "severity": "Media"}]
    assert nvd.enrich(cves, {"timeout": 5}, "ua")["ok"] == 1
    assert cves[0]["severity"] == "Critica" and cves[0]["nvd_kev"] and cves[0]["nvd_score"] == 9.8

    calls = []
    def boom(*a, **k):
        calls.append(1)
        raise nvd.requests.ConnectionError("down")
    monkeypatch.setattr(nvd.requests, "get", boom)
    many = [{"id": f"CVE-2026-{1000 + i}", "valid_id": True} for i in range(10)]
    assert nvd.enrich(many, {"timeout": 5}, "ua")["failed"] == 10
    assert len(calls) == 3  # dopo 3 errori consecutivi smette di chiamare


def test_describe_usage_with_and_without_prices():
    usage = {"input": 6000, "output": 10000, "reasoning": 7000}
    assert describe_usage(usage, {}) == "token: 6000 in ingresso, 10000 in uscita (di cui 7000 di ragionamento)"
    cfg = {"price_input_per_mtok": 0.5, "price_output_per_mtok": 3.4, "price_currency": "EUR"}
    assert describe_usage(usage, cfg).endswith("costo 0.0370 EUR")  # 0.003 + 0.034
    assert describe_usage({}, cfg) == "token non comunicati dal provider"
