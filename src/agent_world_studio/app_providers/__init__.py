"""Explicit registry for installed application providers."""

from collections.abc import Callable
from importlib.util import find_spec

from ..models import ContractModel
from .contracts import (
    AppProvider,
    ProviderSession,
    ProviderSessionClosed,
    ToolFailure,
    ToolSuccess,
)

__all__ = [
    "AppProvider",
    "ProviderInfo",
    "ProviderSession",
    "ProviderSessionClosed",
    "ProviderUnavailable",
    "ToolFailure",
    "ToolSuccess",
    "get_provider",
    "list_providers",
]


class ProviderUnavailable(RuntimeError):
    """Raised when an adapter's simulator is missing."""


class ProviderInfo(ContractModel):
    id: str
    available: bool


def _load_automationbench() -> AppProvider:
    from .automationbench import AutomationBenchProvider

    return AutomationBenchProvider()


def _load_env0() -> AppProvider:
    from .env0 import Env0Provider

    return Env0Provider()


_PROVIDERS: dict[str, tuple[tuple[str, ...], Callable[[], AppProvider]]] = {
    "automationbench": (("automationbench",), _load_automationbench),
    "env0": (("mock_gmail", "mock_slack"), _load_env0),
}


def list_providers() -> list[ProviderInfo]:
    return [
        ProviderInfo(
            id=provider_id,
            available=all(find_spec(module) is not None for module in modules),
        )
        for provider_id, (modules, _) in _PROVIDERS.items()
    ]


def get_provider(provider_id: str) -> AppProvider:
    entry = _PROVIDERS.get(provider_id)
    if entry is None:
        raise ValueError(f"unknown provider {provider_id!r}")
    modules, load = entry
    if any(find_spec(module) is None for module in modules):
        raise ProviderUnavailable(
            f"install provider {provider_id!r} with uv sync --locked --extra {provider_id}"
        )
    return load()
