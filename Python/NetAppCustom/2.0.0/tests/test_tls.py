"""Offline regression tests; no NetApp or Dynatrace credentials are used."""

import json
import logging
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import requests

from netappcustom.__main__ import ExtensionImpl
from netappcustom.transport import get_json_response


@pytest.fixture
def collector():
    # Exercise real collector methods without starting the SDK runtime.
    instance = object.__new__(ExtensionImpl)
    instance._callbacks_executor = Mock()
    instance._internal_executor = Mock()
    instance.logger = logging.getLogger("netapp-test")
    instance.report_metric = Mock()
    return instance


@pytest.fixture
def get(monkeypatch):
    request = Mock(return_value=Mock(status_code=200))
    monkeypatch.setattr("netappcustom.transport.requests.get", request)
    return request


@pytest.mark.parametrize("method", ["get_cluster_name", "get_cifs_sessions", "get_volumes"])
@pytest.mark.parametrize(
    "ca_bundle, expected", [(None, True), ("", True), ("  ", True), ("/trust/ca.pem", "/trust/ca.pem")]
)
def test_every_collector_verifies_tls(collector, get, method, ca_bundle, expected):
    get.return_value.json.return_value = {"name": "cluster", "records": []}
    getattr(collector, method)("https://storage.example", {"Authorization": "Basic test-only"}, ca_bundle)
    assert get.call_args.kwargs["verify"] == expected
    assert get.call_args.kwargs["timeout"] == 30
    assert get.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize(
    "url",
    [
        "http://storage.example",
        "storage.example",
        "https://",
        "https://user:password@storage.example",
        "https://storage.example?token=test",
        "https://storage.example#fragment",
        "https://storage.example/api",
        "https://storage.example:invalid",
        "https://storage.example:99999",
    ],
)
def test_insecure_or_ambiguous_origin_is_rejected_before_io(get, url):
    with pytest.raises(ValueError):
        get_json_response(url, "/api/cluster", {})
    get.assert_not_called()


@pytest.mark.parametrize("value", [False, True, 0, 1, []])
def test_ca_bundle_cannot_disable_verification(get, value):
    with pytest.raises(ValueError):
        get_json_response("https://storage.example", "/api/cluster", {}, value)
    get.assert_not_called()


@pytest.mark.parametrize("failure", [requests.exceptions.SSLError, OSError])
def test_certificate_failure_is_not_retried_insecurely(get, failure):
    get.side_effect = failure("test-only confidential detail")
    with pytest.raises(failure):
        get_json_response("https://storage.example", "/api/cluster", {}, "/missing/ca.pem")
    get.assert_called_once()
    assert get.call_args.kwargs["verify"] == "/missing/ca.pem"


@pytest.mark.parametrize("method", ["get_cifs_sessions", "get_volumes"])
def test_http_error_omits_response_body(collector, get, method):
    get.return_value.status_code = 403
    get.return_value.text = "test-only confidential detail"
    with pytest.raises(RuntimeError, match="HTTP 403") as error:
        getattr(collector, method)("https://storage.example", {})
    assert "confidential" not in str(error.value)


def test_cluster_error_keeps_fallback_without_logging_body(collector, get, caplog):
    get.return_value.status_code = 503
    get.return_value.text = "test-only confidential detail"
    assert collector.get_cluster_name("https://storage.example", {}) == "unknown"
    assert "503" in caplog.text
    assert "confidential" not in caplog.text


def test_query_uses_each_endpoint_ca_and_preserves_metrics(collector, get):
    collector.activation_config = {
        "endpoints": [
            {
                "url": "https://storage.example/",
                "username": "test-user",
                "password": "test-password",
                "ca_bundle": "/trust/ca.pem",
            },
            {"url": "https://second.example", "username": "test-user", "password": "test-password"},
        ]
    }
    cluster = Mock(status_code=200)
    cluster.json.return_value = {"name": "cluster"}
    sessions = Mock(status_code=200)
    sessions.json.return_value = {"records": [{"svm": {"name": "svm"}}, {"svm": {"name": "svm"}}]}
    volumes = Mock(status_code=200)
    volumes.json.return_value = {
        "records": [
            {"name": "volume", "svm": {"name": "svm"}, "space": {"used": 25, "size": 100, "available": 75}}
        ]
    }
    get.side_effect = [cluster, sessions, volumes, cluster, sessions, volumes]
    collector.query()
    assert [item.kwargs["verify"] for item in get.call_args_list] == ["/trust/ca.pem"] * 3 + [True] * 3
    assert collector.report_metric.call_count == 10
    assert (
        call("netapp.cifs.sessions", 2, dimensions={"cluster": "cluster", "svm": "svm"})
        in collector.report_metric.call_args_list
    )
    assert (
        call(
            "netapp.volume.space_used_percent",
            25.0,
            dimensions={"cluster": "cluster", "svm": "svm", "volume": "volume"},
        )
        in collector.report_metric.call_args_list
    )


@pytest.mark.parametrize("failure", [requests.exceptions.SSLError, requests.exceptions.Timeout])
def test_query_redacts_failure_and_continues_next_endpoint(collector, get, caplog, failure):
    collector.activation_config = {
        "endpoints": [
            {"url": "https://private-host.example", "username": "test-user", "password": "test-password"},
            {"url": "https://second.example", "username": "test-user", "password": "test-password"},
        ]
    }
    healthy = Mock(status_code=200)
    healthy.json.return_value = {"name": "cluster", "records": []}
    get.side_effect = [failure("private-host.example test-password"), healthy, healthy, healthy]
    collector.query()
    assert get.call_count == 4
    assert collector.report_metric.call_count == 1
    assert "endpoint 1" in caplog.text
    assert "private-host" not in caplog.text
    assert "test-password" not in caplog.text


def test_activation_schema_exposes_optional_ca_path():
    schema = json.loads((Path(__file__).parents[1] / "extension/activationSchema.json").read_text())
    field = schema["types"]["dynatrace.datasource.python:netappcustom-endpoint"]["properties"]["ca_bundle"]
    assert field["type"] == "text"
    assert field["nullable"] is True
    assert field["default"] == ""
