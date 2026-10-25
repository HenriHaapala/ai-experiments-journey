"""Shared limits for public, paid AI operations."""
import logging
from datetime import datetime, timezone
from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import APIException, Throttled
from rest_framework.throttling import SimpleRateThrottle

logger = logging.getLogger(__name__)


class AIUnavailable(APIException):
    status_code = 503
    default_detail = "AI service is temporarily unavailable."


def reserve_ai_request():
    # Redis add/incr are atomic and share the cap across all server workers.
    key = "ai-budget:" + datetime.now(timezone.utc).date().isoformat()
    try:
        cache.add(key, 0, timeout=86400)
        used = cache.incr(key)
    except Exception:
        logger.error("AI usage counter unavailable")
        raise AIUnavailable() from None
    return used <= settings.AI_DAILY_REQUEST_LIMIT


class AIBurstThrottle(SimpleRateThrottle):
    scope = "ai_burst"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class AIDailyThrottle(AIBurstThrottle):
    scope = "ai_daily"


def enforce_ai_budget():
    if not reserve_ai_request():
        now = datetime.now(timezone.utc)
        wait = 86400 - (now.hour * 3600 + now.minute * 60 + now.second)
        raise Throttled(wait=wait, detail="Daily AI request limit reached.")
