# ElevenLabs

We measured the average monthly 1st response time (SLA) for the technical queries, which has gone down by 25%+ after this solution was implemented.
The accuracy of agentic process was measured by number of re-assignments overriding its decisions, which turns out to be in 70% meaning only 30-35% queries now require the manual re-assignment, and rest of them are successfully reducing the manual triage/assignment workload by 65-70%

## [Queston]

At TI, I have delivered an end-to-end solution for automated classification and routing of queries on technical forum to the respective experts for resolution.
This system has reduced the manual triage time app engineers had to spend on moderation activity, to manually assign the technical queries to respective experts based on the expertise by 60%, saving roughly 7K hours overall annually.

## [Queston]

I personally feel that engineering solutions and challenges at fast paced startup like Elevenlabs is a perfect opportunity for career growth and learnings for my current level of experience and skillset.

## [Queston]

I have a very interesting personal project -  *AutoSocial* . This project takes a topic or piece of text and turns it into a fully rendered, narrated explainer video.
(not a straightforward generative video, but an assembly of steps resembling the actual video composition)
in this project I have used ElevenLabs voice generation along with time-synchronized visuals.
https://github.com/Shubhambawner/componentResolver
https://github.com/Shubhambawner/xml2video

## [Queston]

AI agent or automation in production: 
TI E2E Ticket Routing System (Internal workflow for ALL tickets created at https://e2e.ti.com/)

Description: 
part 1: query classification: Built an Agentic workflow for hierarchical multi-stage classification, which traverses BU-specific decision trees using LLM-based reasoning with retrieval assisted node pruning and dynamic prompt construction.
part 2: auto-assignment of experts based on experts and BU-provided deterministic mapping.

Scale and Impact:
This system has reduced the manual triage time app engineers had to spend on moderation activity, to manually assign the technical queries to respective experts based on the expertise by 80%, saving roughly 7K hours overall annually.

Key learnings:
1. All the possible deterministic application logic must live outside scope of LLM. (like role access, logical evaluations, etc)
2. Evaluation pipelines: Automated statistical evaluation pipelines based on golden dataset and heuristics is mandatory for any system to be considered mature/deployable.
3. Observability and error tracing: the system must have systematic request-id/session-id based full trace available for a time window for prompt-parts, retrieved chunk ids, re-ranking process metadata, agentic response and reasoning. this is helpful in initial phases to find the optimization opportunities, as well as analyzing the failures.

## [Queston]

Approach for building an evaluation harness for an AI agent:
Approach 1: for agents with non-deterministic responses (conversational agents)
1. We need a golden data set of queries-answers in first place, which are either given by human experts after considerable thought on completeness, exhaustibility and accuracy. 
2. Agent-as-a-judge to score the target systems answers in multiple dimensions: groundednes against retrieval/context, similarity/quality of the answers against the golden dataset, as well as evaluation can also be placed for retrieval process (which can be another separate flow to be accurate)
3. The average of the scores given by judge agent is never the true number to be stated. For SLA strict confidence level metrics, bootstrapping/resampling based adjusted lower bounds are generally safe to be considered.

## [Queston]

Problem discovery:
This opportunity was identified as a part of exploration in the moderation activity (which includes many activities, along with automated routing. This was most easily measurable, low-risk/high impact/time saving opportunity for which minimal amounts of datasets could be made available easily) 
Decision process:
1. Initial thought I had was to finetune a model to inherently know the classes for the classification task, but we did not go with this approach, as class definitions are dynamic (5-10% classes change monthly, based on evolving product lines), complex and are linked to each other hierarchically.  Additionally, the scale of data required was not reliably available.
2. The hirarchial nesting structure of classes led me to design an agentic loop that traverses each level recursively instead of single-pass agent.
3. The automated eval pipeline was built as each moderator could only provide limited dataset.
4. The custom class based instructions, query pre-processing, node-pruning were the optimizations identified and added later to the process as we had deep insights due to evaluation process.

## [Queston]

production-readiness: Each forum provides their golden dataset for evaluations, and iteratively updates the class-definitions based on scores, in order to make sure process has acceptable accuracy in the production.
secure: the agent is only limited to output the path of classes (parent class, child class...) and deterministic app process has the responsibility to validate this, map to the experts if available, and trigger the assignment. the impact area is scoped to threads being mis-routed/left unattended in the event of prompt injection. (with the flagging/alerting system in place)

# Hackerrank

## [Queston]

Looking for opportunities that provide growth in multiple fronts including exposure to newer chellanges and knowledge to depths of backend systems and applied AI.

## [Queston]

I have gained exposure to delivering and working of Agentic AI solutions at scale, which is where I am looking to grow as a next advancement in my career. Sarvam AI provides the best opportunity to work at the frontier of AI based problems solutions at the national level. 
Additionally, having worked with startups as a freelancer, I have grown a passion towards fast paced and growth environment.

# some company

## [Queston] Please describe your experience with GenAI

I have a robust exposure to building agentic solutions at production scale, including an autonomous technical query routing agent that saves 7k hours of manual triage work by routing 10k+ queries per month, and multi agent orchestration agent in llamaindex for context enrichment of support chatbot agent designed to answer customer questions at scale.
With these 2 major projects along with several complex hobby projects, I have first hand exposure to building and designing GenAI solutions including agentic RAG, graph RAG, hirarchial chunking, complex retrival and re ranking strategies, vector dahabases, prompt orchestration and dynamic injection, A2A implementation, MCPs, etc.

## [Queston] Have you led any module end-to-end?

I have led the end to end (from functional spec to production) the autonomous agent for query routing. (TI E2E Thread moderation agent)

## [Queston] Please describe your experience leading a module end-to-end. 

After the problem discovery, I had several interactions to understand the manual process of e2e thread moderation. I lernt about the chellanges like limited data availablity, dynamicness in expert availablity, etc.
Then I came up with technical design for autonomous agent based on the situation. I was the leading hand in developement for this, along with some support for infra provisioning like k8/docker pipelines.
Then, in order to confidently gauge the production readyness, we built the automated evaluation and testing pipeline for the agent, and then gradually onboarded each buisness unit into the process. 
Via the evaluation and detailed logs, couple of optimizations were also doscovered, which led to improvements in agent architecture leading accuracy enhancements. 
After production launch, we are also having observablity and alerting in place to detect and resolve the issues.

## [Queston] Please describe your customer-facing experience in internships or full-time roles that you’ve held (be detailed and specific)*

IIITPrep (Freelance Consultant)

I worked directly with the founder of IIITPrep to understand a growing customer support challenge during peak enrollment periods. Through discussions with the owner, I identified the most common support workflows, the systems involved, and the key operational bottlenecks. Based on these requirements, I designed and built an automation solution that consolidated information across multiple platforms and generated contextual response drafts for support agents. After deployment, I continued iterating based on feedback from the founder and support team, refining the surfaced information, handling edge cases, and improving response quality. The solution reduced weekly support effort from 15 hours to 5 hours and gave me end-to-end experience translating business needs into technical solutions.

Texas Instruments – E2E Thread Classification & Routing System

As the sole developer of an internal thread classification and routing system, I worked closely with forum moderators to understand their workflows, decision criteria, and operational challenges. Their feedback shaped key aspects of the system design, and I regularly demonstrated progress, gathered input, and refined the approach based on real-world usage. I also built tools that allowed moderators to evaluate system performance and improve classification accuracy over time. This close collaboration with end users helped deliver a solution that reduced moderator workload by over 20 hours per day.

# XBOW

## [Queston] Briefly describe a recent project, problem, or challenge you're proud of - we're particularly interested in any experience you have in a fast-paced, start-up environment or working within ambiguity.

A recent project I am proud of is the autonomous classification and routing agent I delivered end-to-end at TI for the E2E technical forum (e2e.ti.com), which now routes 10k+ queries per month and saves roughly 7K hours of manual triage annually.
What makes me proud of it is the ambiguity I had to work through: there was no spec, only a manual moderation process. I discovered the opportunity myself while exploring moderation workflows, and every early assumption had to be dropped along the way - fine-tuning a classifier was ruled out because class definitions change 5-10% monthly with evolving product lines, and labeled data was scarce because each moderator could only provide a limited dataset. That pushed me toward an agentic loop that recursively traverses BU-specific decision trees with retrieval-assisted node pruning and dynamic prompt construction, plus an automated eval pipeline so we could iterate confidently on limited data. As the sole developer, I owned everything from stakeholder discussions and functional spec to production, evals and observability.
On the fast-paced startup side, I have worked as a freelance consultant directly with the founder of IIITPrep, where I turned a vaguely described support bottleneck during peak enrollment into an automation that cut weekly support effort from 15 hours to 5 - end-to-end ownership with a founder, no requirements documents, and fast iteration based on direct user feedback.

# Zapier

## [Queston] Pick one AI workflow you've built. Walk us through what triggers it, what it does, and what you had to iterate on. (Please share a link or screenshot!)

AI workflow: Built an Agentic workflow for hierarchical multi-stage classification, and assignment of technical queries asked on https://e2e.ti.com to appropriate experts.
Triggers: Webhook from E2E platform whenever a new E2E thread (technical question) is created. Additionally, there is also a backup batch job built for retrying failed/missed webhook events directly from DB.
What it does: the classification and auto assignment based on class and expert mapping.  The classification: process traverses BU-specific decision trees using LLM-based reasoning with retrieval assisted node pruning and dynamic prompt construction, to get the classes for given question, and then assignes the corresponding class-expert for answering/resolution.
What I had to specifically iterate on: the core classification algorithm/process. Because we had built an eval framework earlier on, that gave me insignts on where we can improve, and accordingly I designed the prompt construction, system instructions and via several iterations we finally arrived at design with dynamic prompt construction design.
(because this is an internal system, I can not get a link/screenshot out of enterprise network, but happy to discuss more details.)

## [Queston] Share a specific example where AI changed quality or stakeholder experience — not just speed — and explain what you did to get there.

I would like to continue the same project of automated assignment of incoming E2E threads to Buisness users/forum moderator experts done at TI.
AI based application I built changed the quality of their day-to-day moderation experience, where they their time spent on manual triage for incoming tickets has been cut down by 80% and because of near-real time automated assignment, the response times have reduced as manual bottleneck process has been bypassed.
What we did to get there: this was a full-blown AI application/process which I led from stakeholder discussions, functional specs to production and eval pipelines, as described in above 1st response.

## [Queston] What’s one way you’ve expanded your impact at work with AI — what problem were you trying to solve, why did you approach it that way, and how has your approach evolved over time?

Apart from my evolution in building AI agents/workflows that have business impact in terms of hours/dollars saved, I would like to present here the one way I have tried to fastrack the development process itself using coding agents.
The problem: We had a big frontend project to be delivered under 2 months timeline, with team of 2.
I proposed to utilize Claude Code to ramp up the initial build, which would save at least a month. This wasn't a single-prompt job, I had to context engineer and provide it with 3 other internal  FE repos and their summaries for TI best practices and team standards, 4 component libraries so it wouldn't rebuild existing components, and a few Confluence pages. For each repo, I first summarized its contents based on the intended usage (reference/components). Additionally, I manually designed the full FE architecture, including component trees, state and prop flows, etc. with help from senior FE developers. Finally, with all these resources, detailed Figma screenshots, and workflow descriptions, we generated the initial version of the application, saving at least a month of development time before handing it to developers for further enhancements and fine-tuning.
This approach was taken because the FE devs had reported initially the ill context awareness and lack of architectural correctness as major flaws in their experience of claude. Because I knew the context issue is something that can be solved with prompt engineering, as well as there already exist a good amount of data for this to happen, I chose this approach to assist the team in ramping up.
This approach is actually result of several past experiences I have with AI workflows and agents, where enriched context, clear directions and context separation has shown significant improvement over AI outputs.


## [Queston] Tell us about the most complex REST API integration you built or maintained in production. What made it complex, and how did you handle that complexity?

webhook from TI E2E varient platform to classif service (automated classification and assignment service): this webhook was planned to be a trigger for automated classification and routing process. as planned I configured the webhook with deployment and endpoint details of classif service. The complexicity lived in the upstream service behaviour, where it unexpectedly batched events, re-delivered events that could not receive 2xx response due to any reason, went down itself ocasionally leading to event loss. I had to design an event idempotency module that persists the processed events and checks before processing each event inside the classif service, as well as return 2xx response each time we are successfully receiving the event.
Despite all this, when we deployed this integration to production, the webhook was not able to reach the prod classif service. Our side logs and network activity showed no incoming requests, but the E2E application logs showed that webhooks were attempted to be fired. upon checking with the E2E platform owners we found that their servers dont have implicit network access to connect to internal servers and we need to raise a ticket to infra team to provision this network connectivity.

## [Queston] Describe a time you debugged a complex issue that spanned multiple services or third-party APIs (e.g., auth failures, upstream API changes, webhook delivery issues). Walk us through: what broke, how you triaged it, what tools/logs/traces you used, and how you resolved it. Be specific about the technical details.

We built a backend service that enables CSP UI to create tickets on TI E2E variant platform (software by external vendor). The CSP is platform built internally to succeed the legacy UI of E2E platform and provide better customer support experience for ticketing. The APIs job is to take the payload, user data, and hit the E2E APIs to create the ticket and return the ticket id. We also implemented failure fallback to create the same ticket into TI CSC platform (internal) if E2E is down. while internal testing and business users testing this service worked best, as well as when the business users created tickets on production there was no issue. but after deployment we saw decline of 15 to 16% in daily volumes, and these tickets were being created into CSC instead. upon inspecting the logs, we found that all the new users who did not explicitly log in/create account on TI E2E separately are silently denied from ticket creation. in testing all the users already had the account created via legacy UI earlier. The fix was to validate the user existence before actual ticket creation API, and hit the user creation APIs before actual ticket creation in order to mimic the platform UI behavior.

## [Question] Have you personally designed or implemented OAuth 2.0 authentication flows (including token management, refresh logic, and handling token expiration or revocation) in a production system? If yes, please describe how you implemented OAuth 2.0 in production — token management, refresh logic, and edge cases you handled.

yes and no, I have used Microsoft Graph API with Oauth 2.0 to build a nightly job that pulls data from onedrive docs and enques them for vector embeddings. i had implemented machine to machine authentication via client credentials and tenant credentials.Since this was a batch job, I had to fetch a fresh token each time as earlier token would be expired. The key complication here was to provision the client application with necessary scopes to read required resources. The edge cases I handled were around the batch job's failure modes rather than the OAuth flow itself as token expiry, caching and refresh were out of scope.

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

[Question] 

