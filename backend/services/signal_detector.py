"""
Microsoft Signal Detector — classifies the stage of a company's Microsoft journey.

Categories:
  FABRIC_TRANSITION  — OneLake, Direct Lake, Synapse Migration signals
  IOT_EDGE           — IoT Hub, Stream Analytics, Edge Computing signals
  GOVERNANCE_GAP     — Power BI Admin, Tenant Management, DAX Optimization
  GENERAL_MSFT       — fallback for general Microsoft Data stack
"""

from models import SignalCategory

FABRIC_SIGNALS = [
    "onelake",
    "direct lake",
    "synapse migration",
    "microsoft fabric",
    "fabric migration",
    "medallion",
    "lakehouse",
    "delta lake",
]

IOT_SIGNALS = [
    "iot hub",
    "azure iot",
    "stream analytics",
    "edge computing",
    "iot edge",
    "real-time streaming",
    "event hub",
    "telemetry",
]

GOVERNANCE_SIGNALS = [
    "power bi admin",
    "tenant management",
    "dax optimization",
    "row-level security",
    "rls",
    "certified dataset",
    "workspace governance",
    "purview",
    "data catalog",
    "sensitivity label",
]

GENERAL_MSFT_SIGNALS = [
    "power bi",
    "azure synapse",
    "azure data factory",
    "adf",
    "microsoft stack",
    "azure sql",
    "analysis services",
]


def classify_signal(raw_jd: str) -> SignalCategory:
    text = raw_jd.lower()
    scores = {
        SignalCategory.FABRIC_TRANSITION: sum(1 for s in FABRIC_SIGNALS if s in text),
        SignalCategory.IOT_EDGE: sum(1 for s in IOT_SIGNALS if s in text),
        SignalCategory.GOVERNANCE_GAP: sum(1 for s in GOVERNANCE_SIGNALS if s in text),
        SignalCategory.GENERAL_MSFT: sum(1 for s in GENERAL_MSFT_SIGNALS if s in text),
    }
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else SignalCategory.GENERAL_MSFT
