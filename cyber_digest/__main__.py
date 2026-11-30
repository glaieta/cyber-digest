"""Uso:
    python -m cyber_digest daily  [--config config.yaml] [--dry-run] [--output digest.html]
    python -m cyber_digest weekly [--config config.yaml] [--dry-run] [--output digest.html]

Codici di uscita: 0 = ok, 1 = errore (digest AI non generato, nessun feed raggiungibile,
invio fallito). Così cron, Dagu o la CI possono segnalare il fallimento.
"""

from __future__ import annotations

import argparse
import html as html_lib
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__, feeds, llm, notify, nvd, prompts, render, selection, verify
from .config import ConfigError, load_config
from .state import SeenStore

log = logging.getLogger("cyber_digest")

MODE_LABEL = {"daily": "giornaliero", "weekly": "settimanale"}


def _period_label(mode: str, now: datetime, tz: str) -> str:
    local = now.astimezone(ZoneInfo(tz))
    if mode == "weekly":
        start = local - timedelta(days=7)
        return f"{start:%d/%m/%Y} - {local:%d/%m/%Y}"
    return local.strftime("%d/%m/%Y")


def _plain_text(digest: dict | None, error: str | None, articles, period: str) -> str:
    if error:
        lines = [f"Digest AI non generato: {error}", "", "Articoli raccolti:"]
        lines += [f"- [{a.source}] {a.title} {a.link}" for a in articles[:80]]
        return "\n".join(lines)
    lines = [f"Digest {period}", ""]
    for s in digest["production_status"]:
        if s["status"] != "safe":
            mark = "A RISCHIO" if s["status"] == "at_risk" else "DA VERIFICARE"
            lines.append(f"[{mark}] {s['product']}: {s['note']} {' '.join(s['cve_ids'])}")
    lines.append("")
    for n in digest["top_news"]:
        lines.append(f"- {n.get('title')} ({n.get('url')})")
    return "\n".join(lines)


def run(mode: str, cfg: dict, dry_run: bool, output: Path | None, use_nvd: bool) -> int:
    mode_cfg = cfg[mode]
    tz = cfg["timezone"]
    now = datetime.now(timezone.utc)
    period = _period_label(mode, now, tz)
    name = cfg.get("report_name") or "Cyber Digest"
    title = f"{name} {MODE_LABEL[mode]}"
    prefix = cfg["email"]["subject_prefix"]

    # 1. Feed
    fetched = feeds.fetch_feeds(cfg["feeds"], cfg["http"], mode_cfg["summary_chars"])
    all_failed = len(fetched.failed_sources) == fetched.total_sources

    # 2. Selezione (+ deduplica per il daily)
    seen = SeenStore(cfg["state_file"], mode_cfg.get("dedup_days", 7)) if mode_cfg.get("dedup") else None
    articles = selection.select_articles(fetched.articles, mode_cfg, now, tz, seen)
    log.info("Articoli selezionati: %d (scaricati %d)", len(articles), len(fetched.articles))

    common = {
        "mode": mode, "title": title, "period_label": period, "articles": articles,
        "failed_sources": fetched.failed_sources, "total_sources": fetched.total_sources,
        "model": cfg["llm"]["model"], "sources": [f["source"] for f in cfg["feeds"]],
        "generated_at": now.astimezone(ZoneInfo(tz)).strftime("%d/%m/%Y %H:%M"),
    }

    # 3. Nessun articolo
    if not articles:
        subject = (f"{prefix} {period} - ERRORE: nessuna fonte raggiungibile" if all_failed
                   else f"{prefix} {period} - nessuna novità")
        text = "Nessun nuovo articolo nel periodo." + (
            f"\nFonti non raggiungibili: {', '.join(fetched.failed_sources)}" if fetched.failed_sources else "")
        if cfg["email"]["send_when_empty"] or all_failed:
            _deliver(cfg, subject, "<p>" + html_lib.escape(text).replace("\n", "<br>") + "</p>", text, dry_run, output)
        if all_failed:
            _ntfy(cfg, "error", f"{title}: nessuna fonte raggiungibile", text, dry_run)
        return 1 if all_failed else 0

    # 4. LLM
    prompt = prompts.build_prompt(mode, selection.articles_as_text(articles), len(articles),
                                  cfg["watchlist"], mode_cfg, period)
    log.info("Prompt: %d caratteri", len(prompt))
    digest, error, error_raw, nvd_stats = None, None, "", None
    try:
        digest = llm.generate_json(prompt, cfg["llm"])
    except llm.LLMError as exc:
        error, error_raw = str(exc), (exc.raw or "")[-800:]
        log.error("Digest AI non generato: %s", error)

    # 5. Controlli deterministici e NVD
    if digest is not None:
        digest = verify.postprocess(digest, articles, cfg["watchlist"])
        if use_nvd and cfg["nvd"]["enabled"] and digest["cves"]:
            nvd_stats = nvd.enrich(digest["cves"], cfg["nvd"], cfg["http"]["user_agent"])
        digest["cves"] = verify.sort_cves(digest["cves"])

    # 6. Email
    if error:
        subject = f"{prefix} {period} - ERRORE generazione digest AI (verificare manualmente)"
    elif digest["alerts_count"]:
        n = digest["alerts_count"]
        subject = f"{prefix} {period} - ATTENZIONE: {n} {'prodotto' if n == 1 else 'prodotti'} a rischio"
    elif digest["check_count"]:
        n = digest["check_count"]
        subject = f"{prefix} {period} - {n} {'segnalazione' if n == 1 else 'segnalazioni'} da verificare"
    else:
        subject = f"{prefix} {period} - produzione OK"
    html = render.render_html(subject=subject, digest=digest or {}, error=error, error_raw=error_raw,
                              nvd_stats=nvd_stats, **common)
    try:
        _deliver(cfg, subject, html, _plain_text(digest, error, articles, period), dry_run, output)
    except Exception as exc:
        log.error("Invio email fallito: %s", exc)
        _ntfy(cfg, "error", f"{title}: invio email fallito", str(exc), dry_run)
        return 1  # notizie non marcate come viste: verranno riproposte

    # 7. Stato e notifiche
    if error:
        _ntfy(cfg, "error", f"{title}: digest AI non generato", error, dry_run)
        return 1
    if seen is not None and not dry_run:
        seen.mark([a.link for a in articles])
        seen.save()
    if digest["alerts_count"]:
        at_risk = [s["product"] for s in digest["production_status"] if s["status"] == "at_risk"]
        _ntfy(cfg, "alerts", subject, "Prodotti a rischio: " + ", ".join(at_risk), dry_run)
    log.info("Fatto: %d a rischio, %d da verificare", digest["alerts_count"], digest["check_count"])
    return 0


def _deliver(cfg: dict, subject: str, html: str, text: str, dry_run: bool, output: Path | None) -> None:
    if output:
        output.write_text(html, encoding="utf-8")
        log.info("HTML salvato in %s", output)
    if dry_run:
        log.info("[dry-run] email non inviata: %s", subject)
        return
    notify.send_email(cfg["email"], subject, html, text)


def _ntfy(cfg: dict, kind: str, title: str, message: str, dry_run: bool) -> None:
    ntfy_cfg = cfg["ntfy"]
    if not ntfy_cfg["enabled"] or dry_run:
        return
    if kind == "error" and ntfy_cfg["on_error"]:
        notify.send_ntfy(ntfy_cfg, title, message, priority="high", tags="rotating_light")
    elif kind == "alerts" and ntfy_cfg["on_alerts"]:
        notify.send_ntfy(ntfy_cfg, title, message, priority="high", tags="warning")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cyber_digest", description="Digest di notizie di sicurezza e CVE con LLM")
    parser.add_argument("mode", choices=["daily", "weekly"])
    parser.add_argument("--config", default=os.environ.get("CYBER_DIGEST_CONFIG", "config.yaml"),
                        help="file di configurazione (default: $CYBER_DIGEST_CONFIG o config.yaml)")
    parser.add_argument("--dry-run", action="store_true", help="non invia email/ntfy e non aggiorna lo stato")
    parser.add_argument("--output", type=Path, help="salva l'HTML del digest in questo file")
    parser.add_argument("--no-nvd", action="store_true", help="salta l'arricchimento NVD")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--version", action="version", version=f"cyber-digest {__version__}")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        log.error("%s", exc)
        return 2
    return run(args.mode, cfg, args.dry_run, args.output, not args.no_nvd)


if __name__ == "__main__":
    sys.exit(main())
