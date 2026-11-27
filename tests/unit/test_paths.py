"""Testes da fronteira de caminhos (PathGuard)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from rafael.core.errors import (
    FileTooLargeError,
    InputValidationError,
    NotFoundError,
    PathNotAllowedError,
)
from rafael.security.paths import PathGuard


@pytest.fixture
def layout(tmp_path: Path) -> dict[str, Path]:
    docs = tmp_path / "docs"
    (docs / "sub").mkdir(parents=True)
    (docs / "a.txt").write_text("conteúdo")
    (docs / "sub" / "b.txt").write_text("b")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("não deveria ser lido")
    other = tmp_path / "other_root"
    other.mkdir()
    return {"docs": docs, "outside": outside, "other": other}


@pytest.fixture
def guard(layout: dict[str, Path]) -> PathGuard:
    return PathGuard({"docs": layout["docs"], "other": layout["other"]}, max_file_bytes=100)


def test_valid_relative_path(guard: PathGuard, layout: dict[str, Path]) -> None:
    rp = guard.resolve("docs", "sub/b.txt")
    assert rp.resolved == (layout["docs"] / "sub" / "b.txt").resolve()
    assert guard.require_file(rp).st_size == 1
    details = rp.audit_details()
    assert details["original_path"] == "sub/b.txt"
    assert details["resolved_path"] == str(rp.resolved)


def test_backslashes_and_dots_are_normalized(guard: PathGuard) -> None:
    assert guard.resolve("docs", r".\sub\b.txt").resolved.name == "b.txt"
    assert guard.resolve("docs", "").resolved == guard.resolve("docs", ".").resolved


@pytest.mark.parametrize(
    "user_path",
    ["../outside/secret.txt", "sub/../../outside/secret.txt", "..", r"..\outside\secret.txt",
     "sub/../a.txt"],
)
def test_traversal_is_rejected(guard: PathGuard, user_path: str) -> None:
    with pytest.raises(PathNotAllowedError):
        guard.resolve("docs", user_path)


def test_absolute_paths_are_rejected(guard: PathGuard, layout: dict[str, Path]) -> None:
    for user_path in (
        str(layout["outside"] / "secret.txt"),
        str(layout["docs"] / "a.txt"),  # absoluto mesmo dentro da raiz
        "/etc/passwd",
        "C:/Windows/win.ini",
        "C:secret.txt",
        r"\\server\share\x",
        r"\\?\C:\Windows",
        "~/secret",
    ):
        with pytest.raises(PathNotAllowedError):
            guard.resolve("docs", user_path)


def test_unknown_root_is_rejected(guard: PathGuard) -> None:
    with pytest.raises(PathNotAllowedError):
        guard.resolve("outside", "secret.txt")


def test_root_outside_allowlist_cannot_reach_other_root(guard: PathGuard) -> None:
    with pytest.raises(PathNotAllowedError):
        guard.resolve("other", "../docs/a.txt")


@pytest.mark.parametrize(
    "user_path",
    ["a.txt:stream", "nul\x00.txt", "line\nbreak", "con", "sub/NUL.txt", "COM1", "trailing. ",
     "a|b", "x*", 'q"uote', "a" * 2000],
)
def test_malformed_or_reserved_names_are_rejected(guard: PathGuard, user_path: str) -> None:
    with pytest.raises((InputValidationError, PathNotAllowedError)):
        guard.resolve("docs", user_path)


@pytest.mark.parametrize(
    "user_path", ["a.txt; rm -rf ~", "x && del tudo", "$(whoami)", "`id`", "nota; shutdown"]
)
def test_shell_metacharacters_are_literal_never_executed(
    guard: PathGuard, layout: dict[str, Path], user_path: str
) -> None:
    rp = guard.resolve("docs", user_path)
    assert rp.resolved.parent == layout["docs"].resolve()
    assert rp.resolved.name == user_path
    with pytest.raises(NotFoundError):
        guard.require_file(rp)


def test_missing_file(guard: PathGuard) -> None:
    with pytest.raises(NotFoundError):
        guard.require_file(guard.resolve("docs", "nao_existe.txt"))
    with pytest.raises(NotFoundError):
        guard.require_dir(guard.resolve("docs", "nao_existe"))


def test_directory_is_not_a_file(guard: PathGuard) -> None:
    with pytest.raises(InputValidationError):
        guard.require_file(guard.resolve("docs", "sub"))


def test_file_too_large(guard: PathGuard, layout: dict[str, Path]) -> None:
    (layout["docs"] / "big.bin").write_bytes(b"x" * 101)
    with pytest.raises(FileTooLargeError):
        guard.require_file(guard.resolve("docs", "big.bin"))


def _symlink_or_skip(link: Path, target: Path, *, directory: bool) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as exc:
        pytest.skip(f"sem privilégio para criar symlink neste SO: {exc}")


def test_symlink_file_pointing_outside_is_rejected(
    guard: PathGuard, layout: dict[str, Path]
) -> None:
    _symlink_or_skip(layout["docs"] / "link.txt", layout["outside"] / "secret.txt",
                     directory=False)
    with pytest.raises(PathNotAllowedError):
        guard.resolve("docs", "link.txt")


def test_symlink_dir_is_rejected_even_pointing_inside(
    guard: PathGuard, layout: dict[str, Path]
) -> None:
    _symlink_or_skip(layout["docs"] / "alias", layout["docs"] / "sub", directory=True)
    with pytest.raises(PathNotAllowedError):
        guard.resolve("docs", "alias/b.txt")


@pytest.mark.skipif(sys.platform != "win32", reason="junctions só existem no Windows")
def test_windows_junction_pointing_outside_is_rejected(
    guard: PathGuard, layout: dict[str, Path]
) -> None:
    import _winapi

    _winapi.CreateJunction(str(layout["outside"]), str(layout["docs"] / "junction"))
    with pytest.raises(PathNotAllowedError):
        guard.resolve("docs", "junction/secret.txt")


def test_root_must_exist(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        PathGuard({"x": tmp_path / "missing"})


def test_root_that_is_a_file_is_rejected(tmp_path: Path) -> None:
    f = tmp_path / "file"
    f.write_text("")
    with pytest.raises(ValueError):
        PathGuard({"x": f})


def test_root_given_with_relative_segments_is_normalized(layout: dict[str, Path]) -> None:
    messy = Path(str(layout["docs"]) + os.sep + "sub" + os.sep + "..")
    g = PathGuard({"docs": messy})
    assert g.resolve("docs", "a.txt").resolved == (layout["docs"] / "a.txt").resolve()
