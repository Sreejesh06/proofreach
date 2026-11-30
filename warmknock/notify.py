"""Optional Telegram and Discord webhook notifications for run summaries and reply briefs."""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from warmknock.config import Settings
from warmknock.pipeline import Result
from warmknock.utils import display_name

log = logging.getLogger(__name__)

TELEGRAM_URL = "https://api.telegram.org/bot{token}/sendMessage"
TELEGRAM_LIMIT = 4096
DISCORD_LIMIT = 2000
_TRUNCATION_SUFFIX = "\n(truncated to fit message limit)"


def _utf16_units(text: str) -> int:
    """Count UTF-16 code units as enforced by Telegram and Discord message limits."""
    return len(text.encode("utf-16-le")) // 2


def _truncate_utf16(text: str, max_units: int) -> str:
    """Trim `text` on a line boundary within `max_units` UTF-16 code units without splitting characters."""
    if _utf16_units(text) <= max_units:
        return text
    allowed = max_units - _utf16_units(_TRUNCATION_SUFFIX)
    consumed = 0
    cutoff_idx = 0
    for idx, ch in enumerate(text):
        ch_units = _utf16_units(ch)
        if consumed + ch_units > allowed:
            cutoff_idx = idx
            break
        consumed += ch_units
    else:
        cutoff_idx = len(text)
    prefix = text[:cutoff_idx]
    if "\n" in prefix:
        prefix = prefix.rsplit("\n", 1)[0]
    return prefix + _TRUNCATION_SUFFIX


def _short_company(result: Result) -> str:
    return display_name(result.company) if result.company else result.domain


def build_summary(results: list[Result], alert_count: int = 0) -> str:
    """Build a single-line run summary such as 'warmknock: 2 new drafts: Northstar, Kestrel · 1 skipped'."""
    drafted_names = [_short_company(r) for r in results if r.outcome == "drafted"]
    skipped_count = sum(1 for r in results if r.outcome == "skipped")
    error_count = sum(1 for r in results if r.outcome == "error")

    if drafted_names:
        plural = "s" if len(drafted_names) != 1 else ""
        lead = f"{len(drafted_names)} new draft{plural}: {', '.join(drafted_names)}"
    else:
        lead = "no new drafts"

    segments = [lead, f"{skipped_count} skipped"]
    if alert_count:
        segments.append(f"{alert_count} new from job alerts")
    if error_count:
        plural_err = "s" if error_count != 1 else ""
        segments.append(f"{error_count} error{plural_err}")

    return "warmknock: " + " · ".join(segments)


def configured(settings: Settings) -> bool:
    """Return True when either Telegram or Discord webhook credentials are present."""
    has_telegram = bool(settings.telegram_bot_token and settings.telegram_chat_id)
    has_discord = bool(settings.discord_webhook_url)
    return has_telegram or has_discord


def _deliver_webhook(client: httpx.Client, channel_name: str, endpoint: str, body: dict) -> bool:
    try:
        response = client.post(endpoint, json=body)
        response.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        # Redact exception message to avoid logging bot tokens or webhook secrets embedded in URLs.
        reason = (
            f"HTTP {exc.response.status_code}"
            if isinstance(exc, httpx.HTTPStatusError)
            else type(exc).__name__
        )
        log.warning("%s notification failed (%s)", channel_name, reason)
        return False


def send_summary(
    text: str,
    settings: Settings,
    client: Optional[httpx.Client] = None,
) -> list[str]:
    """Send `text` to configured Telegram and/or Discord channels and return names of channels that succeeded."""
    dispatches: list[tuple[str, str, dict]] = []
    if settings.telegram_bot_token and settings.telegram_chat_id:
        dispatches.append(
            (
                "Telegram",
                TELEGRAM_URL.format(token=settings.telegram_bot_token),
                {"chat_id": settings.telegram_chat_id, "text": _truncate_utf16(text, TELEGRAM_LIMIT)},
            )
        )
    if settings.discord_webhook_url:
        dispatches.append(
            (
                "Discord",
                settings.discord_webhook_url,
                {"content": _truncate_utf16(text, DISCORD_LIMIT)},
            )
        )
    if not dispatches:
        return []

    managed_client = client is None
    http = client or httpx.Client(timeout=settings.http_timeout)
    try:
        return [
            channel
            for channel, url, payload in dispatches
            if _deliver_webhook(http, channel, url, payload)
        ]
    finally:
        if managed_client:
            http.close()
