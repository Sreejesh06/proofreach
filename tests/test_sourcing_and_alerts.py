"""Clean-room unit tests for WarmKnock startup discovery connectors and inbox alert parsers."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterator

import httpx

from warmknock.config import Settings
from warmknock.sourcing.base import BaseSourcingProvider, Lead, parse_preferences, region_rank
from warmknock.sourcing.hacker_news import HackerNewsProvider, parse_job_comment
from warmknock.sourcing.job_alerts import (
    AlertJob,
    AlertMessage,
    gmail_query,
    is_internship,
    jobs_in,
    parse_internshala,
    parse_linkedin,
    parse_naukri,
)
from warmknock.sourcing.launch_hn import LaunchHNProvider, parse_launch
from warmknock.sourcing.product_hunt import ProductHuntProvider
from warmknock.sourcing.yc_directory import YCDirectoryProvider, parse_regions, select_companies, yc_founders

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "job_alerts"


class _StaticStreamProvider(BaseSourcingProvider):
    name = "static_test"

    def __init__(self, items: list[Lead]) -> None:
        self._items = items

    def iter_leads(self) -> Iterator[Lead]:
        yield from self._items


def test_preferences_and_region_ranking_preserve_exact_order() -> None:
    prefs = parse_preferences(" India , Remote , india , , Europe ")
    assert prefs == ("india", "remote", "europe")
    assert region_rank(("Partly Remote", "India"), prefs) == 0
    assert region_rank(("Remote",), prefs) == 1
    assert region_rank(("Partly Remote",), prefs) == len(prefs)


def test_base_sourcing_provider_fetch_respects_limit() -> None:
    leads = [
        Lead(url="https://northstar.example", source="yc", name_hint="Northstar"),
        Lead(url="https://kestrel.io", source="yc", name_hint="Kestrel"),
        Lead(url="https://orbitdb.dev", source="yc", name_hint="OrbitDB"),
    ]
    provider = _StaticStreamProvider(leads)
    assert len(provider.fetch(2)) == 2
    assert provider.fetch(0) == []


def test_yc_select_companies_filters_and_ranks_by_preference_and_recency() -> None:
    catalog = [
        {
            "name": "Northstar Runtime",
            "website": "https://northstar.example",
            "status": "Active",
            "isHiring": True,
            "team_size": 8,
            "regions": ["America / Canada"],
            "launched_at": 1700000100,
        },
        {
            "name": "Kestrel Systems",
            "website": "https://kestrel.io",
            "status": "Active",
            "isHiring": True,
            "team_size": 12,
            "regions": ["India", "Remote"],
            "launched_at": 1700000050,
        },
        {
            "name": "OrbitDB",
            "website": "https://orbitdb.dev",
            "status": "Active",
            "isHiring": True,
            "team_size": 6,
            "regions": ["Remote"],
            "launched_at": 1700000200,
        },
        {
            "name": "Oversized Corp",
            "website": "https://oversized.example",
            "status": "Active",
            "isHiring": True,
            "team_size": 90,
            "regions": ["India"],
            "launched_at": 1700000999,
        },
        {
            "name": "Inactive Co",
            "website": "https://inactive.example",
            "status": "Inactive",
            "isHiring": True,
            "team_size": 4,
            "regions": ["Remote"],
        },
    ]
    selected = select_companies(
        catalog,
        max_team_size=25,
        regions=parse_regions("India, Remote, America / Canada"),
        prefer=parse_preferences("India, Remote"),
    )
    assert [row["name"] for row in selected] == [
        "Kestrel Systems",
        "OrbitDB",
        "Northstar Runtime",
    ]


def test_yc_provider_and_founder_html_extraction() -> None:
    feed_payload = [
        {
            "name": "**Kestrel**",
            "website": "https://kestrel.io",
            "url": "https://www.ycombinator.com/companies/kestrel",
            "batch": "W26",
            "one_liner": "Deterministic edge queues for Python services",
            "status": "Active",
            "isHiring": True,
            "team_size": 7,
            "regions": ["Remote"],
            "launched_at": 1760000000,
        }
    ]
    inertia_payload = {
        "props": {
            "company": {
                "founders": [
                    {"full_name": "Rohan Nair", "title": "Co-Founder & CTO"},
                    {"full_name": "Meera Sen", "title": "Co-Founder & CEO"},
                ]
            }
        }
    }
    escaped_json = json.dumps(inertia_payload).replace('"', "&quot;")
    profile_html = f'<html><body><div id="app" data-page="{escaped_json}"></div></body></html>'

    def handler(request: httpx.Request) -> httpx.Response:
        if "hiring.json" in str(request.url):
            return httpx.Response(200, json=feed_payload)
        return httpx.Response(200, text=profile_html)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    cfg = Settings()

    leads = list(YCDirectoryProvider(cfg, client=client).iter_leads())
    assert len(leads) == 1
    assert leads[0].url == "https://kestrel.io"
    assert leads[0].name_hint == "Kestrel"
    assert leads[0].founders_url == "https://www.ycombinator.com/companies/kestrel"

    founders = yc_founders("https://www.ycombinator.com/companies/kestrel", client)
    assert founders == [
        ("Meera Sen", "Co-Founder & CEO"),
        ("Rohan Nair", "Co-Founder & CTO"),
    ]


def test_hacker_news_comment_parser_and_provider_dedupes_leads() -> None:
    matching_html = (
        "OrbitDB | Backend &amp; Python Intern | REMOTE | Full-time or Intern<p>"
        'We build distributed storage engines. <a href="https://github.com/orbitdb">GitHub</a> '
        '<a href="https://orbitdb.dev/careers">Apply at orbitdb.dev</a></p>'
    )
    onsite_only_html = 'Quarry | Backend Engineer | Onsite NYC <a href="https://quarrycloud.io">site</a>'

    parsed = parse_job_comment(matching_html)
    assert parsed is not None
    assert parsed.url == "https://orbitdb.dev/careers"
    assert parsed.name_hint == "OrbitDB"
    assert parsed.regions == ("Remote",)
    assert parse_job_comment(onsite_only_html) is None

    now_ts = int(time.time())

    def hn_handler(request: httpx.Request) -> httpx.Response:
        tags = request.url.params.get("tags", "")
        if "author_whoishiring" in tags:
            return httpx.Response(
                200,
                json={"hits": [{"objectID": "42001", "title": "Ask HN: Who is hiring? (November 2026)"}]},
            )
        return httpx.Response(
            200,
            json={
                "hits": [
                    {
                        "objectID": "99001",
                        "parent_id": 42001,
                        "created_at_i": now_ts - 60,
                        "comment_text": matching_html,
                    },
                    {
                        "objectID": "99002",
                        "parent_id": 99001,
                        "created_at_i": now_ts - 30,
                        "comment_text": matching_html,
                    },
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(hn_handler))
    leads = list(HackerNewsProvider(Settings(), client=client).iter_leads())
    assert len(leads) == 1
    assert leads[0].url == "https://orbitdb.dev/careers"


def test_launch_hn_and_product_hunt_providers() -> None:
    story = {
        "title": "Launch HN: Northstar (YC S26) - Sandboxed WASM workers for Python",
        "url": "https://northstar.example/launch",
    }
    lead = parse_launch(story)
    assert lead is not None
    assert lead.name_hint == "Northstar"
    assert parse_launch({"title": "Launch HN: RepoOnly (YC S26)", "url": "https://github.com/org/repo"}) is None

    def launch_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"hits": [story], "nbPages": 1})

    launch_leads = list(LaunchHNProvider(Settings(), client=httpx.Client(transport=httpx.MockTransport(launch_handler))).iter_leads())
    assert [item.url for item in launch_leads] == ["https://northstar.example/launch"]

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <title>Valence Trace</title>
        <link href="https://www.producthunt.com/posts/valence-trace"/>
        <summary type="html">&lt;p&gt;Zero-overhead OpenTelemetry profiler&lt;/p&gt;</summary>
      </entry>
    </feed>"""

    def ph_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if url_str == "https://www.producthunt.com/feed":
            return httpx.Response(200, content=atom_xml.encode("utf-8"))
        if "/posts/valence-trace" in url_str:
            return httpx.Response(200, text='<a href="/r/p/555">Visit Website</a>')
        if "/r/p/555" in url_str:
            return httpx.Response(
                302,
                headers={"Location": "https://valencelabs.dev/?utm_source=producthunt&ref=producthunt&plan=oss"},
            )
        if "valencelabs.dev" in url_str:
            return httpx.Response(200, text="ok")
        return httpx.Response(404)

    ph_client = httpx.Client(transport=httpx.MockTransport(ph_handler), follow_redirects=True)
    ph_leads = list(ProductHuntProvider(Settings(), client=ph_client).iter_leads())
    assert len(ph_leads) == 1
    assert ph_leads[0].url == "https://valencelabs.dev/?plan=oss"
    assert ph_leads[0].name_hint == "Valence Trace"


def test_job_alert_parsers_strip_tracking_and_filter_internships() -> None:
    linkedin_html = (FIXTURES_DIR / "linkedin_alert_sample.html").read_text(encoding="utf-8")
    naukri_html = (FIXTURES_DIR / "naukri_alert_sample.html").read_text(encoding="utf-8")
    internshala_html = (FIXTURES_DIR / "internshala_alert.html").read_text(encoding="utf-8")

    li_jobs = parse_linkedin(linkedin_html)
    assert li_jobs == [
        AlertJob(
            portal="LinkedIn",
            company="Kestrel Systems",
            role="Platform Engineering Intern",
            apply_url="https://www.linkedin.com/jobs/view/8811002/",
            location="Bengaluru (Remote)",
        ),
        AlertJob(
            portal="LinkedIn",
            company="Valence Cloud",
            role="Principal Account Manager",
            apply_url="https://www.linkedin.com/jobs/view/8811003/",
            location="Mumbai",
        ),
    ]

    nk_jobs = parse_naukri(naukri_html)
    assert nk_jobs == [
        AlertJob(
            portal="Naukri",
            company="OrbitDB Labs",
            role="Backend Software Engineering Intern",
            apply_url="https://www.naukri.com/jd/job-listings-backend-intern-orbitdb-77001",
            location="Hyderabad, Remote",
        ),
        AlertJob(
            portal="Naukri",
            company="Quarry Analytics",
            role="Enterprise Sales Lead",
            apply_url="https://www.naukri.com/jd/job-listings-enterprise-sales-lead-77002",
            location="Pune",
        ),
    ]

    is_jobs = parse_internshala(internshala_html)
    assert len(is_jobs) == 3
    assert is_internship("Backend Software Engineering Intern") is True
    assert is_internship("Internal Tools Architect") is False

    query = gmail_query(4)
    assert "newer_than:4d" in query
    assert "jobs-noreply@linkedin.com" in query

    combined = jobs_in(
        [
            AlertMessage("jobs-noreply@linkedin.com", linkedin_html),
            AlertMessage("naukrialerts@naukri.com", naukri_html),
            AlertMessage("unknown@example.org", "<p>ignored</p>"),
        ],
        internships_only=True,
    )
    assert [j.company for j in combined] == ["Kestrel Systems", "OrbitDB Labs"]
    assert all("?" not in j.apply_url for j in combined)
