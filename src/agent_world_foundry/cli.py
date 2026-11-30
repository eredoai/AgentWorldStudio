"""Discover providers and generate business worlds."""

import argparse
import asyncio
import json
import os
import sys
from importlib.util import find_spec
from pathlib import Path
from typing import get_args

import yaml
from pydantic import JsonValue

from .app_providers import ProviderUnavailable, get_provider, list_providers
from .models import WorldGenerationCheckpoint
from .runtime.world import approve_world_permissions


def _list_providers(_: argparse.Namespace) -> JsonValue:
    return [provider.model_dump(mode="json") for provider in list_providers()]


def _list_apps(args: argparse.Namespace) -> JsonValue:
    provider_ids = (
        [args.provider]
        if args.provider is not None
        else [provider.id for provider in list_providers() if provider.available]
    )
    if not provider_ids:
        raise ProviderUnavailable(
            "no provider is installed. Run awf providers list to see registered providers"
        )
    return [
        app.model_dump(mode="json", exclude={"tools", "seed_schema"})
        for provider_id in provider_ids
        for app in get_provider(provider_id).list_apps()
    ]


def _inspect_app(args: argparse.Namespace) -> JsonValue:
    provider = get_provider(args.provider)
    for app in provider.list_apps():
        if app.app_id == args.app:
            details = app.model_dump(mode="json", exclude_none=True)
            details["provider_seed_schema"] = provider.seed_schema([app.app_id])
            return details
    raise ValueError(f"provider {provider.id!r} has no app {args.app!r}")


def _generate_world(args: argparse.Namespace) -> JsonValue:
    try:
        from .pipeline import generate_world
    except ModuleNotFoundError as error:
        if error.name not in {"httpx", "jinja2"}:
            raise
        raise ValueError(
            "Install generation support with uv run --extra generation"
        ) from error

    path = asyncio.run(
        generate_world(
            business=args.business,
            providers=args.providers,
            until=args.until,
            config=args.config,
            output_dir=args.output,
        )
    )
    return {"output": str(path)}


def _dashboard(args: argparse.Namespace) -> JsonValue:
    if find_spec("streamlit") is None:
        raise ValueError("Install dashboard support with uv run --extra dashboard")
    app = Path(__file__).parent / "dashboard" / "app.py"
    root = args.root.resolve()
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            # Headless skips Streamlit's first-run email prompt. Bind locally only.
            "--server.headless=true",
            "--server.address=localhost",
            "--browser.gatherUsageStats=false",
            "--theme.base=dark",
            "--theme.primaryColor=#38BDF8",
            "--theme.backgroundColor=#0B1120",
            "--theme.secondaryBackgroundColor=#141E30",
            "--theme.textColor=#E2E8F0",
            str(app),
            "--",
            "--root",
            str(root),
        ],
    )


def _approve_permissions(args: argparse.Namespace) -> JsonValue:
    manifest = approve_world_permissions(args.world, args.revision)
    return {
        "world": str(args.world),
        "reviewed_permissions_revision": manifest.reviewed_permissions_revision,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="awf", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    providers = commands.add_parser("providers", help="Discover registered providers")
    provider_commands = providers.add_subparsers(required=True)
    list_providers_command = provider_commands.add_parser(
        "list", help="Show provider availability"
    )
    list_providers_command.set_defaults(run=_list_providers)

    apps = commands.add_parser("apps", help="Discover apps and native tools")
    app_commands = apps.add_subparsers(required=True)
    list_apps = app_commands.add_parser("list", help="List available apps")
    list_apps.add_argument("--provider", help="Filter apps to one provider")
    list_apps.set_defaults(run=_list_apps)
    inspect_app = app_commands.add_parser(
        "inspect", help="Show app tools and seed schema"
    )
    inspect_app.add_argument("app", help="Provider app ID")
    inspect_app.add_argument("--provider", required=True, help="Provider ID")
    inspect_app.set_defaults(run=_inspect_app)

    generate = commands.add_parser(
        "generate-world", help="Generate a world through a checkpoint"
    )
    generate.add_argument("--business", required=True, help="Business YAML file")
    generate.add_argument("--providers", required=True, help="Provider YAML file")
    generate.add_argument("--config", help="Generation YAML file")
    generate.add_argument("--output", help="New directory for generated artifacts")
    generate.add_argument(
        "--until",
        choices=get_args(WorldGenerationCheckpoint),
        required=True,
        help="Generation checkpoint",
    )
    generate.set_defaults(run=_generate_world)

    approve = commands.add_parser(
        "approve-permissions", help="Record permission review for a world revision"
    )
    approve.add_argument(
        "--world", type=Path, required=True, help="Path to the world bundle"
    )
    approve.add_argument(
        "--revision",
        required=True,
        help="Exact world revision whose permissions were reviewed",
    )
    approve.set_defaults(run=_approve_permissions)

    dashboard = commands.add_parser(
        "dashboard", help="Open the read-only world and evaluation workspace"
    )
    dashboard.add_argument(
        "--root",
        type=Path,
        default=Path("outputs"),
        help="Workspace containing worlds, task plans, bundles, and evaluation artifacts",
    )
    dashboard.set_defaults(run=_dashboard)

    args = parser.parse_args(argv)
    try:
        output = args.run(args)
    except (ProviderUnavailable, ValueError, OSError, yaml.YAMLError) as exc:
        parser.exit(1, f"awf: {exc}\n")
    print(json.dumps(output, indent=2))
