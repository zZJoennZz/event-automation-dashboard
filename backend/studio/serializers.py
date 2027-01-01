from datetime import timezone
from rest_framework import serializers
from .models import Brand, Experience, Draft, Approval, Execution, AuditEntry

class StrictSerializer(serializers.Serializer):
    """Reject unknown fields instead of silently accepting forged status/actor/brand data."""
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError("Expected a JSON object.")
        extra = set(data) - set(self.fields)
        if extra:
            raise serializers.ValidationError({key: "Unexpected field." for key in sorted(extra)})
        return super().to_internal_value(data)

class BrandSerializer(serializers.ModelSerializer):
    role = serializers.CharField(read_only=True)
    class Meta:
        model = Brand
        fields = ["slug","name","location","timezone","role"]

class EventInput(StrictSerializer):
    name = serializers.CharField(max_length=200)
    date = serializers.DateField()
    start = serializers.TimeField()
    end = serializers.TimeField()
    location = serializers.CharField(max_length=200)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    capacity = serializers.IntegerField(min_value=1, max_value=100000)
    description = serializers.CharField(max_length=12000)
    def validate(self, data):
        if data["end"] <= data["start"]:
            raise serializers.ValidationError({"end":"End must be after start on the same date."})
        return data

class EventEdit(EventInput):
    expected_version = serializers.IntegerField(min_value=1)

class EventSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(source="brand_id")
    class Meta:
        model = Experience
        fields = ["id","brand","name","date","start","end","location","price","capacity","description",
                  "version","published_version","created_at","updated_at"]

class ApprovalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Approval
        fields = ["id","version","event_version","payload_hash","reviewer_username","reviewer_role","approved_at","revoked_at","revocation_reason"]

class DraftSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(source="event.brand_id")
    event_name = serializers.CharField(source="event.name")
    approval = serializers.SerializerMethodField()
    def get_approval(self,obj):
        active = obj.approvals.filter(revoked_at__isnull=True).first()
        return ApprovalSerializer(active).data if active else None
    class Meta:
        model = Draft
        fields = ["id","event","event_name","brand","event_version","channel","title","generation_source","email_subject","content","scheduled_at",
                  "version","status","feedback","approval","created_at","updated_at"]

class GenerateInput(StrictSerializer):
    expected_event_version = serializers.IntegerField(min_value=1)
    channels = serializers.ListField(child=serializers.ChoiceField(choices=Draft.Channel.choices), allow_empty=False, max_length=6)
    def validate_channels(self, value):
        return list(dict.fromkeys(value))

class RevisionInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1)
    content = serializers.CharField(max_length=30000)
    email_subject = serializers.CharField(max_length=250, required=False, allow_blank=False)
    scheduled_at = serializers.DateTimeField(allow_null=True, default_timezone=timezone.utc)
    def validate_scheduled_at(self, value):
        # Require explicit offset to avoid browser timezone ambiguity.
        raw = self.initial_data["scheduled_at"]
        if raw is not None and not (raw.endswith("Z") or len(raw) >= 6 and raw[-6] in "+-" and raw[-3] == ":"):
            raise serializers.ValidationError("Specify an ISO 8601 timestamp with timezone offset.")
        return value

class ReviewInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1)
    decision = serializers.ChoiceField(choices=["approve","request_revision","reject","revoke"])
    feedback = serializers.CharField(max_length=3000, allow_blank=True, default="")
    def validate(self, data):
        if data["decision"] in ["request_revision","revoke"] and not data["feedback"].strip():
            raise serializers.ValidationError({"feedback":"Provide a reason."})
        return data

class VersionInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1)

class ExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Execution
        fields = ["id","draft","approval","executor_username","payload_hash","simulated","executed_at"]

class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEntry
        fields = ["id","brand","actor_username","action","object_id","details","created_at"]

class AIEmailInput(StrictSerializer):
    expected_event_version = serializers.IntegerField(min_value=1)
    provider = serializers.ChoiceField(choices=["chatgpt","api"])
    model = serializers.RegexField(regex=r"^[A-Za-z0-9_.:-]{1,120}$",max_length=120)

class PrepareInput(GenerateInput):
    mode = serializers.ChoiceField(choices=["default","template","api"],default="default")

class ChannelPreferences(StrictSerializer):
    prompt = serializers.CharField(max_length=2000,allow_blank=True,default="")
    negative_prompt = serializers.CharField(max_length=2000,allow_blank=True,default="")

class DraftingSettingsInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=0)
    default_provider = serializers.ChoiceField(choices=["chatgpt","template"])
    model = serializers.RegexField(regex=r"^[A-Za-z0-9_.:-]{1,120}$",max_length=120,allow_blank=True)
    brand_voice = serializers.CharField(max_length=1000,allow_blank=True)
    audience = serializers.CharField(max_length=1000,allow_blank=True)
    language = serializers.CharField(max_length=80)
    length = serializers.ChoiceField(choices=["short","standard","detailed"])
    additional_prompt = serializers.CharField(max_length=4000,allow_blank=True)
    negative_prompt = serializers.CharField(max_length=4000,allow_blank=True)
    channel_prompts = serializers.DictField(child=ChannelPreferences(),allow_empty=True)
    def validate_channel_prompts(self,value):
        from .drafting import MARKETING_CHANNELS
        if set(value)-set(MARKETING_CHANNELS):
            raise serializers.ValidationError("Unsupported marketing channel.")
        return value
