"""The only public workflow mutation paths. No external publishing adapter is present."""
import hashlib
import json
import os
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from .email_composer import compose_email, EmailContext, AIEmailComposer
from .integrations import chatgpt
from .models import Experience, Draft, Approval, Execution, AuditEntry, Membership, ChatGPTConnection
from .permissions import membership, require_role, require_reviewer, EDITOR_ROLES, DRAFT_ROLES

class Conflict(APIException):
    status_code = 409
    default_detail = "The record has changed. Reload and retry."
    default_code = "conflict"

def event_queryset(user):
    return Experience.objects.filter(brand__memberships__user=user, archived=False)

def draft_queryset(user):
    return Draft.objects.filter(event__brand__memberships__user=user, event__archived=False)

def audit(user, event, action, object_id, details=None):
    AuditEntry.objects.create(brand=event.brand, actor=user, actor_username=user.get_username(),
                              action=action, object_id=object_id, details=details or {})

def locked_event(user, event_id):
    return get_object_or_404(event_queryset(user).select_for_update(of=("self",)), pk=event_id)

def locked_draft(user, draft_id):
    # Always lock event before draft, even when requests arrive concurrently.
    link = get_object_or_404(draft_queryset(user).values("event_id"), pk=draft_id)
    event = locked_event(user, link["event_id"])
    draft = get_object_or_404(Draft.objects.select_for_update(), pk=draft_id, event=event)
    draft.event = event
    return event, draft

def verify_version(current, expected):
    if current != expected:
        raise Conflict("Stale version. Reload and review the current record.")

def verify_current(event, draft, expected):
    verify_version(draft.version, expected)
    if draft.channel not in Draft.Channel.values:
        raise Conflict("This channel is retired; generate a new Flodesk draft.")
    if draft.event_version != event.version or draft.status == Draft.Status.SUPERSEDED:
        raise Conflict("This draft belongs to an older event version.")

def revoke(draft, reason):
    Approval.objects.filter(draft=draft, revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revocation_reason=reason)

def snapshot(event, draft):
    payload = {
        "brand": event.brand_id, "event_id": str(event.id), "event_version": event.version,
        "event": {"name": event.name, "date": event.date.isoformat(),
                  "start": event.start.isoformat(), "end": event.end.isoformat(),
                  "location": event.location, "price": str(event.price),
                  "capacity": event.capacity, "description": event.description,
                  "timezone": event.brand.timezone},
        "draft_id": str(draft.id), "draft_version": draft.version, "channel": draft.channel,
        "title": draft.title, "content": draft.content,
        "scheduled_at": draft.scheduled_at.isoformat() if draft.scheduled_at else None,
    }
    if draft.channel == Draft.Channel.FLODESK:
        payload["email_subject"] = draft.email_subject
    return payload

def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

@transaction.atomic
def create_event(user, brand, data):
    member = membership(user, brand, lock=True)
    require_role(member, EDITOR_ROLES)
    event = Experience.objects.create(brand=brand, created_by=user, **data)
    audit(user,event,"event.created",event.id,{"version":event.version})
    return event

@transaction.atomic
def edit_event(user, event_id, data, expected):
    event = locked_event(user, event_id)
    require_role(membership(user,event.brand,lock=True),EDITOR_ROLES)
    verify_version(event.version,expected)
    for key,value in data.items():
        setattr(event,key,value)
    event.version += 1
    event.save()
    superseded = list(event.drafts.select_for_update().filter(status__in=[
        Draft.Status.PENDING,Draft.Status.APPROVED,Draft.Status.REVISION]))
    for d in superseded:
        revoke(d,"Event changed")
        d.status = Draft.Status.SUPERSEDED
        d.save(update_fields=["status","updated_at"])
        audit(user,event,"draft.superseded",d.id,{"event_version":event.version})
    audit(user,event,"event.updated",event.id,{"version":event.version})
    return event

@transaction.atomic
def archive_event(user,event_id,expected):
    event = locked_event(user,event_id)
    require_role(membership(user,event.brand,lock=True),{Membership.Role.OWNER})
    verify_version(event.version,expected)
    if event.published_version is not None or Execution.objects.filter(draft__event=event).exists():
        raise Conflict("Published events cannot be archived; cancellation is not implemented.")
    for d in event.drafts.select_for_update().filter(status__in=[Draft.Status.PENDING,Draft.Status.APPROVED,Draft.Status.REVISION]):
        revoke(d,"Event archived")
        d.status = Draft.Status.SUPERSEDED
        d.save(update_fields=["status","updated_at"])
    event.archived = True
    event.save(update_fields=["archived","updated_at"])
    audit(user,event,"event.archived",event.id,{"version":event.version})

def listing_content(e):
    return f"{e.name}\n\n{e.description}\n\n{e.date.isoformat()} · {e.start:%H:%M}–{e.end:%H:%M} ({e.brand.timezone})\n{e.location}\nUSD {e.price:.2f} per ticket · {e.capacity} seats"

@transaction.atomic
def generate(user,event_id,channels,expected):
    event = locked_event(user,event_id)
    require_role(membership(user,event.brand,lock=True),DRAFT_ROLES)
    verify_version(event.version,expected)
    result = []
    for channel in channels:
        if channel not in Draft.Channel.values:
            raise ValidationError({"channels":"Unsupported channel."})
        if event.drafts.filter(event_version=event.version,channel=channel,status__in=[
                Draft.Status.PENDING,Draft.Status.APPROVED,Draft.Status.REVISION,Draft.Status.EXECUTED]).exists():
            continue
        if channel == Draft.Channel.LUMA and event.published_version == event.version:
            continue
        email_subject = ""
        if channel == Draft.Channel.FLODESK:
            email = compose_email(EmailContext(
                event_name=event.name, brand_name=event.brand.name, description=event.description,
                date=event.date.isoformat(), start=event.start.strftime("%H:%M"), end=event.end.strftime("%H:%M"),
                timezone=event.brand.timezone, location=event.location, price=f"{event.price:.2f}",
                capacity=event.capacity))
            email_subject, content = email.subject, email.body
        else:
            content = listing_content(event)
            if channel != Draft.Channel.LUMA:
                content += "\n\nReserve through the approved event listing. (Simulation only; no live URL.)"
        d = Draft.objects.create(event=event,event_version=event.version,channel=channel,
                                 title=f"{event.name} · {channel}",email_subject=email_subject,content=content,created_by=user)
        audit(user,event,"draft.generated",d.id,{"channel":channel,"version":d.version})
        result.append(d)
    if not result:
        raise Conflict("No new drafts; the selected channels already have active drafts.")
    return result

@transaction.atomic
def revise(user,draft_id,expected,content,scheduled_at,email_subject=None):
    event,draft = locked_draft(user,draft_id)
    require_role(membership(user,event.brand,lock=True),DRAFT_ROLES)
    verify_current(event,draft,expected)
    if draft.status not in (Draft.Status.PENDING,Draft.Status.APPROVED,Draft.Status.REVISION):
        raise Conflict("This draft is read-only.")
    if draft.channel == Draft.Channel.LUMA and content != draft.content:
        raise ValidationError({"content":"Edit the event and regenerate its listing."})
    if draft.channel == Draft.Channel.FLODESK:
        if not isinstance(email_subject,str) or not email_subject.strip() or len(email_subject)>250 or "\r" in email_subject or "\n" in email_subject:
            raise ValidationError({"email_subject":"A single-line subject of up to 250 characters is required."})
        draft.email_subject = email_subject.strip()
    elif email_subject is not None:
        raise ValidationError({"email_subject":"Only Flodesk drafts have an email subject."})
    revoke(draft,"Draft revised")
    draft.content = content
    draft.scheduled_at = scheduled_at
    draft.version += 1
    draft.status = Draft.Status.PENDING
    draft.feedback = ""
    draft.save()
    audit(user,event,"draft.revised",draft.id,{"version":draft.version})
    return draft

@transaction.atomic
def review(user,draft_id,expected,decision,feedback):
    event,draft = locked_draft(user,draft_id)
    member = membership(user,event.brand,lock=True)
    require_reviewer(member,draft.channel)
    verify_current(event,draft,expected)
    if decision == "approve":
        if draft.status != Draft.Status.PENDING:
            raise Conflict("Only a pending draft can be approved.")
        if draft.channel == Draft.Channel.FLODESK and not draft.email_subject.strip():
            raise Conflict("Email subject required before approval.")
        payload = snapshot(event,draft)
        approval = Approval.objects.create(draft=draft,version=draft.version,event_version=event.version,
                                           payload_hash=digest(payload),payload_snapshot=payload,reviewer=user,
                                           reviewer_username=user.get_username(),reviewer_role=member.role,
                                           reviewer_membership_generation=member.generation)
        draft.status = Draft.Status.APPROVED
        audit(user,event,"draft.approved",draft.id,{"version":draft.version,"approval_id":approval.id,"payload_hash":approval.payload_hash})
    else:
        if draft.status not in (Draft.Status.PENDING,Draft.Status.APPROVED):
            raise Conflict("This draft is no longer reviewable.")
        if decision == "revoke" and draft.status != Draft.Status.APPROVED:
            raise Conflict("Only an approved draft can be revoked.")
        revoke(draft,decision)
        draft.status = {"request_revision":Draft.Status.REVISION,"reject":Draft.Status.REJECTED,
                        "revoke":Draft.Status.PENDING}[decision]
        audit(user,event,f"draft.{decision}",draft.id,{"version":draft.version,"feedback":feedback})
    draft.feedback = feedback
    draft.save(update_fields=["status","feedback","updated_at"])
    return draft

@transaction.atomic
def execute(user,draft_id,expected):
    event,draft = locked_draft(user,draft_id)
    verify_current(event,draft,expected)
    approval = draft.approvals.select_for_update().filter(revoked_at__isnull=True).first()
    # Lock actor and reviewer memberships in consistent order before checking rights.
    ids = {user.pk}
    if approval and approval.reviewer_id:
        ids.add(approval.reviewer_id)
    members = {m.user_id:m for m in Membership.objects.select_for_update().filter(
        brand=event.brand,user_id__in=ids).order_by("pk")}
    actor = members.get(user.pk)
    if actor is None:
        raise PermissionDenied("Brand access was removed.")
    require_reviewer(actor,draft.channel)
    if draft.channel == Draft.Channel.FLODESK:
        raise Conflict("Flodesk is draft-only. No email execution, workflow enrollment or sending is enabled.")
    if draft.status != Draft.Status.APPROVED or not approval:
        raise Conflict("Current human approval is required.")
    if (approval.version != draft.version or approval.event_version != event.version or
            approval.payload_hash != digest(snapshot(event,draft)) or
            approval.payload_hash != digest(approval.payload_snapshot)):
        raise Conflict("Approved payload has changed. Obtain new approval.")
    reviewer = members.get(approval.reviewer_id)
    if reviewer is None or not approval.reviewer.is_active or reviewer.generation != approval.reviewer_membership_generation or reviewer.role != approval.reviewer_role:
        raise Conflict("The approving human no longer has access. Revoke and reapprove.")
    try:
        require_reviewer(reviewer,draft.channel)
    except PermissionDenied:
        raise Conflict("The approver's role no longer permits this action. Revoke and reapprove.")
    if draft.scheduled_at and draft.scheduled_at > timezone.now():
        raise Conflict("Scheduled time has not arrived.")
    if draft.channel != Draft.Channel.LUMA and event.published_version != event.version:
        raise Conflict("Execute the approved Luma listing for this event version first.")
    if Execution.objects.filter(draft=draft).exists():
        raise Conflict("This draft was already executed.")
    receipt = Execution.objects.create(draft=draft,approval=approval,executor=user,executor_username=user.get_username(),
                                       payload_hash=approval.payload_hash,simulated=True)
    draft.status = Draft.Status.EXECUTED
    draft.save(update_fields=["status","updated_at"])
    if draft.channel == Draft.Channel.LUMA:
        event.published_version = event.version
        event.save(update_fields=["published_version","updated_at"])
    audit(user,event,"draft.simulated_execution",draft.id,{"version":draft.version,"receipt_id":str(receipt.id)})
    return receipt

def email_context(event):
    return EmailContext(event.name,event.brand.name,event.description,event.date.isoformat(),
        event.start.strftime("%H:%M"),event.end.strftime("%H:%M"),event.brand.timezone,event.location,
        f"{event.price:.2f}",event.capacity)

def ensure_email_available(event):
    if event.drafts.filter(event_version=event.version,channel=Draft.Channel.FLODESK,
        status__in=[Draft.Status.PENDING,Draft.Status.APPROVED,Draft.Status.REVISION,Draft.Status.EXECUTED]).exists():
        raise Conflict("An active email draft already exists for this event version. Review it or reject it before generating a new draft.")

def generate_ai_email(user,event_id,expected,provider,model):
    # No provider work until brand, owner, version and duplication checks pass.
    # Do not hold event locks across inference. Recheck all state before saving.
    event=get_object_or_404(event_queryset(user),pk=event_id)
    member=membership(user,event.brand)
    require_role(member,{Membership.Role.OWNER})
    verify_version(event.version,expected)
    ensure_email_available(event)
    connection_id=None
    if provider=="chatgpt":
        token,connection_id=chatgpt.access_token(member)
        if model not in {m["slug"] for m in chatgpt.models(token)}:
            raise ValidationError({"model":"Select an available ChatGPT model."})
        copy=AIEmailComposer(token,model).compose(email_context(event))
    elif provider=="api":
        key=os.environ.get("OPENAI_API_KEY","").strip()
        configured=os.environ.get("OPENAI_EMAIL_MODEL","").strip()
        if not key or not configured or model!=configured:
            raise chatgpt.AIError("not_configured","The paid API provider and model are not configured.")
        copy=AIEmailComposer(key,configured,api_key=True).compose(email_context(event))
    else:
        raise ValidationError({"provider":"Unsupported AI provider."})
    with transaction.atomic():
        event=locked_event(user,event_id)
        current=membership(user,event.brand,lock=True)
        require_role(current,{Membership.Role.OWNER})
        if current.generation!=member.generation:
            raise Conflict("Brand access changed during generation. No draft was saved.")
        verify_version(event.version,expected)
        ensure_email_available(event)
        if connection_id and not ChatGPTConnection.objects.filter(pk=connection_id,membership=current,
            membership_generation=current.generation,active=True).exclude(encrypted_credentials="").exists():
            raise Conflict("ChatGPT connection changed during generation. No draft was saved.")
        draft=Draft.objects.create(event=event,event_version=event.version,channel=Draft.Channel.FLODESK,
            title=f"{event.name} · Flodesk",email_subject=copy.subject,content=copy.body,
            generation_source=provider,created_by=user)
        audit(user,event,"draft.generated",draft.id,{"channel":"Flodesk","version":draft.version,"provider":provider,"model":model})
        return draft
