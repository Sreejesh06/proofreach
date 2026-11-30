"""Streak CRM integration for WarmKnock: CSV pipeline export, MCP payloads, and REST API v1 sync.

Streak CRM Integration Modes
============================
1. **Streak Official Remote MCP Server (`https://api.streak.com/mcp`):**
   Configured in `~/.gemini/config/mcp_config.json`:
   ```json
   {
     "mcpServers": {
       "streak": {
         "url": "https://api.streak.com/mcp"
       }
     }
   }
   ```
   **2-Click OAuth Activation in Antigravity:**
     1) Open Antigravity -> **MCP Servers** panel -> locate `streak` (`https://api.streak.com/mcp`).
     2) Click **Sign in / Connect** and approve Google + Streak OAuth in your browser.
   **Example Streak MCP Prompts in Antigravity:**
     - "List my Streak pipelines and create an 'Internship Outreach' pipeline with stages Drafted, Scheduled, Sent, Replied, Interview, Offer, LinkedIn Only."
     - "Create or update Streak boxes for my 8 sent startups (Superset, myDataValue, Goodfin, Infer, Lab0, AetherGrid, Kaida, AssumeAI) with their Proposal Doc links."
     - "Show all Streak boxes in stage Sent awaiting reply for 5+ days."

2. **Instant 58-Box Streak CSV Import (`export_streak_csv`):**
   Generates a Streak-formatted CSV with Boxes, Stages, Contacts (`Given Name`, `Family Name`,
   `Email`), and custom fields (`Internship Track`, `Proposal Doc URL`, `Email Subject`, `Notes`)
   for Gmail -> Streak -> *Import Boxes from CSV*.

3. **Direct Streak REST API v1 Sync (`StreakClient` / `sync_to_streak`):**
   When `STREAK_API_KEY` is set in `.env`, syncs pipelines, custom fields, stages, and boxes
   directly via `https://www.streak.com/api/v1`.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

import httpx

from warmknock.sheets_tracker import TrackerRecord, load_tracker_records, read_env_var

STREAK_API_BASE = "https://www.streak.com/api/v1"
STREAK_MCP_URL = "https://api.streak.com/mcp"
DEFAULT_PIPELINE_NAME = "Startup Internship Outreach"

STREAK_STAGE_MAP: dict[str, str] = {
    "drafted": "Drafted",
    "scheduled": "Scheduled",
    "sent": "Sent",
    "replied": "Replied",
    "interview": "Interview",
    "offer": "Offer",
    "bounced": "Bounced",
    "linkedin_only": "LinkedIn Only",
}

STREAK_PIPELINE_STAGES: tuple[str, ...] = (
    "Drafted",
    "Scheduled",
    "Sent",
    "Replied",
    "Interview",
    "Offer",
    "Bounced",
    "LinkedIn Only",
)

STREAK_CSV_COLUMNS: tuple[str, ...] = (
    "Box Name",
    "Stage",
    "Company",
    "Domain",
    "Website",
    "Contact Given Name",
    "Contact Family Name",
    "Contact Email",
    "Internship Track",
    "Gmail Status",
    "Sent Date (IST)",
    "Reply Status",
    "Follow-Up Due",
    "Proposal Doc URL",
    "Email Subject",
    "Notes",
)

STREAK_CUSTOM_FIELDS: tuple[tuple[str, str], ...] = (
    ("Domain", "TEXT_INPUT"),
    ("Website", "TEXT_INPUT"),
    ("Internship Track", "TEXT_INPUT"),
    ("Gmail Status", "TEXT_INPUT"),
    ("Sent Date (IST)", "TEXT_INPUT"),
    ("Reply Status", "TEXT_INPUT"),
    ("Proposal Doc", "TEXT_INPUT"),
    ("Email Subject", "TEXT_INPUT"),
)


class StreakSyncError(RuntimeError):
    """Raised when a Streak REST API v1 request fails."""


def split_contact_name(founder: str) -> tuple[str, str]:
    """Split founder full name into `(given_name, family_name)` for Streak Contacts."""
    cleaned = (founder or "").strip()
    if not cleaned or cleaned in ("-", "Founding Team", "Engineering / Founding Team"):
        return ("Founding", "Team")
    parts = cleaned.split()
    if len(parts) == 1:
        return (parts[0], "")
    return (parts[0], " ".join(parts[1:]))


def compute_followup_due(rec: TrackerRecord, days: int = 5) -> str:
    """Compute `+5 days` ISO follow-up date for sent emails awaiting reply."""
    if rec.stage != "sent" or rec.reply_status != "awaiting_reply":
        return "-"
    date_part = (rec.sent_date_ist or "").strip()[:10]
    try:
        dt = datetime.strptime(date_part, "%Y-%m-%d")
        return (dt + timedelta(days=days)).strftime("%Y-%m-%d")
    except ValueError:
        return "-"


def streak_stage_for(stage: str) -> str:
    return STREAK_STAGE_MAP.get((stage or "").strip().lower(), "Drafted")


def build_streak_csv_row(rec: TrackerRecord) -> dict[str, str]:
    given, family = split_contact_name(rec.founder)
    contact_email = "" if rec.email.startswith("-") else rec.email
    return {
        "Box Name": rec.company,
        "Stage": streak_stage_for(rec.stage),
        "Company": rec.company,
        "Domain": rec.domain,
        "Website": rec.url,
        "Contact Given Name": given,
        "Contact Family Name": family,
        "Contact Email": contact_email,
        "Internship Track": rec.role_track,
        "Gmail Status": rec.gmail_status,
        "Sent Date (IST)": rec.sent_date_ist,
        "Reply Status": rec.reply_status,
        "Follow-Up Due": compute_followup_due(rec),
        "Proposal Doc URL": rec.gdoc_url or "",
        "Email Subject": rec.subject if rec.subject != "-" else "",
        "Notes": rec.wedge_notes,
    }


def export_streak_csv(records: Sequence[TrackerRecord], output_path: Path) -> Path:
    """Export all tracked companies as a Streak CRM pipeline CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(STREAK_CSV_COLUMNS))
        writer.writeheader()
        for rec in records:
            writer.writerow(build_streak_csv_row(rec))
    return output_path


def build_streak_mcp_payloads(
    records: Sequence[TrackerRecord],
    pipeline_name: str = DEFAULT_PIPELINE_NAME,
) -> dict[str, Any]:
    """Build structured Streak MCP / API payloads for `Pipeline`, `Stages`, `Boxes`, and `Contacts`."""
    boxes: list[dict[str, Any]] = []
    for rec in records:
        given, family = split_contact_name(rec.founder)
        contact_email = "" if rec.email.startswith("-") else rec.email
        contact: Optional[dict[str, Any]] = None
        if contact_email or given != "Founding":
            contact = {
                "givenName": given,
                "familyName": family,
                "emailAddresses": [contact_email] if contact_email else [],
                "title": "Founder",
            }
        boxes.append({
            "name": rec.company,
            "stage": streak_stage_for(rec.stage),
            "notes": rec.wedge_notes,
            "domain": rec.domain,
            "contacts": [contact] if contact else [],
            "fields": {
                "Domain": rec.domain,
                "Website": rec.url,
                "Internship Track": rec.role_track,
                "Gmail Status": rec.gmail_status,
                "Sent Date (IST)": rec.sent_date_ist,
                "Reply Status": rec.reply_status,
                "Proposal Doc": rec.gdoc_url,
                "Email Subject": rec.subject if rec.subject != "-" else "",
            },
        })

    return {
        "mcp_server": STREAK_MCP_URL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pipeline": {
            "name": pipeline_name,
            "description": "WarmKnock Startup Internship Outreach & Founder Follow-Up CRM",
            "stages": list(STREAK_PIPELINE_STAGES),
            "custom_fields": [{"name": n, "type": t} for n, t in STREAK_CUSTOM_FIELDS],
        },
        "oauth_instructions": [
            "Open Antigravity -> MCP Servers -> click 'Sign in' next to streak (https://api.streak.com/mcp).",
            "Approve Streak OAuth in browser, then ask Antigravity to sync boxes or query Sent threads.",
        ],
        "boxes_count": len(boxes),
        "boxes": boxes,
    }


@dataclass(frozen=True)
class StreakSyncSummary:
    total_boxes: int
    created: int
    updated: int
    pipeline_key: str
    pipeline_name: str
    csv_path: Optional[Path] = None


class StreakClient:
    """Minimal Streak REST API v1 client (`https://www.streak.com/api/v1`)."""

    def __init__(self, api_key: str, *, timeout: float = 20.0, transport: Optional[httpx.BaseTransport] = None) -> None:
        if not api_key.strip():
            raise ValueError("STREAK_API_KEY is empty")
        self._client = httpx.Client(
            base_url=STREAK_API_BASE,
            auth=(api_key.strip(), ""),
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "StreakClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        resp = self._client.request(method, path, **kwargs)
        if resp.status_code >= 400:
            raise StreakSyncError(f"Streak API {method} {path} -> HTTP {resp.status_code}: {resp.text[:300]}")
        return resp.json() if resp.content else {}

    def list_pipelines(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/pipelines")
        return data if isinstance(data, list) else []

    def create_pipeline(self, name: str, description: str = "") -> dict[str, Any]:
        return self._request("PUT", "/pipelines", data={"name": name, "description": description})

    def create_stage(self, pipeline_key: str, stage_name: str) -> dict[str, Any]:
        return self._request("PUT", f"/pipelines/{pipeline_key}/stages", data={"name": stage_name})

    def create_field(self, pipeline_key: str, field_name: str, field_type: str = "TEXT_INPUT") -> dict[str, Any]:
        return self._request("PUT", f"/pipelines/{pipeline_key}/fields", data={"name": field_name, "type": field_type})

    def ensure_pipeline(self, name: str = DEFAULT_PIPELINE_NAME) -> tuple[str, dict[str, str], dict[str, str]]:
        """Find or create a Streak pipeline, ensuring all stages and custom fields exist.

        Returns `(pipeline_key, stage_name_to_key, field_name_to_key)`.
        """
        existing = next((p for p in self.list_pipelines() if p.get("name") == name), None)
        if existing is None:
            existing = self.create_pipeline(name, "WarmKnock Startup Internship Outreach CRM")
        pkey = str(existing["pipelineKey"])

        stages_raw = existing.get("stages") or {}
        stage_map: dict[str, str] = {}
        if isinstance(stages_raw, dict):
            for skey, sobj in stages_raw.items():
                if isinstance(sobj, dict) and sobj.get("name"):
                    stage_map[str(sobj["name"])] = str(skey)

        for required_stage in STREAK_PIPELINE_STAGES:
            if required_stage not in stage_map:
                created = self.create_stage(pkey, required_stage)
                stage_map[required_stage] = str(created["key"])

        fields_raw = existing.get("fields") or []
        field_map: dict[str, str] = {}
        for fobj in fields_raw:
            if isinstance(fobj, dict) and fobj.get("name") and fobj.get("key"):
                field_map[str(fobj["name"])] = str(fobj["key"])

        for fname, ftype in STREAK_CUSTOM_FIELDS:
            if fname not in field_map:
                created_f = self.create_field(pkey, fname, ftype)
                field_map[fname] = str(created_f["key"])

        return pkey, stage_map, field_map

    def list_boxes(self, pipeline_key: str) -> list[dict[str, Any]]:
        data = self._request("GET", f"/pipelines/{pipeline_key}/boxes")
        return data if isinstance(data, list) else []

    def create_box(self, pipeline_key: str, name: str, stage_key: str, notes: str = "") -> dict[str, Any]:
        payload: dict[str, str] = {"name": name, "stageKey": stage_key}
        if notes:
            payload["notes"] = notes
        return self._request("PUT", f"/pipelines/{pipeline_key}/boxes", data=payload)

    def update_box(self, box_key: str, stage_key: str, notes: str = "") -> dict[str, Any]:
        payload: dict[str, Any] = {"stageKey": stage_key}
        if notes:
            payload["notes"] = notes
        return self._request("POST", f"/boxes/{box_key}", json=payload)

    def set_box_field(self, box_key: str, field_key: str, value: str) -> None:
        self._request("POST", f"/boxes/{box_key}/fields/{field_key}", json={"value": value})


def sync_to_streak(
    db_path: Path,
    *,
    csv_path: Optional[Path] = None,
    json_payload_path: Optional[Path] = None,
    api_key: Optional[str] = None,
    pipeline_name: str = DEFAULT_PIPELINE_NAME,
    api_sync: bool = True,
    dry_run: bool = False,
    client: Optional[StreakClient] = None,
) -> StreakSyncSummary:
    """Export Streak CSV/MCP payloads and optionally sync boxes to Streak REST API v1."""
    records = load_tracker_records(db_path)

    written_csv: Optional[Path] = None
    if csv_path is not None and not dry_run:
        written_csv = export_streak_csv(records, csv_path)

    if json_payload_path is not None and not dry_run:
        import json
        json_payload_path.parent.mkdir(parents=True, exist_ok=True)
        json_payload_path.write_text(
            json.dumps(build_streak_mcp_payloads(records, pipeline_name=pipeline_name), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    resolved_key = (api_key if api_key is not None else read_env_var("STREAK_API_KEY")).strip()
    if dry_run or not api_sync or (not resolved_key and client is None):
        return StreakSyncSummary(
            total_boxes=len(records),
            created=0,
            updated=0,
            pipeline_key="",
            pipeline_name=pipeline_name,
            csv_path=written_csv,
        )

    owns_client = client is None
    sc = client or StreakClient(resolved_key)
    created = 0
    updated = 0
    try:
        pkey, stage_map, field_map = sc.ensure_pipeline(pipeline_name)
        existing_boxes = sc.list_boxes(pkey)
        by_name = {str(b.get("name", "")).strip().lower(): b for b in existing_boxes if b.get("boxKey")}

        for rec in records:
            stage_label = streak_stage_for(rec.stage)
            skey = stage_map[stage_label]
            match = by_name.get(rec.company.strip().lower())
            if match is None:
                box = sc.create_box(pkey, rec.company, skey, notes=rec.wedge_notes)
                bkey = str(box["boxKey"])
                created += 1
            else:
                bkey = str(match["boxKey"])
                sc.update_box(bkey, skey, notes=rec.wedge_notes)
                updated += 1

            field_values = {
                "Domain": rec.domain,
                "Website": rec.url,
                "Internship Track": rec.role_track,
                "Gmail Status": rec.gmail_status,
                "Sent Date (IST)": rec.sent_date_ist,
                "Reply Status": rec.reply_status,
                "Proposal Doc": rec.gdoc_url,
                "Email Subject": rec.subject if rec.subject != "-" else "",
            }
            for fname, fval in field_values.items():
                if fname in field_map and fval:
                    sc.set_box_field(bkey, field_map[fname], fval)
    finally:
        if owns_client:
            sc.close()

    return StreakSyncSummary(
        total_boxes=len(records),
        created=created,
        updated=updated,
        pipeline_key=pkey,
        pipeline_name=pipeline_name,
        csv_path=written_csv,
    )
