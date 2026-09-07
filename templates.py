"""
Base Resume Templates with Bracket Zones ([ ], [[ ]], [[[ ]]]) for Archetypes.
Locked content represents verified, ATS-optimized text.
Brackets represent allowable customization slots:
[ ]   = Word / phrase swap (±10% character count)
[[ ]] = Sentence rewrite (same length ballpark)
[[[ ]]] = Full rewrite (fitted to visual layout)
"""

from typing import Dict, Any

TEMPLATES: Dict[str, Dict[str, Any]] = {
    "GenAI": {
        "name": "GenAI template",
        "archetype": "GenAI",
        "summary": "[[Backend & Autonomous AI Systems Engineer with 2+ years of production experience architecting multi-agent workflows, scalable RAG pipelines, and high-throughput Python services at Texas Instruments.]]",
        "skills": {
            "ai_and_ml": "[[[Multi-Agent Orchestration (LlamaIndex, LangChain), RAG Pipelines, Vector Search (Elasticsearch), LiteLLM, Agent Evals, Tool Calling, Prompt Optimization]]]",
            "backend": "[[[Python (FastAPI), Java (Spring Boot), Distributed Systems, Kafka, RabbitMQ, Redis, PostgreSQL, Oracle, Docker, Jenkins CI/CD, AWS]]]",
            "practices": "[Event-Driven Architecture, Microservices, REST APIs, Benchmarking, Idempotent Processing]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — AI Infrastructure & Backend",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Architected enterprise multi-agent intelligence platform (SIE) orchestrating 10+ parallel sub-agents across LlamaIndex, Kafka, and FastAPI with SSE streaming.]]",
                    "Built hierarchical ticket classification pipeline traversing BU decision trees using LLM reasoning and retrieval node pruning, saving 7,000+ hours annually.",
                    "Designed benchmark-driven evaluation framework evaluating groundedness, similarity, and accuracy against golden datasets across dynamic product classes.",
                    "Integrated distributed Redis lock-free idempotency and write-behind batching for webhook ingestion handling 10,000+ monthly requests."
                ]
            },
            {
                "company": "IIITPrep",
                "role": "Freelance AI Solutions Consultant",
                "location": "Remote",
                "dates": "Aug 2023 – Dec 2023",
                "bullets": [
                    "[[Delivered autonomous customer support triage pipeline using LLM tool-calling over Razorpay payment and LMS APIs to auto-draft contextual resolutions.]]",
                    "Reduced weekly founder support workload by 67% (from 15 to 5 hours/week) during peak enrollment cohorts."
                ]
            }
        ]
    },
    "BE": {
        "name": "BE template",
        "archetype": "BE",
        "summary": "[[Backend & Distributed Systems Engineer with 2+ years of experience designing high-concurrency event-driven microservices, fault-tolerant messaging pipelines, and scalable APIs at Texas Instruments.]]",
        "skills": {
            "core_backend": "[[[Python (FastAPI), Java 21 (Spring Boot), Distributed Systems, Microservices, Event-Driven Architecture, High Throughput Ingestion]]]",
            "databases_and_messaging": "[[[Kafka, RabbitMQ, Redis Sentinel, PostgreSQL, Oracle DB, Elasticsearch, Connection Pooling, Distributed Locking]]]",
            "infrastructure": "[Docker, Jenkins CI/CD Pipelines, JFrog Artifactory, Splunk, Linux Systems, AWS EC2]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Backend & Distributed Systems",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Engineered high-throughput event-driven microservice in Python (FastAPI) and RabbitMQ with Redis idempotency, cutting p95 response latency to <50ms.]]",
                    "Architected unified customer support platform (CSP) handling 80,000+ monthly support tickets across 3 distributed ticketing systems.",
                    "Developed fault-tolerant asynchronous message processing cluster in RabbitMQ with configurable exponential backoff and dead-letter queues.",
                    "Built automated parameterised CI/CD schema migration pipeline in Jenkins with Jira validation gates across enterprise Oracle databases."
                ]
            },
            {
                "company": "Texas Instruments",
                "role": "Software Engineer Intern",
                "location": "Bengaluru, India",
                "dates": "Jan 2024 – Jun 2024",
                "bullets": [
                    "Engineered alert injection and autoheal REST APIs in FastAPI across 200,000+ alerts for critical ti.com and store services."
                ]
            }
        ]
    },
    "FullStack": {
        "name": "FullStack template",
        "archetype": "FullStack",
        "summary": "[[Full Stack Engineer with 2+ years of production experience building high-performance web applications, reusable UI component libraries, and robust backend microservices at Texas Instruments.]]",
        "skills": {
            "frontend": "[[[TypeScript, React, Angular, StencilJS Reusable Web Components, State Management, Responsive Design, WebSockets]]]",
            "backend": "[[[Python (FastAPI), Java (Spring Boot), RESTful APIs, Redis, RabbitMQ, PostgreSQL, Oracle, Docker, CI/CD]]]",
            "tools": "[Git, Jenkins, AG-Grid Tables, Drag-and-Drop UIs, Jest, Playwright, Linux]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Full Stack",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Designed and built 31 enterprise customer support workflow interfaces using StencilJS and ag-grid backed by Spring Boot microservices.]]",
                    "Engineered secure drag-and-drop file upload component with real-time progress indicators, client-side MIME spoofing checks, and hash validation.",
                    "Accelerated frontend delivery timeline by 50% using context-engineered AI development tooling with strict architectural design specs."
                ]
            },
            {
                "company": "AI Kalpa",
                "role": "Full Stack Intern",
                "location": "Bengaluru, India",
                "dates": "Jan 2023 – Apr 2023",
                "bullets": [
                    "Built cross-platform DICOM medical image viewer desktop app in Electron, React, and Node.js with real-time WebSockets synchronization."
                ]
            }
        ]
    }
}
