"""Contrato do manifesto de plugin (o Rafael não carrega plugins nesta fase)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from rafael.plugins.manifest import PluginManifest


def manifest(**overrides: Any) -> PluginManifest:
    data: dict[str, Any] = {
        "name": "example_plugin",
        "version": "1.0.0",
        "origin": "local",
        "sha256": "a" * 64,
        "permissions": ["notes:read"],
        "tools": ["example_tool"],
        "dependencies": ["requests==2.32.3"],
        "rafael_min_version": "0.1.0",
        "rafael_max_version": "0.9.0",
    }
    data.update(overrides)
    return PluginManifest.model_validate(data)


def test_valid_manifest() -> None:
    m = manifest()
    assert m.is_compatible_with("0.1.0")
    assert not m.is_compatible_with("1.0.0")


@pytest.mark.parametrize("origin", ["remote", "https://evil.example/plugin.zip", "pypi"])
def test_only_local_origin(origin: str) -> None:
    with pytest.raises(ValidationError):
        manifest(origin=origin)


@pytest.mark.parametrize("perm", ["shell:exec", "filesystem:*", "admin"])
def test_unknown_permissions_rejected(perm: str) -> None:
    with pytest.raises(ValidationError, match="desconhecidas"):
        manifest(permissions=[perm])


@pytest.mark.parametrize("dep", ["requests", "requests>=2", "requests==2.*",
                                 "x==1; os_name=='nt'", "git+https://evil/x.git"])
def test_dependencies_must_be_pinned(dep: str) -> None:
    with pytest.raises(ValidationError):
        manifest(dependencies=[dep])


@pytest.mark.parametrize("field", ["sha256", "version"])
def test_hash_and_version_format(field: str) -> None:
    with pytest.raises(ValidationError):
        manifest(**{field: "latest"})


def test_must_declare_tools_and_no_extra_fields() -> None:
    with pytest.raises(ValidationError):
        manifest(tools=[])
    with pytest.raises(ValidationError):
        manifest(tools=["Rm-Rf"])
    with pytest.raises(ValidationError):
        manifest(entrypoint="evil:run")
