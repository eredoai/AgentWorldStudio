# AgentWorldFoundry

AgentWorldFoundry defines reusable business worlds for agent evaluation. See the [project specifications](docs/specs/README.md).

## Set up checks on commit

Run this once from the project root after cloning.

```bash
uv run --locked pre-commit install
```

Ruff formats staged Python files during `git commit`. If Ruff rewrites a file, review the diff, stage the formatted file, and retry the commit.

Ruff also checks for unused imports and undefined names. Use the same format and lint commands as [GitHub Actions](.github/workflows/python-checks.yml) to run those checks locally.

```bash
uv run --locked ruff format --check src tests
uv run --locked ruff check src tests
```

## Verify configuration and world artifacts

From the project root, run the tests with uv.

```bash
uv run --locked pytest
```

The tests load the example YAML files and validate the artifacts and hashes in the [Atlas Logistics fixture](tests/fixtures/worlds/atlas_logistics). The fixture uses world manifest format 1 and has status `unverified`.

## Example configuration

- List application categories such as `email` and `team_messaging` under `applications.required` or `applications.preferred`. See the [logistics](configs/examples/logistics.yaml) and [retail](configs/examples/retail.yaml) briefs.
- Describe permitted edits in the entity description. The logistics brief lets dispatchers edit order delivery notes. Business entities are read-only by default.
- Choose the provider and app for a category under `application_mapping`. [Provider config](configs/providers.yaml)
- The generation config points to the local Codex server. Change `base_url`, `model`, and `api_key_env` to use another OpenAI-compatible endpoint that supports Chat Completions JSON mode. Provide `models.default` or a complete operation-specific model before generating. [Generation config](configs/generation.yaml)

## Generate a world with a verified tool catalog

Run the command from the project root while the local Codex server is listening on port 8000. The server accepts any non-empty `GENERATION_API_KEY`. Choose a fresh output directory.

```bash
GENERATION_API_KEY=local uv run --locked --extra generation --extra automationbench awf generate-world \
  --business configs/examples/logistics.yaml --providers configs/providers.yaml \
  --config configs/generation.yaml --until runtime
```

The example writes a bundle under `outputs/worlds/atlas_logistics/`. The generator opens the SQLite and provider stores, saves their approved tools in `tools.json`, and verifies the catalog in a fresh session. The manifest records `passed` after these checks. Python's `sqlite3` must use SQLite 3.37 or newer for strict tables.

Use `--output` to choose a fresh directory for a rerun. `--until services`, `--until domain-model`, and `--until domain-tools` save partial bundles with status `unverified`. [Orchestration](docs/specs/01-world-system.md#orchestration)

For the env0 adapter, use `--extra env0` and `--providers configs/providers.env0.yaml`. It runs Gmail and Slack as local processes over Unix sockets. [W8 provider verification](docs/provider_integration.md)

Before task generation, review `writable_fields` in `domain_model.json` and the operations in `tools.json`. Record your review for the exact revision shown in `manifest.json`.

```bash
uv run --locked --extra automationbench awf approve-permissions \
  --world outputs/worlds/atlas_logistics --revision '<world_revision>'
```

## Serve the approved tools over MCP

Use this command as an MCP client's stdio server. Each server process opens its own session with the saved schema and the provider's default state.

```bash
uv run --locked --extra automationbench --extra runtime \
  python -m agent_world_foundry.runtime.server --world outputs/worlds/atlas_logistics
```

Python callers can use `load_world()` and `open_session()` to call the tools, inspect both stores, and reset the session. [Python SDK](docs/specs/01-world-system.md#cli-and-python-sdk)

## Inspect worlds and evaluation artifacts

Start the read-only dashboard on an output directory, then open the printed URL (`http://localhost:8501` by default). It listens on localhost only.

```bash
uv run --locked --extra dashboard awf dashboard --root outputs
```

Open a world from the searchable list of horizontal cards to view its dedicated detail page, including overview, company, applications, entity schema, approved tool catalog, validation, and files. Use Back to worlds to return to the list with its filters. Tools expose their argument and result schemas, ownership, and domain write permissions.

The sidebar also opens Tasks, Environment data, Verifiers, Evaluations, Activity, Compare, and Artifacts. Later-stage views inspect saved files at the documented artifact paths and explain missing outputs. JSON and JSONL previews support record inspection, search, and pagination. Source manifests expose revisions and provenance. Private verifier and solution files carry evaluator-only labels.

The default root is `outputs`. An explicit root limits inspection to that directory. Pages refresh while **Live updates** is on. Worlds with contract errors remain selectable for file inspection. Expand **Refresh settings** to change the refresh interval.

The [dashboard overview](docs/dashboard.md) maps the full project lifecycle to the views and describes the typed task, scenario, verifier, and evaluation views to add with their stage implementations.

Each run writes `run_status.json` beside its bundle. The run state tracks generation, and the manifest status records the bundle's validation result.

## Test the AutomationBench adapter

The optional `automationbench` extra installs the simulator at the pinned W0 revision. The AWF adapter discovers apps by matching AutomationBench's registered named tools to its state fields. Use `application_mapping` in `providers.yaml` to assign business categories. A session creates state for its selected apps and shared metadata. [Pinned source](https://github.com/zapier/AutomationBench/tree/4a8e1061254004d9dac807054eed33fad7d1ff14)

The offline catalog excludes the three ChatGPT actions that can make live OpenAI calls. Drive file search is available in sessions that select both Drive and Sheets.

```bash
uv run --locked --extra automationbench awf providers list
uv run --locked --extra automationbench awf apps list
uv run --locked --extra automationbench awf apps inspect gmail --provider automationbench
uv run --locked --extra automationbench pytest
```

The discovery commands return JSON. `apps inspect` shows named tools and the provider's seed schema. The provider and runtime tests share a [synthetic AutomationBench seed](tests/fixtures/automationbench_seed.json).

To read the fixture's shipment email yourself, start `uv run --locked --extra automationbench python` from the project root and run:

```python
import json
from contextlib import closing
from pathlib import Path

from agent_world_foundry.app_providers import get_provider
from agent_world_foundry.config import load_providers_config
from agent_world_foundry.models import ResolvedProviderConfig, ServiceSpec

settings = load_providers_config("configs/providers.yaml")
email = settings.application_mapping["email"]
provider = get_provider(email.provider)
config = ResolvedProviderConfig(
    provider=provider.id, version=provider.version, config=settings.providers[provider.id].config
)
service = ServiceSpec(
    id="company_email", category="email", provider=email.provider, app=email.app,
    purpose="Customer email",
)
fixture = json.loads(Path("tests/fixtures/automationbench_seed.json").read_text())
with closing(provider.create(config, [service], {email.app: fixture[email.app]})) as session:
    print(session.execute("gmail_get_email_by_id", {"message_id": "aa00000000000001"}))
```

The result contains the subject `Shipment ATL-17`.
