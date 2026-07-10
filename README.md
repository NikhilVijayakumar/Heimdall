# Heimdall

**Technical Audit Platform** — multi-repository engineering quality assessment.

Heimdall audits source repositories across seven engineering pillars (Engineering, Testing, Documentation, Infrastructure, Security, MLOps, Runtime) and produces scored, ranked reports.

## Installation

```bash
uv sync
```

## Usage

Evaluate a single repository:
```bash
uv run python -m heimdall.cli.main audit ./path/to/repo --profile default
```

Evaluate multiple repositories competitively:
```bash
uv run python -m heimdall.cli.main compete ./repo1 ./repo2 --profile competition
```

### Batch Mode
You can automate audits for multiple repositories using a JSON configuration file.

**1. Create a `batch_config.json`:**
```json
{
  "profile": "competition",
  "output_dir": "./reports",
  "repositories": [
    "https://github.com/user/repo-one.git",
    "https://gitlab.com/user/repo-two.git",
    "/local/path/to/repo"
  ]
}
```

**2. Point to the config in `.env`:**
```ini
HEIMDALL_BATCH_CONFIG=./batch_config.json
```

**3. Run the batch command:**
```bash
uv run python -m heimdall.cli.main batch
```

### Utilities
```bash
uv run python -m heimdall.cli.main list-plugins
uv run python -m heimdall.cli.main list-profiles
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
