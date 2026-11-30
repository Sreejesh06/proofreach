"""End-to-end warmknock orchestration: discovery, signal research, Typst PDF compilation, and draft staging."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterator, Optional
from urllib.parse import urlparse

import httpx

from warmknock.compose import build_gmail_compose_url, recommend_send_window
from warmknock.config import Settings
from warmknock.db import Database
from warmknock.enrichment.company_facts import CompanyFactsClient
from warmknock.enrichment.email_finder import EmailFinder, EmailResult
from warmknock.enrichment.job_boards import JobBoardChecker
from warmknock.followups import FollowUp, draft_followups
from warmknock.gdocs_client import ResearchDocResult, publish_research_doc
from warmknock.intelligence.extractor import CompanyProfile, ExtractionError, Extractor, clearly_not_software
from warmknock.intelligence.scraper import ScrapeError, Scraper
from warmknock.outreach.generator import EmailDraft, LinkedInText, company_text, generate_email, generate_linkedin
from warmknock.outreach.gmail_client import GmailDraftClient, GmailError, token_can_read
from warmknock.playbooks import apply_playbook_postprocess, enforce_playbook_gate
from warmknock.profile import load_profile
from warmknock.providers import build_scraper_adapter
from warmknock.research import CompanyResearch, CompanyResearcher
from warmknock.sourcing.base import BaseSourcingProvider, Lead, parse_preferences, region_rank
from warmknock.sourcing.hacker_news import HackerNewsProvider
from warmknock.sourcing.job_alerts import AlertJob, gmail_query, jobs_in
from warmknock.sourcing.launch_hn import LaunchHNProvider
from warmknock.sourcing.product_hunt import ProductHuntProvider
from warmknock.sourcing.yc_directory import YCDirectoryProvider, yc_founders
from warmknock.trace import Trace, name_in_text
from warmknock.tracker import Change, update_stages
from warmknock.utils import domain_of, non_company_kind, normalize_url

log = logging.getLogger(__name__)

Reporter = Callable[["Result"], None]
NEEDS_CONTACT = "needs contact"
FOUNDER_INBOXES: frozenset[str] = frozenset({"founders", "founder"})

_NON_COMPANY_LABELS: dict[str, str] = {
    "job_board": "a job-board page",
    "news": "a news article",
    "other": "not a company website",
}
_NON_SOFTWARE_LABELS: dict[str, str] = {
    "hardware": "makes hardware",
    "services": "sells a service",
    "other": "doesn't sell software",
}


def _describe_non_company_url(kind: str, company: Optional[str] = None) -> str:
    subject = f" about {company}" if company else ""
    label = _NON_COMPANY_LABELS.get(kind, kind)
    return f"not the company's own site ({label}{subject}); add its website with `target`"


@dataclass
class Result:
    """Outcome record for a single target processed by the warmknock pipeline."""

    domain: str
    outcome: str
    detail: str
    draft: Optional[EmailDraft] = None
    to: Optional[str] = None
    company: Optional[str] = None
    founder: Optional[str] = None
    role: Optional[str] = None
    apply_url: Optional[str] = None
    role_posted: Optional[date] = None
    size: str = ""
    linkedin: Optional[LinkedInText] = None
    research_doc_url: str = ""
    research_local_path: str = ""
    pdf_path: str = ""
    pdf_theme: str = ""
    compose_url: str = ""
    send_window: str = ""


def build_providers(settings: Settings, names: str = "all") -> list[BaseSourcingProvider]:
    """Instantiate lead discovery providers matching `names` ('all' or a single source key)."""
    registry: dict[str, Callable[[Settings], BaseSourcingProvider]] = {
        "yc": YCDirectoryProvider,
        "launchhn": LaunchHNProvider,
        "hn": HackerNewsProvider,
        "producthunt": ProductHuntProvider,
    }
    if names == "all":
        return [ctor(settings) for ctor in registry.values()]
    if names not in registry:
        valid = ", ".join(registry)
        raise ValueError(f"Unknown source {names!r}; choose from: all, {valid}")
    return [registry[names](settings)]


def interleave(streams: list[Iterator[Lead]]) -> Iterator[Lead]:
    """Round-robin across active lead iterators until all streams are exhausted."""
    ring = deque(streams)
    while ring:
        stream = ring.popleft()
        lead = next(stream, None)
        if lead is not None:
            yield lead
            ring.append(stream)


def ranked_interleave(streams: list[Iterator[Lead]], rank: Callable[[Lead], int]) -> Iterator[Lead]:
    """Yield leads ordered by best region rank while rotating fairly among tied streams."""
    buffered: list[tuple[Iterator[Lead], Lead]] = []
    for stream in streams:
        first = next(stream, None)
        if first is not None:
            buffered.append((stream, first))

    cursor = 0
    while buffered:
        top_score = min(rank(item[1]) for item in buffered)
        n = len(buffered)
        chosen_idx = next(
            (cursor + offset) % n
            for offset in range(n)
            if rank(buffered[(cursor + offset) % n][1]) == top_score
        )
        stream, current = buffered[chosen_idx]
        yield current

        replacement = next(stream, None)
        if replacement is None:
            buffered.pop(chosen_idx)
            cursor = chosen_idx % len(buffered) if buffered else 0
        else:
            buffered[chosen_idx] = (stream, replacement)
            cursor = (chosen_idx + 1) % len(buffered)


class Pipeline:
    """Coordinates target scraping, bespoke engineering research, PDF rendering, and draft-only staging."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        *,
        dry_run: bool = False,
        include_large: bool = False,
        theme: str = "auto",
        attach_pdf: bool = False,
        compose_only: bool = False,
        mode: str = "internship",
        pr_url: str = "",
        human_note: str = "",
        lowercase: bool = False,
    ) -> None:
        self.settings = settings
        self.db = db
        self.dry_run = dry_run
        self.include_large = include_large
        self.theme = theme
        self.attach_pdf = attach_pdf
        self.compose_only = compose_only
        self.mode = mode
        self.pr_url = pr_url
        self.human_note = human_note
        self.run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.traces: list[Trace] = []
        self._last_research_email: str = ""

        self.profile = load_profile()
        if lowercase:
            self.profile = self.profile.model_copy(update={"voice": "lowercase", "lowercase_style": True})

        self.scraper = Scraper(settings)
        self.extractor = Extractor(settings)
        self.finder = EmailFinder(settings)
        self.boards = JobBoardChecker(settings.http_timeout)
        self.company_facts = CompanyFactsClient(settings.apollo_api_key, settings.http_timeout)
        self.founder_pages: dict[str, str] = {}
        self.yc_client = httpx.Client(
            timeout=settings.http_timeout,
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent},
        )
        self.can_read_mail = settings.job_alerts or (
            settings.track_mailbox and token_can_read(settings.google_token_file)
        )
        self.gmail = GmailDraftClient(
            settings.google_credentials_file,
            settings.google_token_file,
            settings.headless,
            read_mail=self.can_read_mail,
            docs_access=settings.create_research_gdoc,
            max_drafts_per_day=getattr(settings, "max_drafts_per_day", 10),
        )
        if not dry_run and not compose_only:
            self.gmail.ensure_authenticated()

    def _record(self, level: str, domain: str, message: str) -> None:
        py_level = logging.DEBUG if level == "INFO" else getattr(logging, level)
        log.log(py_level, "%s: %s", domain, message)
        if not self.dry_run:
            self.db.log(level, message, domain)

    def _generic_only(self, email: EmailResult, founder: Optional[str]) -> bool:
        local_part = email.email.split("@", 1)[0].lower()
        if email.confidence != "generic" or local_part in FOUNDER_INBOXES:
            return False
        policy = self.settings.generic_inbox
        return policy == "never" or (policy == "no_founder" and founder is not None)

    def _skip(self, domain: str, url: str, source: str, reason: str, **kw: Optional[str]) -> Result:
        if not self.dry_run:
            self.db.mark_skipped(domain, url, source, reason, **kw)
        self._record("INFO", domain, f"skipped: {reason}")
        return Result(domain, "skipped", reason)

    def process(self, url: str, source: str, name_hint: Optional[str] = None, force: bool = False) -> Result:
        trace = Trace(domain=url, source=source)
        try:
            result = self._process(url, source, name_hint, force, trace)
        except Exception as exc:
            log.debug("Unhandled error processing %s", url, exc_info=True)
            try:
                domain = domain_of(url)
            except ValueError:
                domain = url
            detail = f"unexpected error: {type(exc).__name__}: {exc}"
            self._record("ERROR", domain, detail)
            result = Result(domain, "error", detail)

        if result.outcome != "duplicate":
            trace.domain = result.domain
            trace.outcome = result.outcome
            trace.detail = result.detail
            self.traces.append(trace)
            if not self.dry_run:
                self.db.record_trace(self.run_id, trace)
        return result

    def _process(self, url: str, source: str, name_hint: Optional[str], force: bool, trace: Trace) -> Result:
        try:
            url = normalize_url(url)
        except ValueError as exc:
            return Result(url, "error", str(exc))
        domain = domain_of(url)

        if hasattr(self.db, "is_do_not_contact") and self.db.is_do_not_contact(domain):
            return self._skip(domain, url, source, "domain on do_not_contact list")

        status = self.db.status_of(domain)
        if status == "drafted" or (status == "skipped" and not force):
            return Result(domain, "duplicate", f"already {status}")

        if host_kind := non_company_kind(urlparse(url).hostname or ""):
            return self._skip(domain, url, source, _describe_non_company_url(host_kind))

        max_daily = getattr(self.settings, "max_drafts_per_day", 10)
        if not self.dry_run and max_daily > 0 and hasattr(self.db, "drafts_created_since"):
            since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
            if self.db.drafts_created_since(since_24h) >= max_daily:
                msg = f"daily draft safety cap reached ({max_daily}/day) to protect sender reputation"
                self._record("ERROR", domain, msg)
                return Result(domain, "error", msg)

        facts = None
        if self.settings.max_employees and self.company_facts.enabled:
            with trace.timed("size"):
                facts = self.company_facts.lookup(domain)
        if facts and facts.employees and facts.employees > self.settings.max_employees:
            return self._skip(
                domain,
                url,
                source,
                f"too big: ~{facts.employees} employees (Apollo), over MAX_EMPLOYEES={self.settings.max_employees}",
            )
        size_note = f"; {facts.summary()}" if facts and facts.summary() else ""

        try:
            with trace.timed("scrape"):
                s_prov = getattr(self.settings, "scraper_provider", "http")
                if s_prov in ("firecrawl", "jina"):
                    page = build_scraper_adapter(s_prov, self.settings, fallback=self.scraper).fetch_page(url)
                else:
                    page = self.scraper.fetch(url)
        except ScrapeError as exc:
            if getattr(exc, "permanent", False):
                return self._skip(domain, url, source, f"scrape failed: {exc}")
            self._record("ERROR", domain, f"scrape failed: {exc}")
            return Result(domain, "error", f"scrape failed: {exc}")

        if redirect_kind := non_company_kind(urlparse(page.url).hostname or ""):
            return self._skip(domain, url, source, _describe_non_company_url(redirect_kind))
        trace.pages = len(page.pages)
        trace.text_chars = len(page.text)
        trace.truncated = page.truncated

        try:
            with trace.timed("extract"):
                company = self.extractor.extract(page, name_hint)
        except ExtractionError as exc:
            self._record("ERROR", domain, f"extraction failed: {exc}")
            return Result(domain, "error", f"extraction failed: {exc}")
        finally:
            usage = self.extractor.usage
            trace.model = self.extractor.model
            trace.llm_calls = usage.calls
            trace.input_tokens = usage.input_tokens
            trace.output_tokens = usage.output_tokens

        if company.page_type != "company":
            return self._skip(
                domain,
                url,
                source,
                _describe_non_company_url(company.page_type, company.company_name),
                company_name=company.company_name,
            )

        matched_topic = self.profile.topic_for(company_text(company))
        if self.settings.skip_non_software and clearly_not_software(company) and not matched_topic:
            category = _NON_SOFTWARE_LABELS.get(company.business_type, company.business_type)
            return self._skip(
                domain,
                url,
                source,
                f"not a software company: {category} ({company.one_line_summary}); set SKIP_NON_SOFTWARE=0 to keep these",
                company_name=company.company_name,
            )

        if not self.include_large and company.stage == "growth/large":
            return self._skip(
                domain,
                url,
                source,
                f"{company.company_name} is growth/large stage",
                company_name=company.company_name,
            )

        trace.founder_in_text = name_in_text(company.founder_first_name, company.founder_last_name, page.text)
        if trace.founder_in_text is False:
            company = company.model_copy(update={"founder_first_name": None, "founder_last_name": None})

        founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or None
        if founder is None and (yc_url := self.founder_pages.get(domain)):
            yc_listed = yc_founders(yc_url, self.yc_client)
            if yc_listed:
                founder = yc_listed[0][0]
                first, _, last = founder.partition(" ")
                company = company.model_copy(
                    update={"founder_first_name": first, "founder_last_name": last or None}
                )
                self._record("INFO", domain, f"founder from YC: {founder} ({yc_listed[0][1] or 'founder'})")

        role = apply_url = role_posted = None
        if page.job_boards and self.settings.check_job_boards:
            with trace.timed("jobs"):
                boards = self.boards.check(page.job_boards)
            max_age = self.settings.max_role_age_days
            best = boards.best_role(max_age)
            if best:
                role, apply_url, role_posted = best.title, best.url or None, best.posted
            eng_roles = boards.engineering_roles()
            stale_count = len(eng_roles) - len(boards.recent(eng_roles, max_age))
            if stale_count:
                self._record("INFO", domain, f"{stale_count} internship(s) posted over {max_age} days ago not named")
            if boards.problems:
                self._record("INFO", domain, f"job boards not read: {', '.join(boards.problems)}")

        linkedin = (
            generate_linkedin(company, self.profile, self.settings.linkedin_note_max, role)
            if self.settings.linkedin_note_max > 0
            else None
        )
        metadata: dict = {
            "company": company.company_name,
            "founder": founder,
            "role": role,
            "apply_url": apply_url,
            "role_posted": role_posted,
            "size": facts.summary() if facts else "",
            "linkedin": linkedin,
        }

        def persist_linkedin() -> None:
            if linkedin and not self.dry_run:
                self.db.save_linkedin(domain, linkedin.note, linkedin.message)

        def skip_with_meta(reason: str) -> Result:
            skipped = self._skip(
                domain, url, source, reason, company_name=company.company_name, founder_name=founder
            )
            persist_linkedin()
            return replace(skipped, **metadata)

        with trace.timed("email"):
            email = self.finder.find(
                page.domain,
                company.company_name,
                company.founder_first_name,
                company.founder_last_name,
                page.mailtos,
            )
        if email is None:
            return skip_with_meta("no founder email found")
        trace.email_source = f"{email.source} ({email.confidence})"
        if email.is_guess and not self.settings.allow_guessed_emails:
            return skip_with_meta(f"{NEEDS_CONTACT}: guessed {email.email}, not verified")
        if self._generic_only(email, founder):
            direct_hint = f"; reach {founder} directly" if founder else ""
            return skip_with_meta(f"{NEEDS_CONTACT}: only a generic inbox ({email.email}){direct_hint}")
        if self.db.email_taken(email.email):
            return skip_with_meta(f"email {email.email} already drafted")

        posted_note = f", posted {role_posted}" if role and role_posted else ""
        role_note = (f"; role: {role}" if role else "") + posted_note + size_note

        theme = getattr(self, "theme", "auto")
        attach_pdf = bool(getattr(self, "attach_pdf", False))
        compose_only = bool(getattr(self, "compose_only", False))
        mode = getattr(self, "mode", "internship")
        pr_url = getattr(self, "pr_url", "")
        human_note = getattr(self, "human_note", "")

        spec = enforce_playbook_gate(mode, pr_url)
        use_lower = bool(getattr(self.profile, "effective_lowercase", False))
        _, ai_disclosure = apply_playbook_postprocess("", mode=spec.mode, pr_url=pr_url, lowercase=use_lower)
        resolved_theme = spec.default_theme if theme == "auto" and spec.mode != "internship" else theme

        research: Optional[CompanyResearch] = None
        doc_res: Optional[ResearchDocResult] = None
        if self.profile.email_style == "bespoke" and hasattr(self.extractor, "ask"):
            try:
                researcher = getattr(self, "researcher", None) or CompanyResearcher(self.settings, self.extractor)
                try:
                    research, intel = researcher.research_and_draft(
                        page,
                        company,
                        self.profile,
                        role=role,
                        apply_url=apply_url,
                        size=facts.summary() if facts else "",
                        mode=spec.mode,
                        attach_pdf=attach_pdf,
                        human_note=human_note,
                    )
                except TypeError:
                    research, intel = researcher.research_and_draft(
                        page,
                        company,
                        self.profile,
                        role=role,
                        apply_url=apply_url,
                        size=facts.summary() if facts else "",
                    )
                usage = self.extractor.usage
                trace.llm_calls = (trace.llm_calls or 0) + usage.calls
                trace.input_tokens = (trace.input_tokens or 0) + usage.input_tokens
                trace.output_tokens = (trace.output_tokens or 0) + usage.output_tokens
                doc_res = publish_research_doc(
                    domain,
                    page.url,
                    company,
                    research,
                    self.settings,
                    intel,
                    profile=self.profile,
                    to_email=email.email,
                    role=role,
                    apply_url=apply_url,
                    size=facts.summary() if facts else "",
                    theme=resolved_theme,
                    mode=spec.mode,
                    pr_url=pr_url,
                    ai_disclosure=ai_disclosure,
                    human_note=human_note,
                )
                if doc_res.error and self.settings.create_research_gdoc:
                    log.warning("Research Google Doc warning for %s: %s", domain, doc_res.error)
                if self.settings.linkedin_note_max > 0:
                    linkedin = generate_linkedin(
                        company, self.profile, self.settings.linkedin_note_max, role, research=research
                    )
                    metadata["linkedin"] = linkedin
            except ExtractionError as exc:
                self._record("ERROR", domain, f"bespoke research failed: {exc}")
                return Result(domain, "error", f"bespoke research failed: {exc}")

        metadata["research_doc_url"] = doc_res.gdoc_url if doc_res else ""
        metadata["research_local_path"] = str(doc_res.local_path) if doc_res else ""
        metadata["pdf_path"] = str(doc_res.pdf_path) if (doc_res and doc_res.pdf_path) else ""
        metadata["pdf_theme"] = doc_res.theme_used if doc_res else ""

        draft = generate_email(company, self.profile, role=role, research=research)
        if spec.appends_ai_disclosure:
            updated_body, _ = apply_playbook_postprocess(
                draft.body, mode=spec.mode, pr_url=pr_url, lowercase=use_lower
            )
            draft = EmailDraft(subject=draft.subject, body=updated_body)
        metadata["compose_url"] = build_gmail_compose_url(email.email, draft.subject, draft.body)
        metadata["send_window"] = recommend_send_window(self.settings.prefer_regions, domain).summary

        if self.dry_run:
            return Result(
                domain,
                "drafted",
                f"dry run ({email.source}: {email.confidence}){role_note}",
                draft,
                email.email,
                **metadata,
            )

        if compose_only:
            draft_id = f"compose:{domain}"
        else:
            try:
                with trace.timed("draft"):
                    if attach_pdf and doc_res and doc_res.pdf_path and doc_res.pdf_path.is_file():
                        draft_id = self.gmail.create_draft(
                            email.email,
                            draft.subject,
                            draft.body,
                            attachments=[doc_res.pdf_path],
                        )
                    else:
                        draft_id = self.gmail.create_draft(email.email, draft.subject, draft.body)
            except GmailError as exc:
                self._record("ERROR", domain, f"gmail draft failed: {exc}")
                return Result(domain, "error", f"gmail draft failed: {exc}")

        self.db.mark_drafted(
            domain,
            url,
            source,
            company_name=company.company_name,
            founder_name=founder,
            founder_email=email.email,
            email_source=f"{email.source} ({email.confidence})",
            draft_id=draft_id,
        )
        if research is not None:
            self.db.save_research(domain, doc_res.gdoc_url if doc_res else "", research.model_dump_json())
        if hasattr(self.db, "save_artifact_metadata"):
            self.db.save_artifact_metadata(
                domain,
                pdf_path=metadata["pdf_path"],
                pdf_theme=metadata["pdf_theme"],
                playbook_mode=mode,
                draft_subject=draft.subject,
                draft_body=draft.body,
                human_note=human_note,
            )
        persist_linkedin()
        self._record("INFO", domain, f"drafted to {email.email} via {email.source}{role_note}")
        return Result(
            domain,
            "drafted",
            f"{email.source}: {email.confidence}{role_note}",
            draft,
            email.email,
            **metadata,
        )

    def research_company(
        self,
        url: str,
        *,
        theme: str = "auto",
        mode: str = "internship",
        pr_url: str = "",
        human_note: str = "",
        attach_pdf: bool = False,
    ) -> tuple[str, CompanyProfile, CompanyResearch, ResearchDocResult, EmailDraft]:
        """Run live signal research, compile a 1-page Typst PDF, and return a tailored email draft."""
        spec = enforce_playbook_gate(mode, pr_url)
        use_lower = bool(getattr(self.profile, "effective_lowercase", False))
        _, ai_disclosure = apply_playbook_postprocess("", mode=spec.mode, pr_url=pr_url, lowercase=use_lower)
        resolved_theme = spec.default_theme if theme == "auto" and spec.mode != "internship" else theme

        url = normalize_url(url)
        domain = domain_of(url)
        s_prov = getattr(self.settings, "scraper_provider", "http")
        if s_prov in ("firecrawl", "jina"):
            page = build_scraper_adapter(s_prov, self.settings, fallback=self.scraper).fetch_page(url)
        else:
            page = self.scraper.fetch(url)

        company = self.extractor.extract(page)
        if name_in_text(company.founder_first_name, company.founder_last_name, page.text) is False:
            company = company.model_copy(update={"founder_first_name": None, "founder_last_name": None})

        role = apply_url = None
        if page.job_boards and self.settings.check_job_boards:
            best = self.boards.check(page.job_boards).best_role(self.settings.max_role_age_days)
            if best:
                role, apply_url = best.title, best.url or None

        researcher = CompanyResearcher(self.settings, self.extractor)
        research, intel = researcher.research_and_draft(
            page,
            company,
            self.profile,
            role=role,
            apply_url=apply_url,
            mode=spec.mode,
            attach_pdf=attach_pdf,
            human_note=human_note,
        )
        doc_res = publish_research_doc(
            domain,
            page.url,
            company,
            research,
            self.settings,
            intel,
            profile=self.profile,
            role=role,
            apply_url=apply_url,
            theme=resolved_theme,
            mode=spec.mode,
            pr_url=pr_url,
            ai_disclosure=ai_disclosure,
            human_note=human_note,
        )
        draft = generate_email(company, self.profile, role=role, research=research)
        if spec.appends_ai_disclosure:
            updated_body, _ = apply_playbook_postprocess(
                draft.body, mode=spec.mode, pr_url=pr_url, lowercase=use_lower
            )
            draft = EmailDraft(subject=draft.subject, body=updated_body)

        to_email = ""
        email_source = ""
        finder = getattr(self, "finder", None)
        if finder is not None:
            try:
                found = finder.find(
                    domain,
                    company.company_name,
                    company.founder_first_name,
                    company.founder_last_name,
                    page.mailtos,
                )
                if found:
                    to_email = found.email
                    email_source = found.source
            except Exception:
                to_email = ""
        self._last_research_email = to_email

        db_inst = getattr(self, "db", None)
        if db_inst is not None:
            founder_full = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or None
            if db_inst.status_of(domain) is None:
                if to_email:
                    db_inst.mark_drafted(
                        domain,
                        page.url,
                        "research",
                        company_name=company.company_name,
                        founder_name=founder_full,
                        founder_email=to_email,
                        email_source=email_source or "research",
                        draft_id=f"research:{domain}",
                    )
                else:
                    db_inst.queue(domain, page.url, "research")
                    with db_inst._conn() as conn:
                        conn.execute(
                            "UPDATE companies SET company_name = ?, founder_name = ? WHERE domain = ?",
                            (company.company_name, founder_full, domain),
                        )
            elif to_email:
                with db_inst._conn() as conn:
                    conn.execute(
                        "UPDATE companies SET company_name = COALESCE(company_name, ?), "
                        "founder_name = COALESCE(founder_name, ?), "
                        "founder_email = COALESCE(NULLIF(founder_email, ''), ?) WHERE domain = ?",
                        (company.company_name, founder_full, to_email, domain),
                    )
            db_inst.save_research(domain, doc_res.gdoc_url or "", research.model_dump_json())
            db_inst.save_artifact_metadata(
                domain,
                pdf_path=str(doc_res.pdf_path) if doc_res.pdf_path else "",
                pdf_theme=doc_res.theme_used or (resolved_theme if resolved_theme != "auto" else "stripe_rfc"),
                playbook_mode=spec.mode,
                draft_subject=draft.subject,
                draft_body=draft.body,
                human_note=human_note,
            )

        return domain, company, research, doc_res, draft

    def track(self) -> list[Change]:
        if not self.settings.track_mailbox:
            return []
        return update_stages(self.db, self.gmail, can_read=self.can_read_mail)

    def follow_up(self) -> list[FollowUp]:
        if not (self.settings.track_mailbox and self.can_read_mail):
            return []
        return draft_followups(
            self.db,
            self.gmail,
            self.profile,
            self.settings.follow_up_after_days,
            self.settings.follow_ups_per_run,
        )

    def job_alerts(self) -> list[AlertJob]:
        if not self.settings.job_alerts:
            return []
        try:
            emails = self.gmail.messages(gmail_query(self.settings.job_alert_days), 30)
        except GmailError as exc:
            log.warning("Job alerts not read: %s", exc)
            return []
        all_found = jobs_in(emails, internships_only=False)
        filtered = jobs_in(emails, internships_only=self.settings.job_alert_internships_only)
        if self.dry_run:
            fresh = [j for j in filtered if not self.db.alert_job_seen(j.apply_url)]
        else:
            fresh = [
                j
                for j in filtered
                if self.db.add_alert_job(j.portal, j.company, j.role, j.apply_url, j.location)
            ]
        log.info(
            "Job alerts: scanned %d email(s) over %d day(s): %d opening(s), %d matched, %d new",
            len(emails),
            self.settings.job_alert_days,
            len(all_found),
            len(filtered),
            len(fresh),
        )
        return fresh

    def run(self, limit: int, source: str = "all", on_result: Optional[Reporter] = None) -> list[Result]:
        results: list[Result] = []
        drafted = 0
        attempts = 0
        max_attempts = limit * 6

        def process_target(url: str, src: str, hint: Optional[str]) -> None:
            nonlocal drafted, attempts
            attempts += 1
            res = self.process(url, src, hint)
            if res.outcome == "duplicate":
                attempts -= 1
                return
            results.append(res)
            if on_result:
                on_result(res)
            if res.outcome == "drafted":
                drafted += 1

        for queued_row in self.db.pending_queue(limit * 3):
            if drafted >= limit or attempts >= max_attempts:
                return results
            process_target(queued_row["url"], queued_row["source"], None)

        seen_domains: set[str] = set()
        streams = [provider.iter_leads() for provider in build_providers(self.settings, source)]
        preferred_regions = parse_preferences(self.settings.prefer_regions)
        lead_stream = (
            ranked_interleave(streams, lambda lead: region_rank(lead.regions, preferred_regions))
            if preferred_regions
            else interleave(streams)
        )
        for lead in lead_stream:
            if drafted >= limit or attempts >= max_attempts:
                return results
            try:
                domain = domain_of(lead.url)
            except ValueError:
                continue
            if domain in seen_domains or self.db.is_known(domain):
                continue
            seen_domains.add(domain)
            if lead.founders_url:
                self.founder_pages[domain] = lead.founders_url
            process_target(lead.url, lead.source, lead.name_hint)

        return results
