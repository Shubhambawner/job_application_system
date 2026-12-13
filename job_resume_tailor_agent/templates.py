"""
Resume Sub-type Templates and Master Bracket Definitions.
Contains the exact verbatim bracket strings from the Google Docs master templates
(BE template, GenAI template, FullStack template) and the clean tailored text
for each archetype and sub-type.
"""

from typing import Dict, Any

# =========================================================================
# EXACT MASTER TEMPLATE BRACKETS (Verbatim from Google Drive Docs)
# =========================================================================

MASTER_TEMPLATE_BRACKETS: Dict[str, Dict[str, str]] = {
    "BE": {
        "summary": "[[Backend and distributed systems engineer at Texas Instruments, building robust and scalable backend services and AI-native agentic systems. I own Spring Boot services for customer support systems handling 80K+ monthly requests and an agentic support routing system saving 7K+ hours annually. ]]",
        "languages": "[Java, Python, JavaScript, SQL, FastAPI, Spring Boot, StencilJs, LlamaIndex]",
        "databases": "[Oracle SQL, PostgreSQL, MS SQL, MongoDB, Redis, RabbitMQ, Docker, Jenkins, Git, Elasticsearch]",
        "competencies": "[[[Distributed Systems, Async Messaging, Microservices, LLM Integration, RAG, Vector Search, AWS]]]"
    },
    "GenAI": {
        "summary": "[[[Agentic systems and backend engineer at Texas Instruments, building and shipping LLM-based multi-agent workflows and production-grade backend services. Own Spring Boot services handling 80K+ monthly support requests and an agentic routing system using RAG, tool-use orchestration, and prompt engineering,  saving 7K+ hours annually.]]]",
        "jenkins_bullet": "[[DevSecOps DB Deployment pipelines: developed MyBatis based Jenkins deployment pipelines used across the org for deploying 1k+ monthly DB changes all the way up to production. ]]",
        "caad_bullet": "[[Developed FastAPI backend services for alert management, threshold configuration, and role-based access control.]]",
        "languages": "[[Python, JavaScript, SQL, FastAPI, Spring Boot, StencilJs, LlamaIndex]]",
        "databases": "[[Oracle SQL, PostgreSQL, MS SQL, MongoDB, Redis, RabbitMQ, Docker, Jenkins, Git, Elasticsearch]]",
        "competencies": "[[[Distributed Systems, Async Messaging, Microservices, LLM Integration, RAG, Vector Search, AWS]]]"
    },
    "FullStack": {
        "summary": "[[Backend and distributed systems engineer at Texas Instruments, designing AI-native agentic systems and robust and scalable backend services. I own Spring Boot services for customer support systems handling 80K+ monthly requests and an agentic support routing system saving 7K+ hours annually. ]]",
        "stencil_bullet": "[[Developed StencilJS UI components across 13+ support workflows including file upload and filterable data tables.]]",
        "languages": "[Java, Python, JavaScript, SQL, FastAPI, Spring Boot, StencilJs, LlamaIndex]",
        "databases": "[Oracle SQL, PostgreSQL, MS SQL, MongoDB, Redis, RabbitMQ, Docker, Jenkins, Git, Elasticsearch]",
        "competencies": "[[[Distributed Systems, Async Messaging, Microservices, LLM Integration, RAG, Vector Search, AWS]]]"
    }
}


# =========================================================================
# SUB-TYPE DEFINITIONS WITH CLEAN TAILORED REPLACEMENT STRINGS (NO BRACKETS)
# =========================================================================

RESUME_SUBTYPES: Dict[str, Dict[str, Any]] = {
    # -------------------------- BACKEND ARCHETYPE --------------------------
    "BE-distributed-systems": {
        "archetype": "BE",
        "subtype": "BE-distributed-systems",
        "name": "Backend — High-Concurrency Distributed Systems & Event-Driven Pipelines",
        "keywords": ["distributed", "event-driven", "kafka", "rabbitmq", "redis", "fastapi", "spring boot", "microservices", "concurrency", "throughput", "latency"],
        "summary": "Backend & Distributed Systems Engineer at Texas Instruments, architecting high-throughput event-driven microservices, fault-tolerant messaging clusters, and low-latency APIs. Own Spring Boot services handling 80K+ monthly customer support requests and an agentic support routing system saving 7K+ hours annually.",
        "languages": "Java 21, Python, SQL, FastAPI, Spring Boot, RabbitMQ, Kafka, LlamaIndex",
        "databases": "PostgreSQL, Oracle SQL, Redis Sentinel, MongoDB, Elasticsearch, Docker, Jenkins, Git, AWS",
        "competencies": "Distributed Systems, Event-Driven Architecture, Async Messaging, Microservices, Caching, Low-Latency APIs, AWS"
    },
    "BE-devops-aws": {
        "archetype": "BE",
        "subtype": "BE-devops-aws",
        "name": "Backend — Cloud Infrastructure, CI/CD Pipelines & DevOps",
        "keywords": ["devops", "aws", "docker", "jenkins", "ci/cd", "infrastructure", "kubernetes", "database", "migration", "cloud", "ec2"],
        "summary": "Backend & Cloud Infrastructure Engineer at Texas Instruments, engineering automated CI/CD deployment pipelines, containerized microservices, and auditable database migration tooling. Own Spring Boot services handling 80K+ monthly requests and parameterized enterprise deployment pipelines.",
        "languages": "Python, Java, Groovy, SQL, Bash/Shell, FastAPI, Spring Boot, Jenkins Pipelines",
        "databases": "Docker, AWS EC2, JFrog Artifactory, Oracle DB, PostgreSQL, Redis, MyBatis Migrations, Linux, Git",
        "competencies": "CI/CD Automation, Containerization, Cloud Infrastructure, Database Migrations, Compliance Gates, Linux Systems, AWS"
    },
    "BE-light-fe": {
        "archetype": "BE",
        "subtype": "BE-light-fe",
        "name": "Backend — API Systems with Frontend Integration & WebSockets",
        "keywords": ["api", "rest", "frontend", "ui", "full stack", "integration", "stenciljs", "ag-grid", "websockets", "graphql"],
        "summary": "Backend & API Systems Engineer at Texas Instruments, designing robust RESTful microservices, Server-Sent Events (SSE) streaming proxies, and UI integrations. Own Spring Boot services for 80K+ monthly support requests and 31 enterprise workflow UI interfaces.",
        "languages": "Java 21, Python, TypeScript, JavaScript, SQL, Spring Boot, FastAPI, StencilJS",
        "databases": "Oracle SQL, PostgreSQL, Redis Sentinel, RabbitMQ, ag-grid, WebSockets, Docker, Git",
        "competencies": "RESTful Microservices, Real-Time Streaming (SSE), API Design, UI Data Layer Integration, Redis Caching, AWS"
    },
    "BE-startups": {
        "archetype": "BE",
        "subtype": "BE-startups",
        "name": "Backend — High Velocity, Sole Ownership & Startup Scale",
        "keywords": ["startup", "ownership", "velocity", "founder", "payments", "razorpay", "integration", "mvp", "growth"],
        "summary": "High-ownership Backend Engineer with a strong track record of sole-developer delivery, payment integrations, and automated operational pipelines from prototype to production. Architected autonomous classification and support systems saving 7K+ hours annually.",
        "languages": "Python, JavaScript, Node.js, SQL, FastAPI, Express, Spring Boot, LlamaIndex",
        "databases": "MongoDB, PostgreSQL, Redis, RabbitMQ, Razorpay Webhooks, Docker, AWS EC2, Git",
        "competencies": "End-to-End Ownership, Fast Prototyping, Webhook Ingestion, Payment Gateways, Microservices, Async APIs, AWS"
    },

    # -------------------------- GENAI ARCHETYPE --------------------------
    "GenAI-agentic-rag": {
        "archetype": "GenAI",
        "subtype": "GenAI-agentic-rag",
        "name": "GenAI — Multi-Agent Orchestration & Enterprise RAG",
        "keywords": ["agent", "multi-agent", "llamaindex", "langchain", "rag", "orchestration", "streaming", "sse", "llm", "vector search"],
        "summary": "Agentic AI & Systems Engineer at Texas Instruments, building and shipping production-grade multi-agent LLM workflows and enterprise RAG pipelines. Architected a 3-layer platform orchestrating 10+ parallel sub-agents across LlamaIndex, Kafka, and FastAPI serving 7K+ daily requests and saving 7K+ hours annually.",
        "jenkins_bullet": "E2E Classification Pipeline: engineered hierarchical multi-stage agentic decisioning engine with RAG option pruning and LiteLLM model routing, reducing manual triage by 20+ hours/day.",
        "caad_bullet": "CAAD Automation: developed FastAPI backend services for alert ingestion, dynamic threshold configuration, and automated autoheal across 200K+ enterprise alerts.",
        "languages": "Python, SQL, FastAPI, LlamaIndex, LangChain, Spring Boot, Kafka, Server-Sent Events (SSE)",
        "databases": "Elasticsearch Vector Search, PostgreSQL, Redis, RabbitMQ, Docker, Jenkins, LiteLLM, Git",
        "competencies": "Multi-Agent Orchestration, Enterprise RAG, Vector Search, Streaming LLM APIs, Prompt Engineering, Distributed Systems, AWS"
    },
    "GenAI-evals-fine-tuning": {
        "archetype": "GenAI",
        "subtype": "GenAI-evals-fine-tuning",
        "name": "GenAI — LLM Evaluation, Benchmarking & Prompt Engineering",
        "keywords": ["eval", "benchmark", "fine-tuning", "prompt engineering", "accuracy", "dataset", "ground truth", "metrics", "ragas"],
        "summary": "AI Systems & Evaluation Engineer at Texas Instruments, designing benchmark-driven eval frameworks and high-accuracy LLM classification pipelines. Built the org's first repeatable AI evaluation framework and multi-agent routing system saving 7K+ hours annually.",
        "jenkins_bullet": "AI Evaluation Framework: pioneered benchmark-driven evaluation suite across 30+ LLMs with synthetic test generation and automated regression tracking, achieving 15% triage accuracy gain.",
        "caad_bullet": "CAAD Monitoring: built FastAPI services capturing 200K+ enterprise system alerts with automated threshold validation and anomaly alerts.",
        "languages": "Python, SQL, FastAPI, LlamaIndex, LiteLLM, Spring Boot, PyTest, LangChain",
        "databases": "Elasticsearch, PostgreSQL, MongoDB, Redis, Docker, Jenkins, Git, Grafana",
        "competencies": "LLM Evaluation Frameworks, Benchmark Design, Prompt Engineering, Model Routing, RAG Optimization, Regression Testing"
    },
    "GenAI-solutions-infra": {
        "archetype": "GenAI",
        "subtype": "GenAI-solutions-infra",
        "name": "GenAI — Scalable AI Infrastructure, Streaming APIs & RAG",
        "keywords": ["infrastructure", "fastapi", "kafka", "streaming", "sse", "scale", "latency", "production", "throughput", "pipeline"],
        "summary": "AI Platform & Infrastructure Engineer at Texas Instruments, designing low-latency streaming architectures, Kafka message backbones, and enterprise RAG services. Own Spring Boot services handling 80K+ monthly requests and an asynchronous multi-agent inference system serving 7K+ daily requests.",
        "jenkins_bullet": "DevSecOps Deployment Pipelines: developed Jenkins CI/CD pipelines deploying containerized microservices to JFrog Artifactory with parameterised SQL migrations across Oracle DBs org-wide.",
        "caad_bullet": "Developed FastAPI backend services for alert management, threshold configuration, and automated autoheal across 200K+ enterprise alerts.",
        "languages": "Python, Java 21, SQL, FastAPI, Spring Boot, Kafka, LlamaIndex, Server-Sent Events",
        "databases": "Redis Sentinel, Elasticsearch, Oracle SQL, PostgreSQL, RabbitMQ, Docker, Jenkins, Git",
        "competencies": "AI Platform Infrastructure, Low-Latency Streaming, Multi-Agent Systems, Event-Driven Architecture, Vector Search, AWS"
    },
    "GenAI-startup-fullstack": {
        "archetype": "GenAI",
        "subtype": "GenAI-startup-fullstack",
        "name": "GenAI — Full Stack Agentic Prototypes & Tool-Calling",
        "keywords": ["prototype", "fullstack", "tool-calling", "founder", "mvp", "automation", "gemini", "elevenlabs"],
        "summary": "Full Stack GenAI Engineer with proven sole-ownership delivery translating complex workflows into autonomous tool-calling agents and production web applications. Architected multi-agent triage systems and customer support automation reducing manual operational workloads by 67%.",
        "jenkins_bullet": "Sole Developer AI Classification: designed, built, evaluated, and deployed an end-to-end agentic query classification system handling 10K+ monthly queries and saving 7K+ hours annually.",
        "caad_bullet": "IIITPrep Automation: built full autonomous customer support triage pipeline utilizing LLM tool-calling over payment and LMS APIs, cutting weekly workload from 15 to 5 hours.",
        "languages": "Python, TypeScript, JavaScript, SQL, FastAPI, React, LlamaIndex, OpenAI/Gemini APIs",
        "databases": "Elasticsearch, PostgreSQL, MongoDB, Redis, Docker, AWS EC2, WebSockets, Git",
        "competencies": "Tool-Calling Agents, Full-Stack Prototyping, Multimodal LLM Pipelines, Context Caching, Vector Databases, AWS"
    },

    # -------------------------- FULLSTACK ARCHETYPE --------------------------
    "FullStack-component-systems": {
        "archetype": "FullStack",
        "subtype": "FullStack-component-systems",
        "name": "Full Stack — Reusable Component Systems & Design Systems",
        "keywords": ["component", "stenciljs", "design system", "ag-grid", "react", "angular", "frontend", "ui/ux"],
        "summary": "Full Stack Engineer at Texas Instruments, building high-performance reusable component libraries and robust backend microservices. Designed 31 enterprise workflow UI interfaces in StencilJS and ag-grid backed by Spring Boot services handling 80K+ monthly support requests.",
        "stencil_bullet": "Developed StencilJS reusable web components and ag-grid data tables across 31 enterprise workflows, featuring client-side MIME checks, hash validation, and multi-part upload handling.",
        "languages": "TypeScript, JavaScript, Java 21, Python, SQL, StencilJS, Spring Boot, FastAPI",
        "databases": "Oracle SQL, PostgreSQL, Redis Sentinel, ag-grid, WebSockets, Docker, Jenkins, Git",
        "competencies": "Reusable Web Components, Design Systems, RESTful Microservices, Responsive UI, File Upload Pipelines, AWS"
    },
    "FullStack-backend-heavy": {
        "archetype": "FullStack",
        "subtype": "FullStack-backend-heavy",
        "name": "Full Stack — Backend Heavy Microservices & Modern UI",
        "keywords": ["backend heavy", "spring boot", "fastapi", "microservices", "full stack", "react", "typescript", "apis"],
        "summary": "Backend-Heavy Full Stack Engineer at Texas Instruments, architecting high-throughput microservices and responsive web applications. Own Spring Boot services handling 80K+ monthly support tickets across 3 ticketing systems and real-time streaming endpoints in FastAPI.",
        "stencil_bullet": "Engineered ticket lifecycle workflows and secure file-upload interfaces in StencilJS integrated with async Spring Boot microservices and RabbitMQ message queues.",
        "languages": "Java 21, Python, TypeScript, SQL, Spring Boot, FastAPI, StencilJS, React",
        "databases": "Oracle DB, PostgreSQL, Redis Sentinel, RabbitMQ, Docker, Jenkins, Git, Elasticsearch",
        "competencies": "Distributed Backend Architecture, Event-Driven Messaging, RESTful APIs, Component Systems, Caching, AWS"
    },
    "FullStack-fast-prototype": {
        "archetype": "FullStack",
        "subtype": "FullStack-fast-prototype",
        "name": "Full Stack — Fast Prototyping, Startup Velocity & APIs",
        "keywords": ["prototype", "velocity", "mvp", "node.js", "react", "fastapi", "electron", "desktop"],
        "summary": "Full Stack Engineer with startup velocity and end-to-end product delivery experience across web, desktop, and API systems. Built customer support automations, medical desktop apps, and enterprise support tools serving 80K+ monthly requests.",
        "stencil_bullet": "Delivered full-stack customer support workflow components and medical desktop image viewers in React and Electron with real-time WebSockets synchronization.",
        "languages": "TypeScript, Python, JavaScript, SQL, React, FastAPI, Node.js/Express, StencilJS",
        "databases": "MongoDB, PostgreSQL, Redis, Docker, AWS EC2, WebSockets, Git",
        "competencies": "Fast Prototyping, Full-Stack Architecture, REST APIs, WebSockets, Startup Velocity, Cross-Platform Apps, AWS"
    }
}
