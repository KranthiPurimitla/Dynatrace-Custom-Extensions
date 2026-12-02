# Security and configuration handling

Keep API tokens, passwords, private signing keys, activation files and customer exports outside this repository. Use the credential/configuration mechanism supported by each extension and grant only the permissions required by that vendor API.

Examples must use placeholders and synthetic data. Before sharing logs, dashboards or API responses, remove credentials, authorization headers, tenant identifiers, device addresses and customer information. Certificate verification should remain enabled; provision trusted internal CAs instead of bypassing TLS checks.

## Reporting a concern

Do not put secrets or customer details in a public issue or pull request. Contact the repository owner privately through the contact information on their profile. Describe the affected file and behavior without including a working credential.

## If credentials were committed

Replace or revoke the affected credentials first. Removing a file in a new commit does not erase previous commits, clones or downloaded archives. Coordinate any history rewrite and cleanup of other copies with the repository owner; a normal source change does not perform those steps. See [GitHub's sensitive-data removal guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

## Automated checks and their limits

`python tools/check_repository.py` checks tracked Python/JSON syntax, common local configuration and build-artifact paths, private-key material and a small set of recognizable token formats. It reports file paths and categories only. It is an additional guard, not a complete secret scanner or a review of Git history, dependencies, images, ownership or production access controls.
