from rest_framework import generics
from core.security import InternalServicePermission
from .models import SecurityAudit
from .serializers import SecurityAuditSerializer


class LogSecurityEventView(generics.CreateAPIView):
    """Authenticated service endpoint for security event ingestion."""
    queryset = SecurityAudit.objects.all()
    serializer_class = SecurityAuditSerializer
    authentication_classes = []
    permission_classes = [InternalServicePermission]
