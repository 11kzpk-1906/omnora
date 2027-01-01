# OMNORA Wiki

**Build better. Work smarter. Stay independent.**

OMNORA is an open-source, local-first engineering productivity toolkit for individual developers and technology teams. It aims to reduce avoidable engineering overhead through explainable, privacy-respecting developer intelligence.

> **Project stage:** Pre-alpha / early development. This wiki distinguishes implemented capabilities from planned work. Roadmap items are not release guarantees.

## Start here

- [Getting Started](Getting-Started.md) — install OMNORA and run your first commands.
- [Architecture](Architecture.md) — understand the Python core, data layer, API, desktop app, and optional native accelerator.
- [CLI Reference](CLI-Reference.md) — command groups and usage examples.
- [Intelligence](Intelligence.md) — current analysis capabilities and their limitations.
- [Desktop Application](Desktop.md) — frontend, Tauri host, and local Python integration.
- [Security & Privacy](Security-and-Privacy.md) — data boundaries and safety guarantees.
- [Development Guide](Development.md) — repository workflow, tests, and contribution guidance.
- [Roadmap](Roadmap.md) — current status and planned milestones.

## Core principles

1. **Local-first:** core workflows run on the user's machine.
2. **Privacy-first:** no mandatory account, telemetry, or cloud service.
3. **Read-only by default:** analysis does not modify project source files.
4. **Explicit scope:** users provide project paths; OMNORA does not silently scan arbitrary repositories.
5. **Bounded processing:** file counts, sizes, aggregate bytes, and report sizes are limited.
6. **Explainable findings:** reports include evidence and recommendations rather than pretending to provide a definitive quality score.
7. **Optional components:** API, database tooling, monitoring, AI explanations, and Rust acceleration are not required for basic CLI use.

## Project links

- [Source repository](https://github.com/11kzpk-1906/omnora)
- [Issue tracker](https://github.com/11kzpk-1906/omnora/issues)
- [Pull requests](https://github.com/11kzpk-1906/omnora/pulls)
- [README](../../README.md)
- [Changelog](../../CHANGELOG.md)

## Documentation conventions

- **Implemented** means the capability exists in the repository today.
- **Experimental** means it exists but may change and should not be treated as a stable contract.
- **Planned** means it is a direction for future work, not an available feature.
