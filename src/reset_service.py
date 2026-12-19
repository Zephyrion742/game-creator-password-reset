from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Protocol
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc/v1"
RESET_CAPABILITY = "auth.password.reset_request"
EMAIL_CAPABILITY = "email.send"


class Transport(Protocol):
    def __call__(self, request: Request) -> tuple[int, dict[str, str], bytes]: ...


class InfraiError(Exception):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(str(detail))
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class ForgotPasswordRequest:
    email: str


@dataclass(frozen=True)
class GeneratedAsset:
    asset_id: str
    creator_id: str
    media_type: str
    title: str


@dataclass(frozen=True)
class LiveEvent:
    event_id: str
    title: str
    asset_ids: tuple[str, ...]
    starts_at: str


@dataclass
class ModerationItem:
    asset_id: str
    reason: str
    state: str = "pending"


class InfraiClient:
    def __init__(self, key: str, base_url: str = BASE_URL, transport: Transport | None = None) -> None:
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.transport = transport or self._send

    def _send(self, request: Request) -> tuple[int, dict[str, str], bytes]:
        with urlopen(request, timeout=15) as response:
            return response.status, dict(response.headers), response.read()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(3):
            try:
                status, headers, raw = self.transport(request)
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(0.25 * (2**attempt))
                continue
            envelope = json.loads(raw.decode("utf-8"))
            if status == 429:
                if attempt == 2:
                    raise InfraiError("RATE_LIMITED", envelope, status)
                delay = float(headers.get("Retry-After", 0.25 * (2**attempt)))
                time.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status >= 500:
                if attempt == 2:
                    raise InfraiError("UPSTREAM_ERROR", envelope, status)
                time.sleep(0.25 * (2**attempt))
                continue
            return envelope
        raise InfraiError("REQUEST_REJECTED", {}, 500)

    def reset_request(self, email: str) -> dict[str, Any]:
        return self._post("/auth/password/reset_request", {"email": email})

    def send_reset_email(self, email: str, reset_url: str) -> dict[str, Any]:
        return self._post("/email/send", {
            "to": email,
            "subject": "Reset your game password",
            "body": f"Open this link to choose a new password: {reset_url}",
        })


class ResetService:
    def __init__(self, client: InfraiClient) -> None:
        self.client = client

    def forgot_password(self, request: ForgotPasswordRequest) -> dict[str, str]:
        if "@" not in request.email or not request.email.strip():
            raise ValueError("email must contain @")
        result = self.client.reset_request(request.email)
        if not (result.get("data") or {}).get("sent"):
            raise InfraiError("RESET_REQUEST_NOT_SENT", result, 502)
        return {"status": "reset_link_sent"}


def build_service() -> ResetService:
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise RuntimeError("INFRAI_API_KEY is required")
    return ResetService(InfraiClient(key))


class ForgotPasswordHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        if self.path != "/forgot-password":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length))
            response = build_service().forgot_password(ForgotPasswordRequest(body["email"]))
            self._json(200, response)
        except (ValueError, KeyError, json.JSONDecodeError) as error:
            self._json(400, {"error": str(error)})
        except InfraiError as error:
            self._json(min(max(error.status, 400), 499), {"error": error.code})

    def _json(self, status: int, body: dict[str, str]) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main() -> None:
    print("Listening on http://127.0.0.1:8080")
    HTTPServer(("127.0.0.1", 8080), ForgotPasswordHandler).serve_forever()


if __name__ == "__main__":
    main()
