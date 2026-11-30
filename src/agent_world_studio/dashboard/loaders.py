"""Read generated world bundles without modifying them."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ..models import (
    CompanySpec,
    ContractModel,
    DomainModel,
    ResolvedProviderConfig,
    RunStatus,
    ServicesSpec,
    ToolCatalog,
    ValidationReport,
    WorldManifest,
)

ArtifactState = Literal["ok", "changed", "missing"]


class BundleError(Exception):
    """A bundle file exists but does not match its contract."""


@dataclass(frozen=True)
class WorldView:
    """A bundle as it exists on disk. Artifacts that are not written yet are None."""

    path: Path
    run: RunStatus | None
    manifest: WorldManifest | None
    company: CompanySpec | None
    services: ServicesSpec | None
    domain: DomainModel | None
    provider_config: ResolvedProviderConfig | None
    validation: ValidationReport | None
    files: tuple[str, ...]
    artifact_states: dict[str, ArtifactState]
    tools: ToolCatalog | None = None

    @property
    def changed_artifacts(self) -> tuple[str, ...]:
        """Artifacts listed in the manifest that are missing or no longer match their hash."""
        return tuple(
            name for name, state in self.artifact_states.items() if state != "ok"
        )


@dataclass(frozen=True)
class Fleet:
    """Every bundle under a root, plus the ones that could not be read."""

    worlds: list[WorldView]
    unreadable: dict[Path, str]


def discover_worlds(root: Path) -> list[Path]:
    """Find worlds while leaving downstream manifests to their own inspectors."""
    candidates = {path.parent for path in root.rglob("run_status.json")}
    for path in root.rglob("manifest.json"):
        if not path.resolve().is_relative_to(root.resolve()):
            continue
        try:
            manifest = json.loads(path.read_bytes())
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            candidates.add(path.parent)
            continue
        if isinstance(manifest, dict) and manifest.get("kind") == "world":
            candidates.add(path.parent)
        else:
            candidates.discard(path.parent)
    return sorted(
        path for path in candidates if path.resolve().is_relative_to(root.resolve())
    )


def load_fleet(root: Path) -> Fleet:
    worlds: list[WorldView] = []
    unreadable: dict[Path, str] = {}
    for path in discover_worlds(root):
        try:
            worlds.append(load_world(path))
        except (BundleError, OSError) as error:
            unreadable[path] = str(error)
    return Fleet(worlds, unreadable)


def load_world(path: Path) -> WorldView:
    manifest = _read_model(path / "manifest.json", WorldManifest)
    return WorldView(
        path=path,
        run=_read_model(path / "run_status.json", RunStatus),
        manifest=manifest,
        company=_read_model(path / "company.json", CompanySpec),
        services=_read_model(path / "services.json", ServicesSpec),
        domain=_read_model(path / "domain_model.json", DomainModel),
        provider_config=_read_model(
            path / "provider_config.json", ResolvedProviderConfig
        ),
        validation=_read_model(path / "validation_report.json", ValidationReport),
        files=tuple(sorted(item.name for item in path.iterdir() if item.is_file())),
        artifact_states=_artifact_states(path, manifest),
        tools=_read_model(path / "tools.json", ToolCatalog),
    )


def _read_model[Model: ContractModel](path: Path, model: type[Model]) -> Model | None:
    if not path.resolve().is_relative_to(path.parent.resolve()):
        raise BundleError(f"{path.name}: artifact resolves outside the bundle")
    if not path.exists():
        return None
    try:
        return model.model_validate_json(path.read_bytes())
    except ValidationError as error:
        first = error.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        raise BundleError(
            f"{path.name}: {location or 'file'}: {first['msg']}"
        ) from error
    except OSError as error:
        raise BundleError(f"{path.name}: {error.strerror}") from error


def _artifact_states(
    path: Path, manifest: WorldManifest | None
) -> dict[str, ArtifactState]:
    if manifest is None:
        return {}
    states: dict[str, ArtifactState] = {}
    for name, expected in manifest.artifact_hashes.items():
        artifact = path / name
        if not artifact.resolve().is_relative_to(path.resolve()):
            raise BundleError(f"{name}: artifact resolves outside the bundle")
        if not artifact.exists():
            states[name] = "missing"
        elif sha256(artifact.read_bytes()).hexdigest() != expected:
            states[name] = "changed"
        else:
            states[name] = "ok"
    return states
