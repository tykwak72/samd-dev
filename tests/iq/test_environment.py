import importlib
import os
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

pytestmark = pytest.mark.iq

REPO_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_DOCS = ("URS", "RISK", "SPEC", "VER")


def _major_version(package_name: str) -> int:
    return int(version(package_name).split(".")[0])


def test_python_version() -> None:
    assert sys.version_info >= (3, 11), f"Python >=3.11 required, found {sys.version}"


def test_core_dependencies() -> None:
    assert _major_version("doorstop") == 3
    assert _major_version("PyYAML") == 6
    assert _major_version("pytest") == 8


def test_doorstop_cli_available() -> None:
    assert shutil.which("doorstop") is not None, "doorstop CLI not found on PATH"


def test_core_package_importable() -> None:
    module = importlib.import_module("core")
    assert module is not None


def test_doorstop_tree_structure() -> None:
    reqs_root = REPO_ROOT / "docs" / "reqs"
    for doc in REQUIRED_DOCS:
        config = reqs_root / doc / ".doorstop.yml"
        assert config.is_file(), f"Missing Doorstop document config: {config}"


@pytest.mark.skipif(
    bool(os.environ.get("CI")),
    reason="Git hooks are not required in CI",
)
def test_git_hooks_path_configured() -> None:
    result = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    hooks_path = result.stdout.strip()
    assert result.returncode == 0 and hooks_path == ".githooks", (
        f"Expected git core.hooksPath='.githooks', got '{hooks_path or '<unset>'}'"
    )
