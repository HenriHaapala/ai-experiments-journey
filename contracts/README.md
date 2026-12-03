# Service contracts

Example payloads shared by two services. Both sides test against the same file,
so renaming a field on one side fails CI instead of silently dropping data.

- `github_event.json`: the event Django's webhook sends to the agent
  (`backend/automation/tasks.py: build_agent_event` → `agent_service/learning_logger.py: GitHubEvent`).
  Checked by `backend/tests/test_tasks.py` and `agent_service/tests/test_learning_logger.py`.
