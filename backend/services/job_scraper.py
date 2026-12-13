import re
from typing import Optional

from bs4 import BeautifulSoup

from services import budget, paid_api

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _extract_domain(company_name: str) -> Optional[str]:
    """Best-effort domain from company name."""
    slug = re.sub(r"[^a-z0-9]", "", company_name.lower())
    return f"{slug}.com" if slug else None


async def scrape_linkedin_job(url: str) -> dict:
    """
    Fetch a LinkedIn job posting and extract structured fields.
    Returns a dict ready to POST to /leads/.
    Falls back to empty strings if LinkedIn blocks the request.
    """
    async with paid_api.client(
        "web", "job_fetch", headers=HEADERS, timeout=20, follow_redirects=True
    ) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            html = resp.text
        except budget.BudgetExceeded:
            raise
        except Exception:
            return _empty_result(url)

    soup = BeautifulSoup(html, "html.parser")

    # Job title
    title = (
        _text(soup.find("h1", {"class": re.compile(r"job-title|topcard__title", re.I)}))
        or _text(soup.find("h1"))
        or ""
    )

    # Company name
    company = (
        _text(soup.find("a", {"class": re.compile(r"topcard__org-name|company-name", re.I)}))
        or _text(soup.find("span", {"class": re.compile(r"topcard__flavor", re.I)}))
        or ""
    )

    # Job description body
    jd_div = soup.find(
        "div", {"class": re.compile(r"description__text|show-more-less-html", re.I)}
    ) or soup.find("div", {"id": re.compile(r"job-details", re.I)})
    raw_jd = jd_div.get_text(separator="\n", strip=True) if jd_div else ""

    # Tech stack tags
    tech_stack = _extract_tech_stack(raw_jd)

    # Company domain
    company_domain = _extract_domain(company) if company else None

    return {
        "company_name": company or "Unknown",
        "job_title": title or "Unknown",
        "job_url": url,
        "source": "linkedin",
        "raw_jd": raw_jd,
        "tech_stack": tech_stack,
        "company_domain": company_domain,
    }


TECH_KEYWORDS = [
    "Microsoft Fabric",
    "Power BI",
    "Synapse",
    "Azure Data Factory",
    "OneLake",
    "Delta Lake",
    "PySpark",
    "Databricks",
    "Purview",
    "IoT",
    "Azure IoT",
    "Data Governance",
    "medallion",
    "dbt",
]


def _extract_tech_stack(text: str) -> list[str]:
    found = []
    for kw in TECH_KEYWORDS:
        if kw.lower() in text.lower():
            found.append(kw)
    return found


def _text(tag) -> Optional[str]:
    return tag.get_text(strip=True) if tag else None


def _empty_result(url: str) -> dict:
    return {
        "company_name": "",
        "job_title": "",
        "job_url": url,
        "source": "linkedin",
        "raw_jd": "",
        "tech_stack": [],
        "company_domain": None,
    }
