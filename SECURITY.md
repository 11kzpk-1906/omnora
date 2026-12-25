# Security Policy

## Supported versions

During the initial pre-alpha stage, security fixes are developed against the latest code on the `main` branch. There are no stable releases yet.

## Reporting a vulnerability

Please do not publish exploitable vulnerability details in a public issue.

Use GitHub's private vulnerability reporting feature for this repository, if available. Include:
- A description of the affected component.
- Steps to reproduce in an authorized test environment.
- Potential impact.
- Any suggested mitigation.

Please allow maintainers reasonable time to investigate and prepare a fix before public disclosure.

## Security principles

- Local data remains local unless a user explicitly enables an integration.
- Secrets must never be committed to the repository.
- Destructive or externally visible actions require clear user intent.
- Security findings should include evidence and avoid overstating severity.
