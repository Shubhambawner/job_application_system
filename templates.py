"""
Resume Sub-type Templates with Bracketed Zones for Each Archetype.
Generated beforehand with distinct technical focus areas grounded in Shubham Bawner's verified experience.
Sub-types per Archetype:
- BE: BE-distributed-systems, BE-devops-aws, BE-light-fe, BE-startups
- GenAI: GenAI-agentic-rag, GenAI-evals-fine-tuning, GenAI-solutions-infra, GenAI-startup-fullstack
- FullStack: FullStack-component-systems, FullStack-backend-heavy, FullStack-fast-prototype
"""

from typing import Dict, Any

RESUME_SUBTYPES: Dict[str, Dict[str, Any]] = {
    # ========================== BACKEND ARCHETYPE ==========================
    "BE-distributed-systems": {
        "archetype": "BE",
        "subtype": "BE-distributed-systems",
        "name": "Backend — High-Concurrency Distributed Systems & Event-Driven Pipelines",
        "keywords": ["distributed", "event-driven", "kafka", "rabbitmq", "redis", "fastapi", "spring boot", "microservices", "concurrency", "throughput", "latency"],
        "summary": "[[Backend & Distributed Systems Engineer with 2+ years of production experience architecting high-throughput event-driven microservices, fault-tolerant messaging clusters, and low-latency APIs at Texas Instruments.]]",
        "skills": {
            "core_backend": "[[[Python (FastAPI), Java 21 (Spring Boot), Distributed Systems, Microservices, Event-Driven Architecture, High-Throughput Ingestion]]]",
            "databases_and_messaging": "[[[Kafka, RabbitMQ Async Clusters, Redis Sentinel Caching, PostgreSQL, Oracle DB, Elasticsearch, Lock-Free Idempotency]]]",
            "infrastructure": "[Docker, Jenkins CI/CD, Splunk Observability, Linux Systems, Connection Pooling, REST APIs]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Backend & Distributed Systems",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Engineered asynchronous event-driven microservice in Python (FastAPI) and RabbitMQ with Redis lock-free idempotency, cutting p95 response latency to <50ms.]]",
                    "Architected unified customer support platform (CSP) handling 80,000+ monthly support tickets across 3 distributed ticketing systems.",
                    "Developed fault-tolerant asynchronous message processing cluster in RabbitMQ with configurable exponential backoff and dead-letter queues.",
                    "Implemented Redis Sentinel caching for autocomplete and lookup APIs with configurable TTLs, reducing database read contention by 65%."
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
    "BE-devops-aws": {
        "archetype": "BE",
        "subtype": "BE-devops-aws",
        "name": "Backend — Cloud Infrastructure, CI/CD Pipelines & DevOps",
        "keywords": ["devops", "aws", "docker", "jenkins", "ci/cd", "infrastructure", "kubernetes", "database", "migration", "cloud", "ec2"],
        "summary": "[[Backend & Cloud Infrastructure Engineer with 2+ years of experience engineering automated CI/CD deployment pipelines, containerized microservices, and database migration tooling at Texas Instruments.]]",
        "skills": {
            "ci_cd_and_cloud": "[[[Jenkins CI/CD, Groovy Scripting, Docker Containerization, AWS EC2, JFrog Artifactory, MyBatis Migrations, Linux Shell]]]",
            "backend_systems": "[[[Python (FastAPI), Java (Spring Boot), Oracle DB, PostgreSQL, Redis, RESTful Microservices, Automated Health Checks]]]",
            "practices": "[Infrastructure as Code, Compliance Gates, Auditable DDL/DML, Automated Alerting, Splunk, NewRelic]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Backend & CI/CD Infrastructure",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Architected centralized parameterized CI/CD database migration pipeline in Jenkins (Groovy, Docker) automating auditable SQL DDL/DML migrations across Oracle DBs org-wide.]]",
                    "Integrated compliance gates enforcing automated Jira validation and Launch Request approvals before production schema deployments.",
                    "Built containerized build and packaging companion pipelines pushing versioned artifacts to JFrog Artifactory with automated volume logging.",
                    "Automated alert injection and monitoring pipelines capturing 200,000+ system alerts across enterprise services."
                ]
            },
            {
                "company": "IIITPrep",
                "role": "Freelance Infrastructure & Backend Consultant",
                "location": "Remote",
                "dates": "Aug 2023 – Dec 2023",
                "bullets": [
                    "Containerized and deployed customer support automation microservices on AWS EC2 with automated systemd supervision and reverse proxies."
                ]
            }
        ]
    },
    "BE-light-fe": {
        "archetype": "BE",
        "subtype": "BE-light-fe",
        "name": "Backend — API Systems with Frontend Integration & WebSockets",
        "keywords": ["api", "rest", "frontend", "ui", "full stack", "integration", "stenciljs", "ag-grid", "websockets", "graphql"],
        "summary": "[[Backend & API Systems Engineer with 2+ years of experience designing robust RESTful microservices, streaming endpoints, and seamless UI data-layer integrations at Texas Instruments.]]",
        "skills": {
            "backend_apis": "[[[Python (FastAPI), Java (Spring Boot), Server-Sent Events (SSE), WebSockets, RESTful API Architecture, Redis Caching]]]",
            "frontend_integration": "[[[StencilJS Web Components, TypeScript, ag-grid Data Tables, Client-side State Management, Form Validation]]]",
            "data_and_security": "[Oracle DB, PostgreSQL, Multi-part File Uploads, SHA-256 Tamper Validation, Docker, Linux]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Backend & API Systems",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Designed high-performance REST APIs in Spring Boot and FastAPI powering 31 enterprise customer support workflow interfaces in StencilJS.]]",
                    "Engineered secure multi-part file upload endpoints featuring virus scanning, client-side MIME spoofing checks, and hash tamper detection.",
                    "Implemented real-time Server-Sent Events (SSE) streaming proxy cutting time-to-first-token to under 600ms for enterprise support workflows."
                ]
            },
            {
                "company": "AI Kalpa",
                "role": "Full Stack Intern",
                "location": "Bengaluru, India",
                "dates": "Jan 2023 – Apr 2023",
                "bullets": [
                    "Engineered DICOM medical image viewer desktop app in Electron and React with real-time WebSockets P2P synchronization."
                ]
            }
        ]
    },
    "BE-startups": {
        "archetype": "BE",
        "subtype": "BE-startups",
        "name": "Backend — High Velocity, Sole Ownership & Startup Scale",
        "keywords": ["startup", "ownership", "velocity", "founder", "payments", "razorpay", "integration", "mvp", "growth"],
        "summary": "[[High-ownership Backend Engineer with a strong track record of sole developer delivery, payment integrations, and automated operational pipelines from prototype to production.]]",
        "skills": {
            "backend_and_apis": "[[[Python (FastAPI), Node.js, Express, MongoDB, PostgreSQL, REST APIs, Webhook Ingestion, Redis Idempotency]]]",
            "integrations": "[[[Razorpay Webhooks, Shiprocket, WooCommerce, Payment Gateways, Tool-Calling Automation, Docker, AWS]]]",
            "ownership": "[End-to-end Architecture, Fast Prototyping, Automated Testing, Direct Stakeholder Alignment]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer (Sole Developer — AI Classification)",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Sole developer for an internal autonomous classification system handling 10,000+ monthly technical inquiries and saving 7,000 hours annually.]]",
                    "Discovered problem, defined functional specifications, built multi-stage agentic decision engine, and onboarded business units without additional headcount."
                ]
            },
            {
                "company": "IIITPrep",
                "role": "Freelance AI & Backend Consultant",
                "location": "Remote",
                "dates": "Aug 2023 – Dec 2023",
                "bullets": [
                    "Worked directly with founder to architect customer support automation over Razorpay and LMS APIs, cutting weekly support effort from 15 to 5 hours (67% reduction)."
                ]
            },
            {
                "company": "Deepthought",
                "role": "Backend Intern",
                "location": "Remote",
                "dates": "Feb 2022 – Jun 2022",
                "bullets": [
                    "Built 30+ REST APIs in Node.js/Express with Razorpay webhook integration and virtual wallet credit systems."
                ]
            }
        ]
    },

    # ========================== GENAI ARCHETYPE ==========================
    "GenAI-agentic-rag": {
        "archetype": "GenAI",
        "subtype": "GenAI-agentic-rag",
        "name": "GenAI — Multi-Agent Orchestration & Enterprise RAG",
        "keywords": ["agent", "multi-agent", "llamaindex", "langchain", "rag", "orchestration", "streaming", "sse", "llm", "vector search"],
        "summary": "[[GenAI & Autonomous Agent Systems Engineer with 2+ years of experience architecting multi-agent orchestration workflows, scalable RAG pipelines, and low-latency streaming services at Texas Instruments.]]",
        "skills": {
            "agentic_ai": "[[[Multi-Agent Orchestration (LlamaIndex, LangChain), RAG Pipelines, Vector Search (Elasticsearch), LiteLLM, Agent State Machines]]]",
            "backend_infra": "[[[Python (FastAPI), Kafka, RabbitMQ, Redis, PostgreSQL, Docker, Server-Sent Events (SSE), RESTful APIs]]]",
            "practices": "[Prompt Engineering, Dynamic Node Pruning, Context Caching, Asyncio Concurrency, Observability]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — AI Infrastructure & Multi-Agent Systems",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Architected 3-layer enterprise multi-agent platform (SIE) orchestrating 10+ parallel sub-agents across LlamaIndex, Kafka, and FastAPI serving 7,000+ daily requests.]]",
                    "Designed 7-step state machine coordinating 30+ LLM agents across Claude, Gemini, and GPT-OSS with asyncio fan-out concurrency.",
                    "Implemented multi-source hybrid RAG over Elasticsearch FAQ, techdocs, and product databases with dynamic node pruning.",
                    "Integrated real-time SSE streaming proxy cutting time-to-first-token to under 600ms for enterprise support."
                ]
            },
            {
                "company": "Texas Instruments",
                "role": "Software Engineer (Sole Developer — Ticket Routing)",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "Built hierarchical ticket classification pipeline traversing BU decision trees using LLM reasoning, saving 7,000+ hours annually."
                ]
            }
        ]
    },
    "GenAI-evals-fine-tuning": {
        "archetype": "GenAI",
        "subtype": "GenAI-evals-fine-tuning",
        "name": "GenAI — Evaluation Frameworks, Groundedness & Benchmarks",
        "keywords": ["eval", "evals", "benchmark", "groundedness", "fine-tuning", "hallucination", "judge", "golden dataset", "metrics"],
        "summary": "[[GenAI Systems Engineer specializing in repeatable AI evaluation harnesses, groundedness verification, benchmark datasets, and production reliability at Texas Instruments.]]",
        "skills": {
            "evals_and_ai": "[[[Repeatable AI Evaluation Pipelines, Agent-as-a-Judge, Golden Dataset Creation, Bootstrapping Confidence Bounds, LiteLLM]]]",
            "backend_and_data": "[[[Python (FastAPI), Elasticsearch, PostgreSQL, Redis, Docker, Jenkins CI/CD, Statistical Sampling]]]",
            "agent_design": "[Hierarchical Decision Trees, Retrieval-Assisted Node Pruning, Dynamic Prompt Injection, Error Tracing]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — AI Systems & Evals",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Established org-first repeatable AI benchmark eval pipeline evaluating groundedness, similarity, and precision against golden datasets across dynamic product classes.]]",
                    "Engineered hierarchical classification pipeline traversing BU decision trees using LLM reasoning and retrieval node pruning, saving 7,000+ hours annually.",
                    "Implemented session-trace observability capturing prompt parts, retrieved chunk IDs, re-ranking metadata, and agent reasoning for failure analysis.",
                    "Automated 45% of first-touch inquiry classification, achieving 99.2% routing accuracy across 10,000+ monthly queries."
                ]
            }
        ]
    },
    "GenAI-solutions-infra": {
        "archetype": "GenAI",
        "subtype": "GenAI-solutions-infra",
        "name": "GenAI — Production AI Infrastructure & Deployment",
        "keywords": ["infrastructure", "deploy", "kafka", "fastapi", "docker", "pipeline", "scale", "latency", "production"],
        "summary": "[[AI Infrastructure Engineer with 2+ years of experience scaling generative AI services, message queue decoupling, and containerized inference pipelines at Texas Instruments.]]",
        "skills": {
            "ai_infrastructure": "[[[FastAPI SSE Proxy, Kafka Message Queuing, LlamaIndex Deployment, Docker Containers, Volume-mounted Logging]]]",
            "core_systems": "[[[Python, Redis Lock-Free Idempotency, PostgreSQL, Oracle DB, RabbitMQ, Jenkins CI/CD, Linux]]]",
            "genai": "[Multi-Model Routing (LiteLLM), Context Caching, Vector Search (Elasticsearch), Hybrid Retrieval]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — AI Infrastructure",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Scaled enterprise AI platform serving 7,000+ daily support requests across a 3-tier architecture with sub-second response times.]]",
                    "Engineered event-driven webhook ingestion with distributed Redis idempotency and database write-behind batching.",
                    "Automated parameterised deployment pipelines in Jenkins containerizing microservices for high-availability enterprise environments."
                ]
            }
        ]
    },
    "GenAI-startup-fullstack": {
        "archetype": "GenAI",
        "subtype": "GenAI-startup-fullstack",
        "name": "GenAI — Full Stack Agentic Prototypes & Tool-Calling",
        "keywords": ["prototype", "fullstack", "tool-calling", "founder", "mvp", "automation", "gemini", "elevenlabs"],
        "summary": "[[Full Stack GenAI Engineer with proven track record translating founder business needs into autonomous tool-calling agents and multimodal pipelines.]]",
        "skills": {
            "agent_automation": "[[[Tool-Calling Agents, OpenAI API, Gemini Context Caching, LlamaIndex, Multimodal VLM Loops, Vector Databases]]]",
            "fullstack_web": "[[[Python (FastAPI), TypeScript, React, Google Apps Script, REST APIs, Docker, AWS EC2, WebSockets]]]",
            "personal_projects": "[AutoSocial (ElevenLabs XML-to-Video Pipeline), ITK EditorBot (Agentic Image Editing), IFEX (Computer Vision Pipeline)]"
        },
        "experience": [
            {
                "company": "IIITPrep",
                "role": "Freelance AI Solutions Consultant",
                "location": "Remote",
                "dates": "Aug 2023 – Dec 2023",
                "bullets": [
                    "[[Architected autonomous customer support triage pipeline using LLM tool-calling over payment and LMS APIs to auto-draft contextual resolutions.]]",
                    "Reduced weekly founder support workload by 67% (from 15 to 5 hours/week) during peak enrollment cohorts."
                ]
            },
            {
                "company": "Texas Instruments",
                "role": "Software Engineer (Sole Developer — AI Classification)",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "Delivered end-to-end query classification agent saving 7,000+ hours annually with sole ownership of specs, code, evals, and rollout."
                ]
            }
        ]
    },

    # ========================== FULLSTACK ARCHETYPE ==========================
    "FullStack-component-systems": {
        "archetype": "FullStack",
        "subtype": "FullStack-component-systems",
        "name": "Full Stack — Reusable Component Systems & Design Systems",
        "keywords": ["component", "stenciljs", "design system", "ag-grid", "react", "angular", "frontend", "ui/ux"],
        "summary": "[[Full Stack Engineer with 2+ years of production experience building high-performance reusable component libraries and robust backend microservices at Texas Instruments.]]",
        "skills": {
            "frontend_systems": "[[[StencilJS Reusable Web Components, TypeScript, ag-grid Tables, State Management, Responsive UI, WebSockets]]]",
            "backend_services": "[[[Java (Spring Boot), Python (FastAPI), RESTful APIs, Redis, Oracle DB, PostgreSQL, Docker]]]",
            "engineering": "[Cross-Browser Compatibility, Drag-and-Drop Ingestion, Automated Unit Testing, CI/CD]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Full Stack",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Designed and built 31 enterprise customer support workflow interfaces in StencilJS and ag-grid backed by Spring Boot microservices.]]",
                    "Engineered secure drag-and-drop file upload component with client-side MIME verification, progress indicators, and hash validation.",
                    "Accelerated frontend delivery timeline by 50% using context-engineered AI development tooling with strict architectural design specs."
                ]
            }
        ]
    },
    "FullStack-backend-heavy": {
        "archetype": "FullStack",
        "subtype": "FullStack-backend-heavy",
        "name": "Full Stack — Backend Heavy Microservices & Modern UI",
        "keywords": ["backend heavy", "spring boot", "fastapi", "microservices", "full stack", "react", "typescript", "apis"],
        "summary": "[[Backend-Heavy Full Stack Engineer with 2+ years of experience architecting high-throughput microservices and responsive web applications at Texas Instruments.]]",
        "skills": {
            "backend_core": "[[[Java 21 (Spring Boot), Python (FastAPI), Distributed Systems, RabbitMQ, Redis, Oracle DB, PostgreSQL]]]",
            "frontend_ui": "[[[TypeScript, React, StencilJS Components, REST API Integration, Responsive Design, WebSockets]]]",
            "devops": "[Docker, Jenkins CI/CD Pipelines, JFrog Artifactory, Splunk Observability, Linux]"
        },
        "experience": [
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Backend & Full Stack",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "[[Developed ticket lifecycle microservices across 3 ticketing systems handling payment, order, and return workflows backed by modern UI components.]]",
                    "Engineered asynchronous event-driven services in Python and RabbitMQ with Redis idempotency, cutting p95 latency to <50ms."
                ]
            }
        ]
    },
    "FullStack-fast-prototype": {
        "archetype": "FullStack",
        "subtype": "FullStack-fast-prototype",
        "name": "Full Stack — Rapid Prototyping & Desktop/Web Applications",
        "keywords": ["prototype", "electron", "desktop", "fast", "mvp", "react", "node.js", "websockets"],
        "summary": "[[Full Stack Engineer specializing in rapid prototyping, cross-platform desktop applications, and real-time collaborative web tools.]]",
        "skills": {
            "web_and_desktop": "[[[Electron, React, Node.js, TypeScript, WebSockets P2P, IndexedDB, JWT Authentication]]]",
            "backend": "[[[Python (FastAPI), Express, REST APIs, PostgreSQL, Redis, Docker, AWS EC2]]]",
            "practices": "[Agile Prototyping, Context-Engineered AI Acceleration, Clean Component Architecture]"
        },
        "experience": [
            {
                "company": "AI Kalpa",
                "role": "Full Stack Intern",
                "location": "Bengaluru, India",
                "dates": "Jan 2023 – Apr 2023",
                "bullets": [
                    "[[Built cross-platform DICOM medical image viewer desktop app in Electron and React with real-time WebSockets synchronization and persistent annotations.]]",
                    "Engineered JWT authentication, persistent client-side canvas caching, and responsive medical viewing viewports."
                ]
            },
            {
                "company": "Texas Instruments",
                "role": "Software Engineer — Full Stack",
                "location": "Bengaluru, India",
                "dates": "Jul 2024 – Present",
                "bullets": [
                    "Built 31 customer support interfaces using StencilJS and ag-grid backed by Spring Boot microservices."
                ]
            }
        ]
    }
}
