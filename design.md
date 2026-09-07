## Job filter system:

operation: deterministic+agentic fallback
purpose: which companies are worth applying for. yes/no decision on wether to apply or not.

if role too senior/min YOE experience required is higher than 3 - NO

if company in an allow list of high paying companies master_companies_35lpa_upper_bound.csv then apply YES

else if
name in the another allow list of startups repo crunchbase_3M_consolidated - crunchbase_output.csv

else if name in the denay listof companies - NO

else - trigger compensation finder agent with the company + experience level + job role, to resolve the compensation and put it in allow/denay list accordingly, by fetching the full compensation ladder.

the matching has to be relaxed, Apple and apple inc. need to somehow match.
For yoe we need to use robust set of regexp on JRD, instead of triggering the agent. if it is not mentioned in JD, we optimistically pass this filter.


## job-compensation finder agent

takes in company name + job title/yoe exp/fetch all levels
uses the default AI mode in browser to find the compensation using appropriate searchterms. - advanced web search
if not possible, then does thea gentic web search to figure out.
outputs the compensation ladder found as band [min-max] in rupees for the levels/job fetched.

this uses the freellm for one-shot inference on the web search after the AImode  frombro wser/web search results.