"""Performance Qualification (PQ) end-to-end workflow tests for samd-dev.

Validates authoring, pre-commit gating, human doorstop review, attribute-level
hash invalidation (suspect detection), strict release gating, and RTM export
inside an isolated Git repository.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import doorstop
import pytest
import yaml

pytestmark = pytest.mark.pq

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_PREFIXES: tuple[str, ...] = ("URS", "RISK", "SPEC", "VER")


def _isolated_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    venv_bin = str(Path(sys.executable).parent)
    env["PATH"] = f"{venv_bin}{os.pathsep}{env.get('PATH', '')}"
    return env


def _run(
    cmd: list[str], cwd: Path, *, check: bool = True
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        cmd,
        cwd=cwd,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode != 0:
        raise AssertionError(
            f"Command {cmd!r} failed (rc={result.returncode})\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
    return result


def _update_yaml(path: Path, **updates: Any) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data.update(updates)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@pytest.fixture
def pq_repo(tmp_path: Path) -> Path:
    """Create an isolated Git repository mirroring samd-dev's core, hook, and configs."""
    repo = tmp_path / "samd-dev-pq"
    repo.mkdir()

    # Copy deterministic enforcement artifacts and document configs from live repo
    shutil.copy2(REPO_ROOT / "pyproject.toml", repo / "pyproject.toml")
    shutil.copy2(REPO_ROOT / "AGENTS.md", repo / "AGENTS.md")
    shutil.copytree(
        REPO_ROOT / "core",
        repo / "core",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )

    hook_dst = repo / ".githooks" / "pre-commit"
    hook_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / ".githooks" / "pre-commit", hook_dst)
    hook_dst.chmod(0o755)

    for prefix in DOC_PREFIXES:
        src = REPO_ROOT / "docs" / "reqs" / prefix / ".doorstop.yml"
        dst = repo / "docs" / "reqs" / prefix / ".doorstop.yml"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    # Minimal IQ & OQ test targets inside sandbox so pre-commit pytest and VER001 pass
    iq_file = repo / "tests" / "iq" / "test_sandbox_iq.py"
    iq_file.parent.mkdir(parents=True, exist_ok=True)
    iq_file.write_text(
        "import pytest\n\n@pytest.mark.iq\ndef test_sandbox_env():\n    assert True\n",
        encoding="utf-8",
    )

    oq_file = repo / "tests" / "oq" / "test_sandbox_oq.py"
    oq_file.parent.mkdir(parents=True, exist_ok=True)
    oq_file.write_text(
        "import pytest\n\n@pytest.mark.oq\ndef test_sandbox_gate():\n    assert True\n",
        encoding="utf-8",
    )

    # Initialize isolated Git repository with active pre-commit hook
    _run(["git", "init"], cwd=repo)
    _run(["git", "config", "user.name", "PQ Validator"], cwd=repo)
    _run(["git", "config", "user.email", "pq@example.com"], cwd=repo)
    _run(["git", "config", "commit.gpgsign", "false"], cwd=repo)
    _run(["git", "config", "core.hooksPath", ".githooks"], cwd=repo)

    _run(["git", "add", "."], cwd=repo)
    _run(["git", "commit", "--no-verify", "-m", "chore: initialize PQ sandbox"], cwd=repo)
    return repo


def _author_valid_chain(repo: Path) -> None:
    """Author URS001 -> RISK001/002 -> SPEC001/002 -> VER001/002 via doorstop CLI."""
    for prefix in ("URS", "RISK", "RISK", "SPEC", "SPEC", "VER", "VER"):
        _run(["doorstop", "add", prefix], cwd=repo)

    reqs = repo / "docs" / "reqs"
    _update_yaml(
        reqs / "URS" / "URS001.yml",
        category="compliance",
        rationale="Enforce deterministic FDA CSA traceability across SaMD artifacts.",
        text="The system shall validate bidirectional requirement traceability.",
    )
    _update_yaml(
        reqs / "RISK" / "RISK001.yml",
        links=["URS001"],
        csa_risk="high",
        impact="Unverified code could enter a qualified release baseline.",
        mitigation_type="technical_control",
        text="Broken requirement links could bypass release verification.",
    )
    _update_yaml(
        reqs / "RISK" / "RISK002.yml",
        links=["URS001"],
        csa_risk="high",
        impact="Clinically inaccurate requirements drafted by an agent.",
        mitigation_type="human_review",
        text="LLM-generated text may misstate regulatory intent.",
    )
    _update_yaml(
        reqs / "SPEC" / "SPEC001.yml",
        links=["URS001", "RISK001"],
        component="core",
        deterministic=True,
        text="check_invariants.py enforces INV-001 through INV-006 deterministically.",
    )
    _update_yaml(
        reqs / "SPEC" / "SPEC002.yml",
        links=["URS001", "RISK002"],
        component="runtime",
        deterministic=False,
        text="Human reviewer audits authored requirements before executing doorstop review.",
    )
    _update_yaml(
        reqs / "VER" / "VER001.yml",
        links=["SPEC001"],
        ver_type="OQ",
        assurance_method="scripted",
        test_ref="tests/oq/test_sandbox_oq.py::test_sandbox_gate",
        text="Automated verification of deterministic gate enforcement.",
    )
    _update_yaml(
        reqs / "VER" / "VER002.yml",
        links=["SPEC002"],
        ver_type="OQ",
        assurance_method="unscripted",
        test_ref="",
        text="Human inspection checklist confirming regulatory accuracy prior to sign-off.",
    )


def test_pq_end_to_end_authoring_commit_review_and_release_gate(pq_repo: Path) -> None:
    _author_valid_chain(pq_repo)

    # Strict release gate must reject unreviewed items (INV-006)
    strict_before = _run(
        [sys.executable, "core/check_invariants.py"], cwd=pq_repo, check=False
    )
    assert strict_before.returncode == 1
    assert "[INV-006]" in strict_before.stderr

    # Agent local commit must succeed via .githooks/pre-commit without auto-stamping reviewed
    _run(["git", "add", "docs/reqs"], cwd=pq_repo)
    _run(["git", "commit", "-m", "feat: author initial requirement chain"], cwd=pq_repo)

    strict_after_commit = _run(
        [sys.executable, "core/check_invariants.py"], cwd=pq_repo, check=False
    )
    assert strict_after_commit.returncode == 1
    assert "[INV-006]" in strict_after_commit.stderr

    # Human review stamps items and links, then commits the approved baseline
    _run(["doorstop", "review", "all"], cwd=pq_repo)
    _run(["doorstop", "clear", "all"], cwd=pq_repo)
    _run(["git", "add", "docs/reqs"], cwd=pq_repo)
    _run(["git", "commit", "-m", "chore: human review baseline"], cwd=pq_repo)

    # Strict release gate must pass on clean tree with zero silent file mutations
    strict_after = _run([sys.executable, "core/check_invariants.py"], cwd=pq_repo)
    assert strict_after.returncode == 0
    _run(["doorstop", "-F", "-e"], cwd=pq_repo)
    _run(["git", "diff", "--exit-code"], cwd=pq_repo)


def test_pq_pre_commit_blocks_invariant_violation(pq_repo: Path) -> None:
    _author_valid_chain(pq_repo)
    _update_yaml(
        pq_repo / "docs" / "reqs" / "VER" / "VER001.yml",
        test_ref="tests/oq/test_sandbox_oq.py::test_does_not_exist",
    )

    head_before = _run(["git", "rev-parse", "HEAD"], cwd=pq_repo).stdout.strip()
    _run(["git", "add", "docs/reqs"], cwd=pq_repo)
    commit_res = _run(
        ["git", "commit", "-m", "feat: broken test_ref"], cwd=pq_repo, check=False
    )

    assert commit_res.returncode != 0
    assert "[INV-005] VER001:" in (commit_res.stdout + commit_res.stderr)
    head_after = _run(["git", "rev-parse", "HEAD"], cwd=pq_repo).stdout.strip()
    assert head_after == head_before


def test_pq_attribute_edit_invalidates_review_and_triggers_suspect(
    pq_repo: Path,
) -> None:
    _author_valid_chain(pq_repo)
    _run(["doorstop", "review", "all"], cwd=pq_repo)
    _run(["doorstop", "clear", "all"], cwd=pq_repo)

    # 1. Editing a reviewed custom attribute (csa_risk) must invalidate RISK001 review stamp
    _update_yaml(
        pq_repo / "docs" / "reqs" / "RISK" / "RISK001.yml",
        csa_risk="low",
    )
    tree = doorstop.build(cwd=str(pq_repo))
    assert tree.find_item("RISK001").reviewed is False

    ds_attr = _run(["doorstop", "-F", "-e"], cwd=pq_repo, check=False)
    assert ds_attr.returncode != 0
    assert "RISK001" in (ds_attr.stdout + ds_attr.stderr)

    # 2. Editing parent URS001 text must mark downstream links as suspect
    _update_yaml(
        pq_repo / "docs" / "reqs" / "URS" / "URS001.yml",
        text="The system shall strictly enforce bidirectional traceability and review stamps.",
    )
    tree = doorstop.build(cwd=str(pq_repo))
    assert tree.find_item("URS001").reviewed is False
    assert tree.find_item("SPEC001").cleared is False

    ds_suspect = _run(["doorstop", "-F", "-e"], cwd=pq_repo, check=False)
    assert ds_suspect.returncode != 0
    assert "suspect" in (ds_suspect.stdout + ds_suspect.stderr).lower()

    # 3. Human re-review & clear restores clean strict state
    _run(["doorstop", "review", "all"], cwd=pq_repo)
    _run(["doorstop", "clear", "all"], cwd=pq_repo)
    tree = doorstop.build(cwd=str(pq_repo))
    assert tree.find_item("RISK001").reviewed is True
    assert tree.find_item("URS001").reviewed is True
    assert tree.find_item("SPEC001").cleared is True
    _run(["doorstop", "-F", "-e"], cwd=pq_repo)


def test_pq_publish_generates_rtm_artifacts(pq_repo: Path, tmp_path: Path) -> None:
    _author_valid_chain(pq_repo)
    _run(["doorstop", "review", "all"], cwd=pq_repo)
    _run(["doorstop", "clear", "all"], cwd=pq_repo)

    out_dir = tmp_path / "rtm_export"
    _run(["doorstop", "publish", "all", str(out_dir), "--markdown"], cwd=pq_repo)

    for prefix, expected_uid in (
        ("URS", "URS001"),
        ("RISK", "RISK001"),
        ("SPEC", "SPEC001"),
        ("VER", "VER001"),
    ):
        md_file = out_dir / f"{prefix}.md"
        assert md_file.is_file()
        assert expected_uid in md_file.read_text(encoding="utf-8")
