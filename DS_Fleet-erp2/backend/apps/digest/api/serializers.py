from rest_framework import serializers
from apps.digest.models import DailyDigest, DigestSettings


class BranchInfoSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    code = serializers.CharField()


class DailyDigestSerializer(serializers.ModelSerializer):
    branch = serializers.SerializerMethodField()
    generated_at = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = DailyDigest
        fields = [
            "id",
            "digest_date",
            "branch",
            "generated_at",
            "status",
            "facts",
            "text",
        ]

    def get_branch(self, obj):
        if obj.branch:
            return {
                "id": str(obj.branch.id),
                "name": obj.branch.name,
                "code": obj.branch.code,
            }
        return None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Email fields are exposed ONLY to settings-admin users
        if self.context.get("is_admin", False):
            data["email_status"] = instance.email_status
            data["email_error"] = instance.email_error
            data["email_recipient_count"] = instance.email_recipient_count
        return data


class DailyDigestDetailSerializer(DailyDigestSerializer):
    live_status = serializers.DictField(read_only=True, default=dict)
    links = serializers.DictField(read_only=True, default=dict)

    class Meta(DailyDigestSerializer.Meta):
        fields = DailyDigestSerializer.Meta.fields + ["live_status", "links"]


class DigestSettingsSerializer(serializers.ModelSerializer):
    send_time = serializers.TimeField(format="%H:%M")

    class Meta:
        model = DigestSettings
        fields = [
            "id",
            "company_id",
            "enabled",
            "send_time",
            "timezone",
            "email_enabled",
            "recipient_roles",
            "unavailable_feature_types",
        ]
        read_only_fields = ["id", "company_id"]

