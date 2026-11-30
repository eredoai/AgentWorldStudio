"""Orchestrate world generation through runtime catalog verification."""

import asyncio
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import httpx

from .config import BusinessSpec, ProvidersConfig, parse_yaml
from .generation.world.company import company_id, generate_company
from .generation.world.domain_model import generate_domain_model
from .generation.world.domain_tools import generate_domain_tools
from .generation.world.services import discover_services, generate_services
from .llm.client import GenerationError, OpenAICompatibleGenerator, StructuredGenerator
from .models import (
    WORLD_FORMAT_VERSION,
    CompanySpec,
    ContractModel,
    DomainModel,
    GenerationConfig,
    GenerationStage,
    ModelSettings,
    RunState,
    RunStatus,
    ToolCatalog,
    ValidationReport,
    ValidationStatus,
    WorldGenerationCheckpoint,
    WorldManifest,
)
from .runtime.domain_store import create_domain_store
from .runtime.domain_tools import DomainToolRegistry, load_domain_tool_definitions
from .runtime.session import WorldRuntime
from .runtime.world import world_revision


async def generate_world(
    *,
    business: str | Path,
    providers: str | Path,
    until: WorldGenerationCheckpoint,
    config: str | Path | None = None,
    output_dir: str | Path | None = None,
    generator: StructuredGenerator | None = None,
) -> Path:
    """Write a partial world through the requested checkpoint."""
    sources = {
        "business.yaml": Path(business).read_bytes(),
        "providers.yaml": Path(providers).read_bytes(),
    }
    business_spec = parse_yaml(sources["business.yaml"], BusinessSpec)
    providers_config = parse_yaml(sources["providers.yaml"], ProvidersConfig)
    generation = GenerationConfig()
    if config is not None:
        sources["generation.yaml"] = Path(config).read_bytes()
        generation = parse_yaml(sources["generation.yaml"], GenerationConfig)
    input_hashes = {name: sha256(data).hexdigest() for name, data in sources.items()}

    world_id = company_id(business_spec.name)
    output = (
        Path(output_dir)
        if output_dir is not None
        else Path("outputs/worlds") / world_id
    )
    output.mkdir(parents=True, exist_ok=False)
    run = _RunRecorder(
        output,
        "company_and_discovery"
        if until == "services"
        else "company_discovery_and_domain",
    )
    try:
        if generator is not None:
            await _generate(
                business_spec,
                providers_config,
                generation,
                generator,
                output,
                input_hashes,
                run,
                until,
            )
        else:
            async with httpx.AsyncClient() as http:
                generator = OpenAICompatibleGenerator(http)
                await _generate(
                    business_spec,
                    providers_config,
                    generation,
                    generator,
                    output,
                    input_hashes,
                    run,
                    until,
                )
    except Exception as error:
        messages = _failure_messages(error)
        run.fail(messages)
        _write_json(
            output / "validation_report.json",
            ValidationReport(status="failed", errors=messages),
        )
        if isinstance(error, ExceptionGroup):
            raise GenerationError(
                "World generation failed. " + " | ".join(messages)
            ) from error
        raise
    run.succeed()
    return output


async def _generate(
    business: BusinessSpec,
    providers: ProvidersConfig,
    generation: GenerationConfig,
    generator: StructuredGenerator,
    output: Path,
    input_hashes: dict[str, str],
    run: "_RunRecorder",
    until: WorldGenerationCheckpoint,
) -> None:
    company_settings = generation.model_for("company")
    service_settings = generation.model_for("services")
    domain_settings = (
        generation.model_for("domain_model") if until != "services" else None
    )
    tool_settings = (
        generation.model_for("domain_tools")
        if until in ("domain-tools", "runtime")
        else None
    )

    async def build_company() -> tuple[CompanySpec, str]:
        company, prompt_revision = await generate_company(
            business=business, settings=company_settings, generator=generator
        )
        _write_json(output / "company.json", company)
        return company, prompt_revision

    async def build_domain(settings: ModelSettings) -> tuple[DomainModel, str]:
        domain, prompt_revision = await generate_domain_model(
            business=business, settings=settings, generator=generator
        )
        create_domain_store(domain).close()
        _write_json(output / "domain_model.json", domain)
        return domain, prompt_revision

    async def build_tools(
        domain_task: asyncio.Task[tuple[DomainModel, str]], settings: ModelSettings
    ) -> str:
        domain, _ = await domain_task
        definitions, prompt_revision = await generate_domain_tools(
            domain=domain, settings=settings, generator=generator
        )
        DomainToolRegistry(domain, definitions)
        _write_text(
            output / "domain_tools.jsonl",
            "".join(
                definition.model_dump_json(exclude_defaults=True) + "\n"
                for definition in definitions
            ),
        )
        return prompt_revision

    async with asyncio.TaskGroup() as tasks:
        company_task = tasks.create_task(build_company())
        discovery_task = tasks.create_task(
            asyncio.to_thread(discover_services, business, providers)
        )
        domain_task = None
        tool_task = None
        if domain_settings is not None:
            domain_task = tasks.create_task(build_domain(domain_settings))
            if tool_settings is not None:
                tool_task = tasks.create_task(build_tools(domain_task, tool_settings))

        company, company_prompt = await company_task
        discovery = await discovery_task
        run.enter("services")
        planned = await generate_services(
            business=business,
            company=company,
            discovery=discovery,
            settings=service_settings,
            generator=generator,
        )
        _write_json(output / "services.json", planned.services)
        _write_json(output / "provider_config.json", planned.provider_config)
        if domain_task is not None and not domain_task.done():
            run.enter("domain_model")
            await domain_task
        if tool_task is not None and not tool_task.done():
            run.enter("domain_tools")

    artifact_names = [
        "company.json",
        "services.json",
        "provider_config.json",
        "validation_report.json",
    ]
    model_versions = {
        operation: settings.model
        for operation, settings in (
            ("company", company_settings),
            ("services", service_settings),
            ("domain_model", domain_settings),
            ("domain_tools", tool_settings),
        )
        if settings is not None
    }
    prompt_versions = {"company": company_prompt, "services": planned.prompt_revision}
    evidence = [
        "Validated the generated company and resolved services.",
        "Attached the selected apps' native seed schema.",
    ]
    if domain_task is not None:
        _, prompt_versions["domain_model"] = domain_task.result()
        artifact_names.append("domain_model.json")
        evidence.append("Created empty SQLite tables with foreign-key enforcement.")
    if tool_task is not None:
        prompt_versions["domain_tools"] = tool_task.result()
        artifact_names.append("domain_tools.jsonl")
        evidence.append(
            "Registered business tools and derived their argument and result schemas."
        )
    status: ValidationStatus = "unverified"
    if until == "runtime":
        run.enter("runtime")
        runtime = WorldRuntime(
            DomainModel.model_validate_json(
                (output / "domain_model.json").read_bytes()
            ),
            load_domain_tool_definitions(output / "domain_tools.jsonl"),
            planned.services,
            planned.provider_config,
        )
        catalog_path = output / "tools.json"
        _write_json(catalog_path, runtime.discover_catalog())
        saved_catalog = ToolCatalog.model_validate_json(catalog_path.read_bytes())
        with runtime.open_session(saved_catalog):
            evidence.append(
                "Verified the saved tool catalog against an initialized runtime."
            )
        artifact_names.append(catalog_path.name)
        status = "passed"

    run.enter("writing_artifacts")
    _write_json(
        output / "validation_report.json",
        ValidationReport(
            status=status,
            evidence=evidence,
            warnings=planned.warnings,
        ),
    )

    artifact_hashes = {
        name: sha256((output / name).read_bytes()).hexdigest()
        for name in artifact_names
    }
    installed_version = version("agent-world-foundry")
    _write_json(
        output / "manifest.json",
        WorldManifest(
            kind="world",
            format_version=WORLD_FORMAT_VERSION,
            world_id=company.company_id,
            world_revision=world_revision(artifact_hashes),
            input_hashes=input_hashes,
            artifact_hashes=artifact_hashes,
            runtime_version=installed_version,
            provider_versions={
                planned.provider_config.provider: planned.provider_config.version
            },
            generator_version=installed_version,
            model_versions=model_versions,
            prompt_versions=prompt_versions,
            generation=generation,
            status=status,
        ),
    )


class _RunRecorder:
    """Writes run_status.json so the dashboard can follow a generation in progress."""

    def __init__(self, output: Path, stage: GenerationStage) -> None:
        self._output = output
        self._started_at = datetime.now(UTC)
        self._stage = stage
        self._write("running")

    def enter(self, stage: GenerationStage) -> None:
        self._stage = stage
        self._write("running")

    def succeed(self) -> None:
        self._write("succeeded")

    def fail(self, errors: list[str]) -> None:
        self._write("failed", errors)

    def _write(self, state: RunState, errors: list[str] | None = None) -> None:
        _write_json(
            self._output / "run_status.json",
            RunStatus(
                state=state,
                stage=self._stage,
                started_at=self._started_at,
                updated_at=datetime.now(UTC),
                errors=errors or [],
            ),
        )


def _write_json(path: Path, model: ContractModel) -> None:
    _write_text(path, model.model_dump_json(indent=2, exclude_none=True) + "\n")


def _write_text(path: Path, content: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _failure_messages(error: Exception) -> list[str]:
    if isinstance(error, ExceptionGroup):
        return [
            message
            for cause in error.exceptions
            for message in _failure_messages(cause)
        ]
    return [str(error) or type(error).__name__]
