# Software Validation Plan — `samd-dev`

| Field | Value |
| :--- | :--- |
| **System Name** | `samd-dev` (Agent-Assisted QMS & Traceability Automation Framework) |
| **Classification** | Non-Product QMS Software (ISO 13485:2016 Clause 4.1.6; FDA QMSR / 21 CFR 820.70(i)) |
| **Regulatory Basis** | FDA Computer Software Assurance (CSA), ISO 13485:2016, IEC 62304, ISO 14971, GAMP 5 (2nd Ed.) |
| **Repository Scope** | `core/`, `.githooks/`, `docs/reqs/`, `tests/`, `pyproject.toml`, `AGENTS.md` |

## 1. Intended Use & Scope

### 1.1 Intended Use
`samd-dev` is a deterministic Quality Management System (QMS) and lifecycle governance framework used to author, trace, validate, and audit Software as a Medical Device (SaMD) engineering artifacts—specifically User Requirements (`URS`), Hazard and Risk Analyses (`RISK`), Software Specifications (`SPEC`), and Verification Cases (`VER`)—under Git version control.

The system automates structural integrity, bidirectional traceability, FDA CSA risk-based verification rigor, and automated test-evidence binding so that both human engineers and AI coding agents operate within machine-enforced compliance boundaries.

### 1.2 Explicit Non-Intended Use (Out of Scope)
* `samd-dev` is **not** a medical device and performs no clinical, diagnostic, prognostic, or patient-facing processing.
* `samd-dev` does **not** perform automated regulatory or clinical truth verification; semantic validity remains a Human-in-the-Loop (HITL) responsibility.
* Commercial off-the-shelf (COTS) foundation models and external AI coding agents invoked during authoring are **not** validated as deterministic quality oracles.

## 2. System Architecture & Validation Boundary

`samd-dev` separates deterministic enforcement logic from probabilistic authoring workflows. Validation rigor is concentrated on the deterministic boundary that prevents defective artifacts from entering a released baseline.

| Component (`SPEC.component`) | Deterministic | Validation Approach | Responsibility |
| :--- | :---: | :--- | :--- |
| **`core`** (`core/check_invariants.py`) | `true` | Mandatory scripted OQ/PQ (`INV-004`) | Enforces `INV-001` through `INV-006` over the Doorstop graph and `pytest` AST. |
| **`git_hook`** (`.githooks/pre-commit`) | `true` | Scripted OQ/PQ & operational check | Runs `doorstop`, `check_invariants.py --allow-unreviewed`, and `pytest -m "iq or oq"` on staged changes. |
| **`ci`** (Release/CI pipeline gates) | `true` | Scripted PQ / release gate verification | Executes strict `check_invariants.py` (without `--allow-unreviewed`) and full `pytest` suite prior to baseline release. |
| **`runtime`** (Agent workflows, prompts, `AGENTS.md`) | `false` | Procedural control & HITL (`unscripted` VER) | Guides AI agent drafting; outputs are treated as untrusted until cleared by deterministic gates and human `doorstop review`. |
| **SOUP / COTS Tooling** (Python 3.11+, `doorstop`, `pytest`, `PyYAML`, Git) | N/A | IQ environment verification | Qualified for intended version constraints and configuration via `tests/iq/`. |

## 3. Lifecycle Traceability & Configuration Control

All controlled requirements reside under `docs/reqs/` in a single-root Doorstop tree (`URS` $\rightarrow$ `RISK` | `SPEC` $\rightarrow$ `VER`).

* **Native Integrity:** `doorstop` CLI enforces YAML syntax, UID uniqueness, single-root parent links, link target existence, active/normative link validity, cycle prevention, and `reviewed` digest verification (`suspect` detection).
* **Attribute-Level Hash Tracking:** Every `.doorstop.yml` file registers all custom keys from `attributes.defaults` under `attributes.reviewed` (enforced by `INV-001`). Any edit to critical attributes (`csa_risk`, `mitigation_type`, `deterministic`, `ver_type`, `assurance_method`, `test_ref`, etc.) invalidates the item's `reviewed` fingerprint and requires human re-approval.
* **Domain Invariants:** Detailed structural, topological, CSA, and AST-binding rules (`INV-001` through `INV-006`) are governed by `docs/planning/invariants.md`.

## 4. FDA CSA Risk Assessment & Assurance Strategy

Each hazard in `docs/reqs/RISK/` is assigned a `csa_risk` level based on its potential to compromise downstream SaMD patient safety, product quality, or QMS data integrity, together with a `mitigation_type`. Verification rigor scales proportionally per `INV-003` and `INV-004`.

| `csa_risk` | Risk Impact Criteria | `mitigation_type` | Minimum Required Assurance (`VER`) |
| :--- | :--- | :--- | :--- |
| **`high`** | Direct risk of releasing unverified SaMD controls, silently corrupting traceability/audit records, or bypassing mandatory quality gates. | `technical_control` | $\ge 1$ active **`scripted`** `OQ` or `PQ` `VER` bound 1:1 to a `pytest` node (`INV-003`, `INV-005`). |
| **`high`** | Same high-impact scope where technical automation is infeasible (e.g., clinical/regulatory semantics or external model governance). | `procedural_control` or `human_review` | $\ge 1$ active `OQ` or `PQ` `VER` (`scripted` or `unscripted`). `unscripted` cases must define explicit human inspection criteria in `VER.text` (`test_ref: ""`) and require HITL approval (`INV-006`). |
| **`medium`** | Indirect impact on QMS efficiency, reporting clarity, or non-critical workflow metadata with low likelihood of escaping human review. | Any | $\ge 1$ active `VER` (`IQ`, `OQ`, or `PQ`; `scripted` or `unscripted`). |
| **`low`** | Negligible impact on product quality or data integrity (e.g., cosmetic formatting or non-normative documentation). | Any | Downstream `VER` optional; risk rationale must be documented in `RISK.impact` and `RISK.text` (`INV-001`). |

* **Deterministic Override (`INV-004`):** Regardless of upstream `csa_risk` or `mitigation_type`, every active `SPEC` with `component: core` must declare `deterministic: true`, and every `SPEC` with `deterministic: true` must link to $\ge 1$ active `scripted` `VER`.

## 5. Verification & Qualification Strategy (IQ / OQ / PQ)

| Phase | Pytest Scope | Verification Objective | Evidence Artifacts |
| :--- | :--- | :--- | :--- |
| **Installation Qualification (IQ)** | `tests/iq/**`<br>`@pytest.mark.iq` | Confirm runtime environment meets prerequisites: Python $\ge 3.11$, required packages (`doorstop`, `pytest`, `PyYAML`), valid single-root `docs/reqs/` tree, `pyproject.toml` marker registration, and executable `.githooks/pre-commit`. | Automated `pytest -m iq` execution log. |
| **Operational Qualification (OQ)** | `tests/oq/**`<br>`@pytest.mark.oq` | Verify `core/check_invariants.py` accepts valid baseline repositories and deterministically rejects isolated violations of `INV-001` through `INV-006`, including boundary conditions (`bool`/`int` separation, `DoorstopError` handling, `mitigation_type` branching, AST/marker validation, CLI exit codes). | Automated `pytest -m oq` execution log and `VER` AST bindings. |
| **Performance Qualification (PQ)** | `tests/pq/**`<br>`@pytest.mark.pq`<br>*(+ unscripted checklists)* | Validate end-to-end operational workflows under realistic usage: authoring a complete `URS` $\rightarrow$ `RISK` $\rightarrow$ `SPEC` $\rightarrow$ `VER` chain, local agent commit via pre-commit (`--allow-unreviewed`), human `doorstop review`, `suspect` invalidation on attribute edits, and strict baseline release check. | Automated `pytest -m pq` execution log and signed `unscripted` `VER` items (`reviewed` hashes). |

## 6. Governance, Roles & Human-in-the-Loop (HITL) Controls

Operational permissions are partitioned between AI coding agents (governed by `AGENTS.md`) and human approvers to prevent self-approval of unverified artifacts. Because `INV-006` checks only hash presence, human attribution relies on `AGENTS.md` locally and remote branch protection with signed human commits/tags at release.

| Activity | AI Coding Agent | Human Owner / QA Approver | Enforcement Mechanism |
| :--- | :---: | :---: | :--- |
| Draft/edit `URS`, `RISK`, `SPEC`, `VER`, `core/`, `tests/` | Permitted | Permitted | Git diff & `INV-001`–`INV-005` |
| Execute `doorstop`, `check_invariants.py --allow-unreviewed`, `pytest` | Permitted | Permitted | Local CLI & `.githooks/pre-commit` |
| Local `git commit` (incremental milestones) | Permitted | Permitted | `.githooks/pre-commit` |
| Execute `doorstop review` (sign-off / clear `suspect`) | **Prohibited** | **Required** | `AGENTS.md` (local); human diff review, signed commit & `INV-006` |
| Execute `git push` / baseline release tagging | **Prohibited** | **Required** | Remote branch protection, human credentials & strict CI gate |
| Disposition validation deviations or waive risk | **Prohibited** | **Required** | Git history & documented rationale |

## 7. Release Acceptance Criteria

A `samd-dev` baseline is qualified for use in SaMD development only when **all** of the following objective gates pass on a clean Git working tree:

1. **Native Tree Validation:** `doorstop` exits with code `0`, reporting zero structural errors and zero unresolved `suspect` items.
2. **Strict Invariant Gate:** `python core/check_invariants.py` (invoked **without** `--allow-unreviewed`) exits with code `0`, confirming `INV-001` through `INV-006` compliance across all active items.
3. **Automated Test Execution:** `pytest -m "iq or oq or pq"` achieves a 100% pass rate with zero failed, errored, or skipped mandatory verification tests.
4. **Traceability Completeness:** Every `active` `SPEC` with `deterministic: true` and every `high`/`medium` `RISK` traces to passing verification evidence per `INV-003` and `INV-004`.
5. **HITL Sign-Off:** All active normative items—including `unscripted` `OQ`/`PQ` verification checklists—carry valid human-generated `reviewed` hashes.
6. **Release Evidence Archived:** Each qualified release tag archives a Validation Summary Report (commit SHA, runtime/package versions, IQ/OQ/PQ totals, deviations, human sign-off), `doorstop publish` RTM export, and `pytest --junitxml` execution logs.

## 8. Deviations, Change Control & Re-Qualification

### 8.1 Deviation Management
Any failure in `doorstop`, `check_invariants.py`, or `pytest` during baseline qualification blocks release. Deviations must be resolved through root-cause correction in version-controlled commits and full re-execution of affected IQ/OQ/PQ suites prior to approval.

### 8.2 Re-Qualification Triggers
Full or targeted re-qualification is mandatory whenever any of the following changes occur:

| Change Event | Required Re-Qualification Scope |
| :--- | :--- |
| Upgrade of Python runtime, `doorstop`, `pytest`, or `PyYAML` | Re-run full **IQ**, **OQ**, and **PQ** suites. |
| Modification to `core/check_invariants.py`, `.githooks/pre-commit`, or `docs/planning/invariants.md` | Update affected `SPEC`/`VER` items, clear `suspect` flags via human review, and re-run **OQ** and **PQ**. |
| Addition or modification of `.doorstop.yml` schemas (`attributes.defaults` / `reviewed`) | Re-verify `INV-001`, re-review affected documents, and re-run **IQ** and **OQ**. |
| Change in external LLM model or AI coding agent CLI (`runtime`) | Deterministic `core/` does not require re-validation if unchanged; perform procedural review of `AGENTS.md` and inspect initial agent outputs via HITL (`INV-006`). |
