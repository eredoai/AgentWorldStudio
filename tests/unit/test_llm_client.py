import asyncio
import json

import pytest
from pydantic import ValidationInfo, field_validator

from agent_world_studio.models import (
    ContractModel,
    DomainModel,
    DomainToolDefinition,
    ModelSettings,
)


@pytest.fixture
def model_settings(monkeypatch: pytest.MonkeyPatch) -> ModelSettings:
    monkeypatch.setenv("AGENT_WORLD_STUDIO_TEST_GENERATION_KEY", "test-key")
    return ModelSettings(
        model="test-model",
        base_url="https://model.example.test/v1",
        api_key_env="AGENT_WORLD_STUDIO_TEST_GENERATION_KEY",
        temperature=0.2,
    )


def test_structured_response_repairs_invalid_json_and_unavailable_category(
    model_settings: ModelSettings,
) -> None:
    httpx = pytest.importorskip("httpx")

    from agent_world_studio.llm.client import OpenAICompatibleGenerator

    class ServiceResponse(ContractModel):
        category: str

        @field_validator("category")
        @classmethod
        def check_available(cls, category: str, info: ValidationInfo) -> str:
            if category not in info.context["categories"]:
                raise ValueError("category is unavailable")
            return category

    responses = iter(("broken JSON", '{"category":"unknown"}', '{"category":"email"}'))
    requests = []

    def complete(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://model.example.test/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        requests.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": next(responses)}}]}
        )

    async def generate() -> ServiceResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(complete)) as client:
            return await OpenAICompatibleGenerator(client).generate(
                system_prompt="Return a JSON object.",
                user_prompt="Choose one catalog category.",
                response_model=ServiceResponse,
                settings=model_settings,
                validation_context={"categories": {"email"}},
            )

    assert asyncio.run(generate()).category == "email"
    assert len(requests) == 3
    assert requests[0]["response_format"] == {"type": "json_object"}
    assert requests[-1]["messages"][-2]["content"] == '{"category":"unknown"}'
    assert "category is unavailable" in requests[-1]["messages"][-1]["content"]


def test_domain_tool_generation_repairs_missing_write_coverage(
    model_settings: ModelSettings,
) -> None:
    httpx = pytest.importorskip("httpx")
    pytest.importorskip("jinja2")

    from agent_world_studio.generation.world.domain_tools import generate_domain_tools
    from agent_world_studio.llm.client import OpenAICompatibleGenerator

    fields = ["handling_note", "contact_note"]
    domain = DomainModel.model_validate(
        {
            "entities": {
                "returns": {
                    "fields": {
                        field: {"type": "string", "required": False} for field in fields
                    }
                }
            },
            "writable_fields": {"returns": fields},
        }
    )
    handling, contact = [
        {
            "id": f"returns.update_{field}",
            "entity": "returns",
            "operation": "update",
            "read_fields": ["id", "contact_note"],
            "write_fields": [field],
        }
        for field in fields
    ]
    responses = iter(({"tools": [handling]}, {"tools": [handling, contact]}))
    requests = []

    def complete(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        content = json.dumps(next(responses))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}}]}
        )

    async def generate() -> tuple[list[DomainToolDefinition], str]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(complete)) as client:
            return await generate_domain_tools(
                domain=domain,
                settings=model_settings,
                generator=OpenAICompatibleGenerator(client),
            )

    definitions, _ = asyncio.run(generate())
    assert [tool.write_fields for tool in definitions] == [
        ["handling_note"],
        ["contact_note"],
    ]
    assert len(requests) == 2
    assert "returns.contact_note" in requests[-1]["messages"][-1]["content"]
