from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import httpx
import pytest
from pydantic import ValidationError

from warmknock.config import Settings
from warmknock.db import Database
from warmknock.enrichment.email_finder import EmailResult
from warmknock.gdocs_client import publish_research_doc, render_research_markdown
from warmknock.intelligence.extractor import CompanyProfile, Extractor
from warmknock.intelligence.scraper import ScrapedPage
from warmknock.outreach.generator import generate_email, generate_followup, generate_linkedin
from warmknock.pipeline import Pipeline
from warmknock.profile import load_profile
from warmknock.research import (
    CompanyResearch,
    LiveIntelCollector,
    find_filler_violations,
    has_uppercase_outside_urls,
    to_lowercase_preserving_urls,
)

ROOT = Path(__file__).resolve().parent.parent  # repository root


SAMPLE_RESEARCH = {
    "company_stand": "Kestrel builds automated monorepo release notes and changelog webhooks for engineering teams.",
    "realtime_signals": [
        "Open issue kestrel-hq/sdk#14 (2026-11-12): webhook retries duplicate changelog entries on 502 timeouts",
        "Launch HN thread highlighted demand for GitLab and self-hosted runner support",
    ],
    "stack_and_architecture": ["TypeScript SDK", "GitHub App webhooks", "PostgreSQL"],
    "flaws_and_gaps": [
        "Webhook delivery lacks idempotency keys when downstream CI runners time out (kestrel-hq/sdk#14).",
        "Docs show per-repo config files with no workspace-wide policy inheritance across monorepo packages.",
        "No latency or token telemetry view for teams running custom release-note prompts.",
    ],
    "contribution_plan": [
        "Ship idempotent webhook replay + rollback state machines, drawing directly on Drake's MCP proxy rollback layer.",
        "Add prompt/token latency telemetry similar to Orythm's PostgreSQL interaction pipeline.",
    ],
    "call_questions": [
        "How are you deduplicating webhook deliveries across squashed merge commits right now?",
        "Are customers asking for self-hosted runner execution or hosted GitHub App webhooks?",
        "What is the sharpest bottleneck in monorepo package graph detection today?",
    ],
    "email_format_archetype": "repo_issue_teardown",
    "alignment_rationale": "Open SDK webhook retry bug maps directly to Drake's rollback/policy proxy and ContextOps.",
    "email_subject": "kestrel webhook idempotency / sdk#14",
    "email_body": (
        "hey ada,\n\n"
        "was digging through kestrel's monorepo changelog flow and spotted kestrel-hq/sdk issue 14 around duplicate "
        "entries firing when webhook retries hit 502s.\n\n"
        "- an idempotency ledger keyed on commit-range sha + delivery window fixes the double-post without blocking "
        "manual re-runs\n"
        "- i built a similar policy + rollback layer in drake (https://github.com/Bit-Aura/drake) and shipped "
        "watch-cache invalidation fixes upstream in headlamp and kubernetes node-readiness-controller\n\n"
        "i'm sreejesh, a cse undergrad in india and research intern at iit bombay. would you be open to a quick "
        "15-min call thu or fri to walk through how i'd ship this and help out on the backend?\n\n"
        "portfolio: https://www.sreejesh06.me\n"
        "github: https://github.com/Sreejesh06\n\n"
        "sreejesh"
    ),
}


def test_lowercase_preserves_case_sensitive_urls():
    raw = (
        "Hey Ada, check https://GitHub.com/Sreejesh06/contextOps, "
        "https://docs.google.com/document/d/1AbCdEfGhIjK/edit! Best, Sreejesh"
    )
    out = to_lowercase_preserving_urls(raw)
    assert out.startswith("hey ada, check https://github.com/Sreejesh06/contextOps,")
    assert "https://docs.google.com/document/d/1AbCdEfGhIjK/edit" in out
    assert out.endswith("best, sreejesh")
    assert not has_uppercase_outside_urls(out)


def test_filler_and_call_cta_validators_enforce_hard_rules():
    good = CompanyResearch.model_validate(SAMPLE_RESEARCH)
    assert not has_uppercase_outside_urls(good.email_subject)
    assert not has_uppercase_outside_urls(good.email_body)
    assert find_filler_violations(good.email_body) == []
    assert "https://github.com/Bit-Aura/drake" in good.email_body

    # Rejects banned filler buzzwords
    with pytest.raises(ValidationError, match="filler"):
        CompanyResearch.model_validate({
            **SAMPLE_RESEARCH,
            "email_body": SAMPLE_RESEARCH["email_body"].replace("was digging through", "i was thrilled and impressed by"),
        })

    # Rejects missing call CTA
    with pytest.raises(ValidationError, match="schedule a call"):
        CompanyResearch.model_validate({
            **SAMPLE_RESEARCH,
            "email_body": (
                "hey ada,\n\n"
                "spotted kestrel-hq/sdk issue 14 around duplicate entries when webhook retries hit 502s. "
                "i built a policy and rollback proxy in drake (https://github.com/Bit-Aura/drake) and shipped "
                "643+ upstream fixes across kubernetes and headlamp. i'm sreejesh, a cse undergrad and iit bombay "
                "research intern, and i'd love to contribute to your backend team this semester.\n\n"
                "github: https://github.com/Sreejesh06\nsreejesh"
            ),
        })


def test_live_intel_collector_gathers_subpages_github_hn_and_news():
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == "https://kestrel.dev":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><body><a href="/changelog">Changelog</a><a href="https://github.com/kestrel-hq/sdk">GH</a></body></html>',
            )
        if url == "https://kestrel.dev/changelog":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<html><body><h1>Changelog</h1><p>" + ("Released monorepo diffing v0.4. " * 10) + "</p></body></html>",
            )
        if "api.github.com/users/kestrel-hq/repos" in url:
            return httpx.Response(200, json=[{
                "name": "sdk", "fork": False, "language": "TypeScript",
                "stargazers_count": 42, "pushed_at": "2026-11-20T10:00:00Z", "description": "Kestrel TS SDK",
            }])
        if "api.github.com/repos/kestrel-hq/sdk/issues" in url:
            return httpx.Response(200, json=[
                {"number": 14, "title": "Duplicate webhook on 502 retry", "created_at": "2026-11-12T00:00:00Z", "labels": [{"name": "bug"}]},
                {"number": 15, "title": "PR not an issue", "pull_request": {}},
            ])
        if "hn.algolia.com" in url:
            return httpx.Response(200, json={"hits": [{
                "title": "Launch HN: Kestrel", "created_at": "2026-10-05T00:00:00Z", "points": 88, "objectID": "999",
            }]})
        if "news.google.com/rss" in url:
            rss = """<?xml version="1.0"?><rss version="2.0"><channel><item>
            <title>Kestrel raises seed round</title><link>https://example.com/news</link>
            <pubDate>Mon, 10 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>"""
            return httpx.Response(200, text=rss)
        return httpx.Response(404)

    collector = LiveIntelCollector(Settings(_env_file=None), client=httpx.Client(transport=httpx.MockTransport(handler)))
    intel = collector.collect("https://kestrel.dev", "kestrel.dev", "Kestrel")
    assert len(intel.tech_pages) == 1 and "monorepo diffing" in intel.tech_pages[0][1]
    assert intel.github_owner == "kestrel-hq"
    assert len(intel.github_open_issues) == 1 and "kestrel-hq/sdk#14" in intel.github_open_issues[0]
    assert any("Launch HN: Kestrel" in m for m in intel.hn_mentions)
    assert any("Kestrel raises seed round" in n for n in intel.news_items)


def test_gdocs_publisher_writes_markdown_and_extracts_doc_link(tmp_path: Path):
    fake_gdocs = tmp_path / "gdocs"
    fake_gdocs.write_text(
        "#!/bin/sh\necho 'Imported markdown.'\necho 'Link: https://docs.google.com/document/d/1TestDocId999/edit'\n",
        encoding="utf-8",
    )
    os.chmod(fake_gdocs, 0o755)

    company = CompanyProfile(
        company_name="Kestrel", one_line_summary="Changelogs.", core_domain="DevTools",
        founder_first_name="Ada", personalized_hook="I was curious how Kestrel diffs packages.",
    )
    research = CompanyResearch.model_validate(SAMPLE_RESEARCH)
    settings = Settings(
        _env_file=None,
        create_research_gdoc=True,
        gdocs_bin=str(fake_gdocs),
        research_dir=tmp_path / "research",
    )
    res = publish_research_doc("kestrel.dev", "https://kestrel.dev", company, research, settings, to_email="ada@kestrel.dev")
    assert res.gdoc_url == "https://docs.google.com/document/d/1TestDocId999/edit"
    assert res.local_path.is_file()
    md = render_research_markdown("kestrel.dev", "https://kestrel.dev", company, research)
    assert "## 4. High-Leverage Engineering Bottlenecks & Edge Cases" in md
    assert "Proposal" in md
    assert "\n>" not in md  # no blockquotes so gdocs import-md converts cleanly


def test_sreejesh_profile_and_bespoke_pipeline_end_to_end(tmp_path: Path):
    fixture_profile_path = tmp_path / "profile.json"
    fixture_profile_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "name": "Sreejesh S",
                "email": "candidate@example.dev",
                "intro": "a CSE undergrad in India and research intern at IIT Bombay",
                "role_pitch": "a Backend or AI Agents Engineering Intern.",
                "experience": "643+ upstream CNCF & Linux Foundation commits across Kubernetes and Headlamp.",
                "stack": "Go, Python, TypeScript, PostgreSQL, Redis, Kubernetes",
                "portfolio": "https://www.sreejesh06.me",
                "github": "https://github.com/Sreejesh06",
                "email_style": "bespoke",
                "lowercase": True,
                "voice": "lowercase",
                "shipped_systems": [
                    {
                        "name": "Drake",
                        "url": "https://github.com/Bit-Aura/drake",
                        "domains": ["DevTools", "AI Agents"],
                        "summary": "Policy-enforced MCP proxy with deterministic rollback.",
                    }
                ],
                "proof_metrics": ["643+ CNCF & Linux Foundation Commits", "IIT Bombay Research Intern"],
            }
        ),
        encoding="utf-8",
    )
    profile = load_profile(fixture_profile_path)
    assert profile.name == "Sreejesh S"
    assert profile.email_style == "bespoke" and profile.lowercase is True

    fake_gdocs = tmp_path / "gdocs"
    fake_gdocs.write_text(
        "#!/bin/sh\necho 'Link: https://docs.google.com/document/d/1LiveResearchDoc/edit'\n",
        encoding="utf-8",
    )
    os.chmod(fake_gdocs, 0o755)

    company_dict = {
        "company_name": "Kestrel", "one_line_summary": "Automated changelogs for monorepos.",
        "core_domain": "DevTools", "stage": "pre-seed/seed",
        "founder_first_name": "Ada", "founder_last_name": "Lovelace",
        "personalized_hook": "I was curious how Kestrel diffs release notes across monorepo packages.",
    }
    replies = iter([NS(text=json.dumps(company_dict)), NS(text=json.dumps(SAMPLE_RESEARCH))])
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="fake-key",
        create_research_gdoc=True,
        gdocs_bin=str(fake_gdocs),
        research_dir=tmp_path / "research",
    )
    extractor = Extractor(settings, client=NS(models=NS(generate_content=lambda **kw: next(replies))))

    pipe = Pipeline.__new__(Pipeline)
    pipe.settings = settings
    pipe.db = Database(tmp_path / "outreach.db")
    pipe.dry_run = False
    pipe.include_large = False
    pipe.run_id = "2026-11-28T08:00:00Z"
    pipe.traces = []
    pipe.profile = profile
    pipe.scraper = NS(fetch=lambda url: ScrapedPage(
        url=url, domain="kestrel.dev", text="Kestrel by Co-founder Ada Lovelace.", pages=[url],
    ))
    pipe.extractor = extractor
    pipe.finder = NS(find=lambda *a: EmailResult("ada@kestrel.dev", "mailto", "on site"))
    pipe.boards = NS(check=lambda b: None)
    pipe.company_facts = NS(enabled=False, lookup=lambda d: None)
    pipe.founder_pages = {}
    pipe.yc_client = None
    created_drafts = []
    pipe.gmail = NS(create_draft=lambda to, subj, body: created_drafts.append((to, subj, body)) or "draft-42")
    pipe.researcher = NS(research_and_draft=lambda *a, **kw: (CompanyResearch.model_validate(SAMPLE_RESEARCH), None))

    # Re-seed 1 reply since pipe.researcher is mocked directly above
    replies = iter([NS(text=json.dumps(company_dict))])
    extractor.client = NS(models=NS(generate_content=lambda **kw: next(replies)))

    res = pipe.process("https://kestrel.dev", "yc")
    assert res.outcome == "drafted"
    assert res.research_doc_url == "https://docs.google.com/document/d/1LiveResearchDoc/edit"
    assert not has_uppercase_outside_urls(res.draft.subject)
    assert not has_uppercase_outside_urls(res.draft.body)
    assert "https://github.com/Bit-Aura/drake" in res.draft.body
    assert res.linkedin is not None and not has_uppercase_outside_urls(res.linkedin.note)

    saved_row = pipe.db.drafted()[0]
    assert saved_row["research_doc_url"] == "https://docs.google.com/document/d/1LiveResearchDoc/edit"

    followup = generate_followup("Kestrel", "Ada Lovelace", profile, datetime(2026, 11, 20, tzinfo=timezone.utc), res.draft.subject)
    assert not has_uppercase_outside_urls(followup.subject)
    assert not has_uppercase_outside_urls(followup.body)
    assert generate_email(CompanyProfile(**company_dict), profile).body.startswith("hey ada,")
    assert generate_linkedin(CompanyProfile(**company_dict), profile).note.startswith("hey ada,")
