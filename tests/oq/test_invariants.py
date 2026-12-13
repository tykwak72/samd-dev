"""Operational Qualification (OQ) tests for core/check_invariants.py.

Verifies normal repository acceptance and isolated rejection of INV-001 through INV-006.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import yaml

from core.check_invariants import check_repository, main

pytestmark = pytest.mark.oq

BASE_CONFIGS: dict[str, dict[str, Any]] = {
    "URS": {
        "settings": {"digits": 3, "itemformat": "yaml", "prefix": "URS", "sep": ""},
        "attributes": {
            "defaults": {"category": "functional", "rationale": ""},
            "publish": ["category", "rationale"],
            "reviewed": ["category", "rationale"],
        },
    },
    "RISK": {
        "settings": {
            "digits": 3,
            "itemformat": "yaml",
            "parent": "URS",
            "prefix": "RISK",
            "sep": "",
        },
        "attributes": {
            "defaults": {
                "csa_risk": "high",
                "impact": "",
                "mitigation_type": "technical_control",
            },
            "publish": ["csa_risk", "impact", "mitigation_type"],
            "reviewed": ["csa_risk", "impact", "mitigation_type"],
        },
    },
    "SPEC": {
        "settings": {
            "digits": 3,
            "itemformat": "yaml",
            "parent": "URS",
            "prefix": "SPEC",
            "sep": "",
        },
        "attributes": {
            "defaults": {"component": "core", "deterministic": True},
            "publish": ["component", "deterministic"],
            "reviewed": ["component", "deterministic"],
        },
    },
    "VER": {
        "settings": {
            "digits": 3,
            "itemformat": "yaml",
            "parent": "SPEC",
            "prefix": "VER",
            "sep": "",
        },
        "attributes": {
            "defaults": {
                "ver_type": "OQ",
                "assurance_method": "scripted",
                "test_ref": "",
            },
            "publish": ["ver_type", "assurance_method", "test_ref"],
            "reviewed": ["ver_type", "assurance_method", "test_ref"],
        },
    },
}


class RepoBuilder:
    """Helper for constructing isolated synthetic Doorstop repositories."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._levels: dict[str, int] = defaultdict(int)
        (self.root / ".git").mkdir(parents=True, exist_ok=True)
        for prefix, cfg in BASE_CONFIGS.items():
            self.write_config(prefix, cfg)

    def write_config(self, prefix: str, data: dict[str, Any]) -> Path:
        path = self.root / "docs" / "reqs" / prefix / ".doorstop.yml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return path

    def write_item(self, prefix: str, uid: str, **fields: Any) -> Path:
        self._levels[prefix] += 1
        payload: dict[str, Any] = {
            "active": True,
            "derived": False,
            "header": "",
            "level": float(self._levels[prefix]),
            "links": [],
            "normative": True,
            "ref": "",
            "reviewed": f"hash-{uid.lower()}",
            "text": f"Normative specification text for {uid}.",
        }
        payload.update(fields)
        path = self.root / "docs" / "reqs" / prefix / f"{uid}.yml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
        return path

    def update_item(self, prefix: str, uid: str, **overrides: Any) -> Path:
        path = self.root / "docs" / "reqs" / prefix / f"{uid}.yml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        data.update(overrides)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return path

    def write_test_file(self, rel_path: str, content: str) -> Path:
        path = self.root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path


@pytest.fixture
def valid_repo(tmp_path: Path) -> RepoBuilder:
    builder = RepoBuilder(tmp_path)
    builder.write_item(
        "URS",
        "URS001",
        category="compliance",
        rationale="Required for deterministic FDA CSA traceability.",
        text="The system shall enforce deterministic requirement traceability.",
    )
    builder.write_item(
        "RISK",
        "RISK001",
        links=["URS001"],
        csa_risk="high",
        impact="Unverified software changes could reach release.",
        mitigation_type="technical_control",
        text="Automated checks could miss broken requirement links.",
    )
    builder.write_item(
        "SPEC",
        "SPEC001",
        links=["URS001", "RISK001"],
        component="core",
        deterministic=True,
        text="check_invariants.py validates bidirectional requirement links.",
    )
    builder.write_item(
        "VER",
        "VER001",
        links=["SPEC001"],
        ver_type="OQ",
        assurance_method="scripted",
        test_ref="tests/oq/test_sample.py::test_sample_check",
        text="Verify check_invariants.py rejects invalid graphs.",
    )
    builder.write_test_file(
        "tests/oq/test_sample.py",
        (
            "import pytest\n\n"
            "@pytest.mark.oq\n"
            "def test_sample_check():\n"
            "    assert True\n"
        ),
    )
    return builder


def _assert_has_rule(errors: list[str], rule: str, target: str | None = None) -> None:
    prefix = f"[{rule}] {target}:" if target else f"[{rule}]"
    assert any(err.startswith(prefix) for err in errors), (
        f"Expected error starting with {prefix!r}, got: {errors}"
    )


# --- Baseline ---


def test_valid_baseline_passes(valid_repo: RepoBuilder) -> None:
    assert check_repository(valid_repo.root, allow_unreviewed=False) == []
    assert check_repository(valid_repo.root, allow_unreviewed=True) == []
    assert main(["--root", str(valid_repo.root)]) == 0


# --- INV-001: Schema, Configuration & Content Integrity ---


def test_inv001_rejects_static_doorstop_yml_outside_reqs(
    valid_repo: RepoBuilder,
) -> None:
    stray = valid_repo.root / "tests" / ".doorstop.yml"
    stray.write_text("settings:\n  prefix: BAD\n", encoding="utf-8")

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "tests/.doorstop.yml")


def test_inv001_rejects_missing_reviewed_attribute_in_config(
    valid_repo: RepoBuilder,
) -> None:
    cfg = yaml.safe_load(
        (valid_repo.root / "docs" / "reqs" / "RISK" / ".doorstop.yml").read_text(
            encoding="utf-8"
        )
    )
    cfg["attributes"]["reviewed"] = ["csa_risk"]
    valid_repo.write_config("RISK", cfg)

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "docs/reqs/RISK/.doorstop.yml")


def test_inv001_non_normative_allowed_only_in_urs(valid_repo: RepoBuilder) -> None:
    valid_repo.write_item(
        "URS",
        "URS002",
        normative=False,
        category="functional",
        rationale="",
        reviewed=None,
        text="Section Heading",
    )
    assert check_repository(valid_repo.root) == []

    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        normative=False,
        links=["URS001"],
        component="runtime",
        deterministic=False,
        text="Disallowed heading in SPEC.",
    )
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "SPEC002")


def test_inv001_placeholder_detection_and_word_boundary(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.update_item(
        "URS",
        "URS001",
        text="Integrates with todoist-like lists without issue.",
    )
    assert check_repository(valid_repo.root) == []

    valid_repo.update_item("URS", "URS001", rationale="TBD after review.")
    valid_repo.update_item("RISK", "RISK001", impact="FIXME: quantify impact.")
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "URS001")
    _assert_has_rule(errors, "INV-001", "RISK001")


def test_inv001_rejects_invalid_enum_and_int_for_bool(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.update_item("URS", "URS001", category="unknown_cat")
    valid_repo.update_item("SPEC", "SPEC001", deterministic=1)

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "URS001")
    _assert_has_rule(errors, "INV-001", "SPEC001")


def test_inv001_handles_doorstop_tree_error(valid_repo: RepoBuilder) -> None:
    cfg = yaml.safe_load(
        (valid_repo.root / "docs" / "reqs" / "SPEC" / ".doorstop.yml").read_text(
            encoding="utf-8"
        )
    )
    cfg["settings"].pop("parent", None)
    valid_repo.write_config("SPEC", cfg)

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-001", "docs/reqs")


# --- INV-002: Bidirectional Graph Connectivity & Topology ---


def test_inv002_rejects_disallowed_link_direction(valid_repo: RepoBuilder) -> None:
    valid_repo.update_item("VER", "VER001", links=["SPEC001", "URS001"])

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-002", "VER001")


def test_inv002_rejects_missing_primary_parent(valid_repo: RepoBuilder) -> None:
    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        links=["RISK001"],
        component="runtime",
        deterministic=False,
        text="Missing primary URS parent link.",
    )

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-002", "SPEC002")


def test_inv002_rejects_uncovered_urs_and_risk(valid_repo: RepoBuilder) -> None:
    valid_repo.write_item(
        "URS",
        "URS002",
        category="functional",
        rationale="Standalone user requirement.",
        text="Uncovered URS item.",
    )
    valid_repo.write_item(
        "RISK",
        "RISK002",
        links=["URS001"],
        csa_risk="low",
        impact="Minor formatting inconsistency.",
        mitigation_type="procedural_control",
        text="Uncovered RISK item.",
    )

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-002", "URS002")
    _assert_has_rule(errors, "INV-002", "RISK002")


# --- INV-003: FDA CSA Risk-Based Verification Rigor ---


def test_inv003_high_technical_control_requires_scripted_oq_or_pq(
    valid_repo: RepoBuilder,
) -> None:
    # IQ scripted test is insufficient for high CSA risk
    valid_repo.write_test_file(
        "tests/iq/test_install.py",
        "import pytest\n\n@pytest.mark.iq\ndef test_install_ok():\n    assert True\n",
    )
    valid_repo.update_item(
        "VER",
        "VER001",
        ver_type="IQ",
        test_ref="tests/iq/test_install.py::test_install_ok",
    )
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-003", "RISK001")

    # Unscripted OQ is also insufficient when mitigation_type is technical_control
    valid_repo.update_item("SPEC", "SPEC001", component="runtime", deterministic=False)
    valid_repo.update_item(
        "VER",
        "VER001",
        ver_type="OQ",
        assurance_method="unscripted",
        test_ref="",
    )
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-003", "RISK001")


def test_inv003_high_non_technical_allows_unscripted_oq_pq_only(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.write_item(
        "RISK",
        "RISK002",
        links=["URS001"],
        csa_risk="high",
        impact="Clinically invalid requirement authored by LLM.",
        mitigation_type="human_review",
        text="LLM may hallucinate regulatory intent.",
    )
    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        links=["URS001", "RISK002"],
        component="runtime",
        deterministic=False,
        text="Human reviewer inspects all new requirement items before approval.",
    )
    valid_repo.write_item(
        "VER",
        "VER002",
        links=["SPEC002"],
        ver_type="OQ",
        assurance_method="unscripted",
        test_ref="",
        text="Checklist confirming human inspection criteria and doorstop review gate.",
    )
    assert check_repository(valid_repo.root) == []

    # Downgrading to IQ must fail INV-003 even for human_review / procedural_control
    valid_repo.update_item("RISK", "RISK002", mitigation_type="procedural_control")
    valid_repo.update_item("VER", "VER002", ver_type="IQ")
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-003", "RISK002")


def test_inv003_medium_requires_ver_and_low_allows_none(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.write_item(
        "RISK",
        "RISK002",
        links=["URS001"],
        csa_risk="low",
        impact="Cosmetic warning message drift.",
        mitigation_type="procedural_control",
        text="Low-risk cosmetic issue.",
    )
    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        links=["URS001", "RISK002"],
        component="runtime",
        deterministic=False,
        text="Document formatting conventions.",
    )
    assert check_repository(valid_repo.root) == []

    valid_repo.update_item("RISK", "RISK002", csa_risk="medium")
    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-003", "RISK002")


# --- INV-004: Deterministic Execution Boundary ---


def test_inv004_core_component_requires_deterministic_true(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.update_item("SPEC", "SPEC001", component="core", deterministic=False)

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-004", "SPEC001")


def test_inv004_deterministic_spec_requires_scripted_ver(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        links=["URS001"],
        component="runtime",
        deterministic=True,
        text="Deterministic helper outside core.",
    )
    valid_repo.write_item(
        "VER",
        "VER002",
        links=["SPEC002"],
        ver_type="OQ",
        assurance_method="unscripted",
        test_ref="",
        text="Exploratory check only.",
    )

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-004", "SPEC002")


# --- INV-005: Verification Evidence & Pytest Marker Binding ---


def test_inv005_unscripted_forbids_test_ref(valid_repo: RepoBuilder) -> None:
    valid_repo.write_item(
        "SPEC",
        "SPEC002",
        links=["URS001"],
        component="runtime",
        deterministic=False,
        text="Manual review workflow.",
    )
    valid_repo.write_item(
        "VER",
        "VER002",
        links=["SPEC002"],
        ver_type="OQ",
        assurance_method="unscripted",
        test_ref="tests/oq/test_sample.py::test_other",
        text="Unscripted verification with stray test_ref.",
    )

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-005", "VER002")


def test_inv005_scripted_path_ast_and_marker_validation(
    valid_repo: RepoBuilder,
) -> None:
    # 1. Directory tier mismatch
    valid_repo.update_item(
        "VER", "VER001", test_ref="tests/pq/test_sample.py::test_sample_check"
    )
    _assert_has_rule(check_repository(valid_repo.root), "INV-005", "VER001")

    # 2. Missing file
    valid_repo.update_item(
        "VER", "VER001", test_ref="tests/oq/test_missing.py::test_sample_check"
    )
    _assert_has_rule(check_repository(valid_repo.root), "INV-005", "VER001")

    # 3. Missing AST function
    valid_repo.update_item(
        "VER", "VER001", test_ref="tests/oq/test_sample.py::test_nonexistent"
    )
    _assert_has_rule(check_repository(valid_repo.root), "INV-005", "VER001")

    # 4. Missing matching pytest marker
    valid_repo.write_test_file(
        "tests/oq/test_unmarked.py",
        "def test_plain():\n    assert True\n",
    )
    valid_repo.update_item(
        "VER", "VER001", test_ref="tests/oq/test_unmarked.py::test_plain"
    )
    _assert_has_rule(check_repository(valid_repo.root), "INV-005", "VER001")


def test_inv005_accepts_nested_dir_and_module_pytestmark(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.write_test_file(
        "tests/oq/nested/test_deep.py",
        (
            "import pytest\n\n"
            "pytestmark = pytest.mark.oq\n\n"
            "def test_deep_case():\n"
            "    assert True\n"
        ),
    )
    valid_repo.update_item(
        "VER", "VER001", test_ref="tests/oq/nested/test_deep.py::test_deep_case"
    )
    assert check_repository(valid_repo.root) == []


def test_inv005_rejects_duplicate_test_ref(valid_repo: RepoBuilder) -> None:
    valid_repo.write_item(
        "VER",
        "VER002",
        links=["SPEC001"],
        ver_type="OQ",
        assurance_method="scripted",
        test_ref="tests/oq/test_sample.py::test_sample_check",
        text="Duplicate reference to the same pytest node.",
    )

    errors = check_repository(valid_repo.root)
    _assert_has_rule(errors, "INV-005")


# --- INV-006: Human-in-the-Loop (HITL) Review Gate ---


def test_inv006_review_gate_and_allow_unreviewed_flag(
    valid_repo: RepoBuilder,
) -> None:
    valid_repo.update_item("SPEC", "SPEC001", reviewed=None)

    errors = check_repository(valid_repo.root, allow_unreviewed=False)
    _assert_has_rule(errors, "INV-006", "SPEC001")
    assert check_repository(valid_repo.root, allow_unreviewed=True) == []


# --- CLI Exit Code & Stderr Contract ---


def test_cli_returns_nonzero_and_writes_stderr_on_violation(
    valid_repo: RepoBuilder, capsys: pytest.CaptureFixture[str]
) -> None:
    valid_repo.update_item("SPEC", "SPEC001", reviewed=None)

    exit_code = main(["--root", str(valid_repo.root)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[INV-006] SPEC001:" in captured.err
