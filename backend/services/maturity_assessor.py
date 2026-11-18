from typing import Dict, Tuple

DIMENSIONS = [
    "data_strategy",
    "data_governance",
    "data_architecture",
    "data_culture",
    "data_quality",
    "analytics_capability",
    "ai_ml_adoption",
]

WEIGHTS = {
    "data_strategy": 0.20,
    "data_governance": 0.15,
    "data_architecture": 0.20,
    "data_culture": 0.10,
    "data_quality": 0.15,
    "analytics_capability": 0.10,
    "ai_ml_adoption": 0.10,
}

MATURITY_LABELS = {
    1: "Initial",
    2: "Developing",
    3: "Defined",
    4: "Managed",
    5: "Optimised",
}


def score(dimension_scores: Dict[str, float]) -> Tuple[float, int, str]:
    """
    Compute weighted overall score (1.0–5.0), integer maturity level (1–5),
    and a human-readable label from the 7-dimension DAAM model.
    """
    weighted = sum(
        dimension_scores.get(dim, 1.0) * WEIGHTS[dim]
        for dim in DIMENSIONS
    )
    total_weight = sum(WEIGHTS[dim] for dim in DIMENSIONS if dim in dimension_scores)
    if total_weight == 0:
        return 1.0, 1, MATURITY_LABELS[1]

    overall = weighted / total_weight
    overall = max(1.0, min(5.0, overall))
    level = round(overall)
    level = max(1, min(5, level))
    return round(overall, 2), level, MATURITY_LABELS[level]


def gap_recommendations(dimension_scores: Dict[str, float]) -> Dict[str, str]:
    """
    For each dimension that is below level 3 (Defined), return a short
    recommendation for what capabilities to show in the pitch.
    """
    recommendations: Dict[str, str] = {}
    thresholds = {
        "data_strategy": "Present a Microsoft Fabric adoption roadmap aligned to business strategy.",
        "data_governance": "Demonstrate Microsoft Purview data catalog and lineage implementation.",
        "data_architecture": "Show medallion architecture migration from legacy DW to OneLake.",
        "data_culture": "Highlight Power BI embedded dashboards and self-serve analytics enablement.",
        "data_quality": "Reference DQ automation with Azure Data Factory and Great Expectations.",
        "analytics_capability": "Showcase predictive models and Azure Machine Learning pipelines.",
        "ai_ml_adoption": "Present Azure OpenAI integration case study or Copilot Studio pilot.",
    }
    for dim, score_val in dimension_scores.items():
        if score_val < 3.0 and dim in thresholds:
            recommendations[dim] = thresholds[dim]
    return recommendations
