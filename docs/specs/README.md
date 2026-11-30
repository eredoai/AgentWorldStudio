# AgentWorldFoundry — Staged Technical Specifications

## Goal

An installable Python SDK/CLI that transforms a high-level organization description into reusable executable business worlds, agentic tasks, task-conditioned initial states and verifiable scenarios, then evaluates them with Prime Verifiers V1. Prime-RL consumes the same validated taskset when training-side rollout compatibility is established.

## Implementation order

| Stage | Specification | Input | Deliverables |
|---|---|---|---|
| 01 | [World system](01-world-system.md) | Business YAML, provider and optional generation config | Domain model, provider seed contracts, and approved named tools. Separate second-provider portability evidence. |
| 02 | [Task generation](02-task-generation.md) | Validated world from the Stage 01 first-provider milestone | Task families and plans checked against the world schema and approved tools. |
| 03 | [Task-conditioned state](03-task-conditioned-state.md) | World and task plans | Portable bundle with business rows, provider-native seeds, verifiers, and reference and negative replay evidence. |
| 04 | [Prime integration](04-prime-integration.md) | Validated evaluation bundle | Generic installable taskset adapter; local Verifiers V1 evaluation plus Prime-RL trainer-side rollout smoke evidence. |
| 05 | [End-to-end](05-end-to-end.md) | All previous working stages | One-command generation, portable bundle, separate eval workflow, clean install/reload and documented end-to-end results. |

```text
business.yaml + providers.yaml + optional generation.yaml
                         |
                  01 World system
                         | world (immutable)
                  02 Task generation
                         | task plans + world revision
                  03 State + verification
                         | validated evaluation bundle
                  04 Prime integration
                         | reusable adapter + traces
                  05 End-to-end integration and release gate
```

Stage 05 orchestrates stages 01–03 for generation; Stage 04 is a separate consumer, not a generation step that must run every time.

## Design decisions shared across stages

- Stage 01 defines entity types and relationships. Stage 02 plans against those definitions and the approved catalog. Stage 03 creates the actual rows, app records, and verifiers. The world revision stays immutable.
- Each rollout gets one AWF-owned SQLite database for business records and an isolated external provider session for apps. Providers retain their native state and seed formats. The same hand-written server and handlers run across worlds.
- The generation LLM emits declarative schemas, JSONL tool definitions, records, and task or verifier parameters. Trusted code builds SQL and registers typed, named tools against existing handlers. The agent calls approved tools and receives their results.
- Store supplied policies and authored fixture policies in the saved company context. Tasks reference the policies in their world revision. An agent must receive or be able to retrieve any policy it is scored on.
- Use the same installable Python project in a modular monorepo. Generated artifacts belong in configurable, ignored output locations; small fixtures belong in tests/examples. The Prime-specific taskset is a separate installable package in `environments/awf_taskset/`.
- Use YAML for human generation/business/provider configs and JSON/JSONL for generated specifications (native assets may be binary). Prime config uses its own TOML convention. Use versioned manifests and content hashes; do not persist secrets.
- Each generation package owns one shared system prompt and a Jinja2 user template for each LLM operation. Code selects the packaged resources. Generation configuration controls model settings.
- NVIDIA Data Designer is a Stage 03 optional prototype for scenario parameters and semantic content. The Python materializer builds business rows and provider-native payloads.
- Task and verifier generation belong to AWF; agent loops, rollout orchestration, training machinery and evaluation reporting belong to Prime. The Stage 04 integration includes a Prime-RL environment/rollout smoke, not a required optimizer training run. This interpretation preserves the prior evaluation-first scope.
- Provider feasibility and Prime integration APIs must be tested against pinned revisions. Documentation links and proposed commands are design evidence, not proof of implementation.

## Artifact boundaries

| Artifact kind | Owner | Default development location |
|---|---|---|
| `world` | Stage 01 | `outputs/worlds/<world_id>/` |
| `task_plans` | Stage 02 | `outputs/task-plans/<world_revision>/` |
| `evaluation_bundle` | Stage 03 / Stage 05 packager | `outputs/bundles/<bundle_id>/` |
| Evaluation results | Prime via Stage 04 | `outputs/evaluations/<run_id>/` |

An evaluation bundle includes (or integrity-resolves) the required world, concrete scenarios and private scoring artifacts. It can be relocated and consumed without the generation LLM. A stage must not mutate its upstream validated artifact. Agent-visible tools, prompts and context must be separated from evaluator-only state, assertions, solution data and administration.

## How to implement and review

Start with **Stage 01, checkpoint W0 only**. Each checkpoint in each file specifies a distinct deliverable and observable pass condition. Do not scaffold later stages or implement speculative integrations while the current gate is failing. Use real provider fixtures and explicit errors instead of heuristic patches. If a contract assumption fails, report the exact mismatch and propose the smallest justified change before proceeding. Do not treat a successful configuration parse, mocked API or generated prose as proof of real provider behavior.

At each stage, submit a short stage report with completed checkpoints, changed files, reproducible commands, test results, produced artifact paths and revisions, dependency versions, blockers and deviations requiring approval. Validate each stage's prerequisite before proceeding. Stage 02 can start once the Stage 01 first-provider milestone passes. Track the second-provider portability gate separately and require its evidence for full Stage 01 acceptance. Report Prime evaluation and Prime-RL rollout compatibility separately.

All proposed `awf` commands, package names, artifact schema examples and test targets in these documents are implementation contracts to build, not existing software. No code implementation or live provider/Prime experiment was performed in preparing these specs.
