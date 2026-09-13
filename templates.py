"""
Pre-generated Cold Outreach Templates for Specific Engineering Profiles.
Generated ahead-of-time and populated at runtime with job, company, and recruiter parameters.
Grounded strictly in Shubham Bawner's verified experience (Texas Instruments, IIITPrep, NIT Raipur).
"""

from typing import Dict, Any, List

COLD_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "GenAI-agentic-systems": {
        "name": "GenAI — Multi-Agent Systems & Production RAG",
        "keywords": ["agent", "multi-agent", "llamaindex", "langchain", "rag", "orchestration", "streaming", "sse", "llm"],
        "subject": "Agentic AI & Backend Engineer — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I noticed your engineering team at {company_name} is hiring for the {job_title} position. Given my background designing production multi-agent systems and scalable RAG pipelines at Texas Instruments, I wanted to reach out directly.</p>

<p>A few relevant technical highlights from my work at TI:</p>
<ul>
    <li><strong>Enterprise Support Intelligence Engine (SIE):</strong> Architected an enterprise multi-agent platform orchestrating 10+ parallel sub-agents across LlamaIndex, Kafka, and FastAPI with SSE streaming, serving 7,000+ daily enterprise requests across Claude, Gemini, and GPT-OSS.</li>
    <li><strong>Multi-Source Hybrid RAG:</strong> Implemented hybrid retrieval over Elasticsearch FAQ, techdocs, and product databases with dynamic node pruning and context enrichment.</li>
    <li><strong>Autonomous Ticket Routing:</strong> Sole developer for a hierarchical classification pipeline that recursively traverses BU decision trees using LLM reasoning, saving 7,000+ hours of manual triage annually.</li>
</ul>

<p>I graduated from NIT Raipur (B.Tech) and focus on building low-latency, resilient autonomous agent architectures. I have attached my tailored resume for your review.</p>

<p>Would you or the engineering hiring manager have 10 minutes for a brief call this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "GenAI-evals-fine-tuning": {
        "name": "GenAI — Evals, Benchmarking & Grounded AI",
        "keywords": ["eval", "evals", "benchmark", "groundedness", "fine-tuning", "hallucination", "judge", "golden dataset"],
        "subject": "AI Systems & Evals Engineer — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I saw {company_name}'s opening for the {job_title} role. With my background establishing repeatable AI evaluation harnesses and production agentic pipelines at Texas Instruments, I wanted to share my interest.</p>

<p>Key highlights from my experience:</p>
<ul>
    <li><strong>Repeatable AI Evaluation Harness:</strong> Designed an automated benchmark eval pipeline at TI measuring groundedness, similarity, and accuracy against golden datasets across dynamic product taxonomies.</li>
    <li><strong>Agentic Classification with Pruning:</strong> Traversed multi-level decision trees using retrieval-assisted node pruning and dynamic prompt construction, achieving 99.2% routing accuracy.</li>
    <li><strong>Multi-Provider Routing:</strong> Integrated LiteLLM for dynamic routing and fallback across model families based on latency, cost, and availability.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my resume. I would welcome the opportunity to connect with your engineering leadership.</p>

<p>Would you be open to a quick 10-minute introductory conversation this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "BE-distributed-systems": {
        "name": "Backend — High-Throughput & Event-Driven Systems",
        "keywords": ["distributed", "event-driven", "kafka", "rabbitmq", "redis", "fastapi", "spring boot", "microservices", "latency", "throughput"],
        "subject": "Distributed Systems Engineer (Texas Instruments) — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I am reaching out regarding the {job_title} position at {company_name}. I am a Software Engineer at Texas Instruments specializing in event-driven microservices, distributed messaging, and high-concurrency backend services.</p>

<p>Relevant production systems I have built:</p>
<ul>
    <li><strong>High-Throughput Microservices:</strong> Engineered asynchronous event-driven services in Python (FastAPI) and RabbitMQ with Redis lock-free idempotency, maintaining sub-50ms p95 latency under bursty enterprise workloads.</li>
    <li><strong>Customer Support Platform (CSP):</strong> Core contributor to backend ticketing microservices (Java 21, Spring Boot, Oracle DB, Redis Sentinel) processing 80,000+ monthly requests with zero message loss.</li>
    <li><strong>Webhook Ingestion & Idempotency:</strong> Handled flaky upstream webhook deliverability with persistent deduplication and write-behind batching to relational storage.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my tailored resume. Given {company_name}'s scale and technical priorities, I would love to discuss how I can contribute.</p>

<p>Would you have 10 minutes for a brief discussion this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "BE-devops-aws": {
        "name": "Backend — Cloud Infrastructure, CI/CD & DevOps",
        "keywords": ["devops", "aws", "docker", "jenkins", "ci/cd", "infrastructure", "kubernetes", "database", "migration"],
        "subject": "Backend & Cloud Infrastructure Engineer — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I saw {company_name}'s posting for the {job_title} role and wanted to reach out. As a Software Engineer at Texas Instruments, I have owned both core backend services and automated CI/CD infrastructure.</p>

<p>Highlights of my infrastructure and backend work:</p>
<ul>
    <li><strong>Automated Database CI/CD Pipeline:</strong> Sole developer for an enterprise Jenkins pipeline (Groovy, Docker, MyBatis Migrations) automating auditable SQL DDL/DML migrations across Oracle DBs with Jira approval gates.</li>
    <li><strong>Containerized Deployments:</strong> Packaged and deployed production microservices with volume-mounted logging, health checks, and alerting integrations in Splunk and NewRelic.</li>
    <li><strong>Cloud Deployments:</strong> Deployed containerized services on AWS EC2, configuring reverse proxies, SSL termination, and automated restart policies.</li>
</ul>

<p>I graduated from NIT Raipur (B.Tech) and have attached my resume. I would be glad to discuss how my backend and infrastructure background aligns with your roadmap.</p>

<p>Would you be open to a 10-minute call this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "BE-light-fe": {
        "name": "Backend — API Design with UI Integration",
        "keywords": ["api", "rest", "frontend", "ui", "full stack", "integration", "stenciljs", "ag-grid", "graphql", "endpoints"],
        "subject": "Backend & API Systems Engineer — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I am reaching out regarding the {job_title} role at {company_name}. I am a Software Engineer at Texas Instruments with experience designing high-performance RESTful APIs that power complex enterprise user interfaces.</p>

<p>Key contributions:</p>
<ul>
    <li><strong>Enterprise Workflows Backend:</strong> Designed REST APIs in Spring Boot and FastAPI powering 31 customer support workflows in StencilJS and ag-grid.</li>
    <li><strong>Secure Upload Architecture:</strong> Engineered multi-part file upload endpoints with virus scanning, client-side MIME verification, and SHA-256 tamper validation.</li>
    <li><strong>Real-time Data Streaming:</strong> Implemented Server-Sent Events (SSE) and WebSocket synchronization for instant UI progress updates.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my resume. I would appreciate the chance to discuss how my skills fit {company_name}'s needs.</p>

<p>Would you have 10 minutes this week for an introductory conversation?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "FullStack-component-systems": {
        "name": "Full Stack — Reusable Components & Enterprise Web Apps",
        "keywords": ["frontend", "components", "react", "angular", "stenciljs", "typescript", "ui/ux", "web"],
        "subject": "Full Stack Engineer (Texas Instruments) — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I noticed {company_name} is looking for a {job_title}. I am a Software Engineer at Texas Instruments with hands-on production experience building reusable frontend component systems and scalable backend microservices.</p>

<p>My recent work includes:</p>
<ul>
    <li><strong>Enterprise Component System:</strong> Built 31 web components in StencilJS and ag-grid backed by Spring Boot microservices handling 80,000+ monthly requests.</li>
    <li><strong>Modern Frontend Architecture:</strong> Created responsive, accessible interfaces with complex drag-and-drop interactions and real-time state synchronization.</li>
    <li><strong>Rapid AI-Driven Delivery:</strong> Context-engineered Claude Code workflows with component specs and design systems, accelerating delivery timeline by 50%.</li>
</ul>

<p>I graduated from NIT Raipur (B.Tech) and have attached my tailored resume. I would love to learn more about your frontend and product engineering initiatives.</p>

<p>Would you be open to a 10-minute call this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "Founder-speed": {
        "name": "Startup / Founder Pitch — High Agency & Ownership",
        "keywords": ["founder", "early stage", "seed", "series a", "fast-paced", "autonomy", "ownership", "generalist"],
        "subject": "High-agency Engineer for {company_name} ({job_title})",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I have been following {company_name}'s mission closely and wanted to reach out regarding the {job_title} role. I am an engineer who thrives in high-autonomy environments where product velocity and production reliability both matter.</p>

<p>What I bring to early-stage teams:</p>
<ul>
    <li><strong>Sole Ownership & Ambiguity:</strong> Discovered, designed, and deployed an autonomous AI classification system at Texas Instruments routing 10,000+ queries/month and saving 7,000 hours annually—handling spec, development, evals, and deployment alone.</li>
    <li><strong>Direct Founder Track Record:</strong> Consulted directly with the founder of IIITPrep, building an autonomous customer support tool that cut founder weekly support effort from 15 hours to 5 hours (67% reduction).</li>
    <li><strong>Broad Technical Stack:</strong> Production depth in Python (FastAPI, LlamaIndex), Java/Spring Boot, distributed message queues, and modern web interfaces.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my resume. I would love to hear what technical hurdles your team is tackling right now.</p>

<p>Would you have 10 minutes this week for a brief conversation?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    }
}


def match_template(
    job_title: str,
    jrd_text: str,
    recipient_headline: str = "",
    templates: Dict[str, Dict[str, Any]] = None
) -> str:
    """
    Deterministically selects the best matching pre-generated template using keyword scoring.
    No LLM required.
    """
    templates = templates if templates is not None else COLD_TEMPLATES

    # 1. Founder / Executive check
    hl_lower = (recipient_headline or "").lower()
    if any(h in hl_lower for h in ["founder", "co-founder", "ceo", "cto", "managing director"]) and "Founder-speed" in templates:
        return "Founder-speed"

    combined = (f"{job_title} {jrd_text}").lower()

    # Score each template
    scores = {}
    for t_id, t_info in templates.items():
        score = 0
        for kw in t_info["keywords"]:
            if kw in combined:
                # Give higher weight to matches in job title
                weight = 3 if kw in job_title.lower() else 1
                score += weight
        scores[t_id] = score

    best_t = max(scores, key=scores.get)
    if scores[best_t] == 0:
        return "BE-distributed-systems" if "BE-distributed-systems" in templates else best_t  # Solid default

    return best_t
