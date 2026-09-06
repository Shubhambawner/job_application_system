1. job searching system
2. job analysis agent
3. application question answering agent
4. resume finetuning agent
5. job application agent
6. mail id fetcher agent
7. cold mailing agent  

operation:
1. job search system polls the job listings and selects some job listings (outputs links/images/text detail/whatever available)
2. selected jobs are analysed and job role descripiotn, company descripiton, apply link, possible hr profiles (uses the mail id fetcher) - job analysis agent
3. mail id fetcher takes inn  the linkedin profile, or the text for persons name/full name, company, designation/role and gives the email id. 
4. resume finetuner agent analyses the jrd, company description, creates the spealised resume for it if jrd is available.
5. if the mail profiles are available, cold mailer agent creates the cold mails and sends off.
6. job application agent picks up the url, customised resume, applies to the opening. uses the application questions agentif needed.
7. based on jrd, length of answer required, company description, the applicationqu estionanswer ingagent an swerst he qpplication questions.
