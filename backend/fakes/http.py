"""Fake job-board, enrichment and web responses for paid_api when FAKE_PROVIDERS=true."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

FAKE_POSTING = {
    "company": {"display_name": "Northwind Freight Example"},
    "title": "Supply Chain Data Analyst",
    "redirect_url": "https://jobs.example/postings/1",
    "description": "Fictional posting used by the fake job board.",
    "created": "2026-12-01T00:00:00Z",
}

CANNED_JSON: dict[str, Any] = {
    "adzuna": {"results": [FAKE_POSTING]},
    "theirstack": {"data": []},
    "serpapi": {"jobs_results": [], "organic_results": []},
    "jsearch": {"data": []},
    "careerjet": {"jobs": []},
    "apollo": {
        "people": [
            {
                "first_name": "Avery",
                "last_name": "Example",
                "email": "avery@northwind.example",
                "email_status": "verified",
                "title": "Head of Operations",
                "seniority": "head",
                "country": "Canada",
            }
        ]
    },
    "hunter": {"data": {"domain": None, "emails": [], "email": None}},
    "scraperapi": {},
}


@dataclass
class FakeHttpClient:
    """Stands in for httpx.AsyncClient and records every request."""

    provider: str
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        self.calls.append({"provider": self.provider, "method": method, "url": url, **kwargs})
        fake_calls.append({"provider": self.provider, "method": method, "url": url})
        request = httpx.Request(method, url)
        if self.provider == "hunter" and "email-verifier" in url:
            email = str((kwargs.get("params") or {}).get("email", ""))
            status = "invalid" if "bounce" in email else "valid"
            return httpx.Response(200, json={"data": {"status": status}}, request=request)
        if self.provider == "serpapi" and (kwargs.get("params") or {}).get("engine") == "google":
            results = [{"title": "Fake article", "link": "https://news.example/fake-article"}]
            return httpx.Response(200, json={"organic_results": results}, request=request)
        if self.provider == "sec_edgar":  # buying signals: SEC Form D (M49)
            today = datetime.now(timezone.utc).date().isoformat()
            if url.endswith("primary_doc.xml"):
                doc = (
                    "<edgarSubmission><offeringData><industryGroup>"
                    "<industryGroupType>Other Technology</industryGroupType></industryGroup>"
                    "<offeringSalesAmounts><totalOfferingAmount>6000000</totalOfferingAmount>"
                    "</offeringSalesAmounts></offeringData></edgarSubmission>"
                )
                return httpx.Response(200, text=doc, request=request)
            hit = {
                "_source": {
                    "display_names": ["Northwind Cold Chain Example Inc  (CIK 0001234567)"],
                    "ciks": ["0001234567"],
                    "adsh": "0001234567-26-000001",
                    "file_date": today,
                    "form": "D",
                }
            }
            return httpx.Response(200, json={"hits": {"hits": [hit]}}, request=request)
        if (
            self.provider == "serpapi"
            and (kwargs.get("params") or {}).get("engine") == "google_news"
        ):
            today = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            news = [
                {
                    "title": "Lakeshore Beverage Example names its first Chief Data Officer",
                    "link": "https://news.example/lakeshore-cdo",
                    "snippet": "The new CDO will build out forecasting.",
                    "source": {"name": "Example Wire"},
                    "iso_date": today,
                }
            ]
            return httpx.Response(200, json={"news_results": news}, request=request)
        if self.provider == "ted":  # public tenders: TED search (M50)
            now = datetime.now(timezone.utc)
            notice = {
                "publication-number": "123456-2026",
                "publication-date": now.date().isoformat() + "+01:00",
                "notice-title": {"eng": "Supply chain data platform and dashboards"},
                "buyer-name": {"eng": ["Example Regional Health Logistics"]},
                "buyer-country": ["IRL"],
                "deadline-receipt-tender-date-lot": [
                    (now + timedelta(days=9)).date().isoformat() + "+01:00"
                ],
            }
            return httpx.Response(
                200, json={"notices": [notice], "totalNoticeCount": 1}, request=request
            )
        if self.provider == "canadabuys":  # public tenders: CanadaBuys open data file (M50)
            now = datetime.now(timezone.utc)
            published = now.date().isoformat()
            closes = (now + timedelta(days=19)).strftime("%Y-%m-%dT14:00:00")
            header = (
                "\ufefftitle-titre-eng,title-titre-fra,referenceNumber-numeroReference,"
                "publicationDate-datePublication,tenderClosingDate-appelOffresDateCloture,"
                "contractingEntityName-nomEntitContractante-eng,"
                "tenderDescription-descriptionAppelOffres-eng,unspsc,noticeURL-URLavis-eng"
            )
            rows = [
                f'"Demand forecasting and inventory analytics",Prévision,cb-1-100,{published},'
                f'{closes},Example City Transit Authority,"Forecast parts demand.",43230000,',
                f'"Office furniture",Mobilier,cb-1-101,{published},{closes},'
                f'Example Federal Office,"Desks and chairs.",56100000,',
            ]
            return httpx.Response(200, text="\n".join([header, *rows]), request=request)
        if self.provider == "theirstack" and url.endswith("/companies/search"):
            today = datetime.now(timezone.utc).date().isoformat()
            slugs = (kwargs.get("json") or {}).get("company_technology_slug_or") or ["fake-tech"]
            company = {
                "name": "Cascade Parts Example",
                "domain": "cascadeparts.example",
                "technologies_found": [
                    {
                        "technology": {"slug": slugs[0], "name": slugs[0].title()},
                        "first_date_found": today,
                    }
                ],
            }
            return httpx.Response(200, json={"data": [company]}, request=request)
        if self.provider == "elevenlabs":  # narration audio (M29); tests may swap in real audio
            return httpx.Response(
                200, content=fake_audio[0], headers={"content-type": "audio/mpeg"}, request=request
            )
        if self.provider == "ayrshare":  # posting to social networks (M28)
            body = kwargs.get("json") or {}
            results = [
                {
                    "status": "success",
                    "id": f"fake-{platform}-1",
                    "platform": platform,
                    "postUrl": f"https://social.example/{platform}/fake-1",
                }
                for platform in body.get("platforms", [])
            ]
            return httpx.Response(
                200,
                json={"status": "success", "id": "fake-ayrshare-1", "postIds": results},
                request=request,
            )
        if self.provider == "web":  # the research agent reading a page
            page = (
                "<html><body><h1>About us</h1><p>We run sites around the clock and are hiring "
                "for night shifts.</p></body></html>"
            )
            return httpx.Response(200, text=page, request=request)
        if self.provider in CANNED_JSON:
            body = CANNED_JSON[self.provider]
            if self.provider == "adzuna":  # always fresh, so the search's age filter keeps it
                posting = {**FAKE_POSTING, "created": datetime.now(timezone.utc).isoformat()}
                body = {"results": [posting]}
            return httpx.Response(200, json=body, request=request)
        return httpx.Response(200, text="<html><body>Fake page</body></html>", request=request)


# Every fake HTTP call in this process, for assertions.
fake_calls: list[dict[str, Any]] = []
# The bytes the fake narration service returns (a list so tests can replace them).
fake_audio: list[bytes] = [b"ID3fake-audio"]
