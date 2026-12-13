import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv

load_dotenv()

import models
from db import SessionLocal
from services import budget, embedding_service, llm

CAPABILITIES = [
    {
        "asset_name": "Predictive Maintenance for Manufacturing Equipment",
        "description": (
            "Revolutionized equipment maintenance strategy for Breka Manufacturing using predictive analytics "
            "on IoT sensor data to minimize downtime and optimize production efficiency. Implemented real-time "
            "monitoring of 100+ assets with 95% predictive accuracy. Results: 60% reduction in unplanned "
            "downtime, 35% decrease in maintenance costs, 25% improvement in OEE."
        ),
        "tech_tags": ["Power BI", "Azure IoT Hub", "Machine Learning", "SQL Server"],
        "asset_type": "case_study",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["IOT_EDGE"],
        "client_industry": "Manufacturing",
        "duration_weeks": 12,
    },
    {
        "asset_name": "Green Building Certifications Tracking System",
        "description": (
            "Built a centralized compliance and certification tracking platform for Sustainable Development "
            "Corporation. Eliminated manual documentation, removed data silos across systems, and delivered "
            "real-time visibility into certification status across 50+ construction projects. Results: 80% "
            "reduction in certification reporting time, 60% faster audit processes."
        ),
        "tech_tags": ["Power BI", "Azure Data Factory", "Power Apps", "SharePoint"],
        "asset_type": "case_study",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["GOVERNANCE_GAP"],
        "client_industry": "Construction & Real Estate",
        "duration_weeks": 10,
    },
    {
        "asset_name": "Human Capital Analytics Dashboard",
        "description": (
            "Developed a comprehensive recruitment analytics dashboard for a global technology company providing "
            "real-time visibility into talent acquisition metrics. Implemented diversity tracking, source "
            "effectiveness analysis, and a single source of truth for HR metrics. Results: 40% reduction in "
            "time-to-fill for open positions, improved quality-of-hire through data-driven candidate selection."
        ),
        "tech_tags": ["Power BI", "Azure SQL Database", "Power Automate", "SharePoint"],
        "asset_type": "dashboard",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["GENERAL_MSFT"],
        "client_industry": "Human Resources",
        "duration_weeks": 8,
    },
    {
        "asset_name": "IoT Smart Agriculture Monitoring System",
        "description": (
            "Implemented a comprehensive Smart Agriculture Monitoring System for GreenFields Agricultural "
            "Cooperative using IoT sensors, LoRaWAN gateways, and Azure cloud services. Deployed real-time "
            "soil moisture, temperature, and crop health monitoring with automated anomaly detection. Results: "
            "reduced water and fertilizer usage through precision targeting, lower operational costs, enhanced "
            "crop health monitoring."
        ),
        "tech_tags": [
            "Azure IoT Hub",
            "LoRaWAN",
            "Azure Functions",
            "Stream Analytics",
            "Power BI",
        ],
        "asset_type": "case_study",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["IOT_EDGE"],
        "client_industry": "Agriculture",
        "duration_weeks": 14,
    },
    {
        "asset_name": "From Data Silos to Synchronization with Microsoft Fabric",
        "description": (
            "Transformed Ontario Custom Industrial Equipment from 5 disconnected systems (ERP Syspro, "
            "QuickBooks, HubSpot, Workday, Excel/SharePoint) into a unified Microsoft Fabric intelligence "
            "platform. Implemented Medallion Architecture (Bronze/Silver/Gold), config-driven data pipelines, "
            "and Copilot AI for natural language querying. Results: report latency from 4 days to real-time, "
            "forecast accuracy improved from 60% to 90%."
        ),
        "tech_tags": [
            "Microsoft Fabric",
            "Data Pipelines",
            "Dataflows Gen2",
            "Lakehouse",
            "OneLake",
            "Power BI",
            "Copilot AI",
        ],
        "asset_type": "case_study",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["FABRIC_TRANSITION"],
        "client_industry": "Manufacturing",
        "duration_weeks": 16,
    },
    {
        "asset_name": "Digital Transformation in Construction",
        "description": (
            "Transformed a mid-sized construction company from paper safety forms and manual Excel reporting "
            "to fully digital automated workflows. Built Power Apps digital safety forms with automated "
            "approval workflows, Power BI dashboards for real-time site visibility, and integrated Power "
            "Automate for cross-team coordination. Results: faster approvals with complete digital audit trail, "
            "real-time safety compliance visibility, proactive risk management through trend analysis."
        ),
        "tech_tags": ["Power BI", "Power Apps", "SharePoint", "Power Automate"],
        "asset_type": "case_study",
        "url": "https://curateanalytics.com/use-cases",
        "signal_match": ["GOVERNANCE_GAP"],
        "client_industry": "Construction & Project Management",
        "duration_weeks": 12,
    },
]


def seed():
    db = SessionLocal()
    try:
        existing = db.query(models.Capability).count()
        if existing > 0:
            print(f"Database already has {existing} capabilities. Skipping seed.")
            return

        for data in CAPABILITIES:
            cap = models.Capability(**data)
            try:
                cap.vector_embedding = embedding_service.embed(
                    data["description"], "capability_embedding"
                )
                print(f"  Embedded: {data['asset_name']}")
            except budget.BudgetExceeded:
                raise
            except Exception as e:
                print(f"  Embedding failed for {data['asset_name']}: {e}")
            db.add(cap)

        db.commit()
        print(f"\nSeeded {len(CAPABILITIES)} capabilities successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    try:
        with budget.run_scope("cli:seed_capabilities"):
            seed()
    finally:
        llm.flush()
