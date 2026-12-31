"""Brand-scoped, read-only Meta Graph API connection check."""
import hashlib
import hmac
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

PREFIXES = {"himaya": "META_HIMAYA", "teal": "META_TEAL", "living": "META_LIVING"}
DEFAULT_VERSION = "v26.0"

class MetaError(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def config(brand):
    prefix = PREFIXES.get(brand)
    def get(suffix):
        return os.environ.get(prefix + suffix, "").strip() if prefix else ""
    return get("_PAGE_ACCESS_TOKEN"), get("_PAGE_ID"), get("_INSTAGRAM_ACCOUNT_ID"), get("_USER_ACCESS_TOKEN")

def connection_info(brand):
    token, page, instagram, user_token = config(brand)
    return {
        "configured": bool(token and page),
        "instagram_configured": bool(instagram and user_token),
        "instagram_requested": bool(instagram or user_token),
        "credential_prefix": PREFIXES.get(brand),
        "mode": "read_only",
        "version": os.environ.get("META_GRAPH_API_VERSION", DEFAULT_VERSION),
    }

def graph_get(version, node, token, fields):
    # Only validated numeric IDs or the fixed /me path are supplied by the caller.
    query = {"fields": fields}
    secret = os.environ.get("META_APP_SECRET", "").strip()
    if secret:
        query["appsecret_proof"] = hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()
    url = "https://graph.facebook.com/" + version + "/" + node + "?" + urlencode(query)
    request = Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json",
        "User-Agent": "Experience Studio Meta connection check"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=5) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise MetaError("invalid_response", "Meta returned an unexpected response.")
        payload = json.loads(raw)
        if not isinstance(payload, dict) or "error" in payload:
            raise MetaError("invalid_response", "Meta returned an unexpected response.")
    except HTTPError as exc:
        # Never include the upstream message, URL, proof, or token in a response.
        code = exc.code
        exc.close()
        if code in (400, 401, 403):
            raise MetaError("credentials_rejected", "Meta rejected the request. Check token expiry, access, permissions and app settings.") from None
        if code == 429:
            raise MetaError("rate_limited", "Meta's request limit was reached. Try again later.") from None
        raise MetaError("provider_error", "Meta could not verify this connection.") from None
    except (URLError, TimeoutError, OSError):
        raise MetaError("unavailable", "Unable to reach Meta. Check connectivity and retry.") from None
    except (ValueError, UnicodeDecodeError):
        raise MetaError("invalid_response", "Meta returned an unexpected response.") from None
    return payload

def verify_connection(brand):
    token, page, instagram, user_token = config(brand)
    version = os.environ.get("META_GRAPH_API_VERSION", DEFAULT_VERSION)
    if not token or not page:
        raise MetaError("not_configured", "Set this brand's Page access token and Page ID on the server.")
    if bool(instagram) != bool(user_token):
        raise MetaError("invalid_config", "Set both the Instagram account ID and read-only User access token, or leave both blank.")
    if not re.fullmatch(r"[0-9]{1,32}", page) or (instagram and not re.fullmatch(r"[0-9]{1,32}", instagram)):
        raise MetaError("invalid_config", "Meta account IDs must be numeric.")
    if not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,2}", version) or any(
            not re.fullmatch(r"[!-~]{1,4096}", t) for t in (token, user_token) if t):
        raise MetaError("invalid_config", "Check the Graph API version and access tokens.")
    # /me proves the Page token's identity rather than reading another public Page.
    payload = graph_get(version, "me", token, "id,name")
    if payload.get("id") != page:
        raise MetaError("account_mismatch", "The token does not belong to the configured Facebook Page.")
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 500 or any(t and t in name for t in (token, user_token)):
        raise MetaError("invalid_response", "Meta did not return a valid Page identity.")
    result = {"verified": True, "facebook": {"id": page, "name": name}, "instagram": None,
              "message": "Configured Meta account identities verified. Publishing permissions are not tested."}
    if instagram:
        # Meta documents that instagram_business_account on the Page requires a User token.
        metadata = graph_get(version, page, user_token, "id,instagram_business_account{id,username}")
        if metadata.get("id") != page:
            raise MetaError("account_mismatch", "Meta did not return the configured Facebook Page.")
        linked = metadata.get("instagram_business_account")
        if not isinstance(linked, dict) or linked.get("id") != instagram:
            raise MetaError("account_mismatch", "The configured Instagram professional account is not linked to this Page or is not accessible.")
        handle = linked.get("username")
        if not isinstance(handle, str) or not re.fullmatch(r"[A-Za-z0-9_.]{1,100}", handle) or any(t and t in handle for t in (token, user_token)):
            raise MetaError("invalid_response", "Meta did not return a valid Instagram identity.")
        result["instagram"] = {"id": instagram, "username": handle}
    return result
