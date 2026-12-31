"""Read-only Flodesk v1 connection check. No outbound writes or sending."""
import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener

KEY_NAMES = {
    "himaya": "FLODESK_HIMAYA_API_KEY",
    "teal": "FLODESK_TEAL_API_KEY",
    "living": "FLODESK_LIVING_API_KEY",
}
CHECK_URL = "https://api.flodesk.com/v1/segments?page=1&per_page=1"

class FlodeskError(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code

def key_for_brand(brand_slug):
    name = KEY_NAMES.get(brand_slug)
    return os.environ.get(name, "").strip() if name else ""

def connection_info(brand_slug):
    return {"configured": bool(key_for_brand(brand_slug)),
            "credential_variable": KEY_NAMES.get(brand_slug),
            "mode": "draft_only", "remote_drafts_supported": False}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward Basic credentials to redirects or other destinations.
        return None

def verify_connection(brand_slug):
    key = key_for_brand(brand_slug)
    if not key:
        raise FlodeskError("not_configured","Configure this brand's Flodesk API key in the server environment.")
    token = base64.b64encode((key + ":").encode("utf-8")).decode("ascii")
    request = Request(CHECK_URL, headers={"Authorization": "Basic " + token,
        "Accept": "application/json", "User-Agent": "Experience Studio/0.3"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            body = response.read(65537)
            if len(body) > 65536:
                raise FlodeskError("invalid_response","Flodesk returned an unexpected response.")
            payload = json.loads(body)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise FlodeskError("invalid_response","Flodesk returned an unexpected response.")
    except HTTPError as exc:
        # No upstream body, credentials, or subscriber/segment data is disclosed.
        code = exc.code
        exc.close()
        if code in (401,403):
            raise FlodeskError("credentials_rejected","Flodesk rejected the credentials. Check the account and key.") from None
        if code == 429:
            raise FlodeskError("rate_limited","Flodesk rate limit reached. Wait and try again.") from None
        raise FlodeskError("provider_error","Flodesk could not verify this connection. Try again later.") from None
    except (URLError, TimeoutError, OSError):
        raise FlodeskError("unavailable","Unable to reach Flodesk. Check connectivity and retry.") from None
    except (ValueError, UnicodeDecodeError):
        raise FlodeskError("invalid_response","Flodesk returned an unexpected response.") from None
    return {"verified": True, "message": "Flodesk credentials verified with a read-only request."}
