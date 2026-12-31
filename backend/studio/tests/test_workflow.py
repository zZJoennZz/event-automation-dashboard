from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import connection, close_old_connections
from django.core.management import call_command
from io import StringIO
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from studio.models import Brand, Membership, Draft, Approval, Execution, AuditEntry, Experience
from studio import services

DATA={"name":"Test high tea","date":"2027-04-01","start":"14:00","end":"16:00","location":"Tucson, AZ",
      "price":"75.00","capacity":40,"description":"A sample event."}
def url(brand="himaya"):return f"/api/brands/{brand}/events/"
def detail(event):return f"/api/events/{event}/"
def draft_url(draft,action=""):return f"/api/drafts/{draft}/"+(action+"/" if action else "")

class WorkflowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users={}
        for name,role,brand in [
            ("owner","owner","himaya"),("reviewer","reviewer","himaya"),("team","member","himaya"),
            ("agent","agent","himaya"),("other","owner","teal"),("outsider",None,None)]:
            user=get_user_model().objects.create_user(username=name,password="sample-password-only")
            cls.users[name]=user
            if role:Membership.objects.create(user=user,brand_id=brand,role=role)
    def as_user(self,role):
        self.client.force_authenticate(self.users[role])
    def event(self):
        self.as_user("owner")
        res=self.client.post(url(),DATA,format="json")
        self.assertEqual(res.status_code,201,res.data)
        return res.data
    def drafts(self,event,channels=("Luma","Instagram")):
        res=self.client.post(detail(event["id"])+"generate/",{"expected_event_version":event["version"],"channels":list(channels)},format="json")
        self.assertEqual(res.status_code,201,res.data)
        return {d["channel"]:d for d in res.data}
    def review(self,d,decision="approve",feedback="",version=None):
        return self.client.post(draft_url(d["id"],"review"),{"expected_version":version if version is not None else d["version"],"decision":decision,"feedback":feedback},format="json")
    def execute(self,d,version=None):
        return self.client.post(draft_url(d["id"],"execute"),{"expected_version":version if version is not None else d["version"]},format="json")
    def test_unauthenticated_requests_denied(self):
        self.assertEqual(self.client.get(url()).status_code,403)
        self.assertEqual(self.client.post(url(),DATA,format="json").status_code,403)
    def test_brand_scope_for_list_detail_and_mutations(self):
        e=self.event();d=self.drafts(e)["Luma"]
        self.as_user("other")
        for path in [url(),detail(e["id"]),draft_url(d["id"]),"/api/brands/himaya/drafts/","/api/brands/himaya/audit/"]:
            self.assertEqual(self.client.get(path).status_code,404,path)
        self.assertEqual(self.client.put(detail(e["id"]),{**DATA,"expected_version":1},format="json").status_code,404)
        self.assertEqual(self.review(d).status_code,404)
        self.assertEqual(self.execute(d).status_code,404)
        self.assertEqual(self.client.get(url("teal")).data["count"],0)
    def test_roles_and_no_mass_assignment(self):
        e=self.event();d=self.drafts(e)["Luma"]
        for role in ("agent","team","reviewer"):
            self.as_user(role)
            self.assertEqual(self.review(d).status_code,403)
        self.as_user("agent")
        self.assertEqual(self.client.post(url(),DATA,format="json").status_code,403)
        self.as_user("owner")
        self.assertEqual(self.client.post(url(),{**DATA,"status":"approved"},format="json").status_code,400)
        self.assertEqual(self.client.put(draft_url(d["id"]),{"expected_version":1,"content":d["content"],"scheduled_at":None,"status":"approved"},format="json").status_code,400)
        self.assertEqual(self.client.post(draft_url(d["id"],"review"),{"expected_version":1,"decision":"approve","reviewer":"agent"},format="json").status_code,400)
    def test_flodesk_uses_fresh_human_approval_and_retired_channel_rejected(self):
        event=self.event()
        path=detail(event["id"])+"generate/"
        self.assertEqual(self.client.post(path,{"expected_event_version":1,"channels":["Omnisend"]},format="json").status_code,400)
        drafts=self.drafts(event,("Luma","Flodesk"))
        email=drafts["Flodesk"]
        self.assertEqual(email["email_subject"], "You're invited: Test high tea")
        self.assertIn("A sample event.",email["content"])
        self.assertNotIn("Subject:",email["content"])
        self.as_user("agent")
        self.assertEqual(self.review(email).status_code,403)
        self.as_user("reviewer")
        self.assertEqual(self.review(email).status_code,200)
        self.assertEqual(self.execute(email).status_code,409)
        self.as_user("owner")
        self.assertEqual(self.review(drafts["Luma"]).status_code,200)
        self.assertEqual(self.execute(drafts["Luma"]).status_code,201)
        self.as_user("reviewer")
        self.assertEqual(self.execute(email).status_code,409)
        original=Approval.objects.get(draft_id=email["id"])
        self.assertEqual(original.payload_snapshot["email_subject"],email["email_subject"])
        self.assertEqual(self.client.put(draft_url(email["id"]),{"expected_version":1,"content":email["content"],"scheduled_at":None},format="json").status_code,400)
        revised=self.client.put(draft_url(email["id"]),{"expected_version":1,"email_subject":"New subject","content":email["content"],"scheduled_at":None},format="json")
        self.assertEqual(revised.status_code,200,revised.data)
        original.refresh_from_db()
        self.assertIsNotNone(original.revoked_at)
        self.assertEqual(original.payload_snapshot["email_subject"],email["email_subject"])
        self.assertEqual(self.review(revised.data).status_code,200)
        self.assertEqual(self.execute(revised.data).status_code,409)
        self.assertFalse(Execution.objects.filter(draft_id=email["id"]).exists())

    def test_luma_then_marketing_and_exact_version_once(self):
        e=self.event();ds=self.drafts(e)
        self.assertEqual(self.execute(ds["Luma"]).status_code,409)
        self.as_user("reviewer")
        self.assertEqual(self.review(ds["Instagram"]).status_code,200)
        self.assertEqual(self.execute(ds["Instagram"]).status_code,409)
        self.as_user("owner")
        self.assertEqual(self.review(ds["Luma"]).status_code,200)
        self.assertEqual(self.execute(ds["Luma"],2).status_code,409)
        receipt=self.execute(ds["Luma"])
        self.assertEqual(receipt.status_code,201,receipt.data)
        self.assertTrue(receipt.data["simulated"])
        self.assertEqual(self.execute(ds["Luma"]).status_code,409)
        self.as_user("reviewer")
        self.assertEqual(self.execute(ds["Instagram"]).status_code,201)
        self.assertEqual(Execution.objects.count(),2)
        self.assertEqual(AuditEntry.objects.filter(action="draft.simulated_execution").count(),2)
    def test_revision_revokes_approval_and_stale_review(self):
        e=self.event();d=self.drafts(e)["Instagram"]
        self.assertEqual(self.review(d).status_code,200)
        revised=self.client.put(draft_url(d["id"]),{"expected_version":1,"content":"New approved copy needed","scheduled_at":None},format="json")
        self.assertEqual(revised.status_code,200,revised.data)
        self.assertEqual(revised.data["version"],2)
        self.assertIsNotNone(Approval.objects.get(draft_id=d["id"]).revoked_at)
        self.assertEqual(self.execute(d).status_code,409)
        self.assertEqual(self.review(d).status_code,409)
        self.assertEqual(self.review(revised.data).status_code,200)
    def test_event_edit_revokes_and_supersedes(self):
        e=self.event();d=self.drafts(e)["Luma"];self.assertEqual(self.review(d).status_code,200)
        update=self.client.put(detail(e["id"]),{**DATA,"price":"88.00","expected_version":1},format="json")
        self.assertEqual(update.status_code,200,update.data)
        self.assertEqual(update.data["version"],2)
        self.assertEqual(Draft.objects.get(pk=d["id"]).status,"superseded")
        self.assertEqual(self.execute(d).status_code,409)
        self.assertEqual(self.client.put(detail(e["id"]),{**DATA,"expected_version":1},format="json").status_code,409)
        self.assertEqual(self.drafts(update.data,("Luma",))["Luma"]["event_version"],2)
    def test_revoked_access_and_payload_mismatch_block_execution(self):
        e=self.event();d=self.drafts(e)["Luma"];self.assertEqual(self.review(d).status_code,200)
        Draft.objects.filter(pk=d["id"]).update(content="tampered")
        self.assertEqual(self.execute(d).status_code,409)
        Draft.objects.filter(pk=d["id"]).update(content=d["content"])
        Membership.objects.filter(user=self.users["owner"],brand_id="himaya").update(role="member")
        self.assertEqual(self.execute(d).status_code,403)
        Membership.objects.create(user=self.users["other"],brand_id="himaya",role="owner")
        self.as_user("other")
        self.assertEqual(self.execute(d).status_code,409)
    def test_membership_regrant_requires_new_approval(self):
        e=self.event();d=self.drafts(e)["Luma"]
        self.assertEqual(self.review(d).status_code,200)
        call_command("grant_brand","owner","himaya","member",stdout=StringIO())
        call_command("grant_brand","owner","himaya","owner",stdout=StringIO())
        self.assertEqual(self.execute(d).status_code,409)
        self.assertEqual(self.review(d,"revoke","Authority changed").status_code,200)
        self.assertEqual(self.review(d).status_code,200)
        self.assertEqual(self.execute(d).status_code,201)
    def test_schedule_revoke_and_archive(self):
        e=self.event();d=self.drafts(e)["Luma"]
        response=self.client.put(draft_url(d["id"]),{"expected_version":1,"content":d["content"],
                                   "scheduled_at":(timezone.now()+timedelta(days=1)).isoformat()},format="json")
        self.assertEqual(response.status_code,200,response.data)
        d=response.data;self.assertEqual(self.review(d).status_code,200)
        self.assertEqual(self.execute(d).status_code,409)
        self.assertEqual(self.review(d,"revoke","Pause").status_code,200)
        self.assertEqual(self.execute(d).status_code,409)
        self.assertEqual(self.client.post(detail(e["id"])+"archive/",{"expected_version":1},format="json").status_code,204)
        self.assertEqual(self.client.get(detail(e["id"])).status_code,404)
        self.assertTrue(AuditEntry.objects.filter(action="event.archived").exists())
    def test_published_event_cannot_archive(self):
        e=self.event();d=self.drafts(e)["Luma"]
        self.review(d);self.execute(d)
        self.assertEqual(self.client.post(detail(e["id"])+"archive/",{"expected_version":1},format="json").status_code,409)
    def test_duplicate_active_drafts_and_invalid_data(self):
        e=self.event();self.drafts(e,("Luma",))
        self.assertEqual(self.client.post(detail(e["id"])+"generate/",{"expected_event_version":1,"channels":["Luma"]},format="json").status_code,409)
        self.assertEqual(self.client.post(url(),{**DATA,"capacity":0},format="json").status_code,400)
    def test_session_login_requires_csrf_and_logout_invalidates(self):
        c=APIClient(enforce_csrf_checks=True)
        self.assertEqual(c.post("/api/session/login/",{"username":"owner","password":"sample-password-only"},format="json").status_code,403)
        token=c.get("/api/session/csrf/").json()["csrf_token"]
        result=c.post("/api/session/login/",{"username":"owner","password":"sample-password-only"},format="json",HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code,200,result.content)
        self.assertNotEqual(result.json()["csrf_token"],token)
        self.assertEqual(c.get("/api/me/").json()["brands"][0]["role"],"owner")
        self.assertEqual(c.post(url(),DATA,format="json").status_code,403)
        new_token=result.json()["csrf_token"]
        self.assertEqual(c.post(url(),DATA,format="json",HTTP_X_CSRFTOKEN=new_token).status_code,201)
        self.assertEqual(c.post("/api/session/logout/",{},format="json",HTTP_X_CSRFTOKEN=new_token).status_code,200)
        self.assertEqual(c.get("/api/me/").status_code,403)
    def test_login_throttle(self):
        c=APIClient(enforce_csrf_checks=True)
        token=c.get("/api/session/csrf/").json()["csrf_token"]
        for _ in range(10):
            result=c.post("/api/session/login/",{"username":"unknown","password":"wrong-password"},format="json",HTTP_X_CSRFTOKEN=token)
            self.assertEqual(result.status_code,401)
        self.assertEqual(c.post("/api/session/login/",{"username":"unknown","password":"wrong-password"},format="json",HTTP_X_CSRFTOKEN=token).status_code,429)

class ConcurrencyTests(TransactionTestCase):
    def test_two_simultaneous_execute_requests_create_one_receipt(self):
        self.assertEqual(connection.vendor,"postgresql")
        user=get_user_model().objects.create_user(username="concurrent-owner",password="sample-password-only")
        # TransactionTestCase may flush data migrations between tests.
        brand,_=Brand.objects.get_or_create(slug="himaya",defaults={"name":"Himaya Garden","location":"Tucson","timezone":"America/Phoenix"})
        Membership.objects.create(user=user,brand=brand,role="owner")
        from studio.serializers import EventInput
        form=EventInput(data=DATA);form.is_valid(raise_exception=True)
        event=services.create_event(user,brand,form.validated_data)
        draft=services.generate(user,event.id,["Luma"],1)[0]
        services.review(user,draft.id,1,"approve","")
        barrier=Barrier(2)
        def run():
            close_old_connections()
            try:
                actor=get_user_model().objects.get(pk=user.pk)
                barrier.wait(timeout=10)
                services.execute(actor,draft.id,1)
                return "ok"
            except services.Conflict:
                return "conflict"
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:run(),range(2)))
        self.assertCountEqual(results,["ok","conflict"])
        self.assertEqual(Execution.objects.filter(draft=draft).count(),1)
