import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

class Brand(models.Model):
    slug = models.SlugField(max_length=40, primary_key=True)
    name = models.CharField(max_length=150)
    location = models.CharField(max_length=200)
    timezone = models.CharField(max_length=100)

    def __str__(self):
        return self.name

class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        REVIEWER = "reviewer", "Marketing reviewer"
        MEMBER = "member", "Team member"
        AGENT = "agent", "AI/service account"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="brand_memberships")
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    generation = models.UUIDField(default=uuid.uuid4, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "brand"], name="unique_brand_membership"),
            models.CheckConstraint(condition=Q(role__in=["owner", "reviewer", "member", "agent"]), name="valid_membership_role"),
        ]

class Experience(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="events")
    name = models.CharField(max_length=200)
    date = models.DateField()
    start = models.TimeField()
    end = models.TimeField()
    location = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    capacity = models.PositiveIntegerField()
    description = models.TextField(max_length=12000)
    version = models.PositiveIntegerField(default=1)
    published_version = models.PositiveIntegerField(null=True, blank=True)
    archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "name"]
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name="nonnegative_ticket_price"),
            models.CheckConstraint(condition=Q(capacity__gt=0), name="positive_event_capacity"),
            models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="event_end_after_start"),
            models.CheckConstraint(condition=Q(version__gte=1), name="positive_event_version"),
            models.CheckConstraint(condition=Q(published_version__isnull=True) | Q(published_version__lte=models.F("version")), name="valid_published_event_version"),
        ]

class Draft(models.Model):
    class Channel(models.TextChoices):
        LUMA = "Luma"
        INSTAGRAM = "Instagram"
        FACEBOOK = "Facebook"
        FLODESK = "Flodesk"
        SHOPIFY = "Shopify"
        GOOGLE = "Google Business Profile"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REVISION = "revision", "Revision requested"
        REJECTED = "rejected", "Rejected"
        EXECUTED = "executed", "Simulated published"
        SUPERSEDED = "superseded", "Superseded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(Experience, on_delete=models.PROTECT, related_name="drafts")
    event_version = models.PositiveIntegerField()
    channel = models.CharField(max_length=30, choices=Channel.choices)
    title = models.CharField(max_length=250)
    generation_source = models.CharField(max_length=20, default="template")
    email_subject = models.CharField(max_length=250, blank=True, default="")
    content = models.TextField(max_length=30000)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    feedback = models.TextField(blank=True, max_length=3000)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["event", "event_version", "channel"],
                                    condition=Q(status__in=["pending", "approved", "revision", "executed"]),
                                    name="one_active_channel_per_event_version"),
            models.CheckConstraint(condition=Q(version__gte=1, event_version__gte=1), name="positive_draft_versions"),
            models.CheckConstraint(condition=~Q(channel="Omnisend") | Q(status__in=["rejected","executed","superseded"]), name="retired_email_channel_readonly"),
            models.CheckConstraint(condition=Q(status__in=["pending","approved","revision","rejected","executed","superseded"]), name="valid_draft_status"),
        ]

class Approval(models.Model):
    """Immutable approval receipt, created only by the review service."""
    draft = models.ForeignKey(Draft, on_delete=models.PROTECT, related_name="approvals")
    version = models.PositiveIntegerField()
    event_version = models.PositiveIntegerField()
    payload_hash = models.CharField(max_length=64)
    payload_snapshot = models.JSONField()
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    reviewer_username = models.CharField(max_length=150)
    reviewer_role = models.CharField(max_length=20)
    reviewer_membership_generation = models.UUIDField()
    approved_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True)
    revocation_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["draft"], condition=Q(revoked_at__isnull=True), name="one_active_approval_per_draft"),
            models.CheckConstraint(condition=Q(reviewer_role__in=["owner","reviewer"]), name="approval_human_role"),
        ]

class Execution(models.Model):
    """Local-only receipt. A unique approval cannot execute twice."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    approval = models.OneToOneField(Approval, on_delete=models.PROTECT, related_name="execution")
    draft = models.OneToOneField(Draft, on_delete=models.PROTECT, related_name="execution")
    executor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    executor_username = models.CharField(max_length=150)
    payload_hash = models.CharField(max_length=64)
    simulated = models.BooleanField(default=True, editable=False)
    executed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(simulated=True), name="execution_simulation_only")]

class AuditEntry(models.Model):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    actor_username = models.CharField(max_length=150)
    action = models.CharField(max_length=60)
    object_id = models.UUIDField()
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

class LoginAttempt(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    window_start = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)

class ChatGPTConnection(models.Model):
    """Personal OAuth grant scoped to the owner's exact brand membership."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="chatgpt_connections")
    membership_generation = models.UUIDField()
    client_id = models.CharField(max_length=200)
    subject = models.CharField(max_length=255)
    email = models.CharField(max_length=254, blank=True)
    host_id = models.CharField(max_length=100)
    encrypted_credentials = models.TextField(blank=True)
    active = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["membership","client_id"],name="unique_chatgpt_registration"),
            models.UniqueConstraint(fields=["membership"],condition=Q(active=True),name="one_active_chatgpt_connection"),
        ]

class DraftingSettings(models.Model):
    """Brand-owned prompt configuration; does not contain credentials or grants."""
    brand = models.OneToOneField(Brand, on_delete=models.CASCADE, related_name="drafting_settings")
    version = models.PositiveIntegerField(default=1)
    default_provider = models.CharField(max_length=20, choices=[("chatgpt","ChatGPT"),("template","Template")], default="chatgpt")
    model = models.CharField(max_length=120, blank=True, default="")
    brand_voice = models.CharField(max_length=1000, blank=True, default="")
    audience = models.CharField(max_length=1000, blank=True, default="")
    language = models.CharField(max_length=80, default="English")
    length = models.CharField(max_length=20, choices=[("short","Short"),("standard","Standard"),("detailed","Detailed")], default="standard")
    additional_prompt = models.TextField(max_length=4000, blank=True, default="")
    negative_prompt = models.TextField(max_length=4000, blank=True, default="")
    channel_prompts = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
