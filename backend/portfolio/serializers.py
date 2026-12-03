from rest_framework import serializers
from .models import RoadmapSection, RoadmapItem, LearningEntry, Media, SecurityAudit
from .utils.utils import parse_areas


class RoadmapItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoadmapItem
        fields = ["id", "title", "description", "order", "is_active", "status"]


class RoadmapSectionSerializer(serializers.ModelSerializer):
    items = RoadmapItemSerializer(many=True, read_only=True)

    class Meta:
        model = RoadmapSection
        fields = ["id", "title", "description", "order", "items"]


class MediaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Media
        fields = ["id", "media_type", "url", "caption"]


class LearningEntrySerializer(serializers.ModelSerializer):
    roadmap_item_title = serializers.CharField(
        source="roadmap_item.title", read_only=True
    )
    section_title = serializers.CharField(
        source="roadmap_item.section.title", read_only=True
    )
    media = MediaSerializer(many=True, read_only=True)
    areas = serializers.ListField(
        child=serializers.ChoiceField(choices=LearningEntry.Area.choices),
        required=False,
    )

    class Meta:
        model = LearningEntry
        fields = [
            "id",
            "title",
            "content",
            "areas",
            "created_at",
            "updated_at",
            "is_public",
            "roadmap_item",
            "roadmap_item_title",
            "section_title",
            "media",
        ]

    def validate_areas(self, areas: list[str]) -> list[str]:
        try:
            return parse_areas(areas)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class SecurityAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityAudit
        fields = ["id", "timestamp", "source", "input_content", "violation_type", "action_taken", "metadata"]
        read_only_fields = ["timestamp"]
