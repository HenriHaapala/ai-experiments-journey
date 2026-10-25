"""Permissions for trusted service calls and portfolio administration."""
from django.conf import settings
from django.utils.crypto import constant_time_compare
from rest_framework.permissions import BasePermission, SAFE_METHODS


def valid_service_key(request):
    expected = settings.INTERNAL_API_KEY
    supplied = request.headers.get("X-Service-Key", "")
    return bool(expected and supplied and constant_time_compare(supplied, expected))


def privileged_access(request):
    user = request.user
    return bool(
        (user and user.is_authenticated and user.is_active and user.is_staff)
        or valid_service_key(request)
    )


class StaffOrServiceWritePermission(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or privileged_access(request)


class InternalServicePermission(BasePermission):
    def has_permission(self, request, view):
        return valid_service_key(request)
