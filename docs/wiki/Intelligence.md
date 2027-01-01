# Engineering Intelligence

## Current capabilities

OMNORA's current intelligence features are local analysis tools. They aim to surface evidence and review suggestions without executing the analyzed project's code.

### Source inventory

Counts supported source files, lines, blank lines, TODO/FIXME markers, and file extensions. Common generated/vendor folders and symlinks are skipped. When the optional Rust accelerator is installed, ASCII files use its native summary; non-ASCII files and installations without the extension use the Python reference implementation with identical results.

### Python maintainability analysis

Uses Python AST inspection to report classes, functions, long functions, branch-heavy functions, and functions with many parameters. Its complexity measure is a lightweight branch-count estimate, not a formal quality metric.

### Duplicate-code candidates

Compares normalized function-body structures. Similarity groups are candidates for human review, not proof that two functions behave identically.

### Bug-prone pattern review

Checks a limited set of explainable patterns, including mutable default arguments, broad or bare exception handlers, silently discarded exceptions, dynamic `eval`/`exec` calls, and runtime assertions in non-test code.

### Dependency graph

Builds a static graph of resolvable local Python imports, reports module fan-in/fan-out, and identifies local import cycles. Dynamic imports and external dependencies may not be represented.

### Project health

Combines inventory, Python structure, maintainability signals, duplicate candidates, TODO/FIXME markers, and coverage warnings. Reports include evidence and suggested next steps rather than a single definitive code-quality score.

### Risk assessment

The `assess-risk` command currently considers signals such as:

- Unpinned, range, wildcard, or otherwise concerning dependency declarations.
- Insecure HTTP package sources and selected manifest problems.
- A root `.env` file that is not ignored by `.gitignore`; file contents are not read.
- Local Python import cycles and selected source-pattern findings.
- Maintainability signals, missing Python tests, and incomplete analysis coverage.

The score is a transparent review-priority aid, not a vulnerability verdict or a safety guarantee. No network vulnerability lookup is performed.

### Test and report intelligence

OMNORA can discover pytest/unittest-style test files and definitions without importing modules or running tests. It can also ingest existing JUnit XML, Ruff JSON, and Cobertura/coverage.py XML reports.

### Preview-only check plans

OMNORA can suggest common test, lint, type-check, and build commands based on project manifests. Suggestions are not executed.

## Optional local AI explanations

The opt-in `explain-health` command can use a locally running Ollama model to explain aggregate health metrics. It requires an explicit model name and sends aggregate counts only. Model output is advisory and can be inaccurate.

## Planned intelligence directions

These are future possibilities, not currently promised capabilities:

- Broader language support and deeper static analysis.
- Improved dependency and configuration intelligence.
- Historical trend analysis and regression signals.
- Better explanations and recommendation prioritization.
- More advanced risk models with transparent evidence.
- Team-oriented reporting, if it can be done without compromising local-first defaults.

## Limitations

Static analysis cannot understand every runtime behavior. Dynamic imports, generated code, framework conventions, and external dependencies can be difficult to resolve. Always review findings in context and use dedicated security/testing tools where appropriate.
