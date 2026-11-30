import asyncio
import json
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path

import pytest
from pydantic import BaseModel

from agent_world_foundry import load_world
from agent_world_foundry.config import load_business_spec
from agent_world_foundry.models import (
    CompanyProfile,
    CompanySpec,
    DomainModel,
    JsonObject,
    ModelSettings,
    RunStatus,
    ServicesSpec,
    ValidationReport,
    WorldManifest,
)

pytestmark = pytest.mark.provider
if any(find_spec(module) is None for module in ("automationbench", "httpx", "jinja2")):
    pytest.skip(
        "Install the automationbench and generation extras", allow_module_level=True
    )

from agent_world_foundry.pipeline import generate_world
from agent_world_foundry.runtime.domain_tools import (
    DomainToolRegistry,
    load_domain_tool_definitions,
)

CONFIGS = Path(__file__).resolve().parents[2] / "configs"


class FixedGenerator:
    def __init__(
        self,
        company: JsonObject,
        services: JsonObject,
        *,
        domain: JsonObject | None = None,
        tools: JsonObject | None = None,
    ) -> None:
        self.company = company
        self.services = services
        self.domain = domain
        self.tools = tools
        self.domain_prompt: str | None = None
        self.tool_prompt: str | None = None
        self.plans_requested = 0

    async def generate[Response: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Response],
        settings: ModelSettings,
        validation_context: object | None = None,
    ) -> Response:
        assert "JSON" in system_prompt
        if response_model is CompanyProfile:
            return response_model.model_validate(self.company)
        if issubclass(response_model, DomainModel):
            self.domain_prompt = user_prompt
            return response_model.model_validate(
                self.domain, context=validation_context
            )
        if isinstance(validation_context, DomainModel):
            self.tool_prompt = user_prompt
            return response_model.model_validate(self.tools, context=validation_context)
        self.plans_requested += 1
        assert self.company["name"] in user_prompt
        assert "gmail" in user_prompt and "slack" in user_prompt
        return response_model.model_validate(self.services, context=validation_context)


@pytest.fixture
def generation_config(tmp_path: Path) -> Path:
    config = tmp_path / "generation.yaml"
    config.write_text(
        "models:\n"
        "  default:\n"
        "    model: fixed-response\n"
        "    base_url: https://model.example.test/v1\n"
        "    api_key_env: GENERATION_API_KEY\n"
        "    temperature: 0.2\n",
        encoding="utf-8",
    )
    return config


def company_profile(name: str, department: str, process: str) -> JsonObject:
    return {
        "name": name,
        "departments": [
            {
                "id": department,
                "name": department.title(),
                "roles": ["coordinator"],
                "responsibilities": [process.replace("_", " ")],
            }
        ],
        "business_processes": [
            {
                "id": process,
                "departments": [department],
                "description": process.replace("_", " "),
            }
        ],
    }


def test_two_businesses_generate_distinct_service_plans(
    tmp_path: Path, generation_config: Path
) -> None:
    cases = (
        (
            "logistics",
            "Atlas Logistics",
            "dispatch",
            "schedule_shipments",
            "spreadsheets",
            "google_sheets",
        ),
        ("retail", "Harbor Retail", "support", "process_returns", "crm", "hubspot"),
    )
    for example, name, department, process, category, expected_app in cases:
        business_path = CONFIGS / "examples" / f"{example}.yaml"
        business = load_business_spec(business_path)
        generator = FixedGenerator(
            company_profile(name, department, process),
            {
                "services": [
                    {
                        "id": "customer_mail",
                        "category": "email",
                        "purpose": "Contact customers",
                    },
                    {
                        "id": "operations_chat",
                        "category": "team_messaging",
                        "purpose": "Coordinate work",
                    },
                    {
                        "id": process,
                        "category": category,
                        "purpose": process.replace("_", " "),
                    },
                ],
                "relationships": [
                    {
                        "source": "customer_mail",
                        "target": process,
                        "description": "Track requests",
                    }
                ],
            },
        )
        output = asyncio.run(
            generate_world(
                business=business_path,
                providers=CONFIGS / "providers.yaml",
                until="services",
                config=generation_config,
                output_dir=tmp_path / example,
                generator=generator,
            )
        )

        company = CompanySpec.model_validate_json(
            (output / "company.json").read_bytes()
        )
        services = ServicesSpec.model_validate_json(
            (output / "services.json").read_bytes()
        )
        manifest_data = json.loads((output / "manifest.json").read_bytes())
        assert "seed" not in manifest_data["generation"]
        manifest = WorldManifest.model_validate(manifest_data)
        assert company.name == name
        assert company.policies == business.policies and company.scale == business.scale
        assert {service.app for service in services.services} == {
            "gmail",
            "slack",
            expected_app,
        }
        assert services.provider_seed_schema is not None
        assert set(services.provider_seed_schema["properties"]) == {
            "meta",
            "gmail",
            "slack",
            expected_app,
        }
        assert manifest.status == "unverified"
        assert set(manifest.prompt_versions) == {"company", "services"}
        run = RunStatus.model_validate_json((output / "run_status.json").read_bytes())
        assert run.state == "succeeded" and run.stage == "writing_artifacts"
        assert generator.plans_requested == 1


def test_missing_required_app_stops_service_planning(
    tmp_path: Path, generation_config: Path
) -> None:
    business = tmp_path / "business.yaml"
    business.write_text(
        "name: Atlas\ndescription: Freight company\napplications: {required: [payroll]}\n",
        encoding="utf-8",
    )
    output = tmp_path / "missing-app"
    generator = FixedGenerator(
        company_profile("Atlas", "dispatch", "schedule_shipments"), {}
    )
    with pytest.raises(
        ValueError, match=r"required application categories \(payroll\)"
    ):
        asyncio.run(
            generate_world(
                business=business,
                providers=CONFIGS / "providers.yaml",
                until="services",
                config=generation_config,
                output_dir=output,
                generator=generator,
            )
        )

    report = ValidationReport.model_validate_json(
        (output / "validation_report.json").read_bytes()
    )
    assert report.status == "failed" and "payroll" in report.errors[0]
    run = RunStatus.model_validate_json((output / "run_status.json").read_bytes())
    assert run.state == "failed" and "payroll" in run.errors[0]
    assert generator.plans_requested == 0
    assert not (output / "manifest.json").exists()


@pytest.mark.parametrize(
    ("example", "entities", "writable_fields"),
    [
        (
            "logistics",
            ("customers", "products", "orders", "order_lines"),
            {"orders": ["delivery_notes"]},
        ),
        ("retail", ("inventory", "returns"), {}),
    ],
)
def test_domain_checkpoint_writes_named_or_inferred_entities(
    tmp_path: Path,
    generation_config: Path,
    example: str,
    entities: tuple[str, ...],
    writable_fields: dict[str, list[str]],
) -> None:
    business_path = CONFIGS / "examples" / f"{example}.yaml"
    business = load_business_spec(business_path)
    generator = FixedGenerator(
        company_profile(business.name, "operations", "track_requests"),
        {
            "services": [
                {"id": "mail", "category": "email", "purpose": "Contact customers"},
                {
                    "id": "chat",
                    "category": "team_messaging",
                    "purpose": "Coordinate requests",
                },
            ]
        },
        domain={
            "entities": {
                name: {
                    "fields": {
                        field: {"type": "string", "required": True}
                        for field in ["label", *writable_fields.get(name, [])]
                    }
                }
                for name in entities
            },
            "writable_fields": writable_fields,
        },
    )

    output = asyncio.run(
        generate_world(
            business=business_path,
            providers=CONFIGS / "providers.yaml",
            until="domain-model",
            config=generation_config,
            output_dir=tmp_path / example,
            generator=generator,
        )
    )

    domain_bytes = (output / "domain_model.json").read_bytes()
    domain = DomainModel.model_validate_json(domain_bytes)
    assert tuple(domain.entities) == entities
    assert domain.writable_fields == writable_fields
    assert generator.domain_prompt is not None
    if business.entities:
        assert "Each order belongs to one customer." in generator.domain_prompt
        assert (
            "Dispatchers may directly edit only the delivery notes"
            in generator.domain_prompt
        )
    else:
        assert (
            '"entities":'
            not in generator.domain_prompt.split("Response JSON schema")[0]
        )
    manifest = WorldManifest.model_validate_json(
        (output / "manifest.json").read_bytes()
    )
    assert (
        manifest.artifact_hashes["domain_model.json"]
        == sha256(domain_bytes).hexdigest()
    )
    assert manifest.model_versions["domain_model"] == "fixed-response"
    assert "domain_model" in manifest.prompt_versions
    assert manifest.status == "unverified"
    report = ValidationReport.model_validate_json(
        (output / "validation_report.json").read_bytes()
    )
    assert any("SQLite tables" in item for item in report.evidence)


def test_domain_checkpoint_rejects_omitted_required_entity(
    tmp_path: Path, generation_config: Path
) -> None:
    output = tmp_path / "missing-entities"
    generator = FixedGenerator(
        company_profile("Atlas", "dispatch", "schedule_shipments"),
        {},
        domain={"entities": {"customers": {"fields": {}}}},
    )
    with pytest.raises(ValueError, match="Missing required entities.*orders"):
        asyncio.run(
            generate_world(
                business=CONFIGS / "examples" / "logistics.yaml",
                providers=CONFIGS / "providers.yaml",
                until="domain-model",
                config=generation_config,
                output_dir=output,
                generator=generator,
            )
        )

    assert not (output / "domain_model.json").exists()
    assert not (output / "manifest.json").exists()


def test_domain_generation_rejects_writes_without_an_entity_description(
    tmp_path: Path,
    generation_config: Path,
) -> None:
    generator = FixedGenerator(
        company_profile("Harbor Retail", "support", "help_customers"),
        {},
        domain={
            "entities": {
                "returns": {"fields": {"note": {"type": "string", "required": False}}}
            },
            "writable_fields": {"returns": ["note"]},
        },
    )
    output = tmp_path / "invalid-permissions"
    with pytest.raises(
        ValueError, match="Writable fields require an entity description for.*returns"
    ):
        asyncio.run(
            generate_world(
                business=CONFIGS / "examples" / "retail.yaml",
                providers=CONFIGS / "providers.yaml",
                until="domain-model",
                config=generation_config,
                output_dir=output,
                generator=generator,
            )
        )
    assert not (output / "domain_model.json").exists()


@pytest.mark.parametrize(
    ("checkpoint", "status"), [("domain-tools", "unverified"), ("runtime", "passed")]
)
def test_tools_checkpoint_writes_loadable_definitions(
    tmp_path: Path,
    generation_config: Path,
    checkpoint: str,
    status: str,
) -> None:
    business = tmp_path / "business.yaml"
    business.write_text(
        (CONFIGS / "examples" / "retail.yaml").read_text(encoding="utf-8")
        + "\nentities:\n  - returns: Staff may directly edit only the return handling note.\n",
        encoding="utf-8",
    )
    generator = FixedGenerator(
        company_profile("Harbor Retail", "support", "help_customers"),
        {
            "services": [
                {"id": "mail", "category": "email", "purpose": "Contact customers"},
                {
                    "id": "chat",
                    "category": "team_messaging",
                    "purpose": "Coordinate requests",
                },
            ]
        },
        domain={
            "entities": {
                "returns": {
                    "fields": {
                        "handling_note": {"type": "string", "required": False},
                        "status": {
                            "type": "enum",
                            "values": ["received", "approved"],
                            "required": True,
                        },
                    }
                }
            },
            "writable_fields": {"returns": ["handling_note"]},
        },
        tools={
            "tools": [
                {
                    "id": "returns.get",
                    "operation": "get",
                    "entity": "returns",
                    "read_fields": ["status"],
                },
                {
                    "id": "returns.search",
                    "operation": "search",
                    "entity": "returns",
                    "read_fields": ["id"],
                    "filter_fields": ["status"],
                },
                {
                    "id": "returns.update_handling_note",
                    "operation": "update",
                    "entity": "returns",
                    "read_fields": ["id", "handling_note"],
                    "write_fields": ["handling_note"],
                },
            ]
        },
    )
    output = asyncio.run(
        generate_world(
            business=business,
            providers=CONFIGS / "providers.yaml",
            until=checkpoint,
            config=generation_config,
            output_dir=tmp_path / "retail",
            generator=generator,
        )
    )

    definitions_file = output / "domain_tools.jsonl"
    domain = DomainModel.model_validate_json(
        (output / "domain_model.json").read_bytes()
    )
    assert domain.writable_fields == {"returns": ["handling_note"]}
    registry = DomainToolRegistry(
        domain, load_domain_tool_definitions(definitions_file)
    )
    assert [spec.id for spec in registry.tools()] == [
        "returns.get",
        "returns.search",
        "returns.update_handling_note",
    ]
    assert generator.domain_prompt is not None
    assert (
        "Staff may directly edit only the return handling note."
        in generator.domain_prompt
    )
    assert generator.tool_prompt is not None
    assert '"writable_fields"' in generator.tool_prompt
    assert "provider_seed_schema" not in generator.tool_prompt
    manifest = WorldManifest.model_validate_json(
        (output / "manifest.json").read_bytes()
    )
    assert (
        manifest.artifact_hashes[definitions_file.name]
        == sha256(definitions_file.read_bytes()).hexdigest()
    )
    assert manifest.model_versions["domain_tools"] == "fixed-response"
    assert "domain_tools" in manifest.prompt_versions
    assert manifest.status == status
    if checkpoint == "runtime":
        seed = {"returns": [{"id": "R1", "status": "received"}]}
        with load_world(output).open_session(domain_seed=seed) as session:
            ids = {tool.id for tool in session.tools()}
            assert {
                "returns.get",
                "returns.update_handling_note",
                "mail.gmail_get_email_by_id",
            } <= ids
            page = session.execute(
                "returns.search", {"filters": {"status": "received"}}
            )
            assert page.success and page.payload == {
                "records": [{"id": "R1"}],
                "next_after_id": None,
            }
            result = session.execute(
                "returns.update_handling_note",
                {
                    "id": "R1",
                    "changes": {"handling_note": "Package checked"},
                },
            )
            assert result.success
            assert session.state()["domain"]["returns"] == [
                {"id": "R1", "handling_note": "Package checked", "status": "received"}
            ]
