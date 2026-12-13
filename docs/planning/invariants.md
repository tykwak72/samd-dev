# Repository & Traceability Invariants

Deterministic structural, regulatory, and verification rules enforced by `core/check_invariants.py` across `samd-dev`.

## 1. Boundary with Doorstop Native Validation

`core/check_invariants.py` runs immediately after `doorstop` CLI validation and does not duplicate native Doorstop checks.

| Layer | Responsibility |
| :--- | :--- |
| **`doorstop` CLI** | YAML syntax, UID uniqueness, single-root tree & `parent` link presence, link target existence, blocking links to `active: false` or `normative: false` items, cycle detection, and `reviewed` hash integrity (`suspect` detection). |
| **`core/check_invariants.py`** | Multi-parent topology, bidirectional coverage, FDA CSA risk-based verification rigor (`scripted` vs. `unscripted`), deterministic execution boundaries, AST/marker test binding, and initial human-review gates. |

## 2. Document Schema & Custom Attributes

All requirement artifacts reside under `docs/reqs/` across four ordered document prefixes.

| Prefix | Role | `normative: false` | Required Custom Attributes | Allowed Values / Types |
| :--- | :--- | :--- | :--- | :--- |
| **`URS`** | User Requirements | Allowed (headings only) | `category`<br>`rationale` | `"functional"`, `"data_integrity"`, `"security"`, `"usability"`, `"compliance"`<br>Non-empty `str` (required when `active` and `normative`) |
| **`RISK`** | Hazard & Risk Analysis | Forbidden | `csa_risk`<br>`impact`<br>`mitigation_type` | `"high"`, `"medium"`, `"low"`<br>Non-empty `str` (required when `active`)<br>`"technical_control"`, `"procedural_control"`, `"human_review"` |
| **`SPEC`** | Software Specifications | Forbidden | `component`<br>`deterministic` | `"core"`, `"runtime"`, `"git_hook"`, `"ci"`<br>`bool` (`true` / `false`) |
| **`VER`** | Verification Cases | Forbidden | `ver_type`<br>`assurance_method`<br>`test_ref` | `"IQ"`, `"OQ"`, `"PQ"`<br>`"scripted"`, `"unscripted"`<br>`tests/<ver_type.lower()>/**/test_*.py::test_*` (when `scripted`), `""` (when `unscripted`) |

## 3. Invariant Definitions

### INV-001 — Schema, Configuration & Content Integrity
* **Document Attributes:** Every item in `URS`, `RISK`, `SPEC`, and `VER` must define its required custom attributes with valid types and enum values; `normative: false` is permitted only in `URS`.
* **Content Completeness:** Every `active: true` and `normative: true` item must contain non-empty `text` (plus non-empty `URS.rationale` and `RISK.impact`) with no standalone placeholder tokens matching word boundaries (`\b(TBD|TODO|FIXME)\b`, case-insensitive).
* **Configuration Hygiene:** No static `.doorstop.yml` files may exist outside `docs/reqs/` (excluding `.git`, `.venv`, `venv`, `.pytest_cache`, `__pycache__`, `.mypy_cache`, and `.ruff_cache`). Each `docs/reqs/<PREFIX>/.doorstop.yml` must list all custom attributes of that document under `attributes.reviewed` so attribute edits invalidate the `reviewed` hash.

### INV-002 — Bidirectional Graph Connectivity & Topology
* **Allowed Directed Edges (Child $\rightarrow$ Parent):**
  * `URS`: No parents permitted.
  * `RISK`: Links to `URS` only (`parent: URS`).
  * `SPEC`: Links to `URS` (`parent: URS`) and, when mitigating a hazard, additionally to `RISK`.
  * `VER`: Links to `SPEC` only (`parent: SPEC`).
  * Cross-tier skipping (e.g., `VER` $\rightarrow$ `URS`), reverse links, and same-document links are forbidden.
* **Upstream Completeness:** Every `active` `RISK` must link to $\ge 1$ `URS`; every `active` `SPEC` must link to $\ge 1$ `URS` (and $\ge 1$ `RISK` when implementing a risk control); every `active` `VER` must link to $\ge 1$ `SPEC`.
* **Downstream Coverage:** Every `active` and `normative` `URS` must have $\ge 1$ incoming link from an `active` `RISK` or `SPEC`; every `active` `RISK` must have $\ge 1$ incoming link from an `active` `SPEC`.

### INV-003 — FDA CSA Risk-Based Verification Rigor
* **`high` Risk (`mitigation_type: technical_control`):** Every `active` `RISK` with `csa_risk: high` and `mitigation_type: technical_control` must trace downstream through $\ge 1$ `active` `SPEC` to $\ge 1$ `active` `VER` with `ver_type` in `{"OQ", "PQ"}` and `assurance_method: scripted`.
* **`high` Risk (`mitigation_type: procedural_control` or `human_review`):** Every `active` `RISK` with `csa_risk: high` and `mitigation_type` in `{"procedural_control", "human_review"}` must trace downstream through $\ge 1$ `active` `SPEC` to $\ge 1$ `active` `VER` with `ver_type` in `{"OQ", "PQ"}` (`scripted` or `unscripted`; `unscripted` cases document human verification criteria in `VER.text` and are gated by `INV-006`).
* **`medium` Risk:** Every `active` `RISK` with `csa_risk: medium` must trace downstream through $\ge 1$ `active` `SPEC` to $\ge 1$ `active` `VER` (`"IQ"`, `"OQ"`, or `"PQ"`, `scripted` or `unscripted`).
* **`low` Risk:** Downstream `VER` links are optional; documented rationale in `RISK.impact` and `RISK.text` is enforced by `INV-001`.

### INV-004 — Deterministic Execution Boundary
* **Core Determinism:** Any `active` `SPEC` with `component: core` must declare `deterministic: true` (non-deterministic workflows belong outside `core`).
* **Mandatory Scripted Verification:** Every `active` `SPEC` with `deterministic: true` must have $\ge 1$ incoming link from an `active` `VER` with `assurance_method: scripted`, regardless of whether an upstream `RISK` exists.

### INV-005 — Verification Evidence & Pytest Marker Binding
* **Scripted vs. Unscripted Binding:** Every `active` `VER` with `assurance_method: unscripted` must keep `test_ref` empty (`""`). Every `active` `VER` with `assurance_method: scripted` must define `test_ref` matching `tests/<ver_type.lower()>/**/test_*.py::test_*`, where `<ver_type.lower()>` equals the lowercase `ver_type` (`iq`, `oq`, or `pq`).
* **AST & Pytest Marker Alignment:** The target Python file must exist and define a top-level `test_*` function in its AST, and either the function or its enclosing module (`pytestmark`) must declare `@pytest.mark.<ver_type.lower()>`.
* **1:1 Evidence Mapping:** Two distinct `active` `VER` items must not reference the same `test_ref`.

### INV-006 — Human-in-the-Loop (HITL) Review Gate
* **Approval Hash Required:** Every `active: true` and `normative: true` item across `URS`, `RISK`, `SPEC`, and `VER` must have a non-null `reviewed` hash.
* **Drafting Exception:** Unreviewed items (`reviewed: null`) are permitted only when `core/check_invariants.py` is invoked with `--allow-unreviewed` during local authoring (used by `.githooks/pre-commit` so agents can commit incremental milestones before batch human review). Default invocation without flags enforces `INV-006` strictly for baseline release and CI gates.

## 4. Enforcement Interface

* **Command:** `python core/check_invariants.py [--allow-unreviewed]`
* **Exit Codes:** `0` when all invariants pass; `1` when one or more violations are detected, printing `[INV-XXX] <UID/Path>: <reason>` to `stderr`.
