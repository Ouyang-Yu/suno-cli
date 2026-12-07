#!/usr/bin/env python3
"""Zero-dependency CLI client for Suno's official MCP Streamable HTTP API."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import http.server
import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any

__version__ = "0.1.0"

MCP_URL = "https://api.suno.com/mcp"
PROTECTED_RESOURCE_URL = "https://api.suno.com/.well-known/oauth-protected-resource/mcp"
AUTH_FILE = Path(
    os.environ.get("SUNO_MCP_AUTH_FILE") or (Path.home() / ".config" / "suno-mcp" / "auth.json")
)
USER_AGENT = f"suno-mcp-cli/{__version__}"
DEFAULT_PORT = 18479
PROTOCOL_VERSION = "2025-03-26"


class SunoMcpError(RuntimeError):
    """Raised on OAuth, HTTP, or MCP protocol errors."""


class HttpError(SunoMcpError):
    """HTTP error carrying status code and response body."""

    def __init__(self, status: int, body: str, headers: Any = None) -> None:
        super().__init__(f"HTTP {status}: {body}")
        self.status = status
        self.body = body
        self.headers = headers


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 60.0,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpError(exc.code, body, exc.headers) from exc
    except urllib.error.URLError as exc:
        raise SunoMcpError(f"Network error contacting {url}: {exc.reason}") from exc


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    req_headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        req_headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if headers:
        req_headers.update(headers)
    _, _, raw = _http_request(url, method=method, headers=req_headers, data=data, timeout=timeout)
    if not raw.strip():
        return {}
    return json.loads(raw.decode("utf-8"))


def discover_oauth(timeout: float = 15.0) -> dict[str, Any]:
    """Discover Suno OAuth 2.1 metadata via RFC 9728 and RFC 8414."""
    prm = _http_json(PROTECTED_RESOURCE_URL, timeout=timeout)
    auth_servers = prm.get("authorization_servers") or []
    if not auth_servers:
        raise SunoMcpError("No authorization_servers in protected resource metadata")

    issuer = auth_servers[0].rstrip("/")
    resource = prm.get("resource") or MCP_URL
    scopes = prm.get("scopes_supported") or []

    parsed = urllib.parse.urlparse(issuer)
    candidates = [f"{issuer}/.well-known/oauth-authorization-server"]
    if parsed.path and parsed.path != "/":
        candidates.append(
            f"{parsed.scheme}://{parsed.netloc}/.well-known/oauth-authorization-server{parsed.path}"
        )

    as_meta: dict[str, Any] | None = None
    last_err: Exception | None = None
    for candidate in candidates:
        try:
            as_meta = _http_json(candidate, timeout=timeout)
            break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    if not as_meta:
        raise SunoMcpError(f"Failed to fetch OAuth authorization server metadata: {last_err}")

    return {
        "issuer": issuer,
        "resource": resource,
        "scopes": scopes,
        "authorization_endpoint": as_meta["authorization_endpoint"],
        "token_endpoint": as_meta["token_endpoint"],
        "registration_endpoint": as_meta.get("registration_endpoint"),
    }


def load_auth() -> dict[str, Any] | None:
    if not AUTH_FILE.exists():
        return None
    try:
        return json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise SunoMcpError(f"Failed to read {AUTH_FILE}: {exc}") from exc


def save_auth(data: dict[str, Any]) -> None:
    AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(AUTH_FILE.parent, 0o700)
    tmp_path = AUTH_FILE.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if os.name != "nt":
        os.chmod(tmp_path, 0o600)
    tmp_path.replace(AUTH_FILE)


def refresh_access_token(auth: dict[str, Any]) -> dict[str, Any]:
    """Refresh access_token using stored refresh_token."""
    refresh_token = auth.get("refresh_token")
    token_endpoint = auth.get("token_endpoint")
    client_id = auth.get("client_id")
    if not (refresh_token and token_endpoint and client_id):
        raise SunoMcpError("Missing refresh credentials; please run `suno-mcp login`.")

    form: dict[str, str] = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }
    if auth.get("resource"):
        form["resource"] = auth["resource"]
    if auth.get("client_secret"):
        form["client_secret"] = auth["client_secret"]

    encoded = urllib.parse.urlencode(form).encode("utf-8")
    try:
        _, _, raw = _http_request(
            token_endpoint,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            data=encoded,
            timeout=30.0,
        )
    except HttpError as exc:
        raise SunoMcpError(
            f"Token refresh failed (HTTP {exc.status}); please run `suno-mcp login`."
        ) from exc

    tok = json.loads(raw.decode("utf-8"))
    expires_in = int(tok.get("expires_in", 3600))
    updated = dict(auth)
    updated["access_token"] = tok["access_token"]
    if tok.get("refresh_token"):
        updated["refresh_token"] = tok["refresh_token"]
    updated["token_type"] = tok.get("token_type", "Bearer")
    updated["expires_at"] = time.time() + expires_in
    if tok.get("scope"):
        updated["scope"] = tok["scope"]
    save_auth(updated)
    return updated


def get_valid_auth() -> dict[str, Any]:
    auth = load_auth()
    if not auth or not auth.get("access_token"):
        raise SunoMcpError("Not logged in. Run `suno-mcp login` first.")
    expires_at = float(auth.get("expires_at") or 0)
    if expires_at - 60 <= time.time():
        auth = refresh_access_token(auth)
    return auth


def parse_sse_response(raw_bytes: bytes, target_id: int | str) -> dict[str, Any]:
    """Extract the JSON-RPC message matching target_id from an SSE stream."""
    text = raw_bytes.decode("utf-8", errors="replace")
    data_lines: list[str] = []
    messages: list[dict[str, Any]] = []

    def flush() -> None:
        if not data_lines:
            return
        payload_str = "\n".join(data_lines).strip()
        data_lines.clear()
        if not payload_str or payload_str == "[DONE]":
            return
        try:
            obj = json.loads(payload_str)
            if isinstance(obj, dict):
                messages.append(obj)
        except json.JSONDecodeError:
            pass

    for line in text.splitlines():
        if line == "":
            flush()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip(" "))
    flush()

    for msg in messages:
        if msg.get("id") == target_id:
            return msg
    if messages:
        return messages[-1]
    raise SunoMcpError(f"No JSON-RPC response found in SSE stream: {text[:300]}")


class SunoMcpClient:
    """Minimal MCP Streamable HTTP client."""

    def __init__(self) -> None:
        self.auth = get_valid_auth()
        self.session_id: str | None = None
        self._req_id = 0
        self._initialized = False

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _post(self, payload: dict[str, Any], *, expect_response: bool = True) -> dict[str, Any] | None:
        headers = {
            "Authorization": f"Bearer {self.auth['access_token']}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id

        body_bytes = json.dumps(payload).encode("utf-8")
        try:
            status, resp_headers, raw = _http_request(
                MCP_URL, method="POST", headers=headers, data=body_bytes, timeout=90.0
            )
        except HttpError as exc:
            if exc.status == 401:
                self.auth = refresh_access_token(self.auth)
                headers["Authorization"] = f"Bearer {self.auth['access_token']}"
                status, resp_headers, raw = _http_request(
                    MCP_URL, method="POST", headers=headers, data=body_bytes, timeout=90.0
                )
            else:
                raise

        if resp_headers.get("mcp-session-id"):
            self.session_id = resp_headers["mcp-session-id"]

        if not expect_response or status in (202, 204) or not raw.strip():
            return None

        ctype = resp_headers.get("content-type", "").lower()
        if "text/event-stream" in ctype:
            msg = parse_sse_response(raw, payload["id"])
        else:
            msg = json.loads(raw.decode("utf-8"))

        if "error" in msg and msg["error"] is not None:
            err = msg["error"]
            raise SunoMcpError(f"MCP error {err.get('code')}: {err.get('message')}")
        return msg

    def initialize(self) -> None:
        if self._initialized:
            return
        self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "suno-mcp-cli", "version": __version__},
                },
            }
        )
        self._post(
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            expect_response=False,
        )
        self._initialized = True

    def list_tools(self) -> list[dict[str, Any]]:
        self.initialize()
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {}
            if cursor:
                params["cursor"] = cursor
            resp = self._post(
                {"jsonrpc": "2.0", "id": self._next_id(), "method": "tools/list", "params": params}
            )
            result = (resp or {}).get("result") or {}
            tools.extend(result.get("tools") or [])
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.initialize()
        resp = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
        )
        result = (resp or {}).get("result") or {}
        content = result.get("content") or []
        parsed: Any = result

        if isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict):
            if content[0].get("type") == "text":
                text = content[0].get("text", "")
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    parsed = text

        if result.get("isError"):
            detail = json.dumps(parsed, ensure_ascii=False) if not isinstance(parsed, str) else parsed
            raise SunoMcpError(f"Tool `{name}` returned error: {detail}")
        return parsed

    def close(self) -> None:
        if not self.session_id:
            return
        try:
            _http_request(
                MCP_URL,
                method="DELETE",
                headers={
                    "Authorization": f"Bearer {self.auth['access_token']}",
                    "Mcp-Session-Id": self.session_id,
                },
                timeout=5.0,
            )
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self) -> SunoMcpClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _start_callback_server(
    preferred_port: int,
) -> tuple[http.server.HTTPServer, int, dict[str, Any], threading.Event]:
    result: dict[str, Any] = {}
    done = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            result["code"] = qs.get("code", [None])[0]
            result["state"] = qs.get("state", [None])[0]
            result["error"] = qs.get("error", [None])[0]
            result["error_description"] = qs.get("error_description", [None])[0]

            if result["error"]:
                body = (
                    "<html><body><h2>Authorization failed</h2>"
                    f"<p>{html.escape(str(result['error']))}: "
                    f"{html.escape(str(result.get('error_description') or ''))}</p>"
                    "</body></html>"
                )
            else:
                body = (
                    "<html><body><h2>Suno MCP authorization successful</h2>"
                    "<p>You may close this tab and return to your terminal.</p>"
                    "</body></html>"
                )
            raw = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            done.set()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    try:
        server = http.server.HTTPServer(("127.0.0.1", preferred_port), Handler)
    except OSError:
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    return server, port, result, done


def cmd_login(args: argparse.Namespace) -> None:
    meta = discover_oauth()
    existing = load_auth() or {}
    server, port, cb_result, done = _start_callback_server(args.port)
    redirect_uri = f"http://127.0.0.1:{port}/callback"

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client_id = existing.get("client_id")
        client_secret = existing.get("client_secret")
        if args.force or not client_id or existing.get("redirect_uri") != redirect_uri:
            reg_endpoint = meta.get("registration_endpoint")
            if not reg_endpoint:
                raise SunoMcpError("Authorization server does not expose registration_endpoint")
            reg_resp = _http_json(
                reg_endpoint,
                method="POST",
                payload={
                    "client_name": "suno-mcp-cli",
                    "redirect_uris": [redirect_uri],
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                    "token_endpoint_auth_method": "none",
                },
                timeout=20.0,
            )
            client_id = reg_resp["client_id"]
            client_secret = reg_resp.get("client_secret")

        verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(24)
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": meta["resource"],
        }
        if meta["scopes"]:
            params["scope"] = " ".join(meta["scopes"])

        auth_url = f"{meta['authorization_endpoint']}?{urllib.parse.urlencode(params)}"
        print("Open this URL in your browser to authorize Suno MCP:", file=sys.stderr)
        print(auth_url, file=sys.stderr)
        if not args.no_browser:
            webbrowser.open(auth_url)

        if not done.wait(timeout=args.timeout):
            raise SunoMcpError(f"Timed out after {args.timeout}s waiting for OAuth callback")

        if cb_result.get("error"):
            raise SunoMcpError(
                f"OAuth error: {cb_result['error']} ({cb_result.get('error_description') or ''})"
            )
        if cb_result.get("state") != state:
            raise SunoMcpError("OAuth state mismatch")
        code = cb_result.get("code")
        if not code:
            raise SunoMcpError("Missing authorization code in callback")

        token_form: dict[str, str] = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": meta["resource"],
        }
        if client_secret:
            token_form["client_secret"] = client_secret

        _, _, raw = _http_request(
            meta["token_endpoint"],
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            data=urllib.parse.urlencode(token_form).encode("utf-8"),
            timeout=30.0,
        )
        tok = json.loads(raw.decode("utf-8"))
        expires_in = int(tok.get("expires_in", 3600))
        auth_data = {
            "access_token": tok["access_token"],
            "refresh_token": tok.get("refresh_token"),
            "token_type": tok.get("token_type", "Bearer"),
            "expires_at": time.time() + expires_in,
            "scope": tok.get("scope") or params.get("scope", ""),
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "token_endpoint": meta["token_endpoint"],
            "resource": meta["resource"],
        }
        save_auth(auth_data)
        print(json.dumps({"logged_in": True, "auth_file": str(AUTH_FILE), "expires_in": expires_in}, indent=2))
    finally:
        server.shutdown()
        server.server_close()


def cmd_logout(_: argparse.Namespace) -> None:
    removed = False
    if AUTH_FILE.exists():
        AUTH_FILE.unlink()
        removed = True
    print(json.dumps({"logged_out": True, "removed_auth_file": removed}, indent=2))


def cmd_status(_: argparse.Namespace) -> None:
    auth = load_auth()
    if not auth or not auth.get("access_token"):
        print(json.dumps({"logged_in": False, "auth_file": str(AUTH_FILE)}, indent=2))
        return
    expires_at = float(auth.get("expires_at") or 0)
    out: dict[str, Any] = {
        "logged_in": True,
        "auth_file": str(AUTH_FILE),
        "expires_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(expires_at)),
        "has_refresh_token": bool(auth.get("refresh_token")),
    }
    with SunoMcpClient() as client:
        out["me"] = client.call_tool("account-me")
        out["usage"] = client.call_tool("account-usage")
    print(json.dumps(out, indent=2, ensure_ascii=False))


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_tools(args: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        tools = client.list_tools()
    kw = (args.search or "").lower()
    for t in tools:
        name = t.get("name", "")
        desc = (t.get("description") or "").splitlines()[0]
        if kw and kw not in name.lower() and kw not in desc.lower():
            continue
        print(f"{name:28s} {desc}")


def cmd_schema(args: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        tools = client.list_tools()
    for t in tools:
        if t.get("name") == args.tool:
            _print_json(t)
            return
    raise SunoMcpError(f"Tool not found: {args.tool}")


def cmd_call(args: argparse.Namespace) -> None:
    payload: dict[str, Any] = {}
    if args.json_file:
        payload = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
    elif args.json is not None:
        raw = sys.stdin.read() if args.json == "-" else args.json
        payload = json.loads(raw)
    with SunoMcpClient() as client:
        _print_json(client.call_tool(args.tool, payload))


def _wait_clips(client: SunoMcpClient, clip_ids: list[str], until: str, timeout: int) -> Any:
    deadline = time.time() + timeout
    while True:
        payload: dict[str, Any] = {"until": until}
        if len(clip_ids) == 1:
            payload["id"] = clip_ids[0]
        else:
            payload["ids"] = clip_ids[:12]
        res = client.call_tool("audio-wait", payload)

        clips = res.get("clips") if isinstance(res, dict) and isinstance(res.get("clips"), list) else [res]
        pending = False
        for c in clips:
            if not isinstance(c, dict):
                continue
            st = str(c.get("status") or "").lower()
            if st in ("error", "failed"):
                continue
            if until == "complete" and st != "complete":
                pending = True
            elif until == "playable" and st not in ("streaming", "complete"):
                pending = True

        if not pending or time.time() >= deadline:
            return res
        time.sleep(2.0)


def _read_lyrics(args: argparse.Namespace) -> str | None:
    if getattr(args, "lyrics_file", None):
        return Path(args.lyrics_file).read_text(encoding="utf-8")
    return getattr(args, "lyrics", None)


def _build_controls(args: argparse.Namespace) -> dict[str, Any] | None:
    controls: dict[str, Any] = {}
    if args.variety is not None:
        controls["variety"] = args.variety
    if args.weirdness is not None:
        controls["weirdness"] = args.weirdness
    if args.style_influence is not None:
        controls["style_influence"] = args.style_influence
    if args.audio_influence is not None:
        controls["audio_influence"] = args.audio_influence
    return controls or None


def _extract_clip_ids(res: Any) -> list[str]:
    if not isinstance(res, dict):
        return []
    if isinstance(res.get("clip_ids"), list) and res["clip_ids"]:
        return [str(x) for x in res["clip_ids"]]
    if res.get("id"):
        return [str(res["id"])]
    return []


def cmd_create(args: argparse.Namespace) -> None:
    payload: dict[str, Any] = {
        "idempotency_key": args.idempotency_key or str(uuid.uuid4()),
    }
    lyrics = _read_lyrics(args)
    optional_fields = {
        "description": args.description,
        "lyrics": lyrics,
        "style": args.style,
        "negative_style": args.negative_style,
        "title": args.title,
        "model": args.model,
        "vocal_gender": args.vocal_gender,
        "voice_id": args.voice_id,
        "custom_model_id": args.custom_model_id,
        "workspace_id": args.workspace_id,
        "duration": args.duration,
        "reference_audio_ids": args.reference_ids,
    }
    for k, v in optional_fields.items():
        if v is not None:
            payload[k] = v
    if args.instrumental:
        payload["instrumental"] = True
    if args.max_mode:
        payload["max_mode"] = True
    controls = _build_controls(args)
    if controls is not None:
        payload["controls"] = controls

    with SunoMcpClient() as client:
        res = client.call_tool("audio-create", payload)
        if args.wait:
            ids = _extract_clip_ids(res)
            if ids:
                res = {"create": res, "wait": _wait_clips(client, ids, args.wait, args.timeout)}
        _print_json(res)


def cmd_cover(args: argparse.Namespace) -> None:
    payload: dict[str, Any] = {
        "id": args.clip_id,
        "idempotency_key": args.idempotency_key or str(uuid.uuid4()),
    }
    lyrics = _read_lyrics(args)
    optional_fields = {
        "lyrics": lyrics,
        "style": args.style,
        "negative_style": args.negative_style,
        "title": args.title,
        "model": args.model,
        "voice_id": args.voice_id,
        "custom_model_id": args.custom_model_id,
        "workspace_id": args.workspace_id,
        "duration": args.duration,
    }
    for k, v in optional_fields.items():
        if v is not None:
            payload[k] = v
    if args.max_mode:
        payload["max_mode"] = True
    controls = _build_controls(args)
    if controls is not None:
        payload["controls"] = controls

    with SunoMcpClient() as client:
        res = client.call_tool("audio-covers-create", payload)
        if args.wait:
            ids = _extract_clip_ids(res)
            if ids:
                res = {"cover": res, "wait": _wait_clips(client, ids, args.wait, args.timeout)}
        _print_json(res)


def cmd_wait(args: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        _print_json(_wait_clips(client, args.clip_ids, args.until, args.timeout))


def cmd_usage(_: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        _print_json(client.call_tool("account-usage"))


def cmd_me(_: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        _print_json(client.call_tool("account-me"))


def cmd_voices(_: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        _print_json(client.call_tool("voices-list"))


def cmd_get(args: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        _print_json(client.call_tool("audio-retrieve", {"id": args.clip_id}))


def cmd_library(args: argparse.Namespace) -> None:
    with SunoMcpClient() as client:
        if args.search:
            payload: dict[str, Any] = {"query": args.search}
            if args.limit is not None:
                payload["limit"] = args.limit
            _print_json(client.call_tool("library-search", payload))
        else:
            payload = {}
            if args.limit is not None:
                payload["limit"] = args.limit
            _print_json(client.call_tool("library-list", payload))


def _add_shared_gen_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--lyrics", help="Custom lyrics text")
    p.add_argument("--lyrics-file", help="Read custom lyrics from UTF-8 file")
    p.add_argument("--style", help="Style / genre tags")
    p.add_argument("--negative-style", help="Styles to steer away from")
    p.add_argument("--title", help="Song title")
    p.add_argument("--model", help="Generation model label")
    p.add_argument("--voice-id", help="Voice ID")
    p.add_argument("--custom-model-id", help="Custom model ID")
    p.add_argument("--workspace-id", help="Workspace ID")
    p.add_argument("--duration", type=int, help="Target duration in seconds (15-360)")
    p.add_argument("--variety", type=int, choices=range(0, 5), help="Variety slider (0-4)")
    p.add_argument("--weirdness", type=float, help="Weirdness slider (0.0-1.0)")
    p.add_argument("--style-influence", type=float, help="Style influence slider (0.0-1.0)")
    p.add_argument("--audio-influence", type=float, help="Audio influence slider (0.0-1.0)")
    p.add_argument("--max-mode", action="store_true", help="Enable Max Mode")
    p.add_argument("--idempotency-key", help="Explicit idempotency key (default: random UUID)")
    p.add_argument(
        "--wait",
        nargs="?",
        const="complete",
        choices=["playable", "complete"],
        help="Wait until clips settle (default when flag present: complete)",
    )
    p.add_argument("--timeout", type=int, default=300, help="Wait timeout in seconds (default: 300)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="suno-mcp", description=__doc__)
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_login = sub.add_parser("login", help="Authenticate with Suno MCP via OAuth 2.1 PKCE")
    p_login.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    p_login.add_argument("--port", type=int, default=DEFAULT_PORT, help="Local callback port")
    p_login.add_argument("--timeout", type=int, default=300, help="OAuth callback timeout in seconds")
    p_login.add_argument("--force", action="store_true", help="Force new OAuth client registration")
    p_login.set_defaults(func=cmd_login)

    p_logout = sub.add_parser("logout", help="Remove local OAuth credentials")
    p_logout.set_defaults(func=cmd_logout)

    p_status = sub.add_parser("status", help="Show local auth status and account info")
    p_status.set_defaults(func=cmd_status)

    p_tools = sub.add_parser("tools", help="List available Suno MCP tools")
    p_tools.add_argument("--search", help="Filter tools by keyword")
    p_tools.set_defaults(func=cmd_tools)

    p_schema = sub.add_parser("schema", help="Print JSON schema for a Suno MCP tool")
    p_schema.add_argument("tool", help="Tool name (e.g. audio-create)")
    p_schema.set_defaults(func=cmd_schema)

    p_call = sub.add_parser("call", help="Invoke any Suno MCP tool by name")
    p_call.add_argument("tool", help="Tool name")
    p_call.add_argument("--json", help="JSON arguments string (or '-' for stdin)")
    p_call.add_argument("--json-file", help="Path to JSON arguments file")
    p_call.set_defaults(func=cmd_call)

    p_usage = sub.add_parser("usage", help="Get account plan & credit usage")
    p_usage.set_defaults(func=cmd_usage)

    p_me = sub.add_parser("me", help="Get account profile")
    p_me.set_defaults(func=cmd_me)

    p_voices = sub.add_parser("voices", help="List available voices")
    p_voices.set_defaults(func=cmd_voices)

    p_get = sub.add_parser("get", help="Retrieve a single audio clip by ID")
    p_get.add_argument("clip_id", help="Audio clip ID")
    p_get.set_defaults(func=cmd_get)

    p_lib = sub.add_parser("library", help="List or search your Suno library")
    p_lib.add_argument("--search", help="Search query")
    p_lib.add_argument("--limit", type=int, help="Max items")
    p_lib.set_defaults(func=cmd_library)

    p_wait = sub.add_parser("wait", help="Wait for audio clip(s) to finish")
    p_wait.add_argument("clip_ids", nargs="+", help="One or more clip IDs (max 12)")
    p_wait.add_argument("--until", default="complete", choices=["playable", "complete"])
    p_wait.add_argument("--timeout", type=int, default=300, help="Timeout in seconds (default: 300)")
    p_wait.set_defaults(func=cmd_wait)

    p_create = sub.add_parser("create", help="Generate a new song (audio-create)")
    p_create.add_argument("--description", help="Simple-mode natural language description")
    p_create.add_argument("--instrumental", action="store_true", help="Generate instrumental only")
    p_create.add_argument("--vocal-gender", choices=["male", "female"], help="Force vocal gender")
    p_create.add_argument("--reference-ids", nargs="+", help="Up to 10 reference audio clip IDs")
    _add_shared_gen_flags(p_create)
    p_create.set_defaults(func=cmd_create)

    p_cover = sub.add_parser("cover", help="Create a cover/remix of an existing clip (audio-covers-create)")
    p_cover.add_argument("clip_id", help="Source audio clip ID")
    _add_shared_gen_flags(p_cover)
    p_cover.set_defaults(func=cmd_cover)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except SunoMcpError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
