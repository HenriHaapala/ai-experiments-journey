"""
Hand parsed GitHub events to the agent service, which writes the learning entry.

Django only skips redeliveries and housekeeping pushes and tags the project areas
the changed files belong to. The agent picks the roadmap topic and saves the entry through MCP tools
(see agent_service/learning_logger.py), so all LLM logic stays in the agent.
"""
import logging
import os
from typing import Any, Dict, List, Optional

import requests
from django.conf import settings

from automation.areas import areas_for_paths
from portfolio.models import LearningEntry

logger = logging.getLogger(__name__)

AGENT_LEARNING_ENDPOINT = "/api/learning/github-event"
AGENT_TIMEOUT_SECONDS = 25


class AgentUnavailable(RuntimeError):
    """The agent service could not process the event; the delivery should be retried."""


def dedup_marker_for(delivery_id: Optional[str]) -> Optional[str]:
    return f"GitHub Delivery ID: {delivery_id}" if delivery_id else None


def forward_events_to_agent(
    entries: List[Dict[str, Any]],
    delivery_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send each parsed event to the agent, which creates the learning entry.

    Raises AgentUnavailable if the agent fails, so the webhook can report the
    failed delivery to GitHub (visible there and re-deliverable).
    """
    if not entries:
        return {"created": 0, "skipped": 0, "reason": "no_entries"}

    marker = dedup_marker_for(delivery_id)
    if marker and LearningEntry.objects.filter(content__icontains=marker).exists():
        logger.info("Skipping webhook delivery %s (already processed)", delivery_id)
        return {"created": 0, "skipped": len(entries), "reason": "duplicate_delivery"}

    created: List[Dict[str, Any]] = []
    skipped: Dict[str, int] = {}
    for entry in entries:
        skip_reason = entry.get("skip_reason")
        if skip_reason:
            skipped[skip_reason] = skipped.get(skip_reason, 0) + 1
            logger.info("Skipping webhook entry (%s): %s", skip_reason, entry.get("title"))
            continue
        created.append(send_to_agent(build_agent_event(entry, marker)))

    result: Dict[str, Any] = {
        "created": len(created),
        "skipped": sum(skipped.values()),
        "entries": [
            {key: item.get(key) for key in ("entry_id", "roadmap_item_id", "topic", "confidence", "warning")}
            for item in created
        ],
    }
    if skipped:
        result["skip_reasons"] = skipped
    return result


def build_agent_event(entry: Dict[str, Any], marker: Optional[str], save: bool = True) -> Dict[str, Any]:
    """Map a parser entry to the agent's GitHubEvent payload."""
    payload = entry.get("summary_payload") or {}
    is_pull_request = payload.get("event_type") == "pull_request"
    files = entry.get("files") or []
    return {
        "event_type": "pull_request" if is_pull_request else "push",
        "headlines": entry.get("headlines") or [],
        "commit_messages": [] if is_pull_request else (entry.get("messages") or []),
        "description": (payload.get("body") or "") if is_pull_request else "",
        "labels": payload.get("labels") or [],
        "files": files,
        "areas": areas_for_paths(files),
        "dedup_marker": marker,
        "is_public": entry.get("is_public", True),
        "save": save,
    }


def send_to_agent(event: Dict[str, Any]) -> Dict[str, Any]:
    agent_url = os.getenv("AGENT_URL", "http://agent:8001")
    try:
        response = requests.post(
            f"{agent_url}{AGENT_LEARNING_ENDPOINT}",
            json=event,
            headers={"X-Service-Key": settings.INTERNAL_API_KEY},
            timeout=AGENT_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.error("Agent learning log failed: %s", exc)
        raise AgentUnavailable(str(exc)) from exc

    result = response.json()
    if result.get("warning"):
        logger.error("Agent saved learning entry %s with warning: %s", result.get("entry_id"), result["warning"])
    return result
