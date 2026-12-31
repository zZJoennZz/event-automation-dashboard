from unittest.mock import patch, MagicMock
from io import BytesIO
from urllib.error import HTTPError
import base64
import os
from django.test import SimpleTestCase
from django.core.cache import cache
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from studio.models import Membership
from studio.integrations.flodesk import verify_connection, FlodeskError, CHECK_URL, NoRedirect

class FlodeskProviderTests(SimpleTestCase):
    @patch.dict(os.environ, {"FLODESK_HIMAYA_API_KEY":"fake-test-key"})
    @patch("studio.integrations.flodesk.build_opener")
    def test_read_only_basic_auth(self, opener):
        response=MagicMock()
        response.read.return_value=b'{"data":[]}'
        opener.return_value.open.return_value.__enter__.return_value=response
        self.assertTrue(verify_connection("himaya")["verified"])
        req=opener.return_value.open.call_args.args[0]
        self.assertEqual(req.full_url,CHECK_URL)
        self.assertEqual(req.get_method(),"GET")
        self.assertEqual(req.get_header("Authorization"),"Basic "+base64.b64encode(b"fake-test-key:").decode())
        self.assertIsInstance(opener.call_args.args[0],NoRedirect)
        self.assertEqual(opener.return_value.open.call_args.kwargs["timeout"],8)

    @patch.dict(os.environ, {"FLODESK_HIMAYA_API_KEY":"fake-test-key"})
    @patch("studio.integrations.flodesk.build_opener")
    def test_provider_error_is_sanitized(self, opener):
        opener.return_value.open.side_effect=HTTPError(CHECK_URL,401,"secret response",{},BytesIO(b"private"))
        with self.assertRaises(FlodeskError) as captured:
            verify_connection("himaya")
        self.assertEqual(captured.exception.code,"credentials_rejected")
        self.assertNotIn("secret",str(captured.exception))
        self.assertNotIn("fake-test-key",str(captured.exception))

class FlodeskPermissionTests(APITestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create_user(username="fd-owner")
        self.member=User.objects.create_user(username="fd-member")
        self.agent=User.objects.create_user(username="fd-agent")
        Membership.objects.create(user=self.owner,brand_id="himaya",role="owner")
        Membership.objects.create(user=self.member,brand_id="himaya",role="member")
        Membership.objects.create(user=self.agent,brand_id="himaya",role="agent")

    @patch.dict(os.environ, {"FLODESK_HIMAYA_API_KEY":"fake-private-key"})
    @patch("studio.views.verify_connection",return_value={"verified":True,"message":"Verified."})
    def test_brand_scoped_owner_only_connection_test(self, verify):
        path="/api/brands/himaya/flodesk/"
        self.assertEqual(self.client.get(path).status_code,403)
        self.client.force_authenticate(self.member)
        response=self.client.get(path)
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data["configured"])
        self.assertNotIn("fake-private-key",str(response.data))
        self.assertEqual(self.client.post(path+"check/",{},format="json").status_code,403)
        self.client.force_authenticate(self.agent)
        self.assertEqual(self.client.post(path+"check/",{},format="json").status_code,403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/api/brands/teal/flodesk/").status_code,404)
        self.assertEqual(self.client.post(path+"check/",{"key":"untrusted"},format="json").status_code,400)
        verify.assert_not_called()
        self.assertEqual(self.client.post(path+"check/",{},format="json").status_code,200)
        verify.assert_called_once_with("himaya")
