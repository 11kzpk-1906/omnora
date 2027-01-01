# Security & Privacy

Security and privacy are core design constraints for OMNORA. The project is early-stage; these notes describe current design intentions and implemented safeguards, not a certification or guarantee that every threat is eliminated.

## Local-first operation

- Core CLI workflows run locally.
- No mandatory user account or cloud service is required.
- Project analysis uses explicit paths supplied by the user.
- No mandatory telemetry is intended.
- Optional components must remain opt-in and clearly documented.

## Read-only analysis

Analysis commands are designed not to modify source projects. OMNORA does not import or execute analyzed project modules for static analysis, test discovery, or dependency graph construction.

Commands that write OMNORA's own data (such as initialization, snapshots, or project registration) are explicit.

## Bounded input processing

The project uses limits on file sizes, file counts, aggregate scan bytes, and report sizes. Parsers for external reports are size-bounded and reject dangerous XML DTD/entity declarations.

Limits reduce exposure to unexpectedly large or malformed input; they do not make arbitrary files inherently safe.

## Project registration

Registration stores metadata such as a display name, canonical directory path, and creation timestamp. It does not scan, import, execute, modify, or upload project files. Unregistering removes OMNORA's registration record, not the project directory.

Registration paths are validated to reject parent-directory segments before filesystem operations.

## Local store maintenance

Integrity checks, backups, restores, retention pruning, and exports are explicit local operations. Backup and export destinations must be explicit file paths that differ from the live database. Backups are written to a temporary file, verified with SQLite integrity and foreign-key checks, and only then moved into place. Restores validate the source backup before replacement, migrate older schemas, and preserve the existing store in a timestamped pre-restore copy by default. Pruning previews matching history unless `--apply` is passed; keep rules trim snapshots or activity to configured newest counts, age rules remove older records, and a record matched by any supplied rule is removed. JSON exports are limited to 50 MB and contain local metadata, project paths, snapshot reports, and activity; review them before sharing. Imports read at most 50 MB of UTF-8 JSON, validate every record before starting a transaction, and never execute imported content. Activity events contain JSON-object metadata payloads, not project source code.

## Optional AI

Local AI explanations are opt-in and require an explicit model name. The documented health explanation workflow sends aggregate metrics to a loopback Ollama service, not source code, paths, credentials, or repository contents. Model output is not authoritative.

## Optional monitoring

Sentry monitoring is optional and disabled unless configured with `SENTRY_DSN`. Review the configuration and data handling before enabling monitoring in a sensitive environment.

## Responsible use

- Analyze only directories you are authorized to access.
- Review generated commands before running them.
- Treat risk findings as prompts for investigation, not proof of a vulnerability.
- Do not expose local API or desktop bridge endpoints to untrusted networks.
- Keep dependencies updated and review security advisories.

## Reporting a vulnerability

Please do not publish sensitive exploit details in a public issue. Use the repository's available private vulnerability reporting channel if enabled; otherwise contact the maintainers privately through a verified repository contact method.
