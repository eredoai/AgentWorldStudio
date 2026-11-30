"""Presentation logic for the dashboard. It does not import Streamlit, so it can be tested."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from ..models import (
    CompanySpec,
    DomainModel,
    GenerationStage,
    ReferenceField,
    RunStatus,
    ServicesSpec,
)
from .loaders import WorldView

RunLabel = Literal["running", "succeeded", "failed", "no status"]
StepState = Literal["done", "active", "failed", "pending", "skipped"]
ArtifactRowState = Literal[
    "ok", "changed", "missing", "not hashed", "not generated yet"
]

VIOLET = "#8B5CF6"
BLUE = "#3B82F6"
GREEN = "#22C55E"
RED = "#EF4444"
AMBER = "#F59E0B"
TEAL = "#14B8A6"
SKY = "#0EA5E9"
SLATE = "#94A3B8"

# Streamlit badge color name and graph color, assigned to categories in sorted order.
CATEGORY_PALETTE = (
    ("blue", BLUE),
    ("green", GREEN),
    ("orange", AMBER),
    ("violet", VIOLET),
    ("red", RED),
    ("gray", SLATE),
)

STEP_LABELS = (
    "Company",
    "Services",
    "Domain model",
    "Business tools",
    "Runtime",
    "Artifacts",
)
_STAGE_STEP: dict[GenerationStage, int] = {
    "company_and_discovery": 0,
    "company_discovery_and_domain": 0,
    "services": 1,
    "domain_model": 2,
    "domain_tools": 3,
    "runtime": 4,
    "writing_artifacts": 5,
}

# Files a finished world bundle is specified to hold (docs/specs/01-world-system.md).
EXPECTED_ARTIFACTS = (
    "manifest.json",
    "company.json",
    "services.json",
    "provider_config.json",
    "domain_model.json",
    "domain_tools.jsonl",
    "tools.json",
    "validation_report.json",
)


@dataclass(frozen=True)
class StageStep:
    label: str
    state: StepState


@dataclass(frozen=True)
class FleetCounts:
    total: int
    running: int
    succeeded: int
    failed: int
    integrity_issues: int


@dataclass(frozen=True)
class ArtifactRow:
    name: str
    state: ArtifactRowState


def run_label(world: WorldView) -> RunLabel:
    return world.run.state if world.run else "no status"


def display_name(world: WorldView) -> str:
    if world.company is not None:
        return world.company.name
    if world.manifest is not None:
        return world.manifest.world_id
    return world.path.name


def stage_steps(run: RunStatus, files: tuple[str, ...]) -> list[StageStep]:
    """Place a run on the generation steps for the artifacts it produces."""
    current = _STAGE_STEP[run.stage]
    optional_artifacts = {
        2: "domain_model.json",
        3: "domain_tools.jsonl",
        4: "tools.json",
    }
    steps = []
    for index, label in enumerate(STEP_LABELS):
        passed = run.state == "succeeded" or index < current
        if (
            passed
            and index in optional_artifacts
            and optional_artifacts[index] not in files
        ):
            state: StepState = "skipped"
        elif passed:
            state = "done"
        elif index == current:
            state = "active" if run.state == "running" else "failed"
        else:
            state = "pending"
        steps.append(StageStep(label, state))
    return steps


def run_progress(run: RunStatus) -> float:
    if run.state == "succeeded":
        return 1.0
    in_progress = 0.5 if run.state == "running" else 0.0
    return (_STAGE_STEP[run.stage] + in_progress) / len(STEP_LABELS)


def elapsed(run: RunStatus, now: datetime) -> timedelta:
    """A running generation is measured up to now; a finished one up to its last update."""
    return (now if run.state == "running" else run.updated_at) - run.started_at


def format_duration(delta: timedelta) -> str:
    seconds = max(int(delta.total_seconds()), 0)
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def fleet_counts(worlds: list[WorldView]) -> FleetCounts:
    labels = [run_label(world) for world in worlds]
    return FleetCounts(
        total=len(worlds),
        running=labels.count("running"),
        succeeded=labels.count("succeeded"),
        failed=labels.count("failed"),
        integrity_issues=sum(1 for world in worlds if world.changed_artifacts),
    )


def artifact_rows(world: WorldView) -> list[ArtifactRow]:
    """List the specified artifacts, then any other files, with their integrity state."""
    rows = []
    for name in EXPECTED_ARTIFACTS:
        hashed = world.artifact_states.get(name)
        if hashed is not None:
            state: ArtifactRowState = hashed
        elif name in world.files:
            state = "not hashed"
        else:
            state = "not generated yet"
        rows.append(ArtifactRow(name, state))
    rows.extend(
        ArtifactRow(name, "not hashed")
        for name in world.files
        if name not in EXPECTED_ARTIFACTS
    )
    return rows


def category_colors(categories: Iterable[str]) -> dict[str, tuple[str, str]]:
    ordered = sorted(set(categories))
    return {
        category: CATEGORY_PALETTE[index % len(CATEGORY_PALETTE)]
        for index, category in enumerate(ordered)
    }


def company_graph_dot(company: CompanySpec) -> str:
    lines = [
        *_graph_header(),
        *_node_style(),
        f'edge [color="{SLATE}" arrowhead=none];',
    ]
    for department in company.departments:
        node = _quote(f"department:{department.id}")
        lines.append(f'{node} [label={_quote(department.name)} fillcolor="{VIOLET}"];')
    for process in company.business_processes:
        node = _quote(f"process:{process.id}")
        label = _quote(process.id.replace("_", " "))
        lines.append(f'{node} [label={label} fillcolor="{TEAL}"];')
        lines.extend(
            f"{_quote(f'department:{department}')} -> {node};"
            for department in process.departments
        )
    lines.append("}")
    return "\n".join(lines)


def services_graph_dot(services: ServicesSpec) -> str:
    colors = category_colors(service.category for service in services.services)
    lines = [*_graph_header(), *_node_style(), f'edge [color="{SLATE}"];']
    for service in services.services:
        label = f'"{_escape(service.id)}\\n{_escape(service.app)}"'
        color = colors[service.category][1]
        lines.append(f'{_quote(service.id)} [label={label} fillcolor="{color}"];')
    lines.extend(
        f"{_quote(relationship.source)} -> {_quote(relationship.target)} "
        f"[tooltip={_quote(relationship.description)}];"
        for relationship in services.relationships
    )
    lines.append("}")
    return "\n".join(lines)


def domain_graph_dot(domain: DomainModel) -> str:
    lines = [
        *_graph_header(),
        *_node_style(),
        f'edge [color="{SLATE}" fontcolor="{SLATE}"];',
    ]
    for name in domain.entities:
        lines.append(f'{_quote(name)} [label={_quote(name)} fillcolor="{SKY}"];')
    for name, entity in domain.entities.items():
        lines.extend(
            f"{_quote(name)} -> {_quote(field.target)} [label={_quote(field_name)}];"
            for field_name, field in entity.fields.items()
            if isinstance(field, ReferenceField)
        )
    lines.append("}")
    return "\n".join(lines)


def _graph_header() -> list[str]:
    return ["digraph {", "rankdir=LR; bgcolor=transparent;"]


def _node_style() -> list[str]:
    return [
        'node [shape=box style="filled,rounded" fontname="Helvetica" fontcolor=white '
        'color=none margin="0.2,0.1"];'
    ]


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _quote(text: str) -> str:
    return f'"{_escape(text)}"'
