"""
Map changed file paths to the broad project areas shown as tags on learning entries.

Fixed path rules, no AI: areas describe where the work happened, while the agent
alone decides the roadmap topic.
"""
from fnmatch import fnmatch
from typing import Iterable, List, Optional, Tuple

from portfolio.models import LearningEntry

Area = LearningEntry.Area

# First matching rule wins, so specific folders come before general ones.
# fnmatch's "*" also matches "/", so "frontend/*" covers nested files.
AREA_RULES: Tuple[Tuple[str, Area], ...] = (
    ("*/tests/*", Area.TESTS),
    ("tests/*", Area.TESTS),
    ("*/__tests__/*", Area.TESTS),
    ("*test_*.py", Area.TESTS),
    ("backend/mcp_server/*", Area.MCP),
    ("agent_service/mcp_tools.py", Area.MCP),
    ("backend/portfolio/utils/*", Area.RAG),
    ("agent_service/evaluate_rag.py", Area.RAG),
    ("agent_service/*", Area.AI),
    ("frontend/*", Area.FRONTEND),
    ("backend/*", Area.BACKEND),
    (".github/*", Area.CONFIG),
    ("docker-compose*", Area.CONFIG),
    ("*Dockerfile*", Area.CONFIG),
    ("infra/*", Area.CONFIG),
    ("*requirements*.txt", Area.CONFIG),
    ("package.json", Area.CONFIG),
    ("*.toml", Area.CONFIG),
    ("*.yml", Area.CONFIG),
    ("*.yaml", Area.CONFIG),
    ("docs/*", Area.DOCS),
    ("*.md", Area.DOCS),
)


def area_for_path(path: str) -> Optional[Area]:
    return next((area for pattern, area in AREA_RULES if fnmatch(path, pattern)), None)


def areas_for_paths(paths: Iterable[str]) -> List[str]:
    """Distinct areas touched by `paths`, in the fixed Area order; unmatched paths are ignored."""
    found = {area_for_path(path) for path in paths}
    return [area.value for area in Area if area in found]
