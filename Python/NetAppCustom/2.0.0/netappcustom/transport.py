"""Verified HTTPS transport shared by all NetApp collectors."""

from urllib.parse import urlsplit

import requests


def get_json_response(
    base_url: str, path: str, headers: dict, ca_bundle: str | None = None
) -> requests.Response:
    """Send a request without allowing credentials to leave the configured origin."""
    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise ValueError("NetApp URL must be an HTTPS origin without credentials, path, query or fragment.")
    # Accessing port also rejects invalid or out-of-range port numbers before I/O.
    _ = parsed.port
    if ca_bundle is not None and not isinstance(ca_bundle, str):
        raise ValueError("CA bundle must be a local PEM file path or an empty string.")
    verify = ca_bundle.strip() if ca_bundle else True
    return requests.get(
        f"{base_url.rstrip('/')}{path}",
        headers=headers,
        verify=verify or True,
        timeout=30,
        allow_redirects=False,
    )
