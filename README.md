# samd-dev

Deterministic QMS and traceability governance framework for Software as a Medical Device (SaMD) development under Git version control, aligned with ISO 13485 (Clause 4.1.6), IEC 62304, ISO 14971, and FDA CSA.

> **Status:** Early development. The deterministic validation, traceability, and qualification foundation (`core/`, `.githooks/`, `tests/`, CI, and self-hosted `docs/reqs/` baseline) is operational; agent runtime workflows are under active development.

## Repository Layout

| Path | Role |
| :--- | :--- |
| `core/check_invariants.py` | Deterministic enforcement engine for `INV-001` through `INV-006` |
| `docs/reqs/` | Single-root Doorstop requirement tree (`URS` -> `RISK` \| `SPEC` -> `VER`) |
| `docs/planning/` | Invariant rules (`invariants.md`) and software validation plan (`validation_plan.md`) |
| `tests/` | Qualification test suites (`iq/`, `oq/`, `pq/`) |
| `.githooks/pre-commit` | Local commit gate (non-mutating Doorstop check + `--allow-unreviewed` invariants) |
| `.github/workflows/ci.yml` | Strict CI gate and qualification artifact export (JUnit + Markdown RTM) |
| `AGENTS.md` | Local governance rules separating AI coding agent actions from human sign-off |

## Setup

Requires Python 3.11+ and Git.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"

# Enable the local pre-commit hook
chmod +x .githooks/pre-commit
git config core.hooksPath .githooks
```

## Daily Workflows

### 1. Local Authoring & Agent Verification
Run without mutating `reviewed` hashes or suspect link stamps:

```bash
doorstop -F -W -S
python core/check_invariants.py --allow-unreviewed
pytest -m "iq or oq" -v
```

### 2. Human Review & Sign-Off (HITL)
AI agents are prohibited from executing `doorstop review` or `git push` (see `AGENTS.md`). After inspecting `git diff` and semantic accuracy, run:

```bash
doorstop -W -S && doorstop review all && doorstop clear all
```

*(Running `doorstop -W -S` first normalizes long YAML custom attributes before computing review hashes, preventing post-review hash mismatches.)*

### 3. Strict Gate & Full Qualification Suite
Matches `.github/workflows/ci.yml`:

```bash
python core/check_invariants.py
doorstop -F -e
git diff --exit-code
pytest -m "iq or oq or pq" -v
```

### 4. Export Requirements Traceability Matrix (RTM)

```bash
doorstop publish all artifacts/rtm --markdown
```

## Governance & Validation
* **Invariant Rules:** `docs/planning/invariants.md`
* **Validation Plan:** `docs/planning/validation_plan.md`
* **Agent Rules:** `AGENTS.md`

## License
Apache-2.0
