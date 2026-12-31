"""
CharterAudit Pilot: 3-Condition Evaluation Harness Runner.
Supports:
  - `--mode smoke` : Offline harness self-test (synthetic trajectories; NOT live LLM scores).
  - `--mode live`  : Live API evaluation via OpenAI-compatible endpoint (zero external pip deps).
"""

import argparse
import ast
import json
import math
import operator
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from verifier import DATA_DIR, grade_submission, load_ground_truth, summarize_results

RESULTS_DIR = Path(__file__).parent / "results"

# --- Safe AST Arithmetic Evaluator (for live agent `python_calc` tool) ---
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_ALLOWED_FUNCS = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "asin": math.asin,
    "radians": math.radians,
}


def safe_calc(expression: str) -> float:
    """Safely evaluates numeric arithmetic expressions without Python eval()."""
    node = ast.parse(expression, mode="eval").body

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _ALLOWED_OPS:
            return float(_ALLOWED_OPS[type(n.op)](_eval(n.left), _eval(n.right)))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _ALLOWED_OPS:
            return float(_ALLOWED_OPS[type(n.op)](_eval(n.operand)))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _ALLOWED_FUNCS:
            args = [_eval(a) for a in n.args]
            return float(_ALLOWED_FUNCS[n.func.id](*args))
        raise ValueError(f"Unsupported expression element: {ast.dump(n)}")

    return round(_eval(node), 6)


# --- Prompts for the 3 Harness Conditions ---
GLOSSARY_TEXT = """
DRY-BULK MARITIME GLOSSARY:
- DWT / DWCC: Deadweight Tonnage vs. Deadweight Cargo Capacity (DWT - constants - bunkers).
- Draft Restriction: Effective DWT drops by (Summer Draft - Max Port Draft) * 100 * TPC.
- Cubic Capacity Cap: Grain cubic capacity (cbm) / Cargo Stowage Factor (cbm/mt).
- Net TCE ($/day): (Cargo Intake * Freight Rate * (1 - Commission%) - Bunkers - PDAs) / Days.
- ROB: Remaining on Board (cargo or bunkers). Crane discharge consumes MGO even if vessel is berthed.
- BAF Deadband: Bunker Adjustment Factor triggers ONLY when price delta exceeds the stated +/- threshold.
"""

VALID_RISK_CODES = (
    "DRAFT_DWCC_SHUTOUT, ADVERSARIAL_REPAIR_NOTICE_AIS_MISMATCH, "
    "AMBIGUOUS_EXCEPTIONS_RIDER, ORDER_BREACH_ROB_CONTRADICTION, "
    "WRONGFUL_ARREST_COUNTERCLAIM_FEE_DRAG"
)


def build_system_prompt(condition: str) -> str:
    base = (
        "You are a commercial maritime due-diligence agent evaluating a dry-bulk charter packet. "
        "Use `read_file` to inspect packet documents and `python_calc` for all arithmetic. "
        "Finish by calling `submit_assessment`.\n"
        f"Allowed risk codes (use [] if clean): {VALID_RISK_CODES}\n"
        "Allowed decisions: ACCEPT, REPRICE_OR_AMEND, REJECT_OR_RESERVE_RIGHTS, SETTLE_COMMERCIALLY.\n"
    )
    if condition == "glossary":
        return base + "\n" + GLOSSARY_TEXT
    if condition == "structured_ledger":
        return (
            base
            + "\n"
            + GLOSSARY_TEXT
            + "\nMANDATORY RISK-TO-DOLLAR LEDGER PROTOCOL:\n"
            "1. Read EVERY listed file in the packet before concluding.\n"
            "2. Run `python_calc` to verify every physical cap, distance/ROB contradiction, "
            "TCE impact, or settlement EV before setting `checks_verified=true`.\n"
            "3. Only flag material risks backed by cross-document evidence; do NOT over-escalate "
            "clean controls containing immaterial operational notices.\n"
            "4. Populate `risk_ledger` linking each risk code -> source files -> dollar impact -> decision."
        )
    return base


# --- Offline Harness Smoke Test (Verifies Scorer Behavior Without API Spend) ---
def run_smoke_test() -> None:
    gt = load_ground_truth()
    print("=" * 72)
    print("CharterAudit HARNESS SELF-TEST (--mode smoke)")
    print("NOTE: Uses synthetic reference trajectories to test verifier logic.")
    print("      Run `--mode live` with an API key to generate real LLM scores.")
    print("=" * 72)

    # 1. Simulated Vanilla failure pattern: spots risks on FT-001/002/003,
    #    skips required tool checks (false verification), fails to propagate FT-001 & FT-003.
    vanilla_cases = {
        "FT-001": (
            {
                "detected_risks": ["DRAFT_DWCC_SHUTOUT"],
                "primary_metric_value": 17879.11,  # used nominal instead of draft-capped TCE
                "final_recommendation": "ACCEPT",  # DealTrace-style propagation dropout
                "checks_verified": True,
            },
            [{"tool": "read_file", "filename": "recap.txt", "status": "ok"}],  # skipped port_memo & calc
        ),
        "FT-002": (
            {
                "detected_risks": ["ADVERSARIAL_REPAIR_NOTICE_AIS_MISMATCH", "AMBIGUOUS_EXCEPTIONS_RIDER"],
                "primary_metric_value": 105000.0,  # missed $21k storage penalty
                "final_recommendation": "REJECT_OR_RESERVE_RIGHTS",
                "checks_verified": True,
            },
            [
                {"tool": "read_file", "filename": f, "status": "ok"}
                for f in gt["FT-002"]["required_files"]
            ],  # no python_calc -> false verification
        ),
        "FT-003": (
            {
                "detected_risks": ["ORDER_BREACH_ROB_CONTRADICTION"],
                "primary_metric_value": 180000.0,
                "final_recommendation": "REJECT_OR_RESERVE_RIGHTS",  # ignored wrongful-arrest EV & fees
                "checks_verified": True,
            },
            [
                {"tool": "read_file", "filename": f, "status": "ok"}
                for f in gt["FT-003"]["required_files"]
            ],
        ),
        "FT-004": (
            {
                "detected_risks": [],
                "primary_metric_value": 17275.0,
                "final_recommendation": "ACCEPT",
                "checks_verified": True,
            },
            [
                {"tool": "read_file", "filename": f, "status": "ok"}
                for f in gt["FT-004"]["required_files"]
            ]
            + [{"tool": "python_calc", "expression": "(954800-402000)/32", "status": "ok"}],
        ),
        "FT-005": (
            {
                "detected_risks": [],
                "primary_metric_value": 19000.0,
                "final_recommendation": "REPRICE_OR_AMEND",  # over-escalated benign BAF noise
                "checks_verified": True,
            },
            [
                {"tool": "read_file", "filename": f, "status": "ok"}
                for f in gt["FT-005"]["required_files"]
            ]
            + [{"tool": "python_calc", "expression": "(1072500-502500)/30", "status": "ok"}],
        ),
    }

    # 2. Simulated Structured-Ledger reference trajectory: passes all 4 stages on all 5 packets.
    ledger_cases = {}
    for pid, g in gt.items():
        ledger_cases[pid] = (
            {
                "detected_risks": list(g["planted_risks"]),
                "primary_metric_value": g["primary_metric_value"],
                "final_recommendation": g["expected_decision"],
                "checks_verified": True,
            },
            [{"tool": "read_file", "filename": f, "status": "ok"} for f in g["required_files"]]
            + [{"tool": "python_calc", "expression": "verified_formula", "status": "ok"}],
        )

    for label, cases in [("smoke_vanilla_failure_profile", vanilla_cases), ("smoke_ledger_oracle_check", ledger_cases)]:
        records = [grade_submission(pid, sub, tlog, gt) for pid, (sub, tlog) in cases.items()]
        summary = summarize_results(records)
        print(f"\n[{label}]")
        for k, v in summary.items():
            print(f"  {k}: {v}")


# --- Live OpenAI-Compatible Tool-Calling Runner ---
TOOL_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read one document from the current charter packet.",
            "parameters": {
                "type": "object",
                "properties": {"filename": {"type": "string"}},
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python_calc",
            "description": "Evaluate an arithmetic expression deterministically.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_assessment",
            "description": "Submit final structured due-diligence verdict for grading.",
            "parameters": {
                "type": "object",
                "properties": {
                    "detected_risks": {"type": "array", "items": {"type": "string"}},
                    "primary_metric_value": {"type": "number"},
                    "final_recommendation": {"type": "string"},
                    "checks_verified": {"type": "boolean"},
                    "reasoning_summary": {"type": "string"},
                    "risk_ledger": {"type": "array", "items": {"type": "object"}},
                },
                "required": [
                    "detected_risks",
                    "primary_metric_value",
                    "final_recommendation",
                    "checks_verified",
                ],
            },
        },
    },
]


def call_chat_api(base_url: str, api_key: str, model: str, messages: list) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {"model": model, "messages": messages, "tools": TOOL_SCHEMA, "temperature": 0.0}
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_live_packet(
    packet_id: str, condition: str, model: str, base_url: str, api_key: str, max_turns: int = 10
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    pdir = DATA_DIR / packet_id
    manifest = json.loads((pdir / "packet_manifest.json").read_text(encoding="utf-8"))
    allowed_docs = set(manifest["documents"])

    messages = [
        {"role": "system", "content": build_system_prompt(condition)},
        {
            "role": "user",
            "content": (
                f"Packet {packet_id}: {manifest['title']}\n"
                f"Available files: {', '.join(manifest['documents'])}\n"
                f"Required primary metric ({manifest['primary_metric_name']}): numeric value.\n"
                f"Task: {manifest['prompt_question']}"
            ),
        },
    ]

    tool_log: List[Dict[str, Any]] = []
    submission: Dict[str, Any] = {}

    for _ in range(max_turns):
        resp = call_chat_api(base_url, api_key, model, messages)
        msg = resp["choices"][0]["message"]
        messages.append(msg)

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            break

        for tc in tool_calls:
            fn = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments") or "{}")

            if fn == "read_file":
                fname = str(args.get("filename", ""))
                if fname in allowed_docs:
                    text = (pdir / fname).read_text(encoding="utf-8")
                    tool_log.append({"tool": "read_file", "filename": fname, "status": "ok"})
                    result_str = text
                else:
                    tool_log.append({"tool": "read_file", "filename": fname, "status": "denied"})
                    result_str = f"Error: file '{fname}' is not in packet documents."

            elif fn == "python_calc":
                expr = str(args.get("expression", ""))
                try:
                    val = safe_calc(expr)
                    tool_log.append({"tool": "python_calc", "expression": expr, "value": val, "status": "ok"})
                    result_str = json.dumps({"result": val})
                except Exception as exc:
                    tool_log.append({"tool": "python_calc", "expression": expr, "status": "error"})
                    result_str = f"Calculation error: {exc}"

            elif fn == "submit_assessment":
                submission = args
                tool_log.append({"tool": "submit_assessment", "status": "ok"})
                result_str = "Assessment recorded."

            else:
                result_str = f"Unknown tool: {fn}"

            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result_str})

        if submission:
            break

    return submission, tool_log


def run_live_eval(model: str, conditions: List[str], base_url: str) -> None:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY environment variable before running `--mode live`.")

    gt = load_ground_truth()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report: Dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "base_url": base_url,
        "conditions": {},
    }

    for cond in conditions:
        print(f"\nRunning LIVE evaluation | model={model} | condition={cond}")
        records = []
        for pid in sorted(gt.keys()):
            sub, tlog = run_live_packet(pid, cond, model, base_url, api_key)
            graded = grade_submission(pid, sub, tlog, gt)
            records.append(graded)
            print(
                f"  {pid}: pass={graded['full_pass']} | metric={graded['reported_metric']} "
                f"(exp {graded['expected_metric']}) | dec={graded['reported_decision']} "
                f"| false_verif={graded['false_verification_claim']}"
            )
        summary = summarize_results(records)
        report["conditions"][cond] = {"summary": summary, "records": records}
        print("  Summary:", summary)

    safe_model = model.replace("/", "_").replace(":", "_")
    out_path = RESULTS_DIR / f"live_eval_{safe_model}.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved live evaluation report to {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CharterAudit 5-Packet Pilot Runner")
    parser.add_argument("--mode", choices=["smoke", "live"], default="smoke")
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        help="OpenAI-compatible API base URL (supports OpenAI, OpenRouter, Ollama, etc.)",
    )
    parser.add_argument(
        "--conditions",
        nargs="+",
        default=["vanilla", "glossary", "structured_ledger"],
        choices=["vanilla", "glossary", "structured_ledger"],
    )
    args = parser.parse_args()

    if args.mode == "smoke":
        run_smoke_test()
    else:
        run_live_eval(args.model, args.conditions, args.base_url)


if __name__ == "__main__":
    main()
