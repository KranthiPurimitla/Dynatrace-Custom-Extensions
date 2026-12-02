"""Offline regression tests: every HTTP request and sleep is mocked."""

import json
import traceback
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import Mock, call

import pytest
import requests

from genesyscloud import genesys_client as module
from genesyscloud import genesys_constants as constants
from genesyscloud.genesys_client import GenesysApiError, GenesysAuthError, GenesysClient, retry_after_seconds

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PATH = "/api/v2/example"


def response(status=200, payload=None, retry_after=None):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(payload if payload is not None else {"ok": True}).encode()
    if retry_after is not None:
        result.headers["Retry-After"] = retry_after
    return result


@pytest.fixture
def client(monkeypatch):
    session = Mock(spec=requests.Session)
    monkeypatch.setattr(module.requests, "Session", lambda: session)
    monkeypatch.setattr(module.time, "sleep", Mock())
    monkeypatch.setattr(module.time, "time", lambda: NOW.timestamp())
    result = GenesysClient("us-east-1", "example-client", "example-secret")
    result._token = "example-token"
    result._token_expiry_epoch = NOW.timestamp() + 3600
    return result


@pytest.mark.parametrize("value,expected", [("0", 0), ("12", 12), (" 2.5 ", 2.5)])
def test_numeric_delays(value, expected):
    assert retry_after_seconds(value, now=NOW) == expected


@pytest.mark.parametrize("value", [None, "", " ", "invalid", "-1", "NaN", "inf", "-inf", "1e999",
                                  "Wed, 99 Jan 2026 00:00:00 GMT"])
def test_invalid_delays_use_safe_fallback(value):
    assert retry_after_seconds(value, now=NOW) == constants.BACKOFF_BASE_SECONDS


@pytest.mark.parametrize("offset,expected", [(25, 25), (0, 0), (-25, 0)])
def test_http_dates(offset, expected):
    value = format_datetime(NOW + timedelta(seconds=offset), usegmt=True)
    assert retry_after_seconds(value, now=NOW) == expected


def test_obsolete_http_date_without_timezone_is_utc():
    assert retry_after_seconds("Thu Jan  1 00:00:25 2026", now=NOW) == 25


@pytest.mark.parametrize("header,expected", [("7", 7), ("broken", constants.BACKOFF_BASE_SECONDS),
                                           (None, constants.BACKOFF_BASE_SECONDS)])
def test_429_retries_and_records_telemetry(client, header, expected):
    client._session.request.side_effect = [response(429, retry_after=header), response()]
    assert client.request("GET", PATH) == {"ok": True}
    module.time.sleep.assert_called_once_with(expected)
    assert client.telemetry.drain()["rate_limited"] == 1


def test_http_date_header_is_used_by_request(client, monkeypatch):
    clock = Mock()
    clock.now.return_value = NOW
    monkeypatch.setattr(module, "datetime", clock)
    header = format_datetime(NOW + timedelta(seconds=12), usegmt=True)
    client._session.request.side_effect = [response(429, retry_after=header), response()]
    client.request("GET", PATH)
    module.time.sleep.assert_called_once_with(12)


@pytest.mark.parametrize("header", ["61", "999999999", format_datetime(NOW + timedelta(days=1), usegmt=True)])
def test_long_retry_after_stops_without_retrying_early(client, monkeypatch, header):
    clock = Mock()
    clock.now.return_value = NOW
    monkeypatch.setattr(module, "datetime", clock)
    client._session.request.return_value = response(429, retry_after=header)
    with pytest.raises(GenesysApiError, match="retry wait limit"):
        client.request("GET", PATH)
    assert client._session.request.call_count == 1
    module.time.sleep.assert_not_called()


def test_429_exhaustion_does_not_sleep_after_final_attempt(client):
    client._session.request.return_value = response(429, retry_after="broken")
    with pytest.raises(GenesysApiError, match="rate limited after retries"):
        client.request("GET", PATH)
    assert client._session.request.call_count == constants.MAX_RETRIES + 1
    assert module.time.sleep.call_count == constants.MAX_RETRIES
    assert client.telemetry.drain()["rate_limited"] == constants.MAX_RETRIES + 1


def test_server_errors_use_backoff_then_succeed(client):
    client._session.request.side_effect = [response(503), response(500), response()]
    client.request("GET", PATH)
    assert module.time.sleep.call_args_list == [call(1.5), call(2.25)]
    assert client.telemetry.drain()["errors"] == 2


def test_mixed_failures_cannot_exceed_total_attempt_budget(client):
    client._session.request.side_effect = [response(503)] * constants.MAX_RETRIES + [
        requests.ConnectionError("example transport error"), response()
    ]
    with pytest.raises(GenesysApiError):
        client.request("GET", PATH)
    assert client._session.request.call_count == constants.MAX_RETRIES + 1
    assert module.time.sleep.call_count == constants.MAX_RETRIES


def test_connection_errors_retry_only_once(client):
    client._session.request.side_effect = requests.ConnectionError("unavailable")
    with pytest.raises(GenesysApiError):
        client.request("GET", PATH)
    assert client._session.request.call_count == 2
    module.time.sleep.assert_called_once_with(1)


def test_401_refreshes_token(client):
    client._session.request.side_effect = [response(401), response()]
    client._session.post.return_value = response(payload={"access_token": "new-token", "expires_in": 3600})
    client.request("GET", PATH)
    client._session.post.assert_called_once()
    assert client._session.request.call_args.kwargs["headers"]["Authorization"] == "Bearer new-token"


def test_repeated_401_is_bounded(client):
    client._session.request.return_value = response(401)
    client._session.post.return_value = response(payload={"access_token": "new-token", "expires_in": 3600})
    with pytest.raises(GenesysApiError, match="repeated 401"):
        client.request("GET", PATH)
    assert client._session.request.call_count == constants.MAX_RETRIES + 1
    module.time.sleep.assert_not_called()


def test_expired_token_refreshes_before_request(client):
    client._token_expiry_epoch = NOW.timestamp()
    client._session.post.return_value = response(payload={"access_token": "new-token", "expires_in": 3600})
    client._session.request.return_value = response()
    client.request("GET", PATH)
    client._session.post.assert_called_once()
    assert client._token == "new-token"


def test_api_errors_do_not_expose_response_body(client):
    client._session.request.return_value = response(403, {"detail": "sensitive-marker"})
    with pytest.raises(GenesysApiError) as error:
        client.request("GET", PATH)
    assert "sensitive-marker" not in str(error.value)
    assert client._session.request.call_count == 1


def test_auth_errors_do_not_expose_response_body(client):
    client._token = None
    client._session.post.return_value = response(400, {"detail": "sensitive-marker"})
    with pytest.raises(GenesysAuthError) as error:
        client.request("GET", PATH)
    assert "sensitive-marker" not in str(error.value)
    client._session.request.assert_not_called()


@pytest.mark.parametrize("exception", [requests.ConnectionError("sensitive-marker"),
                                      requests.Timeout("sensitive-marker"),
                                      requests.ConnectionError("failed to resolve sensitive-marker")])
def test_transport_errors_do_not_expose_details_in_logs_or_tracebacks(client, caplog, exception):
    client._session.request.side_effect = exception
    with pytest.raises(GenesysApiError) as error:
        client.request("GET", PATH)
    assert "sensitive-marker" not in "".join(traceback.format_exception(error.value))
    assert "sensitive-marker" not in caplog.text


def test_auth_transport_errors_do_not_expose_details(client):
    client._token = None
    client._session.post.side_effect = requests.ConnectionError("sensitive-marker")
    with pytest.raises(GenesysAuthError) as error:
        client.request("GET", PATH)
    assert "sensitive-marker" not in "".join(traceback.format_exception(error.value))


def test_empty_response_and_request_arguments_preserved(client):
    empty = response(204)
    empty._content = b""
    client._session.request.return_value = empty
    assert client.request("POST", PATH, json_body={"query": 1}, params={"pageNumber": 1}) == {}
    args = client._session.request.call_args
    assert args.args == ("POST", "https://api.mypurecloud.com" + PATH)
    assert args.kwargs["json"] == {"query": 1}
    assert args.kwargs["params"] == {"pageNumber": 1}
    assert args.kwargs["timeout"] == constants.DEFAULT_TIMEOUT_SECONDS
