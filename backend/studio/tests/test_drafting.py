import json
import os
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from studio.integrations import chatgpt as ai
from studio.models import Approval, Draft, DraftingSettings, Execution, Experience, Membership
from studio.tests.test_chatgpt import ENV, IDENTITY, TOKEN
from studio.tests.test_workflow import DATA

MARKETING=["Flodesk","Facebook","Instagram","Shopify","Google Business Profile"]
COPY={channel:{"body":"Join us for a creative experience."} for channel in MARKETING}
COPY["Flodesk"]["subject"]="An invitation for you"

@override_settings(DEBUG=True)
class SharedDraftingTests(APITestCase):
    def setUp(self):
        env=patch.dict(os.environ,ENV)
        env.start()
        self.addCleanup(env.stop)
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create_user(username="draft-owner")
        self.reviewer=User.objects.create_user(username="draft-reviewer")
        self.other=User.objects.create_user(username="draft-other")
        self.second=User.objects.create_user(username="draft-second")
        member=Membership.objects.create(user=self.owner,brand_id="himaya",role="owner")
        Membership.objects.create(user=self.reviewer,brand_id="himaya",role="reviewer")
        Membership.objects.create(user=self.other,brand_id="teal",role="owner")
        Membership.objects.create(user=self.second,brand_id="himaya",role="owner")
        self.conn=ai.save_connection(member,"oaiapp_test",IDENTITY,TOKEN)
        self.client.force_authenticate(self.owner)
        event=self.client.post("/api/brands/himaya/events/",DATA,format="json")
        self.assertEqual(event.status_code,201,event.data)
        self.event=event.data
        self.path="/api/events/"+self.event["id"]+"/prepare/"
        self.settings="/api/brands/himaya/drafting-settings/"

    def prepare(self,channels=MARKETING,**kwargs):
        return self.client.post(self.path,{"expected_event_version":1,"channels":channels,**kwargs},format="json")

    def settings_payload(self,**kwargs):
        result=self.client.get(self.settings)
        self.assertEqual(result.status_code,200,result.data)
        values=dict(result.data)
        values["expected_version"]=values.pop("version")
        return {**values,**kwargs}

    def test_settings_scope_and_version(self):
        payload=self.settings_payload(brand_voice="Warm",negative_prompt="No hype",channel_prompts={"Instagram":{"prompt":"Short","negative_prompt":"No hashtags"}})
        self.assertEqual(payload["default_provider"],"chatgpt")
        self.assertFalse(DraftingSettings.objects.exists())
        res=self.client.put(self.settings,payload,format="json")
        self.assertEqual(res.status_code,200,res.data)
        self.assertEqual(res.data["version"],1)
        self.assertEqual(self.client.put(self.settings,payload,format="json").status_code,409)
        invalid=self.settings_payload(channel_prompts={"Luma":{"prompt":"Change prices","negative_prompt":""}})
        self.assertEqual(self.client.put(self.settings,invalid,format="json").status_code,400)
        self.client.force_authenticate(self.reviewer)
        self.assertEqual(self.client.get(self.settings).status_code,200)
        self.assertEqual(self.client.put(self.settings,payload,format="json").status_code,403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.settings).status_code,404)

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    @patch.object(ai,"infer",return_value=json.dumps(COPY))
    def test_default_batch_and_approval(self,infer,models):
        res=self.client.put(self.settings,self.settings_payload(
            brand_voice="Warm",negative_prompt="Avoid hype",language="English",
            channel_prompts={"Instagram":{"prompt":"Creative","negative_prompt":"No hashtags"}}),format="json")
        self.assertEqual(res.status_code,200,res.data)
        res=self.prepare([*MARKETING,"Luma"])
        self.assertEqual(res.status_code,201,res.data)
        self.assertEqual(len(res.data),6)
        infer.assert_called_once()
        models.assert_called_once()
        token,model,instructions,raw=infer.call_args.args
        self.assertEqual(token,TOKEN["access_token"])
        self.assertEqual(model,"test-model")
        context=json.loads(raw)
        self.assertEqual(context["brand_preferences"]["negative_prompt"],"Avoid hype")
        self.assertEqual(context["requested_channels"]["Instagram"]["preferences"]["negative_prompt"],"No hashtags")
        self.assertNotIn("Luma",context["requested_channels"])
        self.assertNotIn(token,raw)
        drafts={d["channel"]:d for d in res.data}
        self.assertEqual(drafts["Luma"]["generation_source"],"template")
        self.assertEqual(drafts["Flodesk"]["email_subject"],COPY["Flodesk"]["subject"])
        for channel in MARKETING:
            self.assertEqual(drafts[channel]["generation_source"],"chatgpt")
            self.assertEqual(drafts[channel]["status"],"pending")
        self.assertFalse(Approval.objects.exists())
        self.assertFalse(Execution.objects.exists())
        self.assertEqual(self.client.post("/api/drafts/"+drafts["Instagram"]["id"]+"/execute/",{"expected_version":1},format="json").status_code,409)
        self.assertEqual(self.prepare().status_code,409)
        infer.assert_called_once()

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    def test_invalid_or_failed_batch_is_atomic(self,models):
        with patch.object(ai,"infer",return_value=json.dumps({"Flodesk":COPY["Flodesk"]})):
            result=self.prepare([*MARKETING,"Luma"])
            self.assertGreaterEqual(result.status_code,400)
        with patch.object(ai,"infer",side_effect=ai.AIError("rate_limited","Limit reached")):
            self.assertEqual(self.prepare().status_code,429)
        self.assertFalse(Draft.objects.exists())

    @patch.object(ai,"infer")
    def test_other_owner_and_nonowner_cannot_use_grant(self,infer):
        self.client.force_authenticate(self.second)
        self.assertEqual(self.prepare().status_code,409)
        self.client.force_authenticate(self.reviewer)
        self.assertEqual(self.prepare().status_code,403)
        self.assertEqual(self.prepare(["Luma"]).status_code,201)
        self.assertEqual(self.prepare(["Facebook"],mode="template").status_code,201)
        infer.assert_not_called()

    @patch.object(ai,"models",return_value=[{"slug":"test-model","name":"Test"}])
    def test_settings_change_mid_inference(self,models):
        def change(*args,**kwargs):
            DraftingSettings.objects.create(brand_id="himaya",version=1,brand_voice="Changed")
            return json.dumps(COPY)
        with patch.object(ai,"infer",side_effect=change):
            result=self.prepare()
            self.assertEqual(result.status_code,409,result.data)
        self.assertFalse(Draft.objects.exists())

    @patch.object(ai,"infer")
    def test_saved_template_default(self,infer):
        res=self.client.put(self.settings,self.settings_payload(default_provider="template"),format="json")
        self.assertEqual(res.status_code,200,res.data)
        self.assertEqual(self.prepare().status_code,201)
        self.assertEqual(set(Draft.objects.values_list("generation_source",flat=True)),{"template"})
        infer.assert_not_called()
