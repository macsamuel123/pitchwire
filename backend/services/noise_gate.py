"""
Noise Gate — dual-layer recruiter filter.

Layer 1: deterministic regex/keyword check (fast, no API cost)
Layer 2: Claude LLM intent analysis (Phase 3)
"""

import re
from typing import TypedDict

RECRUITER_BLACKLIST = [
    # Generic recruiter/agency words — catch any company with these in their name or JD
    "recruiter",
    "recruiting",
    "recruitment",
    "staffing",
    "headhunter",
    "talent acquisition",
    "resourcing",
    "agency",
    "temp-to-hire",
    "contract-to-hire",
    "on behalf of our client",
    "our client in the",
    "a leading global firm",
    "competitive hourly",
    "weekly pay",
    # Named agencies
    "robert half",
    "teksystems",
    "randstad",
    "adecco",
    "manpower",
    "staffmark",
    "kforce",
    "insight global",
    "tek systems",
    "modis",
    "technisource",
    "apex systems",
    "infosys bpm",
    "swim recruit",
    "malacehr",
    "malace hr",
]

# Big 4, major consulting firms, and IT system integrators.
# These companies hire data people for client delivery, not for internal SMB data builds.
CONSULTING_BLACKLIST = [
    # Big 4
    "deloitte",
    "pwc",
    "pricewaterhousecoopers",
    "ernst & young",
    "ernst and young",
    "kpmg",
    # Strategy consulting
    "mckinsey",
    "boston consulting",
    "bain & company",
    "oliver wyman",
    "accenture",
    "capgemini",
    # IT services / global SIs
    "infosys",
    "wipro",
    "cognizant",
    "tata consultancy",
    "tcs",
    "hcl technologies",
    "hcltech",
    "dxc technology",
    "atos",
    "unisys",
    "cgi group",
    "cgi inc",
    "leidos",
    "saic",
    "booz allen",
    "fujitsu",
    "ntt data",
    # Microsoft-specific partners known for reselling/delivery
    "avanade",
    "slalom",
    "softchoice",
    # Staffing / contract agencies common in Canada
    "navitaspartners",
    "navitas partners",
    "maarut",
    "corgta",
    "hays",
    "randstad",
    "robert half",
    "modis",
    "insight global",
]

# Hyperscalers and large tech companies — not SMB targets
LARGE_COMPANY_BLACKLIST = [
    "microsoft",
    "google",
    "amazon",
    "meta ",
    "apple inc",
    "salesforce",
    "ibm",
    "oracle",
    "sap ",
    "adobe",
    "servicenow",
    "workday",
    "snowflake",
]

# Non-Microsoft BI/data stack keywords — reject if job is SAP/Tableau/Qlik/etc heavy
NON_MSFT_STACK_SIGNALS = [
    "sap bi",
    "sap bw",
    "sap hana",
    "sap businessobjects",
    "tableau developer",
    "qlik developer",
    "qlikview",
    "qlik sense",
    "looker developer",
    "microstrategy",
    "cognos developer",
    "informatica developer",
    "talend developer",
]

AGENCY_DOMAIN_PATTERNS = [
    r"staffing\.com",
    r"recruiting\.com",
    r"talent\.io",
    r"heidrickstrug",
    r"spencerstuart",
]


class NoiseGateResult(TypedDict):
    is_recruiter: bool
    reason: str
    confidence: str  # "high" | "medium" | "low"
    pain_points: list[str]


def regex_filter(company_name: str, raw_jd: str) -> tuple[bool, str]:
    company_lower = company_name.lower()
    text = (company_name + " " + raw_jd).lower()
    for term in RECRUITER_BLACKLIST:
        if term in text:
            return True, f"Matched recruiter term: '{term}'"
    for term in CONSULTING_BLACKLIST:
        if term in text:
            return True, f"Matched consulting firm: '{term}'"
    for term in LARGE_COMPANY_BLACKLIST:
        if term in company_lower:
            return True, f"Matched large company: '{term}'"
    for pattern in AGENCY_DOMAIN_PATTERNS:
        if re.search(pattern, text):
            return True, f"Matched agency domain pattern: '{pattern}'"
    for term in NON_MSFT_STACK_SIGNALS:
        if term in text:
            return True, f"Non-Microsoft stack: '{term}'"
    return False, ""


def llm_classify(raw_jd: str) -> NoiseGateResult:
    # Phase 3: wire Anthropic Claude API here.
    # System prompt should instruct Claude to return structured JSON:
    # { is_recruiter: bool, reason: str, pain_points: ["pain1", "pain2", "pain3"] }
    raise NotImplementedError("Phase 3: implement with anthropic.Anthropic().messages.create()")


def run(company_name: str, raw_jd: str) -> NoiseGateResult:
    is_recruiter, reason = regex_filter(company_name, raw_jd)
    if is_recruiter:
        return NoiseGateResult(is_recruiter=True, reason=reason, confidence="high", pain_points=[])
    # Phase 3: fall through to LLM classify
    return NoiseGateResult(
        is_recruiter=False, reason="Passed regex filter", confidence="low", pain_points=[]
    )
