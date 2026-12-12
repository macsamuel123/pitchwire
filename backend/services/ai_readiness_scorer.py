from typing import Dict, List, Tuple

DIMENSION_KEYWORDS: Dict[str, List[str]] = {
    "data_infrastructure": [
        "lakehouse",
        "onelake",
        "fabric",
        "synapse",
        "medallion",
        "delta lake",
        "data warehouse",
        "data lake",
    ],
    "ai_tooling_signals": [
        "azure openai",
        "openai",
        "copilot",
        "machine learning",
        "ml",
        "llm",
        "gpt",
        "embedding",
        "vector",
        "ai platform",
    ],
    "talent_signals": [
        "data scientist",
        "ml engineer",
        "ai engineer",
        "machine learning engineer",
        "ai team",
        "data science team",
        "mlops",
    ],
    "cloud_adoption": [
        "azure",
        "cloud-first",
        "cloud migration",
        "multi-cloud",
        "cloud native",
        "aws",
        "gcp",
        "microsoft 365",
    ],
    "governance_readiness": [
        "purview",
        "data catalog",
        "data lineage",
        "compliance",
        "gdpr",
        "data governance",
        "data steward",
        "access control",
    ],
    "experimentation_culture": [
        "proof of concept",
        "poc",
        "pilot",
        "innovation",
        "r&d",
        "experimentation",
        "sandbox",
        "hackathon",
        "prototyp",
    ],
}

TIER_THRESHOLDS = [
    (75, "Leader"),
    (50, "High"),
    (25, "Medium"),
    (0, "Low"),
]


def score_from_jd(raw_jd: str) -> Tuple[Dict[str, float], float, str, List[str]]:
    """
    Scan a raw job description for signal keywords.
    Returns (dimension_scores, overall_score 0-100, readiness_tier, signals_found).
    """
    text = raw_jd.lower()
    dimension_scores: Dict[str, float] = {}
    signals_found: List[str] = []

    for dim, keywords in DIMENSION_KEYWORDS.items():
        matched = [kw for kw in keywords if kw in text]
        signals_found.extend(matched)
        # Score 0-100: each keyword contributes equally up to the max
        raw_score = min(100.0, len(matched) / max(len(keywords), 1) * 100)
        dimension_scores[dim] = round(raw_score, 1)

    overall = round(sum(dimension_scores.values()) / len(dimension_scores), 1)

    tier = "Low"
    for threshold, label in TIER_THRESHOLDS:
        if overall >= threshold:
            tier = label
            break

    return dimension_scores, overall, tier, list(set(signals_found))
