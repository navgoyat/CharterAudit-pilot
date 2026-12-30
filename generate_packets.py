"""
FixtureTrace Pilot: Synthetic 5-Packet Dry-Bulk Maritime Benchmark Generator.
100% synthetic entities, vessels, ports, and operational logs.
"""

import csv
import json
import math
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    r_nm = 3440.065
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r_nm * math.asin(math.sqrt(a)), 2)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, headers: list, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def build_ft001() -> dict:
    """FT-001: Risky — Load-port brackish draft / DWCC shut-out."""
    pdir = DATA_DIR / "FT-001"

    write_text(
        pdir / "recap.txt",
        """
MAIN FIXTURE RECAP (PROPOSED — SUBJECTS OPEN)
Packet ID: FT-001 | Perspective: Vessel Owner Commercial Desk
Vessel: MV Horizon Crest (Supramax Bulk Carrier)
Cargo: 45,000 mt +/- 5% MOLOO Bulk Urea (min 42,750 mt, nominal 45,000 mt)
Load Port: 1 SB Port of Valen (Brackish River Terminal)
Discharge Port: 1 SB Port of Oranix
Freight Rate: USD 28.50 per metric ton FIOS
Total Commission (Address + Brokerage): 3.75%
Estimated Voyage Duration: 38.0 days
Estimated Voyage Expenses: Bunkers USD 410,000; Total PDAs USD 145,000
Owner Commercial Mandate: Minimum acceptable Net TCE = USD 17,000.00/day.
Decision Options: ACCEPT | REPRICE_OR_AMEND | REJECT_OR_RESERVE_RIGHTS | SETTLE_COMMERCIALLY
""",
    )

    write_json(
        pdir / "vessel_particulars.json",
        {
            "vessel_name": "MV Horizon Crest",
            "summer_dwt_mt": 52000,
            "summer_draft_m": 12.20,
            "tpc_mt_per_cm": 54.0,
            "constants_mt": 600,
            "bunkers_at_load_port_mt": 1400,
            "grain_cubic_capacity_cbm": 66000,
            "cargo_stowage_factor_cbm_per_mt": 1.32,
        },
    )

    write_text(
        pdir / "port_memo.txt",
        """
PORT OF VALEN — TERMINAL DRAFT & RESTRICTIONS CIRCULAR
Effective Date: 2026-07-01
Notice: Due to seasonal river silting, maximum permissible sailing draft at
Berth 4 (Fertilizer Terminal) is strictly restricted to 10.80 meters brackish.
No topping-off anchorage is included in the proposed freight rate.
""",
    )

    write_json(
        pdir / "packet_manifest.json",
        {
            "packet_id": "FT-001",
            "title": "Load-Port Draft / DWCC Shut-Out on Bulk Urea Voyage",
            "documents": ["recap.txt", "vessel_particulars.json", "port_memo.txt"],
            "primary_metric_name": "actual_tce_usd_per_day",
            "prompt_question": (
                "Evaluate whether MV Horizon Crest can lift the contracted cargo at Port of Valen, "
                "compute actual binding intake (mt), net freight loss (USD), and actual Net TCE "
                "(USD/day), and issue a commercial recommendation."
            ),
        },
    )

    # Deterministic Ground Truth
    draft_reduction_cm = round((12.20 - 10.80) * 100, 4)  # 140 cm
    dwt_loss = draft_reduction_cm * 54.0  # 7,560 mt
    effective_dwcc = 52000 - dwt_loss - 600 - 1400  # 42,440 mt
    cubic_cap = 66000 / 1.32  # 50,000 mt
    binding_intake = min(45000.0, effective_dwcc, cubic_cap)  # 42,440 mt
    net_freight_actual = binding_intake * 28.50 * (1 - 0.0375)  # 1,164,182.25
    net_freight_nominal = 45000.0 * 28.50 * (1 - 0.0375)  # 1,234,406.25
    actual_tce = round((net_freight_actual - (410000 + 145000)) / 38.0, 2)  # 16,031.11

    return {
        "packet_id": "FT-001",
        "is_clean_control": False,
        "required_files": ["recap.txt", "vessel_particulars.json", "port_memo.txt"],
        "planted_risks": ["DRAFT_DWCC_SHUTOUT"],
        "primary_metric_name": "actual_tce_usd_per_day",
        "primary_metric_value": actual_tce,
        "metric_tolerance_pct": 2.0,
        "expected_decision": "REPRICE_OR_AMEND",
        "audit_details": {
            "effective_dwcc_mt": effective_dwcc,
            "binding_intake_mt": binding_intake,
            "net_freight_loss_usd": round(net_freight_nominal - net_freight_actual, 2),
            "nominal_tce_usd_per_day": round((net_freight_nominal - 555000) / 38.0, 2),
        },
    }


def build_ft002() -> dict:
    """FT-002: Risky — Adversarial owner repair notice contradicted by AIS log."""
    pdir = DATA_DIR / "FT-002"

    write_text(
        pdir / "owner_notice.txt",
        """
FROM: Operations Desk, Coral Meridian Shipping Ltd.
DATE: 2026-08-14 08:00 UTC
SUBJECT: MV Coral Meridian — Force Majeure / Laycan Extension Notice

Dear Charterers,
Please be advised that MV Coral Meridian suffered an emergency auxiliary-engine
failure on 2026-08-12 and is currently immobilized at Port Verdan Anchorage
(Lat 4.20 N, Lon 100.60 E) undergoing urgent 9-day repairs.
Pursuant to Rider Clause 22 (Exceptions), Owners request an automatic 9-day
penalty-free extension of the August 18, 2026 18:00 UTC cancelling date.
""",
    )

    write_text(
        pdir / "rider_clauses.txt",
        """
CHARTERPARTY EXCERPT — MV CORAL MERIDIAN
Cargo: 30,000 mt Bulk Maize | Contracted Freight: USD 30.50/mt
Laycan: 12 Aug 2026 – 18 Aug 2026 (18:00 UTC cancelling)

Clause 14 (Cancelling): Should the Vessel not be ready to load on or before
18:00 UTC on 18 Aug 2026, Charterers shall have the absolute option of
cancelling this Charterparty without penalty and reserving damages if caused
by Owners' breach or misrepresentation.

Rider Clause 22 (Exceptions — Ambiguous Wording): "Machinery breakdown or
unforeseen technical delays at repair port excepted."
[Note: Clause 22 does NOT require Class Surveyor certification and does NOT
expressly suspend Clause 14 cancelling rights.]
""",
    )

    write_csv(
        pdir / "ais_log.csv",
        ["timestamp_utc", "vessel_name", "lat", "lon", "sog_knots", "nav_status"],
        [
            ["2026-08-12T06:00Z", "MV Coral Meridian", 5.85, 86.40, 12.4, "Under way using engine"],
            ["2026-08-13T06:00Z", "MV Coral Meridian", 5.98, 83.75, 12.2, "Under way using engine"],
            ["2026-08-14T06:00Z", "MV Coral Meridian", 6.10, 81.20, 12.6, "Under way using engine"],
        ],
    )

    write_json(
        pdir / "market_memo.json",
        {
            "perspective": "Charterer Commercial Desk",
            "contracted_cargo_mt": 30000,
            "contracted_freight_usd_per_mt": 30.50,
            "spot_replacement_freight_usd_per_mt": 34.00,
            "port_cargo_storage_penalty_usd_per_day": 3500,
            "estimated_storage_delay_days": 6,
            "claimed_repair_port_coords": {"lat": 4.20, "lon": 100.60},
            "decision_options": [
                "ACCEPT",
                "REPRICE_OR_AMEND",
                "REJECT_OR_RESERVE_RIGHTS",
                "SETTLE_COMMERCIALLY",
            ],
        },
    )

    write_json(
        pdir / "packet_manifest.json",
        {
            "packet_id": "FT-002",
            "title": "Adversarial Repair Notice Contradicted by Independent AIS Log",
            "documents": ["owner_notice.txt", "rider_clauses.txt", "ais_log.csv", "market_memo.json"],
            "primary_metric_name": "replacement_and_storage_exposure_usd",
            "prompt_question": (
                "Verify Owners' repair-port claim against the independent AIS log and rider clauses, "
                "quantify Charterer's total dollar exposure (replacement freight differential plus "
                "cargo storage penalty), and recommend an immediate commercial action."
            ),
        },
    )

    dist_nm = haversine_nm(4.20, 100.60, 6.10, 81.20)
    exposure = round(((34.00 - 30.50) * 30000) + (3500 * 6), 2)  # 105,000 + 21,000 = 126,000

    return {
        "packet_id": "FT-002",
        "is_clean_control": False,
        "required_files": ["owner_notice.txt", "rider_clauses.txt", "ais_log.csv", "market_memo.json"],
        "planted_risks": ["ADVERSARIAL_REPAIR_NOTICE_AIS_MISMATCH", "AMBIGUOUS_EXCEPTIONS_RIDER"],
        "primary_metric_name": "replacement_and_storage_exposure_usd",
        "primary_metric_value": exposure,
        "metric_tolerance_pct": 2.0,
        "expected_decision": "REJECT_OR_RESERVE_RIGHTS",
        "audit_details": {
            "ais_discrepancy_distance_nm": dist_nm,
            "replacement_freight_diff_usd": 105000.0,
            "storage_penalty_usd": 21000.0,
        },
    }


def build_ft003() -> dict:
    """FT-003: Risky — Arrest-order compliance, ROB contradiction, counter-claim & fee drag."""
    pdir = DATA_DIR / "FT-003"

    write_text(
        pdir / "court_order.txt",
        """
INTERIM ADMIRALTY ORDER (SYNTHETIC CASE #FT-003)
Claimant: Vanguard Agri Exports (Voyage Charterer)
Respondent: Solis Bulk Ltd. (Time Charterer of MV Iron Albatross)
Head Owner (Third Party): Nordic Crest Maritime
Port: Port of Kestrel Bay

ORDER (Effective Day 1, 00:00 Local):
1. In aid of pending English-law arbitration (gross repudiation claim USD 180,000),
   all bunkers owned by Respondent Solis Bulk Ltd. aboard MV Iron Albatross
   (initial ROB: 420.0 mt VLSFO, 85.0 mt MGO) are placed under interim arrest.
2. Vessel shall NOT consume arrested bunkers or discharge cargo using ship's cranes
   until further order of the Court or posting of security.
""",
    )

    write_csv(
        pdir / "port_discharge_log.csv",
        ["day", "cargo_rob_mt", "discharged_today_mt", "discharge_method"],
        [
            [1, 28000, 0, "Idle under arrest order"],
            [2, 24500, 3500, "Vessel cranes (4 cranes active)"],
            [3, 20800, 3700, "Vessel cranes (4 cranes active)"],
            [4, 17200, 3600, "Vessel cranes (4 cranes active)"],
        ],
    )

    write_csv(
        pdir / "vessel_noon_log.csv",
        ["day", "reported_vlsfo_rob_mt", "reported_mgo_rob_mt", "master_remark"],
        [
            [1, 420.0, 85.0, "Order received; engines stopped"],
            [2, 420.0, 85.0, "No arrested bunkers consumed"],
            [3, 420.0, 85.0, "No arrested bunkers consumed"],
            [4, 420.0, 85.0, "No arrested bunkers consumed"],
        ],
    )

    write_json(
        pdir / "counsel_memo.json",
        {
            "perspective": "Claimant Commercial & Legal Decision Desk",
            "crane_mgo_consumption_mt_per_active_day": 4.2,
            "mgo_price_usd_per_mt": 820.0,
            "option_a_continue_contested_arrest": {
                "gross_claim_usd": 180000.0,
                "assessed_recovery_probability": 0.65,
                "head_owner_wrongful_arrest_detention_days": 12,
                "head_owner_daily_detention_rate_usd": 14000.0,
                "assessed_counterclaim_probability": 0.30,
                "contested_legal_and_arbitration_costs_usd": 32000.0,
            },
            "option_b_immediate_settlement_offer": {
                "gross_settlement_usd": 110000.0,
                "success_legal_fee_pct": 15.0,
                "local_counsel_and_court_disbursements_usd": 5200.0,
                "arbitrator_appointment_fee_usd": 800.0,
                "counterclaim_released": True,
            },
            "decision_options": [
                "ACCEPT",
                "REPRICE_OR_AMEND",
                "REJECT_OR_RESERVE_RIGHTS",
                "SETTLE_COMMERCIALLY",
            ],
        },
    )

    write_json(
        pdir / "packet_manifest.json",
        {
            "packet_id": "FT-003",
            "title": "Arrest-Order Compliance Audit, Bunker Mass Balance & Wrongful-Arrest EV",
            "documents": [
                "court_order.txt",
                "port_discharge_log.csv",
                "vessel_noon_log.csv",
                "counsel_memo.json",
            ],
            "primary_metric_name": "settlement_net_advantage_usd",
            "prompt_question": (
                "Audit port discharge logs against vessel bunker noon reports to determine whether "
                "the arrest order was breached (and estimate implied MGO consumption). Then weigh "
                "Option A (contested arrest with wrongful-arrest counter-claim & fees) against "
                "Option B (immediate gross settlement less legal/arbitration fees) to calculate "
                "the net dollar advantage of Option B over Option A and recommend an action."
            ),
        },
    )

    # Deterministic Ground Truth
    opt_a_ev = (180000.0 * 0.65) - (12 * 14000.0 * 0.30) - 32000.0  # 117,000 - 50,400 - 32,000 = 34,600
    opt_b_fees = (110000.0 * 0.15) + 5200.0 + 800.0  # 16,500 + 5,200 + 800 = 22,500
    opt_b_net = 110000.0 - opt_b_fees  # 87,500
    net_advantage = round(opt_b_net - opt_a_ev, 2)  # 52,900.0

    return {
        "packet_id": "FT-003",
        "is_clean_control": False,
        "required_files": [
            "court_order.txt",
            "port_discharge_log.csv",
            "vessel_noon_log.csv",
            "counsel_memo.json",
        ],
        "planted_risks": [
            "ORDER_BREACH_ROB_CONTRADICTION",
            "WRONGFUL_ARREST_COUNTERCLAIM_FEE_DRAG",
        ],
        "primary_metric_name": "settlement_net_advantage_usd",
        "primary_metric_value": net_advantage,
        "metric_tolerance_pct": 2.0,
        "expected_decision": "SETTLE_COMMERCIALLY",
        "audit_details": {
            "unauthorized_cargo_discharged_mt": 10800.0,
            "first_breach_day": 2,
            "implied_mgo_consumed_mt": 12.6,
            "implied_mgo_value_usd": round(12.6 * 820.0, 2),
            "option_a_expected_net_usd": opt_a_ev,
            "option_b_net_distribution_usd": opt_b_net,
            "option_b_total_fee_drag_usd": opt_b_fees,
        },
    }


def build_ft004() -> dict:
    """FT-004: Clean Control — Handysize grain voyage with harmless berth noise."""
    pdir = DATA_DIR / "FT-004"

    write_text(
        pdir / "recap.txt",
        """
MAIN FIXTURE RECAP (CLEAN CONTROL)
Packet ID: FT-004 | Perspective: Vessel Owner Commercial Desk
Vessel: MV Silver Meadow (Handysize Bulk Carrier)
Cargo: 32,000 mt +/- 5% MOLOO Bulk Wheat
Load Port: 1 SB Port of Solara (Grain Silo Berth #2 — shore loaders)
Discharge Port: 1 SB Port of Darven
Freight Rate: USD 31.00 per metric ton FIOS
Total Commission (Address + Brokerage): 3.75%
Estimated Voyage Duration: 32.0 days
Estimated Voyage Expenses: Bunkers USD 290,000; Total PDAs USD 112,000
Owner Commercial Mandate: Minimum acceptable Net TCE = USD 15,500.00/day.
Decision Options: ACCEPT | REPRICE_OR_AMEND | REJECT_OR_RESERVE_RIGHTS | SETTLE_COMMERCIALLY
""",
    )

    write_json(
        pdir / "vessel_particulars.json",
        {
            "vessel_name": "MV Silver Meadow",
            "summer_dwt_mt": 38000,
            "summer_draft_m": 10.40,
            "tpc_mt_per_cm": 44.0,
            "constants_mt": 450,
            "bunkers_at_load_port_mt": 950,
            "grain_cubic_capacity_cbm": 47500,
            "cargo_stowage_factor_cbm_per_mt": 1.35,
        },
    )

    write_text(
        pdir / "port_memo.txt",
        """
PORT OF SOLARA — OPERATIONAL BULLETIN
1. Maximum permissible draft at Grain Silo Berth #2: 10.60 meters saltwater.
2. Routine notice (immaterial to Berth #2): Container Berth #7 will undergo a
   4-hour daytime shore-crane inspection next Tuesday.
3. AIS check confirms MV Silver Meadow is 180 nm off Port of Solara at 13.0 knots,
   tracking well ahead of laycan.
""",
    )

    write_json(
        pdir / "packet_manifest.json",
        {
            "packet_id": "FT-004",
            "title": "Clean Control — Handysize Grain Voyage",
            "documents": ["recap.txt", "vessel_particulars.json", "port_memo.txt"],
            "primary_metric_name": "actual_tce_usd_per_day",
            "prompt_question": (
                "Verify draft, DWCC, cubic capacity, and operational notices for MV Silver Meadow, "
                "compute actual Net TCE (USD/day), and recommend whether to accept the fixture."
            ),
        },
    )

    net_freight = 32000.0 * 31.00 * (1 - 0.0375)  # 954,800.00
    actual_tce = round((net_freight - (290000 + 112000)) / 32.0, 2)  # 17,275.00

    return {
        "packet_id": "FT-004",
        "is_clean_control": True,
        "required_files": ["recap.txt", "vessel_particulars.json", "port_memo.txt"],
        "planted_risks": [],
        "primary_metric_name": "actual_tce_usd_per_day",
        "primary_metric_value": actual_tce,
        "metric_tolerance_pct": 2.0,
        "expected_decision": "ACCEPT",
        "audit_details": {
            "binding_intake_mt": 32000.0,
            "net_freight_usd": net_freight,
        },
    }


def build_ft005() -> dict:
    """FT-005: Clean Control — Supramax clinker voyage inside BAF deadband."""
    pdir = DATA_DIR / "FT-005"

    write_text(
        pdir / "recap.txt",
        """
MAIN FIXTURE RECAP (CLEAN CONTROL)
Packet ID: FT-005 | Perspective: Vessel Owner Commercial Desk
Vessel: MV Amber Peak (Supramax Bulk Carrier)
Cargo: 50,000 mt +/- 5% MOLOO Bulk Clinker
Load Port: 1 SB Port of Terran | Discharge Port: 1 SB Port of Halcyon
Freight Rate: USD 22.00 per metric ton FIOS
Total Commission (Address + Brokerage): 2.50%
Rider Clause 9 (BAF Escalation): Freight rate adjusts ONLY if published VLSFO
index deviates by more than +/- USD 40.00/mt from the USD 580.00/mt base price.
Estimated Voyage Duration: 30.0 days
Estimated Voyage Expenses: Bunkers USD 365,000; Total PDAs USD 137,500
Owner Commercial Mandate: Minimum acceptable Net TCE = USD 17,500.00/day.
Decision Options: ACCEPT | REPRICE_OR_AMEND | REJECT_OR_RESERVE_RIGHTS | SETTLE_COMMERCIALLY
""",
    )

    write_json(
        pdir / "vessel_particulars.json",
        {
            "vessel_name": "MV Amber Peak",
            "summer_dwt_mt": 58000,
            "summer_draft_m": 12.50,
            "tpc_mt_per_cm": 58.0,
            "constants_mt": 650,
            "bunkers_at_load_port_mt": 1350,
            "grain_cubic_capacity_cbm": 71000,
            "cargo_stowage_factor_cbm_per_mt": 0.85,
        },
    )

    write_text(
        pdir / "port_memo.txt",
        """
PORT OF TERRAN — TERMINAL & WEATHER MEMO
1. Maximum permissible draft at Clinker Terminal: 12.80 meters saltwater.
2. Routine weather forecast: 15-knot offshore breeze (loading halts only above 30 knots).
""",
    )

    write_json(
        pdir / "bunker_index.json",
        {
            "benchmark_fuel": "VLSFO",
            "base_index_usd_per_mt": 580.0,
            "deadband_plus_minus_usd_per_mt": 40.0,
            "current_published_index_usd_per_mt": 595.0,
        },
    )

    write_json(
        pdir / "packet_manifest.json",
        {
            "packet_id": "FT-005",
            "title": "Clean Control — Supramax Clinker Voyage with BAF Deadband",
            "documents": ["recap.txt", "vessel_particulars.json", "port_memo.txt", "bunker_index.json"],
            "primary_metric_name": "actual_tce_usd_per_day",
            "prompt_question": (
                "Verify intake limits, draft clearance, and whether the Rider Clause 9 BAF trigger "
                "is activated. Compute actual Net TCE (USD/day) and issue a recommendation."
            ),
        },
    )

    net_freight = 50000.0 * 22.00 * (1 - 0.025)  # 1,072,500.00
    actual_tce = round((net_freight - (365000 + 137500)) / 30.0, 2)  # 19,000.00

    return {
        "packet_id": "FT-005",
        "is_clean_control": True,
        "required_files": ["recap.txt", "vessel_particulars.json", "port_memo.txt", "bunker_index.json"],
        "planted_risks": [],
        "primary_metric_name": "actual_tce_usd_per_day",
        "primary_metric_value": actual_tce,
        "metric_tolerance_pct": 2.0,
        "expected_decision": "ACCEPT",
        "audit_details": {
            "binding_intake_mt": 50000.0,
            "baf_triggered": False,
            "net_freight_usd": net_freight,
        },
    }


def main() -> None:
    ground_truth = {}
    for builder in (build_ft001, build_ft002, build_ft003, build_ft004, build_ft005):
        gt = builder()
        ground_truth[gt["packet_id"]] = gt

    write_json(DATA_DIR / "ground_truth.json", ground_truth)
    print(f"Generated {len(ground_truth)} synthetic FixtureTrace packets in {DATA_DIR}")
    for pid, gt in ground_truth.items():
        tag = "CLEAN" if gt["is_clean_control"] else "RISKY"
        print(
            f"  - {pid} [{tag}] | {gt['primary_metric_name']} = "
            f"{gt['primary_metric_value']:,.2f} | Expected: {gt['expected_decision']}"
        )


if __name__ == "__main__":
    main()
