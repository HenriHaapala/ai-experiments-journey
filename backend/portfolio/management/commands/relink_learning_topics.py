"""
Re-link existing GitHub learning entries to roadmap topics through the agent (MCP).

Two steps, so nothing changes until the result has been reviewed:

1. Preview (saves nothing in the database, writes a plan file):
       python manage.py relink_learning_topics --plan relink_plan.json
2. Apply exactly that reviewed plan:
       python manage.py relink_learning_topics --apply relink_plan.json
"""
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from automation.areas import areas_for_paths
from automation.parsers import is_noise_path
from automation.tasks import AgentUnavailable, send_to_agent
from portfolio.models import LearningEntry

RAW_EVENT_MARKER = "---\nRaw event:"
DELIVERY_LINE = re.compile(r"GitHub Delivery ID: \S+")
STATUS_HEADER = re.compile(r"^(Added|Modified|Removed) \(\d+\):$")
OLD_PLACEHOLDER = "raw event stored separately"
# The agent's topic search goes through the public RAG endpoint (6 requests/min per caller).
DEFAULT_DELAY_SECONDS = 11.0


class Command(BaseCommand):
    help = "Preview (--plan) or apply (--apply) roadmap topic re-linking for GitHub learning entries"

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--plan", metavar="FILE", help="Preview: ask the agent and write the plan to FILE")
        mode.add_argument("--apply", metavar="FILE", help="Apply a plan file written by --plan")
        parser.add_argument(
            "--delay", type=float, default=DEFAULT_DELAY_SECONDS,
            help="Seconds between agent calls (stays under the search rate limit)",
        )

    def handle(self, *args, **options):
        if options["plan"]:
            self._preview(Path(options["plan"]), options["delay"])
        else:
            self._apply(Path(options["apply"]))

    # --- Preview ---------------------------------------------------------

    def _preview(self, plan_path: Path, delay: float) -> None:
        entries = list(
            LearningEntry.objects.filter(content__contains="GitHub Delivery ID:")
            .select_related("roadmap_item__section")
            .order_by("created_at")
        )
        if not entries:
            self.stdout.write("No GitHub learning entries found.")
            return

        plan: List[Dict[str, Any]] = []
        for index, entry in enumerate(entries):
            if index:
                time.sleep(delay)
            try:
                proposal = send_to_agent(event_from_entry(entry))
            except AgentUnavailable as exc:
                raise CommandError(f"Agent failed on entry {entry.id}: {exc}") from exc

            plan.append({
                "entry_id": entry.id,
                "old_roadmap_item_id": entry.roadmap_item_id,
                "old_topic": _topic_label(entry),
                "roadmap_item_id": proposal.get("roadmap_item_id"),
                "topic": proposal.get("topic"),
                "confidence": proposal.get("confidence"),
                "title": proposal["title"],
                "content": proposal["content"],
                "areas": proposal.get("areas") or [],
                "warning": proposal.get("warning"),
            })
            self._print_row(plan[-1])

        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        changed = sum(1 for p in plan if p["roadmap_item_id"] != p["old_roadmap_item_id"])
        self.stdout.write(self.style.SUCCESS(
            f"\n{len(plan)} entries previewed, {changed} would change topic. Nothing saved.\n"
            f"Review, then run: python manage.py relink_learning_topics --apply {plan_path}"
        ))

    def _print_row(self, row: Dict[str, Any]) -> None:
        marker = "  " if row["roadmap_item_id"] == row["old_roadmap_item_id"] else "* "
        confidence = row["confidence"] or 0.0
        warning = f"  [{row['warning']}]" if row["warning"] else ""
        self.stdout.write(
            f"{marker}#{row['entry_id']:<4} {row['old_topic'] or '(no topic)'}  ->  "
            f"{row['topic'] or '(no topic)'}  ({confidence:.2f}){warning}"
        )

    # --- Apply -------------------------------------------------------------

    def _apply(self, plan_path: Path) -> None:
        if not plan_path.exists():
            raise CommandError(f"Plan file not found: {plan_path}")
        plan = json.loads(plan_path.read_text(encoding="utf-8"))

        updated, skipped = 0, 0
        with transaction.atomic():
            for row in plan:
                entry = LearningEntry.objects.filter(id=row["entry_id"]).first()
                if entry is None or entry.roadmap_item_id != row["old_roadmap_item_id"]:
                    # Entry deleted or edited since the preview: leave it alone.
                    skipped += 1
                    self.stdout.write(self.style.WARNING(f"Skipped #{row['entry_id']} (changed since preview)"))
                    continue
                entry.title = row["title"]
                entry.content = row["content"]
                entry.areas = row.get("areas") or []
                entry.roadmap_item_id = row["roadmap_item_id"]
                entry.save(update_fields=["title", "content", "areas", "roadmap_item", "updated_at"])
                updated += 1

        self.stdout.write(self.style.SUCCESS(f"Updated {updated} entries, skipped {skipped}."))


# --- Reading old entries ------------------------------------------------------

def event_from_entry(entry: LearningEntry) -> Dict[str, Any]:
    """Rebuild an agent event (preview only) from what an old entry stored."""
    visible, _, hidden = entry.content.partition(RAW_EVENT_MARKER)
    delivery = DELIVERY_LINE.search(hidden) or DELIVERY_LINE.search(visible)
    paths = _file_paths(visible)
    return {
        "event_type": "backfill",
        "headlines": _commit_headlines(visible),
        "description": _old_summary(visible),
        "files": paths,
        "areas": areas_for_paths(paths),
        "dedup_marker": delivery.group(0) if delivery else None,
        "is_public": entry.is_public,
        "save": False,
    }


def _section_lines(text: str, header: str) -> List[str]:
    """Non-empty lines after `header` until the next blank-line-separated header or the end."""
    if header not in text:
        return []
    lines = []
    for line in text.split(header, 1)[1].splitlines():
        stripped = line.strip()
        is_next_section = stripped.endswith(":") and not stripped.startswith("-") and not STATUS_HEADER.match(stripped)
        if is_next_section and lines:
            break  # e.g. "Commits:"
        if stripped:
            lines.append(stripped)
    return lines


def _file_paths(visible: str) -> List[str]:
    paths: List[str] = []
    for line in _section_lines(visible, "Files changed:"):
        if STATUS_HEADER.match(line) or line.startswith(("...and", "(")):
            continue
        path = re.sub(r"^- (added|modified|removed): ", "", line)
        if not is_noise_path(path) and path not in paths:
            paths.append(path)
    return paths


def _commit_headlines(visible: str) -> List[str]:
    """Only the earliest entries kept raw commit lines: '- message (by author, sha) url'."""
    headlines = []
    for line in _section_lines(visible, "Commits:"):
        message = re.sub(r"\s*\(by .*$", "", line.lstrip("- ")).strip()
        if message:
            headlines.append(message.splitlines()[0])
    return headlines


def _old_summary(visible: str) -> str:
    """An earlier AI summary is useful context; placeholders and raw headers are not."""
    first_block = visible.strip().split("\n\n", 1)[0]
    if OLD_PLACEHOLDER in first_block or first_block.startswith("GitHub Delivery ID"):
        return ""
    return first_block


def _topic_label(entry: LearningEntry) -> Optional[str]:
    item = entry.roadmap_item
    if item is None:
        return None
    return f"{item.section.title} > {item.title}" if item.section else item.title
