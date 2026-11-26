"""Test helper: drive Keycloak's REAL browser flows over HTTP (no browser), for F04 tests.

``BrowserFlow`` keeps cookies like a browser, opens the authorization or registration endpoint of a
public PKCE client, submits Keycloak's own HTML forms (login, registration), follows the e-mail
verification link taken from the Mailpit inbox, and exchanges the authorization code for tokens.
Nothing is mocked: Keycloak validates every step as for a user. Synthetic accounts only.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
import secrets
import time
import urllib.parse

import httpx


class FlowError(AssertionError):
    pass


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def form_action(page: str, form_id: str) -> str:
    tag = re.search(rf'<form\b[^>]*\bid="{re.escape(form_id)}"[^>]*>', page)
    if not tag:
        raise FlowError(f"form {form_id!r} not found on the page")
    action = re.search(r'\baction="([^"]+)"', tag.group(0))
    if not action:
        raise FlowError(f"form {form_id!r} has no action")
    return html.unescape(action.group(1))


class BrowserFlow:
    def __init__(self, base_url: str, realm: str, client_id: str, redirect_uri: str) -> None:
        self.base, self.realm, self.client_id, self.redirect_uri = base_url.rstrip("/"), realm, client_id, redirect_uri
        self.http = httpx.Client(follow_redirects=False, timeout=30)
        self.verifier, self.challenge = _pkce()
        self.code: str | None = None
        self.page = ""

    def close(self) -> None:
        self.http.close()

    # -------------------------------------------------------------- navigation
    def _follow(self, resp: httpx.Response) -> None:
        """Follow redirects until a page is shown or the client's redirect URI receives a code."""
        for _ in range(15):
            if resp.status_code in (301, 302, 303, 307, 308):
                location = urllib.parse.urljoin(str(resp.url), resp.headers["location"])
                if location.startswith(self.redirect_uri.split("?")[0]):
                    query = urllib.parse.parse_qs(urllib.parse.urlparse(location).query)
                    if "error" in query:
                        raise FlowError(f"authorization error: {query['error'][0]}")
                    self.code = query["code"][0]
                    self.page = ""
                    return
                resp = self.http.get(location)
                continue
            self.page = resp.text
            return
        raise FlowError("too many redirects")

    def _endpoint(self, kind: str) -> str:
        params = {"client_id": self.client_id, "redirect_uri": self.redirect_uri, "response_type": "code",
                  "scope": "openid email profile", "code_challenge": self.challenge,
                  "code_challenge_method": "S256", "state": secrets.token_hex(8)}
        return f"{self.base}/realms/{self.realm}/protocol/openid-connect/{kind}?{urllib.parse.urlencode(params)}"

    def open_login(self) -> "BrowserFlow":
        self._follow(self.http.get(self._endpoint("auth")))
        return self

    def open_registration(self) -> "BrowserFlow":
        self._follow(self.http.get(self._endpoint("registrations")))
        return self

    def submit(self, form_id: str, fields: dict[str, str]) -> "BrowserFlow":
        self._follow(self.http.post(form_action(self.page, form_id), data=fields))
        return self

    def open_url(self, url: str) -> "BrowserFlow":
        self._follow(self.http.get(url))
        return self

    # -------------------------------------------------------------- high level
    def register(self, email: str, password: str, first: str = "Test", last: str = "Founder",
                 extra: dict[str, str] | None = None) -> "BrowserFlow":
        self.open_registration()
        fields = {"email": email, "firstName": first, "lastName": last, "password": password,
                  "password-confirm": password, **(extra or {})}
        if 'name="username"' in self.page:
            fields["username"] = email
        return self.submit("kc-register-form", fields)

    def login(self, email: str, password: str) -> "BrowserFlow":
        self.open_login()
        if self.code:                       # already signed in (session cookie)
            return self
        return self.submit("kc-form-login", {"username": email, "password": password})

    def tokens(self) -> dict:
        if not self.code:
            raise FlowError("no authorization code (is a required action such as e-mail verification pending?)")
        resp = httpx.post(f"{self.base}/realms/{self.realm}/protocol/openid-connect/token", data={
            "grant_type": "authorization_code", "client_id": self.client_id, "code": self.code,
            "redirect_uri": self.redirect_uri, "code_verifier": self.verifier}, timeout=30)
        if resp.status_code != 200:
            raise FlowError(f"token exchange failed: HTTP {resp.status_code}")
        self.code = None
        return resp.json()

    def refresh(self, refresh_token: str) -> dict:
        resp = httpx.post(f"{self.base}/realms/{self.realm}/protocol/openid-connect/token", data={
            "grant_type": "refresh_token", "client_id": self.client_id, "refresh_token": refresh_token}, timeout=30)
        resp.raise_for_status()
        return resp.json()


def mailpit_link(mailpit_url: str, to: str, *, contains: str = "action-token", timeout: float = 60.0) -> str:
    """The first link containing ``contains`` in the newest message to ``to`` (Mailpit API)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = httpx.get(f"{mailpit_url}/api/v1/search", params={"query": f"to:{to}"}, timeout=15).json()
        for msg in found.get("messages", []):
            full = httpx.get(f"{mailpit_url}/api/v1/message/{msg['ID']}", timeout=15).json()
            body = (full.get("Text") or "") + " " + html.unescape(full.get("HTML") or "")
            for link in re.findall(r'https?://[^\s"<>]+', body):
                if contains in link:
                    return html.unescape(link)
        time.sleep(1)
    raise FlowError(f"no e-mail with a {contains!r} link for this address")


def mailpit_messages(mailpit_url: str, to: str) -> list[dict]:
    return httpx.get(f"{mailpit_url}/api/v1/search", params={"query": f"to:{to}"}, timeout=15).json().get("messages", [])


def decode_claims(token: str) -> dict:
    """Claims of a JWT WITHOUT verifying it — for assertions on tokens Keycloak just issued."""
    import json

    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
