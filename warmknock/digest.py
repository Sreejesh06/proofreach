"""Markdown run digest formatter without recipient email exposure."""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable, Sequence

from warmknock.utils import linkedin_people_search

if TYPE_CHECKING:  # pragma: no cover
    from warmknock.pipeline import Result
    from warmknock.sourcing.job_alerts import AlertJob


def _company_tag(res: "Result") -> str:
    label = res.company or res.domain
    return f"**{label}** ({res.domain})"


def _team_size_suffix(res: "Result") -> str:
    return f", {res.size}" if res.size else ""


def _posted_suffix(res: "Result") -> str:
    if not res.role_posted:
        return ""
    d = res.role_posted
    return f", posted {d.day} {d:%b %Y}"


def _blockquote_lines(content: str) -> list[str]:
    return [f"> {line}" if line else ">" for line in content.strip().splitlines()]


def _format_linkedin_entry(res: "Result") -> list[str]:
    founder = res.founder or ""
    search_url = linkedin_people_search(founder, res.company or "")
    note_block = _blockquote_lines(res.linkedin.note) if res.linkedin else []
    followup_block = _blockquote_lines(res.linkedin.message) if res.linkedin else []
    return [
        f"{_company_tag(res)}: {founder}, [find on LinkedIn]({search_url})",
        "",
        *note_block,
        "",
        "<details><summary>After they accept</summary>",
        "",
        *followup_block,
        "",
        "</details>",
        "",
    ]


def build_digest(
    results: Iterable["Result"],
    *,
    dry_run: bool = False,
    alerts: Sequence["AlertJob"] = (),
) -> str:
    """Render a compact Markdown run digest covering open roles, staged drafts, and manual LinkedIn notes."""
    items = list(results)
    open_roles = [r for r in items if r.role and r.apply_url]
    manual_reach = [
        r for r in items if r.outcome == "skipped" and r.founder and r.detail.startswith("needs contact")
    ]
    staged_drafts = [r for r in items if r.outcome == "drafted"]
    linkedin_items = [r for r in items if r.linkedin and r.founder]

    if not (open_roles or alerts or manual_reach or staged_drafts or linkedin_items):
        return ""

    out: list[str] = []
    if dry_run:
        out.append("_Dry run: nothing was saved to Gmail or the database._\n")

    if open_roles:
        out.append("### Apply")
        for r in open_roles:
            out.append(f"- {_company_tag(r)}: [{r.role}]({r.apply_url}){_posted_suffix(r)}{_team_size_suffix(r)}")
        out.append("")

    if alerts:
        out.append("### From your job alerts")
        for job in alerts:
            loc = f", {job.location}" if job.location else ""
            out.append(f"- **{job.company}**: [{job.role}]({job.apply_url}){loc} ({job.portal})")
        out.append("")

    if manual_reach:
        out.append("### Reach the founder on LinkedIn")
        out.append("Only a generic or unverified address was found, so no email draft was created.")
        for r in manual_reach:
            url = linkedin_people_search(r.founder or "", r.company or "")
            out.append(f"- {_company_tag(r)}: {r.founder}, [find on LinkedIn]({url}){_team_size_suffix(r)}")
        out.append("")

    if staged_drafts:
        out.append("### Drafts to review in Gmail")
        for r in staged_drafts:
            role_part = f": {r.role}" if r.role else ""
            gdoc_part = f" · [Research GDoc]({r.research_doc_url})" if r.research_doc_url else ""
            out.append(f"- {_company_tag(r)}{role_part}{_team_size_suffix(r)}{gdoc_part}")
        out.append("")

    if linkedin_items:
        out.append("### LinkedIn notes")
        out.append("Copy the note when sending a connection request; send the follow-up message after acceptance.")
        out.append("")
        for r in linkedin_items:
            out.extend(_format_linkedin_entry(r))

    return "\n".join(out).rstrip() + "\n"
