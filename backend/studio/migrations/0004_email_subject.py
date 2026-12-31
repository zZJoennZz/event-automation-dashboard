from django.db import migrations, models
from django.utils import timezone

def structure_flodesk_drafts(apps, schema_editor):
    """Preserve terminal history; revise unfinished drafts, never transfer an approval."""
    db = schema_editor.connection.alias
    Draft = apps.get_model("studio", "Draft")
    Approval = apps.get_model("studio", "Approval")
    AuditEntry = apps.get_model("studio", "AuditEntry")
    now = timezone.now()
    drafts = Draft.objects.using(db).filter(channel="Flodesk", status__in=["pending","approved","revision"]).select_related("event")
    for draft in drafts.iterator():
        subject = ("Join us for " + draft.event.name.replace("\r"," ").replace("\n"," "))[:250]
        body = draft.content
        first, separator, rest = body.partition("\n")
        if separator and first.startswith("Subject:") and first[8:].strip() and rest.strip():
            subject = first[8:].strip()[:250]
            body = rest.lstrip("\r\n")
        Approval.objects.using(db).filter(draft_id=draft.pk, revoked_at__isnull=True).update(
            revoked_at=now, revocation_reason="Email subject separated; review the new version."
        )
        Draft.objects.using(db).filter(pk=draft.pk).update(
            email_subject=subject, content=body, version=draft.version+1, status="pending",
            feedback="Email draft updated to separate the subject and body. Review required.", updated_at=now
        )
        AuditEntry.objects.using(db).create(
            brand_id=draft.event.brand_id,actor_username="system:migration",
            action="draft.subject_structured",object_id=draft.pk,
            details={"old_version":draft.version,"version":draft.version+1}
        )

class Migration(migrations.Migration):
    dependencies = [("studio","0003_flodesk_channel")]
    operations = [
        migrations.AddField(model_name="draft",name="email_subject",
            field=models.CharField(blank=True,default="",max_length=250)),
        migrations.RunPython(structure_flodesk_drafts,migrations.RunPython.noop),
    ]
