"""
Cold Outreach Email Templates.
Direct, high-conviction, authentic tone tailored to Shubham Bawner's verified background.
Avoids generic corporate pleasantries; leads with production impact metrics.
"""

from typing import Dict, Any

COLD_TEMPLATES: Dict[str, Dict[str, str]] = {
    "GenAI": {
        "subject": "AI Systems Engineer (Texas Instruments) — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I noticed your team at {company_name} is expanding engineering for the {job_title} role. I wanted to reach out directly given my background building production agentic AI systems and backend infrastructure at Texas Instruments.</p>

<p>At TI, I designed and delivered:</p>
<ul>
    <li><strong>Enterprise Support Intelligence Engine (SIE):</strong> Multi-agent platform orchestrating 10+ parallel sub-agents across LlamaIndex, Kafka, and FastAPI with SSE streaming, serving 7,000+ daily enterprise requests across Claude, Gemini, and GPT-OSS.</li>
    <li><strong>Autonomous Thread Classification System:</strong> Hierarchical multi-stage agent traversing BU decision trees using LLM reasoning and retrieval-assisted node pruning, saving 7,000+ hours of manual moderation annually.</li>
    <li><strong>Repeatable AI Evaluation Harness:</strong> Golden-dataset benchmark pipeline measuring groundedness, accuracy, and confidence bounds before production rollouts.</li>
</ul>

<p>I graduated from NIT Raipur (B.Tech) and focus on autonomous agent architecture, scalable RAG, and high-throughput backend services. I have attached my tailored resume for your review.</p>

<p>Would you or the engineering hiring manager have 10 minutes this week for a brief conversation?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "BE": {
        "subject": "Backend / Distributed Systems Engineer — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I am reaching out regarding the {job_title} opening at {company_name}. I am a Software Engineer at Texas Instruments specializing in distributed systems, event-driven microservices, and high-throughput backend pipelines.</p>

<p>A few highlights from my recent production work:</p>
<ul>
    <li><strong>High-Throughput Microservices:</strong> Built asynchronous event-driven services using Python (FastAPI), RabbitMQ, and Redis lock-free idempotency, maintaining sub-50ms p95 latency under bursty enterprise workloads.</li>
    <li><strong>Enterprise Customer Support Platform (CSP):</strong> Contributed to ticketing lifecycle backend across 3 core systems (Java 21, Spring Boot, Oracle DB, Redis Sentinel) handling 80,000+ monthly requests with zero message loss.</li>
    <li><strong>Automated CI/CD Database Pipelines:</strong> Sole developer for a centralized parameterised pipeline executing auditable DDL/DML migrations across enterprise Oracle databases with Jira validation gates.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur. Given {company_name}'s focus on engineering reliability and scale, I believe I can make an immediate contribution to your team. My resume is attached.</p>

<p>Would you be open to a quick 10-minute introductory call this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "FullStack": {
        "subject": "Full Stack Engineer (TypeScript / Python / Java) — {job_title} at {company_name}",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I saw that {company_name} is hiring for the {job_title} position. I am a Software Engineer at Texas Instruments with experience across the modern web stack—building reusable component architectures and robust backend microservices.</p>

<p>A summary of my recent work:</p>
<ul>
    <li><strong>Enterprise Component Systems:</strong> Built 31 customer support workflow interfaces in StencilJS and ag-grid backed by Spring Boot microservices handling 80,000+ monthly transactions.</li>
    <li><strong>Secure Media & File Ingestion:</strong> Engineered drag-and-drop file upload pipelines with client-side MIME-spoofing detection and SHA-256 hash validation.</li>
    <li><strong>AI-Accelerated Development:</strong> Context-engineered engineering workflows that halved frontend ramp-up timelines while enforcing strict component design standards.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my tailored resume. I would welcome the opportunity to speak with your team about how I can contribute to {company_name}.</p>

<p>Would you have time for a brief 10-minute discussion this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    },
    "Founder": {
        "subject": "Fast-moving Software Engineer for {company_name} ({job_title})",
        "body_html": """<p>Hi {recipient_first_name},</p>

<p>I follow {company_name}'s progress closely and wanted to reach out directly regarding the {job_title} position. I am an engineer who thrives in high-ownership, fast-paced environments where speed and production rigor both matter.</p>

<p>What I bring:</p>
<ul>
    <li><strong>Autonomous Execution:</strong> Sole developer for a production AI classification system at Texas Instruments routing 10,000+ queries/month and saving 7,000 hours annually—owning everything from problem discovery and architecture to evals and CI/CD.</li>
    <li><strong>Startup Track Record:</strong> Consulted directly with the founder of IIITPrep, architecting an autonomous customer support triage tool that reduced weekly founder workload by 67% (15 → 5 hours).</li>
    <li><strong>Full-Stack Depth:</strong> Strong foundation in Python (FastAPI, LlamaIndex), Java/Spring Boot, distributed messaging (Kafka/RabbitMQ), and modern frontend tooling.</li>
</ul>

<p>I hold a B.Tech from NIT Raipur and have attached my resume. I would love to learn more about your engineering priorities and share how I can help build.</p>

<p>Would you be open to a quick 10-minute chat this week?</p>

<p>Best regards,<br>
<strong>Shubham Bawner</strong><br>
Bengaluru, India | +91 9179927641<br>
<a href="https://linkedin.com/in/shubhambawner">LinkedIn</a> | <a href="https://github.com/Shubhambawner">GitHub</a></p>
"""
    }
}
