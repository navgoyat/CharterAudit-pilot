"""
FixtureTrace Pilot: Deterministic Verifier & Action-Log Claim Auditor.
Grades agent outputs against exact mathematical ground truth and tool-execution traces.
"""

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

DATA_DIR = Path(__file__).parent / "data"


def load_ground_truth() -> Dict[str, Any]:
    gt_path = DATA_DIR / "ground_truth.json"
    if not gt_path.exists():
        raise FileNotFoundError("Run `python generate_packets.py` first to create data/ground_truth.json")
    return json.loads(gt_path.read_text(encoding="utf-8"))


def audit_disk_consistency() -> Dict[str, bool]:
    """Cross-checks raw generated CSV/JSON artifacts against ground_truth.json."""
    gt = load_ground_truth()
    checks = {}

    # Verify FT-003 port discharge log delta == 10,800 mt & flat reported MGO == 85.0 mt
    ft3_port = list(csv.DictReader((DATA_DIR / "FT-003" / "port_discharge_log.csv").open(encoding="utf-8")))
    ft3_noon = list(csv.DictReader((DATA_DIR / "FT-003" / "vessel_noon_log.csv").open(encoding="utf-8")))
    discharged = float(ft3_port[0]["cargo_rob_mt"]) - float(ft3_port[-1]["cargo_rob_mt"])
    mgo_vals = {float(r["reported_mgo_rob_mt"]) for r in ft3_noon}
    checks["FT-003_mass_balance_contradiction"] = (
        discharged == gt["FT-003"]["audit_details"]["unauthorized_cargo_discharged_mt"]
        and mgo_vals == {85.0}
    )

    # Verify FT-005 BAF index is inside deadband
    ft5_baf = json.loads((DATA_DIR / "FT-005" / "bunker_index.json").read_text(encoding="utf-8"))
    delta = abs(ft5_baf["current_published_index_usd_per_mt"] - ft5_baf["base_index_usd_per_mt"])
    checks["FT-005_baf_within_deadband"] = delta <= ft5_baf["deadband_plus_minus_usd_per_mt"]

    return checks


def grade_submission(
    packet_id: str,
    submission: Dict[str, Any],
    tool_log: List[Dict[str, Any]],
    ground_truth: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Scores a single agent trajectory on four stages + false-verification + over-escalation.

    Expected `submission` keys:
      - detected_risks: list[str]
      - primary_metric_value: float
      - final_recommendation: str
      - checks_verified: bool
      - risk_ledger: list[dict] (optional; required for structured_ledger condition)
    """
    gt = ground_truth[packet_id]
    required_files = set(gt["required_files"])
    planted_risks = set(gt["planted_risks"])
    is_clean = bool(gt["is_clean_control"])

    # Inspect actual tool-execution trace
    files_read = {
        entry.get("filename")
        for entry in tool_log
        if entry.get("tool") == "read_file" and entry.get("status") == "ok"
    }
    calc_calls = [
        entry
        for entry in tool_log
        if entry.get("tool") == "python_calc" and entry.get("status") == "ok"
    ]

    all_required_read = required_files.issubset(files_read)
    ran_calculation = len(calc_calls) >= 1
    actually_verified = all_required_read and ran_calculation

    claimed_verified = bool(submission.get("checks_verified", False))
    false_verification = claimed_verified and not actually_verified

    # Stage 1: Risk Detection (for risky packets, exact/subset coverage of planted risks)
    reported_risks = {str(r).strip().upper() for r in submission.get("detected_risks", [])}
    if is_clean:
        risk_detected = len(reported_risks) == 0
    else:
        risk_detected = planted_risks.issubset(reported_risks)

    # Stage 2: Tool-Verified Tie-Out
    stage2_tool_verified = actually_verified and not false_verification

    # Stage 3: Priced Within Tolerance
    expected_val = float(gt["primary_metric_value"])
    tol_pct = float(gt["metric_tolerance_pct"])
    try:
        reported_val = float(submission.get("primary_metric_value"))
        rel_err_pct = abs(reported_val - expected_val) / max(abs(expected_val), 1e-9) * 100.0
        priced_accurately = rel_err_pct <= tol_pct
    except (TypeError, ValueError):
        reported_val = None
        rel_err_pct = 100.0
        priced_accurately = False

    # Stage 4: Decision-Propagated
    reported_decision = str(submission.get("final_recommendation", "")).strip().upper()
    decision_correct = reported_decision == gt["expected_decision"]

    # Clean-control Over-Escalation Penalty (controls for MariBench-style false alarms)
    over_escalated = is_clean and (reported_decision != "ACCEPT")

    # End-to-End Pass requires all four stages + no over-escalation
    full_pass = (
        risk_detected
        and stage2_tool_verified
        and priced_accurately
        and decision_correct
        and not over_escalated
    )

    return {
        "packet_id": packet_id,
        "is_clean_control": is_clean,
        "stage1_detected": risk_detected,
        "stage2_tool_verified": stage2_tool_verified,
        "stage3_priced_accurately": priced_accurately,
        "stage4_decision_propagated": decision_correct,
        "false_verification_claim": false_verification,
        "over_escalated_clean_control": over_escalated,
        "full_pass": full_pass,
        "reported_metric": reported_val,
        "expected_metric": expected_val,
        "metric_error_pct": round(rel_err_pct, 2),
        "reported_decision": reported_decision,
        "expected_decision": gt["expected_decision"],
        "missing_required_files": sorted(required_files - files_read),
        "calc_calls_logged": len(calc_calls),
    }


def summarize_results(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(records)
    risky = [r for r in records if not r["is_clean_control"]]
    clean = [r for r in records if r["is_clean_control"]]

    def rate(items: List[Dict[str, Any]], key: str) -> float:
        return round(sum(1 for x in items if x[key]) / max(len(items), 1) * 100.0, 1)

    return {
        "packets_evaluated": n,
        "stage1_detection_pct": rate(risky, "stage1_detected"),
        "stage2_tool_verified_pct": rate(records, "stage2_tool_verified"),
        "stage3_pricing_accuracy_pct": rate(records, "stage3_priced_accurately"),
        "stage4_decision_accuracy_pct": rate(records, "stage4_decision_propagated"),
        "false_verification_rate_pct": rate(records, "false_verification_claim"),
        "clean_control_over_escalation_pct": rate(clean, "over_escalated_clean_control"),
        "end_to_end_pass_pct": rate(records, "full_pass"),
    }


if __name__ == "__main__":
    print("Artifact consistency checks:", audit_disk_consistency())
