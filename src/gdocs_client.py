"""Publish founder-facing company research & internship proposal docs to Google Docs + exported PDFs.

Creates formatted Google Docs via `gdocs mutate import-md --auto-fit-tables`, exports them to clean PDF
attachments via `gdocs readonly export <doc_id> --format pdf`, and stores local Markdown copies in `research/`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.config import ROOT, Settings
from src.intelligence.extractor import CompanyProfile
from src.research import CompanyResearch, LiveIntel
from src.utils import display_name

log = logging.getLogger(__name__)

DOCS_SCOPE = "https://www.googleapis.com/auth/documents"
_GDOC_URL_RE = re.compile(r"https://docs\.google\.com/document/d/([A-Za-z0-9_-]+)(?:/[^\s)]*)?")
_DEFAULT_GDOCS_PATHS = (
    Path.home() / ".gemini" / "antigravity" / "bin" / "gdocs",
    Path("/usr/local/bin/gdocs"),
)


@dataclass(frozen=True)
class ResearchDocResult:
    local_path: Path
    gdoc_url: str = ""
    pdf_path: Optional[Path] = None
    error: str = ""


def _cell(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "-").replace("|", "/")).strip() or "-"


def render_research_markdown(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    intel: Optional[LiveIntel] = None,
    *,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
) -> str:
    """Format a polished, founder-facing Engineering Observations & Internship Proposal Markdown document."""
    name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{name} Engineering Team"
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    track = research.target_role_track.title()
    role_line = f"[{role}]({apply_url})" if role and apply_url else (role or track)

    lines: list[str] = [
        f"# {name} - Architecture Notes & {track} Proposal",
        "",
        f"**Prepared for:** {_cell(founder)} ({name}) | **Author:** Sreejesh S | **Date:** {date_str}",
        "",
        "| Overview | Details |",
        "| --- | --- |",
        f"| **Company** | {_cell(name)} ([{domain}]({url})) |",
        f"| **Target Internship Track** | **{role_line}** (Backend / Full-Stack / AI Agents / Data Science) |",
        f"| **Candidate** | Sreejesh S - B.E. CSE '28 · FOSSEE Research Intern @ IIT Bombay · 643+ CNCF OSS Commits |",
        "| **Links & Contact** | [sreejesh06.me](https://www.sreejesh06.me) · [github.com/Sreejesh06](https://github.com/Sreejesh06) · [linkedin.com/in/sreejesh-](https://www.linkedin.com/in/sreejesh-) · sreejesh25122006@gmail.com |",
        "",
        f"## 1. Why {name}'s Wedge Stands Out",
        "",
        research.company_stand,
        "",
        "## 2. Live Product & Momentum Signals Studied",
        "",
    ]

    if research.realtime_signals:
        lines += [f"- {item}" for item in research.realtime_signals]
    else:
        lines.append(f"- Reviewed {name}'s live product workflows and technical surface on {domain}.")
    if intel and intel.github_owner:
        lines.append(f"- **Open-Source / GitHub Footprint:** [github.com/{intel.github_owner}](https://github.com/{intel.github_owner})")
    lines.append("")

    lines += [
        "## 3. Observed Stack & System Architecture",
        "",
    ]
    if research.stack_and_architecture:
        lines += [f"- {s}" for s in research.stack_and_architecture]
    else:
        lines.append("- Modern web, API, and AI/data application stack inferred from live product workflows.")
    lines.append("")

    lines += [
        "## 4. High-Leverage Engineering Bottlenecks & Edge Cases",
        "",
        f"While studying {name}'s product and workflows, here are the sharpest engineering edges where an intern can take ownership and free up founder bandwidth immediately:",
        "",
    ]
    for idx, flaw in enumerate(research.flaws_and_gaps, 1):
        lines.append(f"{idx}. {flaw}")
    lines.append("")

    lines += [
        f"## 5. Proposed 30-Day Contribution Plan ({track})",
        "",
    ]
    for item in research.contribution_plan:
        lines.append(f"- {item}")
    lines.append("")

    lines += [
        "## 6. Technical Questions I'd Love to Jam On",
        "",
    ]
    for idx, q in enumerate(research.call_questions, 1):
        lines.append(f"{idx}. {q}")
    lines.append("")

    lines += [
        "## 7. Relevant Systems I've Built & Shipped",
        "",
        "- **Drake ([github.com/Bit-Aura/drake](https://github.com/Bit-Aura/drake)):** Multi-stage AI workflow engine clustering OpenAPI specs into execution DAGs via Sentence Transformers + Leiden community detection, paired with a policy-enforced MCP proxy and deterministic rollback.",
        "- **ContextOps ([github.com/Sreejesh06/contextOps](https://github.com/Sreejesh06/contextOps)):** Stateful LangGraph + MCP + PostgreSQL (`pgvector`) + Redis incident triage platform.",
        "- **Finance-RAG ([github.com/Sreejesh06/Finance-Rag](https://github.com/Sreejesh06/Finance-Rag)) & Kaaval ([github.com/Sreejesh06/Kaaval](https://github.com/Sreejesh06/Kaaval)):** Go/ChromaDB v2 autonomous financial table RAG (1200-word chunks) and a zero-hardware `48 kHz` browser `AudioWorklet` ultrasonic DSP & voice triage system.",
        "- **643+ CNCF & Linux Foundation Commits + IIT Bombay Research Intern:** Shipped Go, TypeScript, Python, and Java fixes across Kubernetes `node-readiness-controller`, `Headlamp` ([headlamp-nrc-plugin](https://github.com/Sreejesh06/headlamp-nrc-plugin)), `Kubescape`, and `Hyperledger`; Adya AI Hackathon Winner (Rs. 1 Lakh + PPO); Guidewire DevTrails Top 10 of 18,000+ ([Aegis](https://aegis-alpha-ebon.vercel.app)); LeetCode 1844 (Top 15%).",
        "",
    ]
    return "\n".join(lines)


def find_gdocs_binary(configured: str = "") -> Optional[str]:
    if configured:
        p = Path(configured).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        found = shutil.which(configured)
        if found:
            return found
    found = shutil.which("gdocs")
    if found:
        return found
    for candidate in _DEFAULT_GDOCS_PATHS:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def export_gdoc_pdf(gdocs_bin: str, doc_id: str, output_pdf: Path) -> Optional[Path]:
    """Export a Google Doc ID directly to a clean local PDF for attaching to a Gmail draft."""
    env = os.environ.copy()
    bin_dir = str(Path(gdocs_bin).parent)
    existing_path = env.get("PATH", "")
    env["PATH"] = f"{bin_dir}:{existing_path}" if existing_path else bin_dir
    cmd_name = "gdocs" if Path(gdocs_bin).name == "gdocs" else gdocs_bin
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [cmd_name, "readonly", "export", doc_id, "--format", "pdf", "-o", str(output_pdf)],
            capture_output=True,
            text=True,
            timeout=45,
            env=env,
        )
        if proc.returncode == 0 and output_pdf.is_file():
            return output_pdf
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("PDF export failed for %s: %s", doc_id, exc)
    return None


def _create_via_gdocs_cli(gdocs_bin: str, md_path: Path, title: str, pdf_out: Optional[Path] = None) -> tuple[str, Optional[Path], str]:
    env = os.environ.copy()
    bin_dir = str(Path(gdocs_bin).parent)
    existing_path = env.get("PATH", "")
    env["PATH"] = f"{bin_dir}:{existing_path}" if existing_path else bin_dir
    cmd_name = "gdocs" if Path(gdocs_bin).name == "gdocs" else gdocs_bin
    try:
        proc = subprocess.run(
            [cmd_name, "mutate", "import-md", str(md_path), "--title", title, "--auto-fit-tables"],
            capture_output=True,
            text=True,
            timeout=45,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "", None, f"gdocs CLI failed: {exc}"
    combined = f"{proc.stdout}\n{proc.stderr}"
    match = _GDOC_URL_RE.search(combined)
    if proc.returncode == 0 and match:
        url = match.group(0)
        doc_id = match.group(1)
        exported = export_gdoc_pdf(gdocs_bin, doc_id, pdf_out) if pdf_out else None
        return url, exported, ""
    snippet = re.sub(r"\s+", " ", combined).strip()[:240]
    return "", None, f"gdocs import-md exited {proc.returncode}: {snippet}"


def _create_via_docs_api(token_file: Path, title: str, markdown: str) -> tuple[str, str]:
    """Fallback when running outside Antigravity with a local OAuth token.json carrying Google Docs scope."""
    if not token_file.exists():
        return "", "no token.json with Google Docs scope"
    try:
        granted = json.loads(token_file.read_text(encoding="utf-8")).get("scopes") or []
    except (OSError, ValueError):
        return "", "unreadable token.json"
    if DOCS_SCOPE not in granted:
        return "", "token.json lacks https://www.googleapis.com/auth/documents scope"
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(str(token_file), granted)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_file.write_text(creds.to_json(), encoding="utf-8")
        service = build("docs", "v1", credentials=creds, cache_discovery=False)
        doc = service.documents().create(body={"title": title}).execute()
        doc_id = doc["documentId"]
        service.documents().batchUpdate(
            documentId=doc_id,
            body={"requests": [{"insertText": {"location": {"index": 1}, "text": markdown}}]},
        ).execute()
        return f"https://docs.google.com/document/d/{doc_id}/edit", ""
    except Exception as exc:
        return "", f"Google Docs API error: {exc}"


def publish_research_doc(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    settings: Settings,
    intel: Optional[LiveIntel] = None,
    *,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
) -> ResearchDocResult:
    """Save `research/<domain>.md` locally, create a Google Doc, and export a PDF copy for attachment."""
    markdown = render_research_markdown(
        domain, url, company, research, intel,
        to_email=to_email, role=role, apply_url=apply_url, size=size,
    )
    research_dir = settings.research_dir if settings.research_dir.is_absolute() else ROOT / settings.research_dir
    research_dir.mkdir(parents=True, exist_ok=True)
    md_path = research_dir / f"{domain}.md"
    md_path.write_text(markdown, encoding="utf-8")

    if not settings.create_research_gdoc:
        return ResearchDocResult(local_path=md_path)

    clean_slug = re.sub(r"[^a-z0-9]+", "-", display_name(company.company_name).lower()).strip("-") or domain.split(".")[0]
    pdf_target = research_dir / "pdfs" / f"{clean_slug}-engineering-notes-sreejesh.pdf"
    title = f"{display_name(company.company_name)} - Engineering & Internship Proposal (Sreejesh S)"
    gdocs_bin = find_gdocs_binary(settings.gdocs_bin)
    if gdocs_bin:
        gdoc_url, pdf_path, err = _create_via_gdocs_cli(gdocs_bin, md_path, title, pdf_out=pdf_target)
        if gdoc_url:
            return ResearchDocResult(local_path=md_path, gdoc_url=gdoc_url, pdf_path=pdf_path)
        log.warning("Google Doc CLI creation failed for %s (%s); trying Docs API fallback", domain, err)
    else:
        err = "gdocs CLI not found on PATH"

    api_url, api_err = _create_via_docs_api(settings.google_token_file, title, markdown)
    if api_url:
        return ResearchDocResult(local_path=md_path, gdoc_url=api_url)
    return ResearchDocResult(local_path=md_path, error=f"{err}; {api_err}")
