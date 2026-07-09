# Heimdall

**Technical Audit Platform** — multi-repository engineering quality assessment.

Heimdall audits source repositories across seven engineering pillars (Engineering, Testing, Documentation, Infrastructure, Security, MLOps, Runtime) and produces scored, ranked reports.

## Installation

```bash
uv sync
```

## Usage

```bash
heimdall run --profile competition ./path/to/repo
heimdall list-plugins
heimdall list-profiles
```

## Development

```bash
uv sync --group dev
ruff check src/
mypy src/
pytest
```

## Documentation

Further documentation lives under `docs/raw/`:

- [Vision](docs/raw/vision/) — what this project is and why it exists
- [Architecture](docs/raw/architecture/) — how the system is structured
- [Feature](docs/raw/feature/) — functional specifications
- [Design](docs/raw/design/) — design documents
- [Engineering](docs/raw/engineering/) — build, test, and code standards
