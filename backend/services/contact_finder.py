import logging
import os
import re
import urllib.parse
from typing import Any, Dict, Optional

import pycountry

from services import budget, paid_api, providers
from services.errors import ProviderError

logger = logging.getLogger(__name__)

APOLLO_URL = "https://api.apollo.io/v1"
HUNTER_URL = "https://api.hunter.io/v2"

DECISION_MAKER_TITLES = [
    "Head of Data",
    "VP Data",
    "VP Analytics",
    "Chief Data Officer",
    "Director of Data",
    "Director Analytics",
    "Head of Analytics",
    "Data Engineering Manager",
    "CTO",
    "VP Engineering",
    "Director of IT",
]

# Heuristics: auto-generated domains contain these slugs and are likely fake
_FAKE_DOMAIN_SIGNALS = [
    "ltd",
    "inc",
    "corp",
    "llc",
    "systems",
    "solutions",
    "technologies",
    "services",
    "consulting",
    "group",
    "enterprise",
    "international",
]


async def _resolve_domain(company_name: str, company_domain: str, hunter_key: str) -> str:
    """Use Hunter.io company-name search to get the real domain when the stored one looks auto-generated."""
    if company_domain:
        # Long slugs like "huskyinjectionmoldingsystemsltd.com" are fake
        bare = company_domain.split(".")[0]
        looks_fake = len(bare) > 30 or any(s in bare for s in _FAKE_DOMAIN_SIGNALS)
        if not looks_fake:
            return company_domain

    if not hunter_key or not company_name:
        return company_domain or ""

    try:
        async with paid_api.client("hunter", "enrich", timeout=10) as client:
            resp = await client.get(
                f"{HUNTER_URL}/domain-search",
                params={"company": company_name, "api_key": hunter_key, "limit": 1},
            )
            if resp.status_code == 200:
                found = resp.json().get("data", {}).get("domain", "")
                if found:
                    return found
    except budget.BudgetExceeded:
        raise
    except Exception:
        pass

    return company_domain or ""


async def enrich_from_apollo(
    company_domain: str,
    company_name: str = "",
    api_key: Optional[str] = None,
    strict: bool = False,
) -> Optional[Dict[str, Any]]:
    """Apollo people/search — filters by decision-maker titles, returns top result."""
    key = api_key or os.environ.get("APOLLO_API_KEY", "")
    if not key:
        return None

    base_payload: dict = {"page": 1, "per_page": 1}
    if company_domain:
        base_payload["q_organization_domains"] = company_domain
    elif company_name:
        base_payload["q_organization_name"] = company_name
    else:
        return None

    async def _search(extra: dict) -> list:
        payload = {**base_payload, **extra}
        async with paid_api.client("apollo", "enrich", timeout=15) as client:
            resp = await client.post(
                f"{APOLLO_URL}/people/search",
                json=payload,
                headers={"X-Api-Key": key, "Content-Type": "application/json"},
            )
            if resp.status_code not in (200, 201):
                if strict:
                    raise ProviderError(f"Apollo returned HTTP {resp.status_code}")
                return []
            return resp.json().get("people", [])

    # Try with title filter first, then relax to seniority-only
    people = await _search({"person_titles": DECISION_MAKER_TITLES[:8]})
    if not people:
        people = await _search({"person_seniorities": ["vp", "director", "c_suite", "head"]})
    if not people:
        return None

    person = people[0]
    phones = person.get("phone_numbers") or []
    return {
        "source": "apollo",
        "first_name": person.get("first_name"),
        "last_name": person.get("last_name"),
        "email": person.get("email"),
        "email_confidence": _confidence_to_float(person.get("email_status")),
        "title": person.get("title"),
        "linkedin_url": person.get("linkedin_url"),
        "seniority": person.get("seniority"),
        "department": (person.get("departments") or [None])[0],
        "phone": phones[0].get("sanitized_number") if phones else None,
        "country": country_code(
            person.get("country") or (person.get("organization") or {}).get("country")
        ),
        "raw_payload": person,
    }


async def enrich_from_hunter(
    company_domain: str,
    company_name: str = "",
    api_key: Optional[str] = None,
    strict: bool = False,
) -> Optional[Dict[str, Any]]:
    """Hunter.io domain/company search — picks highest-seniority contact."""
    key = api_key or os.environ.get("HUNTER_API_KEY", "")
    if not key:
        return None

    params: dict = {"api_key": key, "limit": 10}
    if company_domain:
        params["domain"] = company_domain
    elif company_name:
        params["company"] = company_name
    else:
        return None

    async with paid_api.client("hunter", "enrich", timeout=15) as client:
        resp = await client.get(f"{HUNTER_URL}/domain-search", params=params)
        if resp.status_code != 200:
            if strict:
                raise ProviderError(f"Hunter returned HTTP {resp.status_code}")
            return None
        data = resp.json()

    emails = data.get("data", {}).get("emails", [])
    if not emails:
        return None

    best = _pick_best_contact(emails)
    return {
        "source": "hunter",
        "first_name": best.get("first_name"),
        "last_name": best.get("last_name"),
        "email": best.get("value"),
        "email_confidence": (best.get("confidence") or 0) / 100,
        "title": best.get("position"),
        "linkedin_url": best.get("linkedin"),
        "seniority": None,
        "department": best.get("department"),
        "phone": None,
        "country": country_code(best.get("country") or data.get("data", {}).get("country")),
        "raw_payload": best,
    }


async def enrich_email_by_name(
    first_name: str,
    last_name: str,
    company_domain: str,
    company_name: str = "",
    api_key: Optional[str] = None,
) -> Optional[str]:
    """
    Hunter Email Finder — given a known name + domain, returns a verified email.
    Costs 1 Hunter credit. Returns email string or None.
    """
    key = api_key or os.environ.get("HUNTER_API_KEY", "")
    if not key or not first_name or not last_name:
        return None

    params: dict = {
        "first_name": first_name,
        "last_name": last_name,
        "api_key": key,
    }
    if company_domain:
        params["domain"] = company_domain
    elif company_name:
        params["company"] = company_name
    else:
        return None

    try:
        async with paid_api.client("hunter", "enrich", timeout=15) as client:
            resp = await client.get(f"{HUNTER_URL}/email-finder", params=params)
            if resp.status_code != 200:
                logger.warning(
                    f"Hunter email-finder returned {resp.status_code} for {first_name} {last_name}"
                )
                return None
            data = resp.json().get("data", {})
            email = data.get("email")
            confidence = data.get("score", 0)
            if email and confidence >= 50:
                logger.info(f"Hunter email-finder: {email} ({confidence}% confidence)")
                return email
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        logger.warning(f"Hunter email-finder error: {e}")
    return None


def _parse_linkedin_google_title(title_text: str) -> tuple[str, str]:
    """Parse 'Name - Job Title at Company | LinkedIn' → (name, job_title)."""
    clean = title_text.split("|")[0].split(" - LinkedIn")[0].strip()
    parts = [p.strip() for p in clean.split(" - ")]
    if len(parts) >= 2:
        name = parts[0]
        job_title = parts[1].split(" at ")[0].strip()
        return name, job_title
    return clean, ""


async def enrich_from_serpapi(
    company_name: str,
    api_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Final fallback — Google via SerpAPI for site:linkedin.com/in "company_name".
    Returns any relevant staff member (name + title + LinkedIn URL). No email.
    """
    key = api_key or os.environ.get("SERPAPI_KEY", "")
    if not key or not company_name:
        return None

    query = f'site:linkedin.com/in "{company_name}"'

    async with paid_api.client("serpapi", "enrich", timeout=15) as client:
        resp = await client.get(
            "https://serpapi.com/search",
            params={"q": query, "api_key": key, "engine": "google", "num": 5},
        )
        if resp.status_code != 200:
            return None
        data = resp.json()

    results = [
        r for r in data.get("organic_results", []) if "linkedin.com/in/" in r.get("link", "")
    ]
    if not results:
        return None

    PREFERRED = _preferred_title_terms()
    best = max(
        results,
        key=lambda r: sum(
            1 for kw in PREFERRED if kw in (r.get("title", "") + " " + r.get("snippet", "")).lower()
        ),
    )

    name, job_title = _parse_linkedin_google_title(best.get("title", ""))
    parts = name.split(" ", 1)

    return {
        "source": "linkedin_search",
        "first_name": parts[0] if parts else None,
        "last_name": parts[1] if len(parts) > 1 else None,
        "email": None,
        "email_confidence": None,
        "title": job_title or None,
        "linkedin_url": best.get("link"),
        "seniority": None,
        "department": None,
        "phone": None,
        "raw_payload": best,
    }


def _pick_best_contact(emails: list) -> dict:
    priority = ["director", "vp", "head", "chief", "manager", "cto", "cdo", "president"]
    for contact in emails:
        pos = (contact.get("position") or "").lower()
        if any(kw in pos for kw in priority):
            return contact
    return emails[0]


_SENIORITY_TERMS = ("head", "director", "vp", "chief", "manager", "lead")


def _preferred_title_terms() -> list[str]:
    """Terms that make a LinkedIn result a likely buyer: seniority words plus the words of the
    configured job titles (signals.yaml), so the ranking follows the consultancy's niche."""
    from consultancy.loader import get_config

    words = {
        w
        for title in get_config().signals.job_titles
        for w in re.findall(r"[a-z0-9]+", title.lower())
        if len(w) > 3
    }
    return [*_SENIORITY_TERMS, *sorted(words)]


async def enrich_from_duckduckgo(company_name: str) -> Optional[Dict[str, Any]]:
    """
    Keyless LinkedIn employee search via DuckDuckGo HTML — no API key required.
    Searches site:linkedin.com/in for the company and returns the best-matching
    data/analytics/IT employee found. No email address.
    """
    if not company_name:
        return None

    query = f'site:linkedin.com/in "{company_name}" data OR analytics OR IT OR engineer OR director OR manager'
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with paid_api.client(
            "duckduckgo", "enrich", timeout=15, headers=headers, follow_redirects=True
        ) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            if resp.status_code != 200:
                logger.debug(f"DuckDuckGo returned {resp.status_code} for '{company_name}'")
                return None
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        logger.warning(f"DuckDuckGo LinkedIn search error: {e}")
        return None

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    for a in soup.select("a.result__a"):
        href = a.get("href", "")
        # DDG wraps real URLs in a redirect — extract the actual URL
        if "uddg=" in href:
            try:
                params = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                real_url = urllib.parse.unquote(params.get("uddg", [""])[0])
            except budget.BudgetExceeded:
                raise
            except Exception:
                real_url = href
        else:
            real_url = href

        if "linkedin.com/in/" not in real_url:
            continue

        name, job_title = _parse_linkedin_google_title(a.get_text(strip=True))
        if name:
            results.append({"name": name, "title": job_title, "url": real_url})

    if not results:
        logger.debug(f"DuckDuckGo: no LinkedIn profiles found for '{company_name}'")
        return None

    terms = _preferred_title_terms()
    best = max(results, key=lambda r: sum(1 for kw in terms if kw in r["title"].lower()))
    parts = best["name"].split(" ", 1)
    logger.info(f"DuckDuckGo found: {best['name']} ({best['title']}) @ {company_name}")
    return {
        "source": "linkedin_search",
        "first_name": parts[0] if parts else None,
        "last_name": parts[1] if len(parts) > 1 else None,
        "email": None,
        "email_confidence": None,
        "title": best["title"] or None,
        "linkedin_url": best["url"],
        "seniority": None,
        "department": None,
        "phone": None,
        "raw_payload": best,
    }


async def enrich_from_scraperapi(
    company_name: str, api_key: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Google site:linkedin.com/in search via ScraperAPI proxy.
    Handles bot detection so we get real results. No Apollo plan required.
    Returns name + title + LinkedIn URL (no email).
    """
    key = api_key or os.environ.get("SCRAPERAPI_KEY", "")
    if not key or not company_name:
        return None

    query = f'site:linkedin.com/in "{company_name}" (data OR analytics OR IT OR engineer OR director OR manager)'
    target = f"https://www.google.com/search?q={urllib.parse.quote(query)}&num=10&hl=en"

    try:
        async with paid_api.client("scraperapi", "enrich", timeout=30) as client:
            resp = await client.get(
                "https://api.scraperapi.com/",
                params={"api_key": key, "url": target, "country_code": "ca"},
            )
            if resp.status_code != 200:
                logger.warning(f"ScraperAPI returned {resp.status_code} for '{company_name}'")
                return None
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        logger.warning(f"ScraperAPI error: {e}")
        return None

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(resp.text, "html.parser")

    seen_urls: set[str] = set()
    results = []
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        if "linkedin.com/in/" not in href:
            continue
        # Normalise away anchor fragments (same profile appears twice)
        clean_url = href.split("#")[0]
        if clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)

        # Walk up the DOM to find the nearest h3 (Google result title)
        h3 = None
        node = a
        for _ in range(6):
            h3 = node.find("h3")
            if h3:
                break
            node = node.parent
            if node is None:
                break
        title_text = h3.get_text(strip=True) if h3 else a.get_text(strip=True)
        name, job_title = _parse_linkedin_google_title(title_text)
        if name:
            results.append({"name": name, "title": job_title, "url": clean_url})

    if not results:
        logger.debug(f"ScraperAPI: no LinkedIn profiles found for '{company_name}'")
        return None

    terms = _preferred_title_terms()
    best = max(results, key=lambda r: sum(1 for kw in terms if kw in r["title"].lower()))
    parts = best["name"].split(" ", 1)
    logger.info(f"ScraperAPI found: {best['name']} ({best['title']}) @ {company_name}")
    return {
        "source": "linkedin_search",
        "first_name": parts[0] if parts else None,
        "last_name": parts[1] if len(parts) > 1 else None,
        "email": None,
        "email_confidence": None,
        "title": best["title"] or None,
        "linkedin_url": best["url"],
        "seniority": None,
        "department": None,
        "phone": None,
        "raw_payload": best,
    }


def country_code(value: Any) -> Optional[str]:
    """An ISO 3166-1 alpha-2 code, upper case, from a code or a country name; None if unknown."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return str(pycountry.countries.lookup(value.strip()).alpha_2).upper()
    except LookupError:
        return None


_KEYED_PROVIDERS = (("apollo", "APOLLO_API_KEY"), ("hunter", "HUNTER_API_KEY"))


def _usable(provider: str, env_key: str) -> bool:
    return bool(os.environ.get(env_key)) and providers.is_allowed(provider, "enrichment")


def enrichment_configured() -> bool:
    """The contact stage runs only with a keyed enrichment provider that compliance.yaml allows."""
    return any(_usable(provider, key) for provider, key in _KEYED_PROVIDERS)


async def find_contact(company_domain: str, company_name: str = "") -> Optional[Dict[str, Any]]:
    """The pipeline's contact stage: Apollo, then Hunter. Raises ProviderError when a provider
    fails (HTTP 429, 5xx...), so the stage is marked failed and can be retried."""
    hunter_key = os.environ.get("HUNTER_API_KEY", "") if _usable("hunter", "HUNTER_API_KEY") else ""
    resolved = await _resolve_domain(company_name, company_domain, hunter_key)
    if _usable("apollo", "APOLLO_API_KEY"):
        result = await enrich_from_apollo(resolved, company_name, strict=True)
        if result:
            return result
    if _usable("hunter", "HUNTER_API_KEY"):
        return await enrich_from_hunter(resolved, company_name, strict=True)
    return None


async def enrich(company_domain: str, company_name: str = "") -> Optional[Dict[str, Any]]:
    """Apollo → ScraperAPI LinkedIn → Hunter → SerpAPI LinkedIn → DuckDuckGo LinkedIn.

    A source that compliance.yaml doesn't allow for enrichment is skipped (and logged).
    """
    hunter_key = os.environ.get("HUNTER_API_KEY", "") if _usable("hunter", "HUNTER_API_KEY") else ""
    resolved = await _resolve_domain(company_name, company_domain, hunter_key)
    attempts = (
        ("apollo", lambda: enrich_from_apollo(resolved, company_name)),
        ("scraperapi", lambda: enrich_from_scraperapi(company_name)),
        ("hunter", lambda: enrich_from_hunter(resolved, company_name)),
        ("serpapi", lambda: enrich_from_serpapi(company_name)),
        ("duckduckgo", lambda: enrich_from_duckduckgo(company_name)),
    )
    for provider, attempt in attempts:
        if not providers.is_allowed(provider, "enrichment"):
            logger.info("Enrichment source %s skipped: not in allowed_providers", provider)
            continue
        result = await attempt()
        if result:
            return result
    return None


def _confidence_to_float(status: Optional[str]) -> Optional[float]:
    mapping = {"verified": 1.0, "likely": 0.7, "guessed": 0.4, "risky": 0.2}
    return mapping.get(status or "", None)
