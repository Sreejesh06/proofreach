"""Job-alert emails (#36): the openings a job portal emails you, read from your own Gmail inbox.

Portals such as Naukri forbid scraping, but they email you the roles that match the alerts you set up
there. With JOB_ALERTS=1, `run` reads those emails (read-only) and lists each new opening in the run
digest with its apply link. An alert names a company but not its website, so these openings are listed
for you to apply to; they don't become drafts. To also write to a company, add its site yourself with
`python main.py add-target <url>`.

One small parser per sender. An email from a sender with no parser is never opened.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup

from src.enrichment.job_boards import _INTERN

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AlertJob:
    portal: str  # "Naukri", "LinkedIn"
    company: str
    role: str
    apply_url: str
    location: str = ""


@dataclass(frozen=True)
class AlertMessage:
    """One email, as the Gmail client hands it over."""
    sender: str  # bare address, lower-cased
    html: str


def _without_query(url: str) -> str:
    """Drop the query string: portal links carry the reader's user id and auto-login tokens there."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def parse_naukri(html: str) -> list[AlertJob]:
    """Naukri's "Jobs matching your job alert" email: one card per job.

    Each card links to naukri.com/jd/job-listings-...; the link that holds the title sits in a small
    table whose text reads title, company, (rating), location.
    """
    jobs: list[AlertJob] = []
    for link in BeautifulSoup(html, "html.parser").select('a[href*="naukri.com/jd/job-listings-"]'):
        if link.find("table"):  # the same link also wraps the whole card; that one isn't the title
            continue
        card = link.find_parent("table")
        role = link.get_text(" ", strip=True)
        texts = list(card.stripped_strings) if card else []
        if not role or len(texts) < 2:
            continue
        place = card.select_one("td.cart_subheading")
        jobs.append(AlertJob("Naukri", texts[1], role, _without_query(link["href"]),
                             place.get_text(" ", strip=True) if place else ""))
    return jobs


_LINKEDIN_JOB = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)")


def parse_linkedin(html: str) -> list[AlertJob]:
    """LinkedIn's job emails ("New jobs similar to ..."): one card per job.

    A card links to linkedin.com/comm/jobs/view/<id>/ three times: the logo, the whole card, and the
    title on its own. The title link sits in a small table whose text reads title, then
    "Company · Location". The email's heading links to a job too, but has no such line and is left out.
    """
    jobs: list[AlertJob] = []
    seen: set[str] = set()
    for link in BeautifulSoup(html, "html.parser").find_all("a", href=_LINKEDIN_JOB):
        job_id = _LINKEDIN_JOB.search(link["href"]).group(1)
        role = link.get_text(" ", strip=True)
        card = link.find_parent("table")
        texts = list(card.stripped_strings) if card else []
        # the title link: its text is the first line of its table, and "Company · Location" follows
        if job_id in seen or not role or len(texts) != 2 or texts[0] != role or "·" not in texts[1]:
            continue
        company, _, place = (part.strip() for part in texts[1].partition("·"))
        if not company:
            continue
        seen.add(job_id)
        # the plain job page: no /comm/ (LinkedIn's email click tracking) and no tracking query
        jobs.append(AlertJob("LinkedIn", company, role, f"https://www.linkedin.com/jobs/view/{job_id}/", place))
    return jobs


_INTERNSHALA_DETAIL = re.compile(r"internshala\.com/(?:internship|job)/detail/[^\s\"'<>]+", re.I)


def parse_internshala(html: str) -> list[AlertJob]:
    """Internshala's internship/job alert emails (#82): one card per opening.

    Cards link to `internshala.com/internship/detail/<slug>` (with tracking query params); the card text
    contains the role title, company name, and location (`Work From Home` normalized to `Remote`).
    """
    jobs: list[AlertJob] = []
    seen: set[str] = set()
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.find_all("a", href=_INTERNSHALA_DETAIL):
        if link.find("table"):
            continue
        raw_href = link.get("href") or ""
        clean_url = _without_query(raw_href)
        if not clean_url.startswith(("http://", "https://")):
            clean_url = "https://" + clean_url.lstrip("/")
        role = link.get_text(" ", strip=True)
        if not role or role.lower() in {"view details", "apply now", "view internship", "know more"}:
            continue
        if clean_url in seen:
            continue

        container = link.find_parent(["table", "div", "tr", "li"])
        company = ""
        place = ""
        if container is not None:
            comp_el = container.select_one(".company_name, .company-name, [data-company], p.company")
            loc_el = container.select_one(".location, .locations, [data-location], span.location")
            if comp_el:
                company = comp_el.get_text(" ", strip=True)
            if loc_el:
                place = loc_el.get_text(" ", strip=True)

            if not company or not place:
                texts = [
                    t.strip()
                    for t in container.stripped_strings
                    if t.strip()
                    and t.strip() != role
                    and t.strip().lower() not in {"view details", "apply now", "view internship", "actively hiring"}
                ]
                if not company and texts:
                    company = texts[0]
                if not place and len(texts) >= 2:
                    for cand in texts[1:]:
                        if not re.search(r"₹|\bstipend\b|\bmonth|\bweek|\bapply\s+by\b", cand, re.I):
                            place = cand
                            break

        if not company:
            continue
        if re.search(r"\bwork\s+from\s+home\b", place, re.I):
            place = "Remote"
        place = re.sub(r"^location\s*:\s*", "", place, flags=re.I).strip()
        seen.add(clean_url)
        jobs.append(AlertJob("Internshala", company, role, clean_url, place))
    return jobs


# sender address -> parser. Add a portal here once you have one of its real alert emails to test with.
PARSERS: dict[str, Callable[[str], list[AlertJob]]] = {
    "naukrialerts@naukri.com": parse_naukri,
    "jobs-noreply@linkedin.com": parse_linkedin,
    "student@internshala.com": parse_internshala,
    "noreply@internshala.com": parse_internshala,
    "alerts@internshala.com": parse_internshala,
}


def gmail_query(days: int) -> str:
    return f"from:({' OR '.join(PARSERS)}) newer_than:{max(days, 1)}d"


def is_internship(title: str) -> bool:
    return bool(_INTERN.search(title))


def jobs_in(messages: Iterable[AlertMessage], *, internships_only: bool = True) -> list[AlertJob]:
    """Every opening in these emails, newest email first, each apply link once."""
    seen: set[str] = set()
    jobs: list[AlertJob] = []
    for message in messages:
        parser = PARSERS.get(message.sender)
        if parser is None:
            continue
        try:
            found = parser(message.html)
        except Exception as exc:  # a portal changed its email layout: lose that email, not the run
            log.warning("Could not read a job-alert email from %s: %s", message.sender, exc)
            continue
        for job in found:
            if job.apply_url in seen or (internships_only and not is_internship(job.role)):
                continue
            seen.add(job.apply_url)
            jobs.append(job)
    return jobs
