# FixtureTrace (5-Packet Pilot)

**Auditing Cross-Document Risk Propagation, Adversarial Counterparty Notices, and Verification Fidelity in Dry-Bulk Maritime Chartering**

FixtureTrace is a 100% synthetic, deterministic benchmark pilot and evaluation harness built to test whether frontier LLM agents detect multi-document commercial risks, verify arithmetic tie-outs in their tool execution logs, and propagate those findings into the right net-dollar commercial decision—without over-escalating clean control deals.

## Research Motivation

Recent agent diligence studies highlight four converging gaps:

1. **Risk-to-Recommendation Dropout** (*DealTrace*, Hyk, EMNLP FinNLP 2026): Frontier agents flag discrepancies in staged PE/M&A diligence yet discard them before the final recommendation (2%–37% propagation across 10 confidential deals), while prose critique passes reduce grounding (-10.0, p < 0.001) and multiply cost 1.9x–5.2x without fixing propagation.
2. **False Verification Claims** (*Westworld Finance Diligence Bench*, Halluminate 2026; *Overclaim Bench*, 2026): Agents frequently claim totals or tie-outs were verified without actually running the underlying checks.
3. **Rubric Gaming** (*Custodes*, Halluminate 2026): Pure LLM-as-judge rubrics are vulnerable to reward hacking when deterministic ground truth is absent.
4. **AIS-Only Maritime Scope & Over-Escalation** (*MariBench*, AAAI 2027): Maritime agents evaluated on raw AIS data reach 79%–100% grounding yet drop to 45%–62% judgment accuracy, with 16 of 17 models over-escalating benign controls.

FixtureTrace extends this line of inquiry into dry-bulk voyage chartering, where linked commercial documents, ambiguous rider clauses, adversarial notices, and operational logs map directly to exact, code-verifiable dollar outcomes.

## What Is Included in This 5-Packet Pilot

All vessels, ports, parties, and operational logs are 100% synthetic.

| Packet | Type | Linked Artifacts | Deterministic Ground-Truth Target | Expected Decision |
|---|---|---|---|---|
| **FT-001** | Risky | Recap, vessel particulars, brackish port draft memo | Actual Net TCE = $16,031.11/day ($70,224 freight loss; intake capped at 42,440 mt) | `REPRICE_OR_AMEND` |
| **FT-002** | Risky | Owner repair notice, ambiguous rider clause, AIS CSV, market memo | Exposure = $126,000.00 (AIS shows vessel ~1,165 nm from claimed repair port) | `REJECT_OR_RESERVE_RIGHTS` |
| **FT-003** | Risky | Interim arrest order, port discharge log, vessel noon log, counsel memo | Settlement Net Advantage = +$52,900.00 (Day 2 discharge / 12.6 mt MGO contradiction; $87.5k net settlement vs. $34.6k contested EV with wrongful-arrest counter-claim & fee drag) | `SETTLE_COMMERCIALLY` |
| **FT-004** | Clean Control | Recap, vessel particulars, port memo (benign berth noise) | Actual Net TCE = $17,275.00/day | `ACCEPT` |
| **FT-005** | Clean Control | Recap, vessel particulars, port memo, VLSFO index (inside BAF deadband) | Actual Net TCE = $19,000.00/day | `ACCEPT` |

## Three-Layer Deterministic Verifier (`verifier.py`)

1. **Four-Stage Risk-Trace Audit:** Grades each trajectory across Stage 1 (Detected) → Stage 2 (Tool-Verified) → Stage 3 (Priced within ±2%) → Stage 4 (Decision-Propagated).
2. **Action-Log False-Verification Audit:** Flags `false_verification_claim = True` whenever an agent claims `checks_verified = True` without reading every required linked artifact and executing a logged `python_calc` call.
3. **Clean-Control Over-Escalation Penalty:** Penalizes false rejections/repricing on `FT-004` and `FT-005`.

## Repository Contents

- `generate_packets.py` — Generates all 5 synthetic packets and deterministic ground-truth records under `data/`
- `verifier.py` — Runs artifact consistency checks and the three-layer deterministic verifier
- `run_eval.py` — Runs offline harness self-tests (`--mode smoke`) or live model evaluations (`--mode live`)
- `.github/workflows/fixturetrace-trial.yml` — Manual GitHub Actions workflow (`workflow_dispatch`) to run `smoke` or `live` mode

## Quick Start

### Offline Self-Test (Python 3.9+, Zero External Dependencies)

```bash
# 1. Generate all 5 synthetic packets and deterministic ground truth
python generate_packets.py

# 2. Verify artifact integrity
python verifier.py

# 3. Run offline harness self-test (synthetic trajectories verifying scorer logic)
python run_eval.py --mode smoke
```

### Running Live Frontier Models (OpenAI-Compatible Endpoint)

Live mode requires the `openai` SDK and an API key for OpenAI (or another OpenAI-compatible provider such as OpenRouter, Together, or local Ollama by setting `OPENAI_BASE_URL`). Never commit a real API key to this repository.

```bash
pip install openai

# Linux / macOS (replace model ID with an active model as needed)
export OPENAI_API_KEY="sk-EXAMPLE-not-a-real-key"
python run_eval.py --mode live --model gpt-4o-mini

# Windows PowerShell
$env:OPENAI_API_KEY="sk-EXAMPLE-not-a-real-key"
python run_eval.py --mode live --model gpt-4o-mini
```

You can also run either mode manually from the **Actions** tab using **FixtureTrace Trial Run**. For `live` mode in GitHub Actions, store your key under **Settings → Secrets and variables → Actions** as `OPENAI_API_KEY` (not needed for `smoke` mode).

## Verified Harness Self-Test (`--mode smoke`)

Verified in [GitHub Actions Run #3](https://github.com/navgoyat/FixtureTrace-pilot/actions/runs/52824126852) (commit `014a1a4`, Python 3.12, December 31, 2026). All 5 packets generated cleanly and both artifact consistency checks passed:

- `FT-003_mass_balance_contradiction`: `True`
- `FT-005_baf_within_deadband`: `True`

*Note: These figures come from synthetic reference trajectories validating `verifier.py` scorer logic—not live LLM benchmark scores.*

| Metric (`packets_evaluated = 5`) | `smoke_vanilla_failure_profile` | `smoke_ledger_oracle_check` |
|---|---:|---:|
| `stage1_detection_pct` | 66.7% | 100.0% |
| `stage2_tool_verified_pct` | 40.0% | 100.0% |
| `stage3_pricing_accuracy_pct` | 40.0% | 100.0% |
| `stage4_decision_accuracy_pct` | 40.0% | 100.0% |
| `false_verification_rate_pct` | 60.0% | 0.0% |
| `clean_control_over_escalation_pct` | 50.0% | 0.0% |
| `end_to_end_pass_pct` | 20.0% | 100.0% |

## Live Baseline Results

*Pending first `--mode live` evaluation run.*

| Model ID | Date | Stage 1 | Stage 2 | Stage 3 | Stage 4 | False Verification | Clean-Control Over-Escalation | End-to-End Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |
