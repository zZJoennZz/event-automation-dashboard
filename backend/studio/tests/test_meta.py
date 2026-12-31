from unittest.mock import patch, MagicMock
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, parse_qs
import hashlib
import hmac
import os
from django.test import SimpleTestCase
from django.core.cache import cache
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from studio.models import Membership
from studio.integrations import meta

ENV = {"META_HIMAYA_PAGE_ID":"123","META_HIMAYA_PAGE_ACCESS_TOKEN":"fake-page-token",
       "META_HIMAYA_INSTAGRAM_ACCOUNT_ID":"456","META_HIMAYA_USER_ACCESS_TOKEN":"fake-user-token",
       "META_GRAPH_API_VERSION":"v26.0","META_APP_SECRET":"fake-app-secret"}

@patch.dict(os.environ, ENV)
class MetaProviderTests(SimpleTestCase):
    @patch("studio.integrations.meta.build_opener")
    def test_fixed_gets_and_appsecret_proof(self, opener):
        response=MagicMock()
        response.read.side_effect=[b'{"id":"123","name":"Garden"}',
            b'{"id":"123","instagram_business_account":{"id":"456","username":"garden_example"}}']
        opener.return_value.open.return_value.__enter__.return_value=response
        result=meta.verify_connection("himaya")
        self.assertEqual(result["facebook"]["id"],"123")
        self.assertEqual(result["instagram"]["username"],"garden_example")
        calls=opener.return_value.open.call_args_list
        self.assertEqual(len(calls),2)
        for call,token,node in zip(calls,["fake-page-token","fake-user-token"],["me","123"]):
            req=call.args[0]
            parts=urlsplit(req.full_url)
            self.assertEqual((parts.scheme,parts.netloc,parts.path),("https","graph.facebook.com","/v26.0/"+node))
            self.assertEqual(req.method,"GET")
            self.assertEqual(req.get_header("Authorization"),"Bearer "+token)
            self.assertNotIn(token,req.full_url)
            self.assertEqual(parse_qs(parts.query)["appsecret_proof"],[hmac.new(b"fake-app-secret",token.encode(),hashlib.sha256).hexdigest()])
            self.assertEqual(call.kwargs["timeout"],5)
        self.assertIsInstance(opener.call_args.args[0],meta.NoRedirect)
        self.assertNotIn("fake-",str(result))

    @patch("studio.integrations.meta.graph_get")
    def test_mismatched_id_blocks_second_request(self, get):
        get.return_value={"id":"999","name":"Other page"}
        with self.assertRaises(meta.MetaError) as err:
            meta.verify_connection("himaya")
        self.assertEqual(err.exception.code,"account_mismatch")
        get.assert_called_once()

    @patch("studio.integrations.meta.graph_get")
    def test_wrong_linked_instagram_rejected(self, get):
        get.side_effect=[{"id":"123","name":"Garden"},{"id":"123","instagram_business_account":{"id":"789","username":"other"}}]
        with self.assertRaises(meta.MetaError) as err:
            meta.verify_connection("himaya")
        self.assertEqual(err.exception.code,"account_mismatch")

    @patch.dict(os.environ,{"META_HIMAYA_INSTAGRAM_ACCOUNT_ID":"","META_HIMAYA_USER_ACCESS_TOKEN":""})
    @patch("studio.integrations.meta.graph_get",return_value={"id":"123","name":"Garden"})
    def test_facebook_only(self,get):
        self.assertIsNone(meta.verify_connection("himaya")["instagram"])
        get.assert_called_once()

    @patch.dict(os.environ,{"META_HIMAYA_PAGE_ID":"../evil"})
    @patch("studio.integrations.meta.graph_get")
    def test_rejects_invalid_configuration_before_network(self,get):
        with self.assertRaises(meta.MetaError) as err:
            meta.verify_connection("himaya")
        self.assertEqual(err.exception.code,"invalid_config")
        get.assert_not_called()

    @patch("studio.integrations.meta.build_opener")
    def test_provider_errors_sanitized(self,opener):
        for code,expected in [(400,"credentials_rejected"),(429,"rate_limited"),(500,"provider_error"),(302,"provider_error")]:
            opener.return_value.open.side_effect=HTTPError("https://graph.facebook.com",code,"fake-page-token",{},BytesIO(b"private body"))
            with self.assertRaises(meta.MetaError) as err:
                meta.verify_connection("himaya")
            self.assertEqual(err.exception.code,expected)
            self.assertNotIn("fake-page-token",str(err.exception))
        opener.return_value.open.side_effect=URLError("private")
        with self.assertRaises(meta.MetaError) as err:
            meta.verify_connection("himaya")
        self.assertEqual(err.exception.code,"unavailable")

    @patch.dict(os.environ,{"META_TEAL_PAGE_ID":"","META_TEAL_PAGE_ACCESS_TOKEN":""})
    @patch("studio.integrations.meta.graph_get")
    def test_no_cross_brand_fallback(self,get):
        self.assertFalse(meta.connection_info("teal")["configured"])
        with self.assertRaises(meta.MetaError):
            meta.verify_connection("teal")
        get.assert_not_called()

class MetaPermissionTests(APITestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create_user(username="meta-owner")
        self.member=User.objects.create_user(username="meta-member")
        self.agent=User.objects.create_user(username="meta-agent")
        for user,role in [(self.owner,"owner"),(self.member,"member"),(self.agent,"agent")]:
            Membership.objects.create(user=user,brand_id="himaya",role=role)

    @patch.dict(os.environ,ENV)
    @patch("studio.integrations.meta.verify_connection",return_value={"verified":True})
    def test_brand_scoped_owner_only(self, verify):
        path="/api/brands/himaya/meta/"
        self.assertEqual(self.client.get(path).status_code,403)
        for user in (self.member,self.agent):
            self.client.force_authenticate(user)
            self.assertTrue(self.client.get(path).data["configured"])
            self.assertEqual(self.client.post(path+"check/",{},format="json").status_code,403)
        self.client.force_authenticate(self.owner)
        res=self.client.get(path)
        self.assertNotIn("fake-",str(res.data))
        self.assertEqual(res["Cache-Control"],"no-store")
        self.assertEqual(self.client.get("/api/brands/teal/meta/").status_code,404)
        self.assertEqual(self.client.post(path+"check/",{"token":"untrusted"},format="json").status_code,400)
        verify.assert_not_called()
        self.assertEqual(self.client.post(path+"check/",{},format="json").status_code,200)
        verify.assert_called_once_with("himaya")
