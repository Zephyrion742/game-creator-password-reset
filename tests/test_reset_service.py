import json

from src.reset_service import ForgotPasswordRequest, InfraiClient, ResetService


def test_forgot_password_requests_reset_message() -> None:
    calls: list[tuple[str, dict]] = []

    def transport(request):
        payload = json.loads(request.data.decode("utf-8"))
        calls.append((request.full_url, payload))
        return 200, {}, b'{"ok":true,"data":{"sent":true},"error":null,"metadata":{}}'

    service = ResetService(InfraiClient("test-key", "https://api.infrai.cc/v1", transport))
    result = service.forgot_password(ForgotPasswordRequest("creator@example.com"))

    assert result == {"status": "reset_link_sent"}
    assert calls[0][1]["email"] == "creator@example.com"
    assert len(calls) == 1
    assert calls[0][0] == "https://api.infrai.cc/v1/auth/password/reset_request"
