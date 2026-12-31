from django.db import migrations, models
from django.utils import timezone


def retire_legacy_drafts(apps, schema_editor):
    """Never transfer an approval to a different email platform."""
    alias = schema_editor.connection.alias
    Draft = apps.get_model("studio", "Draft")
    Approval = apps.get_model("studio", "Approval")
    AuditEntry = apps.get_model("studio", "AuditEntry")
    now = timezone.now()
    drafts = Draft.objects.using(alias).filter(
        channel="Omnisend", status__in=["pending", "approved", "revision"]
    ).select_related("event")
    for draft in drafts.iterator():
        Approval.objects.using(alias).filter(draft_id=draft.pk, revoked_at__isnull=True).update(
            revoked_at=now, revocation_reason="Email provider changed; new Flodesk approval required."
        )
        Draft.objects.using(alias).filter(pk=draft.pk).update(
            status="superseded", feedback="Email provider changed; generate a new Flodesk draft.", updated_at=now
        )
        AuditEntry.objects.using(alias).create(
            brand_id=draft.event.brand_id, actor_username="system:migration",
            action="draft.provider_retired", object_id=draft.pk,
            details={"previous_channel": "Omnisend", "replacement": "Flodesk", "version": draft.version},
        )


class Migration(migrations.Migration):
    dependencies = [("studio", "0002_initial_brands")]
    operations = [
        migrations.RunPython(retire_legacy_drafts, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="draft", name="channel",
            field=models.CharField(max_length=30, choices=[
                ("Luma", "Luma"), ("Instagram", "Instagram"), ("Facebook", "Facebook"),
                ("Flodesk", "Flodesk"), ("Shopify", "Shopify"), ("Google Business Profile", "Google"),
            ]),
        ),
        migrations.AddConstraint(
            model_name="draft",
            constraint=models.CheckConstraint(
                condition=~models.Q(channel="Omnisend") | models.Q(status__in=["rejected", "executed", "superseded"]),
                name="retired_email_channel_readonly",
            ),
        ),
    ]
