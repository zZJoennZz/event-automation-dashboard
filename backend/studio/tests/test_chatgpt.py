import json
import os
import time
from io import BytesIO
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import SimpleTestCase,override_settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase
from studio.integrations import chatgpt as ai
from studio.models import ChatGPTConnection,Membership,Draft,Approval,Execution,Experience
from studio.email_composer import AIEmailComposer,EmailContext
from studio.tests.test_workflow import DATA

ENV={"STUDIO_CHATGPT_ENABLED":"true","STUDIO_CHATGPT_HOST_ID":"urn:uuid:4405e9cf-5a5b-477b-963a-afbfd6639c00",
     "STUDIO_AI_CREDENTIAL_KEY":Fernet.generate_key().decode(),"OPENAI_API_KEY":"","OPENAI_EMAIL_MODEL":""}
IDENTITY={"sub":"subject-test","email":"owner@example.invalid"}
TOKEN={"access_token":"test-oauth-access","refresh_token":"test-oauth-refresh","scope":ai.SCOPES,"expires_at":time.time()+3600,"id_token":"test-id"}
CONTEXT=EmailContext("Tea","Garden","Invite friends","2027-04-01","14:00","16:00","America/Phoenix","Tucson","75.00",40)

@override_settings(DEBUG=True)
@patch.dict(os.environ,ENV)
class OAuthTests(SimpleTestCase):
    def test_pkce_and_wrong_state(self):
        attempt=ai.authorization_attempt("http://127.0.0.1:1455/auth/callback")
        params=parse_qs(urlsplit(attempt["url"]).query)
        self.assertEqual(params["client_id"],["dynamic_agent_client"])
        self.assertEqual(params["resource"],[ai.RESOURCE])
        self.assertEqual(params["code_challenge_method"],["S256"])
        self.assertNotIn(attempt["verifier"],attempt["url"])
        with patch.object(ai,"_post_form") as call:
            with self.assertRaises(ai.AIError):
                ai.exchange(attempt,{"state":"wrong","code":"fake","client_id":"oaiapp_test"})
            call.assert_not_called()
    def test_exchange_uses_issued_id_and_granted_scopes(self):
        attempt=ai.authorization_attempt("http://127.0.0.1:1455/auth/callback")
        reply={**TOKEN,"token_type":"Bearer","expires_in":3600}
        with patch.object(ai,"_post_form",return_value=reply) as call,patch.object(ai,"verify_identity",return_value=IDENTITY):
            client,identity,data=ai.exchange(attempt,{"state":attempt["state"],"client_id":"oaiapp_test","code":"sample-code"})
            self.assertEqual(client,"oaiapp_test")
            self.assertEqual(call.call_args.args[1]["client_id"],client)
            self.assertEqual(call.call_args.args[1]["code_verifier"],attempt["verifier"])
            self.assertEqual(data["refresh_token"],TOKEN["refresh_token"])
        with self.assertRaises(ai.AIError):
            ai.token_record({**reply,"scope":"openid email"})
    def test_signed_identity_validates_nonce_audience_issuer(self):
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        key=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
        key["kid"]="test"
        payload={"iss":ai.ISSUER,"aud":"oaiapp_test","sub":"subject","iat":int(time.time()),"exp":int(time.time())+60,"nonce":"correct"}
        encoded=jwt.encode(payload,private,algorithm="RS256",headers={"kid":"test"})
        with patch.object(ai,"_json",return_value={"keys":[key]}):
            self.assertEqual(ai.verify_identity(encoded,"oaiapp_test","correct")["sub"],"subject")
            for client,nonce in [("oaiapp_wrong","correct"),("oaiapp_test","wrong")]:
                with self.assertRaises(ai.AIError):
                    ai.verify_identity(encoded,client,nonce)
    def test_stream_requires_completion_and_uses_public_endpoint(self):
        stream=BytesIO(b'data: {"type":"response.output_text.delta","delta":"hello"}\n\ndata: {"type":"response.completed"}\n\n')
        with patch.object(ai,"_request",return_value=stream) as call:
            self.assertEqual(ai.infer("fake-token","model","instructions","facts"),"hello")
            req=call.call_args.args[0]
            self.assertEqual(req.full_url,ai.RESOURCE+"/responses")
            body=json.loads(req.data)
            self.assertTrue(body["stream"])
            self.assertFalse(body["store"])
            self.assertNotIn("background",body)
            self.assertNotIn("max_output_tokens",body)
            self.assertEqual(req.get_header("Authorization"),"Bearer fake-token")
        with patch.object(ai,"_request",return_value=BytesIO(b'data: {"type":"response.output_text.delta","delta":"partial"}\n')):
            with self.assertRaises(ai.AIError):
                ai.infer("fake","model","instructions","facts")
    def test_invalid_copy_not_usable(self):
        with patch.object(ai,"infer",return_value='{"subject":"Good","body":"Invitation"}'):
            self.assertEqual(AIEmailComposer("fake","model").compose(CONTEXT).subject,"Good")
        for output in ["not JSON",'{"subject":"bad\\nsubject","body":"Email"}','{"subject":"Good","body":"Email","publish":true}']:
            with patch.object(ai,"infer",return_value=output):
                with self.assertRaises(ai.AIError):
                    AIEmailComposer("fake","model").compose(CONTEXT)

@override_settings(DEBUG=True)
@patch.dict(os.environ,ENV)
class AIWorkflowTests(APITestCase):
    def setUp(self):
        env_patch=patch.dict(os.environ,ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create_user(username="ai-owner")
        self.reviewer=User.objects.create_user(username="ai-reviewer")
        self.other=User.objects.create_user(username="ai-other")
        self.member=Membership.objects.create(user=self.owner,brand_id="himaya",role="owner")
        Membership.objects.create(user=self.reviewer,brand_id="himaya",role="reviewer")
        Membership.objects.create(user=self.other,brand_id="teal",role="owner")
        self.client.force_authenticate(self.owner)
        self.event=self.client.post("/api/brands/himaya/events/",DATA,format="json").data
        self.path="/api/events/"+self.event["id"]+"/email-ai/"
        self.payload={"expected_event_version":1,"provider":"chatgpt","model":"test-model"}
        self.conn=ai.save_connection(self.member,"oaiapp_test",IDENTITY,TOKEN)

    def test_encrypted_storage_and_brand_scope(self):
        self.assertNotIn(TOKEN["access_token"],self.conn.encrypted_credentials)
        result=self.client.get("/api/brands/himaya/ai/")
        self.assertTrue(result.data["connected"])
        self.assertNotIn(TOKEN["refresh_token"],str(result.data))
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/brands/himaya/ai/").status_code,404)
        with patch.object(ai,"infer") as call:
            self.assertEqual(self.client.post(self.path,self.payload,format="json").status_code,404)
            self.client.force_authenticate(self.reviewer)
            self.assertEqual(self.client.post(self.path,self.payload,format="json").status_code,403)
            call.assert_not_called()

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    @patch.object(ai,"infer",return_value='{"subject":"Tea invitation","body":"Join us for tea."}')
    def test_ai_draft_approval_and_no_execution(self,infer,models):
        res=self.client.post(self.path,self.payload,format="json")
        self.assertEqual(res.status_code,201,res.data)
        draft=res.data
        self.assertEqual(draft["generation_source"],"chatgpt")
        self.assertEqual(draft["email_subject"],"Tea invitation")
        self.assertEqual(draft["status"],"pending")
        self.assertFalse(Approval.objects.filter(draft_id=draft["id"]).exists())
        base="/api/drafts/"+draft["id"]+"/"
        self.assertEqual(self.client.post(base+"review/",{"expected_version":1,"decision":"approve"},format="json").status_code,200)
        self.assertEqual(self.client.post(base+"execute/",{"expected_version":1},format="json").status_code,409)
        self.assertFalse(Execution.objects.filter(draft_id=draft["id"]).exists())
        self.assertEqual(self.client.post(self.path,self.payload,format="json").status_code,409)
        infer.assert_called_once()

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    @patch.object(ai,"infer",side_effect=ai.AIError("rate_limited","Limit reached"))
    def test_failure_does_not_create_or_fallback(self,infer,models):
        res=self.client.post(self.path,self.payload,format="json")
        self.assertEqual(res.status_code,429)
        self.assertFalse(Draft.objects.filter(event_id=self.event["id"]).exists())
        infer.assert_called_once()

    def test_rotating_refresh_token(self):
        self.conn.encrypted_credentials=ai.encrypt({**TOKEN,"expires_at":0})
        self.conn.save()
        response={**TOKEN,"access_token":"replacement-access","refresh_token":"replacement-refresh","token_type":"Bearer","expires_in":3600}
        with patch.object(ai,"_post_form",return_value=response) as call:
            value,_=ai.access_token(self.member)
            self.assertEqual(value,"replacement-access")
            self.assertEqual(call.call_args.args[1]["refresh_token"],TOKEN["refresh_token"])
        self.conn.refresh_from_db()
        self.assertEqual(ai.decrypt(self.conn.encrypted_credentials)["refresh_token"],"replacement-refresh")

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    def test_edit_during_inference_blocks_stale_copy(self,models):
        def update(*args,**kwargs):
            Experience.objects.filter(pk=self.event["id"]).update(version=2)
            return '{"subject":"Tea","body":"Invitation"}'
        with patch.object(ai,"infer",side_effect=update):
            self.assertEqual(self.client.post(self.path,self.payload,format="json").status_code,409)
        self.assertFalse(Draft.objects.filter(event_id=self.event["id"]).exists())

    @patch.object(ai,"_json",side_effect=ai.AIError("unavailable","Offline"))
    def test_disconnect_clears_locally_even_if_revocation_fails(self,call):
        res=self.client.post("/api/brands/himaya/ai/disconnect/",{},format="json")
        self.assertEqual(res.status_code,200)
        self.assertFalse(res.data["revoked"])
        self.conn.refresh_from_db()
        self.assertEqual(self.conn.encrypted_credentials,"")
        self.assertFalse(self.conn.active)

    @patch.dict(os.environ,{"OPENAI_API_KEY":"fake-paid-key","OPENAI_EMAIL_MODEL":"test-api-model"})
    @patch.object(ai,"infer",return_value='{"subject":"Paid mode test","body":"Test copy"}')
    @patch.object(ai,"access_token")
    def test_api_mode_explicit_only(self,access,infer):
        result=self.client.post(self.path,{**self.payload,"provider":"api","model":"test-api-model"},format="json")
        self.assertEqual(result.status_code,201,result.data)
        self.assertEqual(result.data["generation_source"],"api")
        self.assertEqual(infer.call_args.args[0],"fake-paid-key")
        self.assertTrue(infer.call_args.kwargs["api_key"])
        access.assert_not_called()

    @patch.object(ai,"infer")
    def test_another_owner_cannot_use_personal_grant(self,infer):
        second=get_user_model().objects.create_user(username="second-owner")
        Membership.objects.create(user=second,brand_id="himaya",role="owner")
        self.client.force_authenticate(second)
        self.assertFalse(self.client.get("/api/brands/himaya/ai/").data["connected"])
        self.assertEqual(self.client.post(self.path,self.payload,format="json").status_code,409)
        infer.assert_not_called()
