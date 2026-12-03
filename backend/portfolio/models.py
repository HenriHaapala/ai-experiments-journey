from django.db import models
from pgvector.django import VectorField
import uuid

class RoadmapSection(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return self.title


class RoadmapItem(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "Not Started"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        DONE = "DONE", "Done"

    section = models.ForeignKey(
        RoadmapSection,
        on_delete=models.CASCADE,
        related_name="items",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NOT_STARTED,
    )

    class Meta:
        ordering = ["section", "order", "id"]

    def __str__(self) -> str:
        return f"{self.section.title} – {self.title}"


class LearningEntry(models.Model):
    class Area(models.TextChoices):
        """Broad project areas shown as tags; the value is also the display label."""

        FRONTEND = "Frontend", "Frontend"
        BACKEND = "Backend", "Backend"
        AI = "AI", "AI"
        RAG = "RAG", "RAG"
        MCP = "MCP", "MCP"
        TESTS = "Tests", "Tests"
        CONFIG = "Config", "Config"
        DOCS = "Docs", "Docs"

    roadmap_item = models.ForeignKey(
        RoadmapItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="learning_entries",
    )
    title = models.CharField(max_length=255)
    content = models.TextField()  # markdown / notes / description of what you did
    areas = models.JSONField(default=list, blank=True)  # LearningEntry.Area values
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        if self.roadmap_item:
            return f"{self.roadmap_item.title}: {self.title}"
        return self.title


class Media(models.Model):
    class MediaType(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Video"
        LINK = "link", "Link"
        FILE = "file", "File"

    learning_entry = models.ForeignKey(
        LearningEntry,
        on_delete=models.CASCADE,
        related_name="media",
    )
    media_type = models.CharField(
        max_length=10,
        choices=MediaType.choices,
        default=MediaType.IMAGE,
    )
    url = models.URLField(max_length=500)
    caption = models.CharField(max_length=255, blank=True)

    def __str__(self) -> str:
        return f"{self.media_type}: {self.url[:50]}"

class Embedding(models.Model):
    learning_entry = models.OneToOneField(
        LearningEntry,
        on_delete=models.CASCADE,
        related_name="embedding",
    )
    # Cohere embed-english-v3.0 → 1024 dims
    vector = VectorField(dimensions=1024)
    model = models.CharField(max_length=100, default="embed-english-v3.0")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Embedding"
        verbose_name_plural = "Embeddings"

    def __str__(self) -> str:
        return f"Embedding for entry {self.learning_entry_id}"
    
class SiteContent(models.Model):
    slug = models.SlugField(unique=True, null=True, blank=True)
    title = models.CharField(max_length=200)
    body = models.TextField()

    is_published = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.title
    
class KnowledgeSource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    source_type = models.CharField(max_length=50, default="uploaded")  # e.g. roadmap/note/pdf/uploaded
    original_filename = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # optional: full_text = models.TextField(blank=True)

    def __str__(self):
        return self.title


class KnowledgeChunk(models.Model):
    class SourceType(models.TextChoices):
        LEARNING_ENTRY = "learning_entry", "Learning Entry"
        ROADMAP_ITEM = "roadmap_item", "Roadmap Item"
        SITE_CONTENT = "site_content", "Site Content"
        DOCUMENT = "document", "Document"  # for future docs

    source_type = models.CharField(
        max_length=50,
        choices=SourceType.choices,
    )
    # ID in the original table (LearningEntry, RoadmapItem, etc.)
    source_id = models.IntegerField(null=True, blank=True)

    title = models.CharField(max_length=255)
    content = models.TextField()

    section_title = models.CharField(max_length=255, blank=True)
    item_title = models.CharField(max_length=255, blank=True)
    tags = models.CharField(max_length=255, blank=True)

    # Cohere embed-english-v3.0 → 1024 dimensions
    vector = VectorField(dimensions=1024)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"[{self.source_type}] {self.title}"

class DocumentUpload(models.Model):
    """
    Used only as a log/trigger for ingestion via admin.
    We do NOT store the actual file on this model.
    """
    title = models.CharField(max_length=255)
    source_type = models.CharField(max_length=50, default="uploaded")
    original_filename = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Document upload (RAG)"
        verbose_name_plural = "Document uploads (RAG)"

    def __str__(self):
        return self.title


class SecurityAudit(models.Model):
    class ViolationType(models.TextChoices):
        JAILBREAK = "jailbreak", "Jailbreak Attempt"
        TOXICITY = "toxicity", "Toxic Content"
        PROMPT_INJECTION = "prompt_injection", "Prompt Injection"
        PII_LEAK = "pii_leak", "PII Leakage"
        UNKNOWN = "unknown", "Unknown"

    class ActionTaken(models.TextChoices):
        BLOCKED = "blocked", "Blocked"
        FLAGGED = "flagged", "Flagged"
        NONE = "none", "None"

    timestamp = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=50, default="Agent")
    input_content = models.TextField(help_text="The prompt or input that triggered the violation")
    violation_type = models.CharField(
        max_length=50,
        choices=ViolationType.choices,
        default=ViolationType.UNKNOWN,
    )
    action_taken = models.CharField(
        max_length=50,
        choices=ActionTaken.choices,
        default=ActionTaken.BLOCKED,
    )
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Security Audit Log"
        verbose_name_plural = "Security Audit Logs"

    def __str__(self):
        return f"[{self.violation_type}] {self.source} @ {self.timestamp}"
