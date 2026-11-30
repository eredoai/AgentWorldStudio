# Agent World Studio

Agent World Studio turns business briefs into reusable environments for evaluating agents. A world bundles a business schema, simulated apps, and tools that agents can call over MCP.

## Try the example

Install `uv` and run these commands from the repository root. The project uses Python 3.13 and requires SQLite 3.37 or newer for the world runtime.

```sh
uv run --locked --extra dashboard agws dashboard --root tests/fixtures/worlds
```

Open the URL printed in the terminal and select Atlas Logistics.

## Generate a world

Set `generation.models.default.model` and `generation.models.default.base_url` for an OpenAI-compatible endpoint that supports Chat Completions JSON mode. Export the endpoint's API key as `GENERATION_API_KEY`. [Atlas Logistics config](configs/examples/logistics.yaml)

```sh
uv run --locked --extra generation --extra automationbench agws generate-world \
  --business configs/examples/logistics.yaml
```

The YAML sets the generation checkpoint in `run.until`. The Atlas Logistics example writes a runtime bundle to `outputs/worlds/atlas_logistics/`. Use `--output` with a fresh path to rerun generation. To inspect generated worlds, start the dashboard with `--root outputs`.

Configure your MCP client to launch this stdio command with the repository root as its working directory.

```sh
uv run --locked --extra automationbench --extra runtime \
  python -m agent_world_studio.runtime.server --world outputs/worlds/atlas_logistics
```

## Development

Install the commit hooks once, then run the local checks as needed.

```sh
uv run --locked pre-commit install
uv run --locked ruff format --check src tests
uv run --locked ruff check src tests
uv run --locked --extra generation pytest -m 'not provider'
```

The hooks format staged Python and check for unused imports and undefined names. If Ruff reformats a file, review and re-stage it before retrying the commit. [GitHub Actions workflow](.github/workflows/python-checks.yml)

[Project specifications](docs/specs/README.md)
