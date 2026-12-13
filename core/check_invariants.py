"""Deterministic repository and traceability invariant checker for samd-dev.

Builds on doorstop's native tree validation and .doorstop.yml definitions to enforce
INV-001 through INV-006 (docs/planning/invariants.md).
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import doorstop
import yaml

EXPECTED_PREFIXES: tuple[str, ...] = ("URS", "RISK", "SPEC", "VER")

ENUM_CONSTRAINTS: dict[str, dict[str, set[Any]]] = {
    "URS": {
        "category": {"functional", "data_integrity", "security", "usability", "compliance"},
    },
    "RISK": {
        "csa_risk": {"high", "medium", "low"},
        "mitigation_type": {"technical_control", "procedural_control", "human_review"},
    },
    "SPEC": {
        "component": {"core", "runtime", "git_hook", "ci"},
        "deterministic": {True, False},
    },
    "VER": {
        "ver_type": {"IQ", "OQ", "PQ"},
        "assurance_method": {"scripted", "unscripted"},
    },
}

IGNORED_SCAN_DIRS: set[str] = {
    ".git",
    ".venv",
    "venv",
    ".pytest_cache",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
}

PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME)\b", re.IGNORECASE)
TEST_REF_RE = re.compile(
    r"^tests/(iq|oq|pq)/(?:[A-Za-z0-9_]+/)*test_[A-Za-z0-9_]+\.py::(test_[A-Za-z0-9_]+)$"
)


def _fmt(rule: str, target: str, msg: str) -> str:
    return f"[{rule}] {target}: {msg}"


def _has_placeholder(text: str) -> bool:
    return bool(PLACEHOLDER_RE.search(text))


def _check_config_hygiene(repo_root: Path) -> list[str]:
    """INV-001: Forbid .doorstop.yml outside docs/reqs/ and ensure reviewed tracks all defaults."""
    errors: list[str] = []
    expected_configs = {
        (repo_root / "docs" / "reqs" / prefix / ".doorstop.yml").resolve()
        for prefix in EXPECTED_PREFIXES
    }

    def _walk(directory: Path) -> None:
        for entry in sorted(directory.iterdir(), key=lambda p: p.name):
            if entry.is_dir():
                if entry.name not in IGNORED_SCAN_DIRS:
                    _walk(entry)
            elif entry.name == ".doorstop.yml" and entry.resolve() not in expected_configs:
                rel = entry.relative_to(repo_root).as_posix()
                errors.append(
                    _fmt("INV-001", rel, "Static .doorstop.yml is forbidden outside docs/reqs/.")
                )

    if repo_root.is_dir():
        _walk(repo_root)

    for prefix in EXPECTED_PREFIXES:
        cfg_path = repo_root / "docs" / "reqs" / prefix / ".doorstop.yml"
        rel = cfg_path.relative_to(repo_root).as_posix()
        if not cfg_path.is_file():
            errors.append(_fmt("INV-001", rel, "Missing .doorstop.yml configuration."))
            continue
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        attrs = raw.get("attributes") or {}
        defaults = attrs.get("defaults") or {}
        reviewed = set(attrs.get("reviewed") or [])
        missing = sorted(set(defaults.keys()) - reviewed)
        if missing:
            errors.append(
                _fmt(
                    "INV-001",
                    rel,
                    f"attributes.reviewed is missing keys defined in defaults: {', '.join(missing)}.",
                )
            )

    return errors


def _verify_pytest_ast(file_path: Path, func_name: str, expected_marker: str) -> str | None:
    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    except (SyntaxError, OSError) as exc:
        return f"Unable to parse '{file_path.as_posix()}': {exc}."

    def _markers_from(expr: ast.AST) -> set[str]:
        found: set[str] = set()
        nodes = expr.elts if isinstance(expr, (ast.List, ast.Tuple)) else [expr]
        for node in nodes:
            target = node.func if isinstance(node, ast.Call) else node
            if isinstance(target, ast.Attribute) and (
                (
                    isinstance(target.value, ast.Attribute)
                    and isinstance(target.value.value, ast.Name)
                    and target.value.value.id == "pytest"
                    and target.value.attr == "mark"
                )
                or (isinstance(target.value, ast.Name) and target.value.id == "mark")
            ):
                found.add(target.attr)
        return found

    module_markers: set[str] = set()
    target_func: ast.FunctionDef | ast.AsyncFunctionDef | None = None

    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets
        ):
            module_markers.update(_markers_from(stmt.value))
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.target.id == "pytestmark"
            and stmt.value is not None
        ):
            module_markers.update(_markers_from(stmt.value))
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name == func_name:
            target_func = stmt

    if target_func is None:
        return f"Top-level function '{func_name}' not found in '{file_path.as_posix()}'."

    func_markers = set().union(*(_markers_from(d) for d in target_func.decorator_list))
    if expected_marker not in (module_markers | func_markers):
        return f"Test '{func_name}' lacks @pytest.mark.{expected_marker}."
    return None


def check_repository(repo_root: Path, *, allow_unreviewed: bool = False) -> list[str]:
    errors = _check_config_hygiene(repo_root)

    try:
        tree = doorstop.build(cwd=str(repo_root))
    except doorstop.DoorstopError as exc:
        errors.append(_fmt("INV-001", "docs/reqs", f"Doorstop tree validation failed: {exc}"))
        return sorted(errors)
    docs = {doc.prefix: doc for doc in tree}
    if set(docs.keys()) != set(EXPECTED_PREFIXES):
        errors.append(
            _fmt(
                "INV-001",
                "docs/reqs",
                f"Expected documents {EXPECTED_PREFIXES}, found {tuple(sorted(docs.keys()))}.",
            )
        )
        return sorted(errors)

    items_by_uid: dict[str, tuple[str, doorstop.Item]] = {}
    for prefix, doc in docs.items():
        for item in doc.items:
            items_by_uid[str(item.uid)] = (prefix, item)

    active_children: dict[str, list[tuple[str, doorstop.Item]]] = defaultdict(list)
    seen_test_refs: dict[str, str] = {}

    for prefix, doc in docs.items():
        allowed_targets = {doc.parent} if doc.parent else set()
        if prefix == "SPEC":
            allowed_targets.add("RISK")

        enum_rules = ENUM_CONSTRAINTS.get(prefix, {})

        for item in doc.items:
            uid = str(item.uid)

            # INV-001: normative: false allowed only in URS
            if not item.normative and prefix != "URS":
                errors.append(_fmt("INV-001", uid, f"normative: false is forbidden in {prefix}."))

            # INV-001: Enum & non-empty content validation
            for attr_name, allowed_vals in enum_rules.items():
                val = item.get(attr_name)
                is_bool_domain = all(isinstance(v, bool) for v in allowed_vals)
                if is_bool_domain and not isinstance(val, bool):
                    errors.append(_fmt("INV-001", uid, f"{attr_name} must be a boolean, got '{val}'."))
                    continue
                if not is_bool_domain and isinstance(val, bool):
                    val = None
                if val not in allowed_vals:
                    errors.append(
                        _fmt("INV-001", uid, f"Invalid {attr_name} '{val}'. Allowed: {sorted(map(str, allowed_vals))}.")
                    )

            if item.active and item.normative:
                if not item.text.strip() or _has_placeholder(item.text):
                    errors.append(
                        _fmt("INV-001", uid, "Active normative item has empty text or TBD/TODO/FIXME.")
                    )
                if prefix == "URS":
                    rationale = str(item.get("rationale") or "")
                    if not rationale.strip() or _has_placeholder(rationale):
                        errors.append(
                            _fmt("INV-001", uid, "Active normative URS requires non-empty rationale without placeholders.")
                        )
                if prefix == "RISK":
                    impact = str(item.get("impact") or "")
                    if not impact.strip() or _has_placeholder(impact):
                        errors.append(
                            _fmt("INV-001", uid, "Active RISK requires non-empty impact without placeholders.")
                        )

            # INV-006: Initial human review hash gate
            if not allow_unreviewed and item.active and item.normative and not item.data.get("reviewed"):
                errors.append(_fmt("INV-006", uid, "Active normative item has null reviewed hash."))

            if not item.active:
                continue

            # INV-002: Edge direction, upstream parent presence, and active child indexing
            has_primary_parent = False
            for link in item.links:
                target_uid = str(link)
                if target_uid not in items_by_uid:
                    continue
                target_prefix, target_item = items_by_uid[target_uid]
                if target_prefix not in allowed_targets:
                    errors.append(
                        _fmt("INV-002", uid, f"Disallowed link {prefix} -> {target_prefix} ('{target_uid}').")
                    )
                elif target_item.active and target_item.normative:
                    if doc.parent and target_prefix == doc.parent:
                        has_primary_parent = True
                    active_children[target_uid].append((prefix, item))

            if doc.parent and not has_primary_parent:
                errors.append(
                    _fmt("INV-002", uid, f"Active {prefix} must link to at least one active normative {doc.parent}.")
                )

            # INV-004: Core determinism boundary
            if prefix == "SPEC" and item.get("component") == "core" and item.get("deterministic") is not True:
                errors.append(_fmt("INV-004", uid, "SPEC with component 'core' must set deterministic: true."))

            # INV-005: VER evidence & pytest marker binding
            if prefix == "VER":
                ver_type = item.get("ver_type")
                method = item.get("assurance_method")
                test_ref = str(item.get("test_ref") or "")

                if method == "unscripted":
                    if test_ref.strip():
                        errors.append(_fmt("INV-005", uid, "Unscripted VER must have empty test_ref."))
                elif method == "scripted" and ver_type in {"IQ", "OQ", "PQ"}:
                    match = TEST_REF_RE.match(test_ref)
                    if not match:
                        errors.append(
                            _fmt("INV-005", uid, f"Invalid scripted test_ref '{test_ref}'.")
                        )
                    elif match.group(1) != ver_type.lower():
                        errors.append(
                            _fmt("INV-005", uid, f"test_ref tier 'tests/{match.group(1)}/' mismatches ver_type '{ver_type}'.")
                        )
                    elif test_ref in seen_test_refs:
                        errors.append(
                            _fmt("INV-005", uid, f"Duplicate test_ref '{test_ref}' already used by {seen_test_refs[test_ref]}.")
                        )
                    else:
                        seen_test_refs[test_ref] = uid
                        rel_file = test_ref.split("::", 1)[0]
                        target_file = repo_root / rel_file
                        if not target_file.is_file():
                            errors.append(_fmt("INV-005", uid, f"Test file '{rel_file}' does not exist."))
                        else:
                            ast_err = _verify_pytest_ast(target_file, match.group(2), ver_type.lower())
                            if ast_err:
                                errors.append(_fmt("INV-005", uid, ast_err))

    # Post-pass graph checks (INV-002 downstream coverage, INV-003 CSA risk, INV-004 deterministic VER)
    for uid, (prefix, item) in items_by_uid.items():
        if not item.active:
            continue
        children = active_children.get(uid, [])

        if prefix == "URS" and item.normative:
            if not any(cp in {"RISK", "SPEC"} for cp, _ in children):
                errors.append(_fmt("INV-002", uid, "Active normative URS has no active RISK or SPEC child."))

        elif prefix == "RISK":
            specs = [c for cp, c in children if cp == "SPEC"]
            if not specs:
                errors.append(_fmt("INV-002", uid, "Active RISK has no active SPEC child."))
                continue

            vers = [
                v
                for spec in specs
                for vp, v in active_children.get(str(spec.uid), [])
                if vp == "VER"
            ]
            csa_risk = item.get("csa_risk")
            mitigation_type = item.get("mitigation_type")

            if csa_risk == "high":
                if mitigation_type == "technical_control":
                    has_qualifying_ver = any(
                        v.get("ver_type") in {"OQ", "PQ"}
                        and v.get("assurance_method") == "scripted"
                        for v in vers
                    )
                    if not has_qualifying_ver:
                        errors.append(
                            _fmt(
                                "INV-003",
                                uid,
                                "High CSA risk with technical_control requires at least one active scripted OQ/PQ VER.",
                            )
                        )
                elif mitigation_type in {"procedural_control", "human_review"}:
                    has_qualifying_ver = any(
                        v.get("ver_type") in {"OQ", "PQ"} for v in vers
                    )
                    if not has_qualifying_ver:
                        errors.append(
                            _fmt(
                                "INV-003",
                                uid,
                                f"High CSA risk with {mitigation_type} requires at least one active OQ/PQ VER.",
                            )
                        )
            elif csa_risk == "medium" and not vers:
                errors.append(_fmt("INV-003", uid, "Medium CSA risk requires at least one active VER."))

        elif prefix == "SPEC" and item.get("deterministic") is True:
            has_scripted_ver = any(
                cp == "VER" and c.get("assurance_method") == "scripted" for cp, c in children
            )
            if not has_scripted_ver:
                errors.append(_fmt("INV-004", uid, "Deterministic SPEC requires at least one active scripted VER."))

    return sorted(errors)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate samd-dev repository invariants.")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)

    errors = check_repository(args.root.resolve(), allow_unreviewed=args.allow_unreviewed)
    for err in errors:
        print(err, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
