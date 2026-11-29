"""Invio email (SMTP) e notifiche push (ntfy)."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

import requests

from .config import secret

log = logging.getLogger(__name__)


def send_email(email_cfg: dict, subject: str, html: str, text: str) -> None:
    """Configurazione SMTP da variabili d'ambiente: SMTP_HOST, SMTP_PORT, SMTP_USER,
    SMTP_PASSWORD, SMTP_SECURITY (starttls | ssl | none)."""
    host = secret("SMTP_HOST", required=True)
    port = int(secret("SMTP_PORT") or 587)
    security = (secret("SMTP_SECURITY") or "starttls").lower()
    user, password = secret("SMTP_USER"), secret("SMTP_PASSWORD")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = email_cfg["from"]
    recipients = email_cfg["to"] if isinstance(email_cfg["to"], list) else [email_cfg["to"]]
    msg["To"] = ", ".join(recipients)
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    if security == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=60, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=60)
    with server:
        if security == "starttls":
            server.starttls(context=context)
        if user and password:
            server.login(user, password)
        server.send_message(msg)
    log.info("Email inviata a %s", ", ".join(recipients))


def send_ntfy(ntfy_cfg: dict, title: str, message: str, priority: str = "default", tags: str = "") -> None:
    url = secret(ntfy_cfg.get("url_env"))
    if not url:
        log.warning("ntfy abilitato ma %s non impostata", ntfy_cfg.get("url_env"))
        return
    # titolo e priorità come parametri URL: gestiscono bene i caratteri non ASCII
    params = {"title": title, "priority": priority}
    if tags:
        params["tags"] = tags
    headers = {}
    token = secret(ntfy_cfg.get("token_env"))
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        requests.post(url, params=params, data=message.encode("utf-8"), headers=headers, timeout=15).raise_for_status()
    except requests.RequestException as exc:
        log.warning("Invio ntfy fallito: %s", exc)
