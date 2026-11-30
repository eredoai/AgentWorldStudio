import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from yaml.constructor import ConstructorError

from agent_world_foundry.config import (
    BusinessSpec,
    ProviderSettings,
    load_business_spec,
    load_generation_config,
    load_providers_config,
)

CONFIGS = Path(__file__).resolve().parents[2] / "configs"
BRIEF = {"name": "Atlas", "description": "Freight forwarding."}


def test_load_examples() -> None:
    logistics = load_business_spec(CONFIGS / "examples/logistics.yaml")
    retail = load_business_spec(CONFIGS / "examples/retail.yaml")
    providers = load_providers_config(CONFIGS / "providers.yaml")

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
    messaging = providers.application_mapping["team_messaging"]
    assert messaging.app == "slack"
    assert messaging.provider == "automationbench"
    assert providers.application_mapping["crm"].app == "hubspot"
    assert providers.providers["automationbench"] == ProviderSettings(
        enabled=True, config={}
    )


def test_business_applications_reject_provider_mappings(tmp_path: Path) -> None:
    path = tmp_path / "business.yaml"
    path.write_text(
        "name: Harbor Retail\ndescription: Specialty retailer.\napplications:\n"
        "  required:\n    - app: slack\n      provider: automationbench\n",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match=r"applications\.required\.0"):
        load_business_spec(path)


def test_business_requires_only_name_and_description(tmp_path: Path) -> None:
    path = tmp_path / "business.yaml"
    path.write_text(
        "name: Harbor Retail\ndescription: Specialty retailer.\n", encoding="utf-8"
    )

    business = load_business_spec(path)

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


def test_rejects_mapping_to_undeclared_provider(tmp_path: Path) -> None:
    path = tmp_path / "providers.yaml"
    path.write_text(
        "providers: {sandbox: {}}\napplication_mapping: {email: {provider: typo, app: gmail}}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="unknown provider 'typo'"):
        load_providers_config(path)


def test_yaml_rejects_duplicate_mapping_keys(tmp_path: Path) -> None:
    path = tmp_path / "business.yaml"
    path.write_text(
        "name: Atlas\ndescription: Freight forwarder.\nentities:\n"
        "  - orders: Original description.\n    orders: Duplicate description.\n",
        encoding="utf-8",
    )
    with pytest.raises(ConstructorError, match="duplicate key 'orders'"):
        load_business_spec(path)


def test_yaml_rejects_python_specific_tags(tmp_path: Path) -> None:
    path = tmp_path / "business.yaml"
    path.write_text("!!python/tuple [Atlas, Freight forwarder]\n", encoding="utf-8")
    with pytest.raises(ConstructorError, match="could not determine a constructor"):
        load_business_spec(path)


def test_generation_defaults_and_complete_overrides(tmp_path: Path) -> None:
    defaults = load_generation_config()
    with pytest.raises(
        ValueError, match=r"Configure models\.services or models\.default"
    ):
        defaults.model_for("services")

    path = tmp_path / "generation.yaml"
    config = load_generation_config(CONFIGS / "generation.yaml")
    raw = config.model_dump(mode="json", exclude_none=True)
    raw["models"]["company"] = {
        "model": "other-company-model",
        "base_url": "https://models.example.test/v1",
        "api_key_env": "COMPANY_MODEL_API_KEY",
        "temperature": 0.4,
    }
    path.write_text(json.dumps(raw), encoding="utf-8")
    config = load_generation_config(path)
    assert config.model_for("company").api_key_env == "COMPANY_MODEL_API_KEY"
    assert config.model_for("services").api_key_env == "GENERATION_API_KEY"

    path.write_text("models: {company: {model: selected-model}}\n", encoding="utf-8")
    with pytest.raises(ValidationError, match=r"models\.company"):
        load_generation_config(path)
