from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class FlodeskMigrationTests(TransactionTestCase):
    def test_upgrade_preserves_history_and_revokes_unfinished_approval(self):
        before = ("studio", "0002_initial_brands")
        after = ("studio", "0003_flodesk_channel")
        executor = MigrationExecutor(connection)
        executor.migrate([before])
        try:
            old = executor.loader.project_state([before]).apps
            Brand = old.get_model("studio", "Brand")
            Experience = old.get_model("studio", "Experience")
            Draft = old.get_model("studio", "Draft")
            Approval = old.get_model("studio", "Approval")
            Membership = old.get_model("studio", "Membership")
            User = old.get_model("auth", "User")
            brand, _ = Brand.objects.get_or_create(slug="himaya", defaults={
                "name": "Himaya Garden", "location": "Tucson", "timezone": "America/Phoenix"
            })
            user = User.objects.create(username="migration-test-owner")
            member = Membership.objects.create(user=user, brand=brand, role="owner")
            event = Experience.objects.create(brand=brand, name="Migration example", date="2027-03-01",
                start="12:00", end="13:00", location="Tucson", price=10, capacity=20, description="Test",
                version=2)
            prior = Draft.objects.create(event=event, event_version=2, channel="Omnisend", title="Old copy",
                content="Approved copy for old destination", status="approved")
            historical = Draft.objects.create(event=event, event_version=1, channel="Omnisend", title="Historical",
                content="Prior executed copy", status="executed")
            receipt = Approval.objects.create(draft=prior, version=1, event_version=2,
                payload_hash="a"*64, payload_snapshot={"channel":"Omnisend"}, reviewer=user,
                reviewer_username=user.username, reviewer_role="owner", reviewer_membership_generation=member.generation)
            ids = prior.pk, historical.pk, receipt.pk
            executor = MigrationExecutor(connection)
            executor.migrate([after])
            new = executor.loader.project_state([after]).apps
            migrated = new.get_model("studio", "Draft").objects.get(pk=ids[0])
            saved = new.get_model("studio", "Approval").objects.get(pk=ids[2])
            self.assertEqual(migrated.channel,"Omnisend")
            self.assertEqual(migrated.status,"superseded")
            self.assertEqual(saved.payload_snapshot,{"channel":"Omnisend"})
            self.assertEqual(saved.payload_hash,"a"*64)
            self.assertIsNotNone(saved.revoked_at)
            self.assertEqual(new.get_model("studio", "Draft").objects.get(pk=ids[1]).status,"executed")
            self.assertTrue(new.get_model("studio", "AuditEntry").objects.filter(
                object_id=ids[0],action="draft.provider_retired").exists())
        finally:
            MigrationExecutor(connection).migrate([("studio","0005_chatgpt_connection")])

    def test_subject_upgrade_revokes_approval_without_changing_history(self):
        before = ("studio","0003_flodesk_channel")
        after = ("studio","0004_email_subject")
        executor = MigrationExecutor(connection)
        executor.migrate([before])
        try:
            old=executor.loader.project_state([before]).apps
            brand,_=old.get_model("studio","Brand").objects.get_or_create(slug="himaya",defaults={
                "name":"Himaya Garden","location":"Tucson","timezone":"America/Phoenix"})
            user=old.get_model("auth","User").objects.create(username="subject-migration-owner")
            member=old.get_model("studio","Membership").objects.create(user=user,brand=brand,role="owner")
            event=old.get_model("studio","Experience").objects.create(brand=brand,name="High tea",date="2027-03-01",
                start="12:00",end="13:00",location="Tucson",price=10,capacity=20,description="Test",version=2)
            Draft=old.get_model("studio","Draft")
            prior=Draft.objects.create(event=event,event_version=2,channel="Flodesk",title="Email",content="Subject: Join us for tea\n\nBody here.",status="approved")
            history=Draft.objects.create(event=event,event_version=1,channel="Flodesk",title="Old email",content="Historical content",status="executed")
            receipt=old.get_model("studio","Approval").objects.create(draft=prior,version=1,event_version=2,
                payload_hash="b"*64,payload_snapshot={"content":prior.content},reviewer=user,reviewer_username=user.username,
                reviewer_role="owner",reviewer_membership_generation=member.generation)
            executor=MigrationExecutor(connection)
            executor.migrate([after])
            new=executor.loader.project_state([after]).apps
            migrated=new.get_model("studio","Draft").objects.get(pk=prior.pk)
            saved=new.get_model("studio","Approval").objects.get(pk=receipt.pk)
            self.assertEqual((migrated.email_subject,migrated.content,migrated.status,migrated.version),("Join us for tea","Body here.","pending",2))
            self.assertIsNotNone(saved.revoked_at)
            self.assertEqual(saved.payload_snapshot,{"content":prior.content})
            self.assertEqual(saved.payload_hash,"b"*64)
            self.assertEqual(new.get_model("studio","Draft").objects.get(pk=history.pk).content,"Historical content")
        finally:
            MigrationExecutor(connection).migrate([("studio","0005_chatgpt_connection")])
