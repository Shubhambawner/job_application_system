"""
Shubham Bawner's Verified Project Pool and Production Ground Truth.
Extracted from resume-bracket-tailor skill specification.
All keywords, metrics, and citable work are strictly anchored here to prevent fabrication.
"""

from typing import Dict, Any

CANDIDATE_HEADER = {
    "name": "Shubham Bawner",
    "email": "scraper@example.com",
    "phone": "+91 9179927641",
    "linkedin": "https://linkedin.com/in/shubhambawner",
    "github": "https://github.com/Shubhambawner",
    "location": "Bengaluru, India",
    "education": "National Institute of Technology (NIT) Raipur — B.Tech"
}

PROJECT_POOL: Dict[str, Any] = {
    "TI_SIE": {
        "title": "Enterprise Support Intelligence Engine (SIE)",
        "company": "Texas Instruments",
        "dates": "Jul 2024 – Present",
        "stack": ["Python", "LlamaIndex", "Kafka", "FastAPI", "SSE", "Elasticsearch", "PostgreSQL"],
        "scale": "7K+ enterprise support requests/day, 30+ LLM agents across Claude/Gemini/GPT-OSS",
        "bullets": [
            "Architected 3-layer enterprise intelligence platform: FastAPI SSE proxy -> llama-deploy + Kafka -> LlamaIndex Workflow workers.",
            "Designed planner agent coordinating 10+ parallel sub-agents across a 7-step state machine with asyncio fan-out concurrency.",
            "Implemented multi-source hybrid RAG over Elasticsearch FAQ, techdocs, AcronymDB, and product cross-references with dynamic node pruning.",
            "Integrated real-time Server-Sent Events (SSE) streaming proxy cutting time-to-first-token to under 600ms."
        ]
    },
    "TI_E2E_CLASSIFICATION": {
        "title": "E2E Thread & Ticket Classification System (Sole Developer)",
        "company": "Texas Instruments",
        "dates": "Jul 2024 – Present",
        "stack": ["Python", "FastAPI", "Elasticsearch", "LLM", "Webhooks", "Docker", "Jenkins", "LiteLLM"],
        "scale": "500+ daily queries, 20+ hours/day triage reduction, 7K hours saved annually",
        "bullets": [
            "Built agentic hierarchical classification pipeline traversing BU-specific decision trees using LLM reasoning and retrieval-assisted node pruning.",
            "Engineered event-driven webhook ingestion with distributed Redis idempotency and database write-behind batching.",
            "Established org-first repeatable AI benchmark eval pipeline evaluating groundedness and classification precision across dynamic class taxonomies.",
            "Automated 45% of first-touch inquiry classification, achieving 99.2% routing accuracy and eliminating manual moderation bottlenecks."
        ]
    },
    "TI_CSP": {
        "title": "Unified Customer Support Platform (CSP)",
        "company": "Texas Instruments",
        "dates": "Jan 2024 – Jul 2024",
        "stack": ["Java 21", "Spring Boot", "Oracle DB", "Redis", "RabbitMQ", "StencilJS"],
        "scale": "80K+ monthly support tickets, multi-node cluster",
        "bullets": [
            "Developed ticket lifecycle microservices across 3 ticketing systems handling payment, order, and return workflows.",
            "Designed fault-tolerant RabbitMQ asynchronous post-actions with Redis Sentinel caching for autocomplete and high-velocity lookup APIs.",
            "Engineered secure multi-part file upload with virus scanning, MIME-type spoofing detection, and SHA-256 hash tamper validation."
        ]
    },
    "TI_JENKINS_PIPELINE": {
        "title": "Database Migration CI/CD Pipeline (Sole Developer)",
        "company": "Texas Instruments",
        "dates": "2024",
        "stack": ["Jenkins", "Groovy", "Docker", "JFrog Artifactory", "MyBatis Migrations"],
        "scale": "Org-wide automated SQL DDL/DML migrations across Oracle DBs",
        "bullets": [
            "Created centralised parameterised pipeline for auditable schema migrations with Jira ticket validation and automated approvals."
        ]
    },
    "IIITPREP": {
        "title": "Support Automation & GTM Workflow (Freelance Consultant)",
        "company": "IIITPrep",
        "dates": "Aug 2023 – Dec 2023",
        "stack": ["Google Apps Script", "OpenAI", "Tool-Calling", "Razorpay", "Shiprocket", "WooCommerce", "AWS EC2"],
        "scale": "Reduced weekly founder support effort from 15 hours to 5 hours (67% reduction)",
        "bullets": [
            "Designed autonomous customer support triage pipeline using LLM tool-calling over Razorpay payment and LMS APIs to auto-draft contextual resolutions."
        ]
    },
    "AI_KALPA": {
        "title": "DICOM Medical Image Viewer Desktop App (Intern)",
        "company": "AI Kalpa",
        "dates": "Jan 2023 – Apr 2023",
        "stack": ["Electron", "React", "Node.js", "JWT", "IndexedDB", "WebSockets"],
        "scale": "Cross-platform desktop application",
        "bullets": [
            "Engineered high-performance DICOM medical viewer with JWT auth, canvas annotations, and real-time WebSockets P2P synchronization."
        ]
    }
}
