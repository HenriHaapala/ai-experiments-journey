"""
GitHub push parsing for the learning log: file statuses, noise filtering,
housekeeping skips and headlines. Area tags are tested in test_areas.py;
summary and topic choice in agent_service/tests/test_learning_logger.py.
"""
from automation.parsers import collect_file_changes, parse_push_event


def _push(*commits):
    return {
        "ref": "refs/heads/main",
        "repository": {"full_name": "someone/repo"},
        "commits": [
            {
                "id": f"{i:07d}abcdef",
                "message": c.get("message", "feat: change"),
                "author": {"name": "Someone"},
                "added": c.get("added", []),
                "modified": c.get("modified", []),
                "removed": c.get("removed", []),
            }
            for i, c in enumerate(commits)
        ],
    }


def test_file_statuses_are_net_across_commits():
    statuses, hidden = collect_file_changes(
        [
            {"added": ["new.py", "temp.py"], "modified": ["kept.py"]},
            {"modified": ["new.py"], "removed": ["temp.py", "old.py"]},
        ]
    )
    assert statuses == {"new.py": "added", "kept.py": "modified", "old.py": "removed"}
    assert hidden == 0


def test_build_artifacts_and_local_settings_are_hidden():
    entry = parse_push_event(
        _push(
            {
                "modified": ["backend/app.py"],
                "removed": [
                    "agent_service/__pycache__/agent.cpython-311.pyc",
                    ".claude/settings.local.json",
                ],
            }
        ),
        delivery_id="d1",
    )[0]
    assert entry["files"] == ["backend/app.py"]
    assert entry["hidden_noise_files"] == 2
    assert entry["skip_reason"] is None


def test_push_with_only_deletions_is_housekeeping():
    entry = parse_push_event(_push({"removed": ["old.md", "x/__pycache__/a.pyc"]}), delivery_id="d2")[0]
    assert entry["skip_reason"] == "housekeeping_only"


def test_headlines_use_first_line_and_drop_merges():
    entry = parse_push_event(
        _push(
            {"message": "feat: add RAG eval\n\nlong body", "added": ["a.py"]},
            {"message": "Merge branch 'main' into dev", "modified": ["a.py"]},
        ),
        delivery_id="d3",
    )[0]
    assert entry["headlines"] == ["feat: add RAG eval"]
