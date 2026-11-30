"""Zero-CASA 1-click Gmail Web Compose URL builder, recipient timezone send-window advisor, and .edu safety."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

from warmknock.profile import is_academic_email

GMAIL_COMPOSE_BASE = "https://mail.google.com/mail/"
MAX_SAFE_COMPOSE_URL_LEN = 7500
IST_ZONE = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class SendWindowAdvice:
    recipient_tz: str
    recipient_city_label: str
    recommended_local_iso: str
    recommended_recipient_str: str
    recommended_ist_str: str
    is_prime_now: bool
    summary: str


def build_gmail_compose_url(
    to: str,
    subject: str,
    body: str,
    *,
    cc: str = "",
    bcc: str = "",
) -> str:
    """Build a 1-click Zero-CASA Gmail Web Compose URL (`mail.google.com/mail/?view=cm&fs=1...`).

    Uses `urllib.parse.quote(val, safe="")` exclusively (`%20` for spaces, `%2B` for `+`, `%26` for `&`,
    `%23` for `#`, `%0A` for `\\n`), never `quote_plus`, so literal `+` signs and spaces never corrupt.
    """
    normalized_body = body.replace("\r\n", "\n")
    pairs: list[tuple[str, str]] = [
        ("view", "cm"),
        ("fs", "1"),
        ("to", to.strip()),
        ("su", subject.strip()),
    ]
    if cc.strip():
        pairs.append(("cc", cc.strip()))
    if bcc.strip():
        pairs.append(("bcc", bcc.strip()))
    pairs.append(("body", normalized_body))

    def _encode_pair(k: str, v: str) -> str:
        return f"{quote(k, safe='')}={quote(v, safe='')}"

    query = "&".join(_encode_pair(k, v) for k, v in pairs)
    full_url = f"{GMAIL_COMPOSE_BASE}?{query}"
    if len(full_url) <= MAX_SAFE_COMPOSE_URL_LEN:
        return full_url

    # Gracefully trim body if an unusually long draft approaches browser URL limits
    budget = max(200, MAX_SAFE_COMPOSE_URL_LEN - (len(full_url) - len(quote(normalized_body, safe=""))) - 64)
    trimmed = normalized_body
    while trimmed and len(quote(trimmed, safe="")) > budget:
        trimmed = trimmed[: max(0, len(trimmed) - 80)].rsplit(" ", 1)[0] + "\n[truncated - paste full draft]"
        if len(trimmed) < 120:
            break
    pairs[-1] = ("body", trimmed)
    return f"{GMAIL_COMPOSE_BASE}?" + "&".join(_encode_pair(k, v) for k, v in pairs)


def _infer_recipient_timezone(regions_or_location: str = "", domain: str = "") -> tuple[str, str]:
    hint = f"{regions_or_location} {domain}".lower()
    dom = domain.lower().strip()
    if any(k in hint for k in ("india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune", "chennai")) or dom.endswith((".in", ".co.in", ".ac.in")):
        return "Asia/Kolkata", "India"
    if any(k in hint for k in ("london", "united kingdom", "uk", "edinburgh", "manchester")) or dom.endswith((".uk", ".co.uk", ".ac.uk")):
        return "Europe/London", "London"
    if any(k in hint for k in ("berlin", "germany", "paris", "france", "amsterdam", "netherlands", "zurich", "lisbon", "madrid", "stockholm", "europe", "eu")) or dom.endswith((".de", ".fr", ".nl", ".eu", ".ch", ".es", ".se")):
        return "Europe/Berlin", "Central Europe"
    if any(k in hint for k in ("singapore", "apac")) or dom.endswith(".sg"):
        return "Asia/Singapore", "Singapore"
    if any(k in hint for k in ("tokyo", "japan")) or dom.endswith(".jp"):
        return "Asia/Tokyo", "Tokyo"
    if any(k in hint for k in ("sydney", "melbourne", "australia")) or dom.endswith((".au", ".com.au")):
        return "Australia/Sydney", "Sydney"
    if any(k in hint for k in ("new york", "nyc", "boston", "toronto", "atlanta", "miami", "chicago", "east coast", "est", "edt")):
        return "America/New_York", "New York"
    return "America/Los_Angeles", "San Francisco"


def _fmt_clock(dt: datetime) -> str:
    hour12 = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    tz_abbr = dt.tzname() or "Local"
    return f"{dt:%a} {hour12}:{dt.minute:02d} {ampm} {tz_abbr}"


def recommend_send_window(
    regions_or_location: str = "",
    domain: str = "",
    *,
    now_utc: Optional[datetime] = None,
) -> SendWindowAdvice:
    """Compute the optimal founder inbox window (Tue–Thu 8:45 AM recipient local time) and IST/local conversion."""
    ref_utc = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    tz_name, city_label = _infer_recipient_timezone(regions_or_location, domain)
    recip_zone = ZoneInfo(tz_name)
    recip_now = ref_utc.astimezone(recip_zone)

    # Check if recipient is currently in a prime weekday window (Mon–Fri 08:00–10:30 or Tue–Thu 16:00–17:30)
    is_prime = (
        recip_now.weekday() < 5
        and (
            (8 <= recip_now.hour < 10 or (recip_now.hour == 10 and recip_now.minute <= 30))
            or (recip_now.weekday() in (1, 2, 3) and (recip_now.hour == 16 or (recip_now.hour == 17 and recip_now.minute <= 30)))
        )
    )

    # Pick next Tue (1), Wed (2), or Thu (3) at 08:45 recipient local time (or 16:30 today if Tue–Thu morning passed)
    candidate: Optional[datetime] = None
    for day_offset in range(0, 8):
        day_dt = recip_now + timedelta(days=day_offset)
        if day_dt.weekday() not in (1, 2, 3):
            continue
        morning = day_dt.replace(hour=8, minute=45, second=0, microsecond=0)
        if morning > recip_now:
            candidate = morning
            break
        if day_offset == 0:
            afternoon = day_dt.replace(hour=16, minute=30, second=0, microsecond=0)
            if afternoon > recip_now:
                candidate = afternoon
                break

    if candidate is None:
        candidate = (recip_now + timedelta(days=1)).replace(hour=8, minute=45, second=0, microsecond=0)

    cand_ist = candidate.astimezone(IST_ZONE)
    try:
        local_tz = datetime.now().astimezone().tzinfo or IST_ZONE
    except Exception:
        local_tz = IST_ZONE
    cand_local = candidate.astimezone(local_tz)

    recip_str = _fmt_clock(candidate)
    ist_str = _fmt_clock(cand_ist)

    if is_prime:
        now_str = _fmt_clock(recip_now)
        summary = f"Prime inbox window now ({now_str} in {city_label}) — great time to send!"
    else:
        summary = f"Best send window: {recip_str} ({city_label}) / {ist_str}"

    return SendWindowAdvice(
        recipient_tz=tz_name,
        recipient_city_label=city_label,
        recommended_local_iso=cand_local.isoformat(timespec="minutes"),
        recommended_recipient_str=recip_str,
        recommended_ist_str=ist_str,
        is_prime_now=is_prime,
        summary=summary,
    )


def academic_email_advisory(email: str) -> str:
    """Return a non-blocking university SMTP safety warning if `email` is `.edu`/`.ac.in`/`.ac.uk`, else `""`."""
    if not is_academic_email(email):
        return ""
    return (
        f"Academic address detected ({email.strip()}): university Workspace servers throttle cold outreach strictly. "
        "Recommended pace: <=5 tailored plain-text emails/day (attach PDF on reply), or send from a personal Gmail "
        "citing your university address in the signature."
    )
