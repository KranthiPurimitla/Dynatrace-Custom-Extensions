# Dynatrace Custom Extensions

Python integrations that collect vendor API data and report metrics and topology through Dynatrace Extensions 2.0. Each extension lives in its own versioned directory with its implementation, activation schema and extension definition.

## Extension catalog

| Extension | Source and setup | Collection scope |
| --- | --- | --- |
| VeloCloud SD-WAN | [4.0.0](Python/VeloCloud/4.0.0/) | Edge, link and health metrics; asynchronous collection and request pacing |
| Genesys Cloud | [0.0.3](Python/GenesysCloud/0.0.3/) | Conversation and platform health metrics; OAuth and paginated API collection |
| Pure Storage (Pure1) | [1.0.0](Python/PureExtension/1.0.0/) | Per-volume capacity and utilization metrics from the Pure1 REST API |
| NetApp Custom | [2.0.0](Python/NetAppCustom/2.0.0/) | Cluster, CIFS session and volume metrics |
| Devin AI ACU | [2.0.2](Python/DevinAI/2.0.2/) | ACU consumption, usage and topology metrics from the Devin enterprise API |

## How collection fits together

```mermaid
flowchart LR
    A[Vendor API] --> B[Python API client]
    C[Runtime configuration and credentials] --> B
    B --> D[Extension collection lifecycle]
    D --> E[Dynatrace metrics and topology]
    F[Extension YAML and activation schema] --> D
```

The exact authentication, scheduling and failure handling differ by integration. Use its README and activation schema as the configuration reference. Metric declarations, units and topology rules are in each `extension/extension.yaml` file.

## Getting started

1. Select an integration from the catalog and read its README, `setup.py` and `extension/extension.yaml`.
2. Use an isolated Python environment compatible with that extension's declared runtime. This repository contains multiple runtime requirements; a single Python version is not a deployment guarantee for every integration.
3. Install the extension's development dependencies using its documented procedure. Keep credentials, activation files, signing material and vendor data outside Git.
4. Run relevant tests and syntax/configuration checks before building. Validate collection against a non-production target before signing or deploying an extension.

Build and sign packages using the [Dynatrace extension signing workflow](https://docs.dynatrace.com/docs/ingest-from/extensions/develop-your-extensions/sign-extensions). Deployment requires the appropriate trust configuration and environment permissions; CI in this repository does not publish to a Dynatrace environment.

## Local source checks

From the repository root, with Python 3.14:

```sh
python -m unittest discover -s tools -p 'test_*.py'
python tools/check_repository.py
```

These offline checks validate tracked Python/JSON syntax and reject common local configuration, generated archives and recognizable credential material. They do not execute the collectors or validate vendor API compatibility. See [SECURITY.md](SECURITY.md) for coverage and limits. Extension-specific tests should run separately when changing a collector.

## Contributing changes

- Keep changes focused on an integration or a shared repository concern and submit a pull request.
- Preserve metric keys, dimensions and activation compatibility unless the change explicitly documents a migration.
- Use mocked API responses and synthetic fixtures for regression tests. Avoid live credentials in CI.
- Document behavior changes, runtime requirements and any validation that still needs an ActiveGate or vendor environment.
- Review version numbers and release notes before building a new signed release from an existing version directory.
