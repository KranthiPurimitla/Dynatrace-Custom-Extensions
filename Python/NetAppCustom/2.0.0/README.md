# NetApp ONTAP custom extension

Collects CIFS session counts and volume capacity from the NetApp REST API and reports them to Dynatrace Extensions 2.0. The source directory is retained for compatibility; `extension/extension.yaml` declares the package version.

## What it collects

| Metric | Meaning | Dimensions |
| --- | --- | --- |
| `netapp.cifs.sessions` | Sessions per SVM | cluster, svm |
| `netapp.cifs.total_sessions` | Sessions in the returned response | cluster |
| `netapp.volume.space.used` | Used bytes | cluster, svm, volume |
| `netapp.volume.space.available` | Available bytes | cluster, svm, volume |
| `netapp.volume.space_used_percent` | Used / size × 100 | cluster, svm, volume |

The manifest also declares `netapp.volume.state`, but the current collector does not emit it. Collection currently uses one response per API; paginated responses are not followed, so counts can be incomplete on larger systems.

```mermaid
flowchart LR
  ONTAP[NetApp HTTPS REST API] -->|Verified TLS| Collector[Python extension]
  Collector -->|Session and volume metrics| Dynatrace[Dynatrace]
```

## Configuration and TLS migration

Version 2.0.1 verifies server certificates and hostnames for **every** request. Existing installations that relied on untrusted or self-signed certificates must configure trust before upgrading. There is no switch to disable verification.

- `url`: HTTPS origin, such as `https://storage.example:443`. Use the hostname on the server certificate. Do not include credentials, API paths, query strings or fragments.
- `username` and `password`: a NetApp account authorized to read cluster, CIFS session and volume information. Store the password in the secret field in the monitoring configuration.
- `ca_bundle` (optional): path to a PEM file containing the trusted internal CA chain. Provision it at the same absolute path on every ActiveGate or local host that may run this extension. The extension service account must be able to read it. Keep private keys out of this file.

Leave `ca_bundle` empty to use the [Requests default trust configuration](https://requests.readthedocs.io/en/stable/user/advanced/#ssl-cert-verification), including `REQUESTS_CA_BUNDLE` when configured in the extension process environment. A configured endpoint bundle takes precedence. Missing files, an untrusted CA, an expired certificate or a hostname mismatch fail that endpoint; the collector never falls back to insecure TLS.

HTTP redirects are not followed. Configure the final HTTPS origin directly. Endpoint failures are identified by their position in the monitoring configuration, without logging hostnames, credentials, raw response bodies or exception messages.

## Development and validation

From this directory:

```sh
python -m venv .venv
# Activate the environment using the command for your shell.
python -m pip install -e . pytest ruff build
python -m pytest -q
python -m ruff check --select E9,F63,F7,F82 netappcustom tests
python -m build --wheel
```

The manifest currently requires Python 3.14 or later and Dynatrace 1.333 or later. GitHub Actions runs offline regression tests and wheel builds on Python 3.14 and 3.15. Tests mock HTTP calls and exercise TLS options, HTTPS validation, failure handling, confidentiality, endpoint isolation and metric preservation; they do not contact a live NetApp or Dynatrace environment.

## Build and deploy

1. Install the SDK CLI with `python -m pip install '.[dev]'`.
2. Run `dt-sdk build .` using your organization's extension signing setup.
3. Validate the signed package in a non-production Dynatrace environment, including a trusted server, an untrusted certificate and an internal CA bundle.
4. Upload and activate the reviewed package through your normal release process.

CI builds a Python wheel for packaging checks. It does not sign, upload or activate extensions. Do not commit activation files, credentials, certificate private keys or client-specific API responses.
