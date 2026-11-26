# F22 Agent Memory — Feature Rules

- **F22-R-01** Every memory namespace starts with `tenant_id`; a read without it is a Blocker.
- **F22-R-02** Memory content never enters a system prompt.
- **F22-R-03** Agents never write prompts, rubrics, policies or tool lists.
- **F22-R-04** A remembered "fact" without a citation is stored only as a labelled summary.
