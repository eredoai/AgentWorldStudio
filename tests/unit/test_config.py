import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from yaml.constructor import ConstructorError

from agent_world_foundry.config import (
    BusinessSpec,
    ProviderSettings,
    parse_world_config,
)
from agent_world_foundry.models import GenerationConfig

CONFIGS = Path(__file__).resolve().parents[2] / "configs"
BRIEF = {"name": "Atlas", "description": "Freight forwarding."}


def test_load_examples() -> None:
    world = parse_world_config((CONFIGS / "examples/logistics.yaml").read_bytes())
    logistics = world.business
    retail = parse_world_config(
        (CONFIGS / "examples/retail.yaml").read_bytes()
    ).business

    assert logistics.name == "atlas_logistics"
    assert logistics.entities is not None
    assert [(entity.name, entity.description) for entity in logistics.entities] == [
        ("customers", None),
        ("products", None),
        (
            "orders",
            "Each order belongs to one customer. Dispatchers may directly edit only the delivery notes on an order.",
        ),
        ("order_lines", "Each line links an order to a product."),
    ]
    assert logistics.scale is not None and logistics.scale.employees == 10
    assert BusinessSpec.model_validate_json(logistics.model_dump_json()) == logistics
    assert retail.entities is None
    assert logistics.applications.required == ["email", "team_messaging"]
    assert retail.applications.required == logistics.applications.required
    assert retail.applications.preferred == ["crm"]
    messaging = world.application_mapping["team_messaging"]
    assert messaging.app == "slack"
    assert messaging.provider == "automationbench"
    assert world.application_mapping["crm"].app == "hubspot"
    assert world.providers["automationbench"] == ProviderSettings(
        enabled=True, config={}
    )
    assert world.run.until == "runtime" and world.run.output is None

    env0 = parse_world_config((CONFIGS / "examples/logistics.env0.yaml").read_bytes())
    assert env0.business == logistics
    assert set(env0.providers) == {"env0"}
    assert {mapping.app for mapping in env0.application_mapping.values()} == {
        "gmail",
        "slack",
    }


def test_business_applications_reject_provider_mappings() -> None:
    with pytest.raises(ValidationError, match=r"applications\.required\.0"):
        BusinessSpec.model_validate(
            {
                **BRIEF,
                "applications": {
                    "required": [{"app": "slack", "provider": "automationbench"}]
                },
            }
        )


def test_business_requires_only_name_and_description() -> None:
    business = BusinessSpec.model_validate(
        {"name": "Harbor Retail", "description": "Specialty retailer."}
    )
    assert business.name == "Harbor Retail"
    assert business.entities is None
    assert business.policies == []
    assert business.scale is None


def test_rejects_malformed_entity_entry() -> None:
    with pytest.raises(ValidationError, match=r"entities\.0"):
        BusinessSpec.model_validate(
            {**BRIEF, "entities": [{"orders": "Orders", "products": "Products"}]}
        )


def test_rejects_duplicate_entity_names() -> None:
    with pytest.raises(ValidationError, match="entity names must be unique"):
        BusinessSpec.model_validate(
            {**BRIEF, "entities": ["orders", {"orders": "All customer orders."}]}
        )


def test_policies_keep_exact_text_and_require_unique_ids() -> None:
    rule = {
        "id": "refund_approval",
        "text": "  Obtain manager approval.\nThen contact the customer.\n",
    }
    business = BusinessSpec.model_validate({**BRIEF, "policies": [rule]})
    assert business.policies[0].model_dump() == rule

    with pytest.raises(ValidationError, match="policy IDs must be unique"):
        BusinessSpec.model_validate({**BRIEF, "policies": [rule, rule]})


def test_rejects_negative_scale_count() -> None:
    with pytest.raises(ValidationError, match=r"scale\.employees"):
        BusinessSpec.model_validate({**BRIEF, "scale": {"employees": -1}})


def test_rejects_mapping_to_undeclared_provider() -> None:
    with pytest.raises(ValidationError, match="unknown provider 'typo'"):
        parse_world_config(
            b"business: {name: Atlas, description: Freight forwarder.}\n"
            b"providers: {sandbox: {}}\n"
            b"application_mapping: {email: {provider: typo, app: gmail}}\n"
            b"generation: {}\nrun: {until: services}\n"
        )


def test_yaml_rejects_duplicate_mapping_keys() -> None:
    with pytest.raises(ConstructorError, match="duplicate key 'orders'"):
        parse_world_config(
            b"business:\n  name: Atlas\n  description: Freight forwarder.\n"
            b"  entities:\n    - orders: Original description.\n"
            b"      orders: Duplicate description.\n"
        )


def test_yaml_rejects_python_specific_tags() -> None:
    with pytest.raises(ConstructorError, match="could not determine a constructor"):
        parse_world_config(b"!!python/tuple [Atlas, Freight forwarder]\n")


def test_generation_defaults_and_complete_overrides() -> None:
    defaults = GenerationConfig()
    with pytest.raises(
        ValueError,
        match=r"Configure generation\.models\.services or generation\.models\.default",
    ):
        defaults.model_for("services")

    world = parse_world_config((CONFIGS / "examples/logistics.yaml").read_bytes())
    raw = world.model_dump(mode="json", exclude_none=True)
    raw["generation"]["models"]["company"] = {
        "model": "other-company-model",
        "base_url": "https://models.example.test/v1",
        "api_key_env": "COMPANY_MODEL_API_KEY",
        "temperature": 0.4,
    }
    config = parse_world_config(json.dumps(raw).encode()).generation
    assert config.model_for("company").api_key_env == "COMPANY_MODEL_API_KEY"
    assert config.model_for("services").api_key_env == "GENERATION_API_KEY"

    raw["generation"]["models"]["company"] = {"model": "selected-model"}
    with pytest.raises(ValidationError, match=r"models\.company"):
        parse_world_config(json.dumps(raw).encode())


@pytest.mark.parametrize("run", [b"{}", b"{until: domain_model}"])
def test_world_config_requires_a_valid_run_checkpoint(run: bytes) -> None:
    with pytest.raises(ValidationError, match=r"run\.until"):
        parse_world_config(
            b"business: {name: Atlas, description: Freight forwarder.}\n"
            b"providers: {}\ngeneration: {}\nrun: " + run
        )
