"""Build the static demo page for predictive-maintenance-dispatch into site/.

Reads the committed output of `pm-dispatch simulate` (docs/results.json, docs/results.png).
Standard library only, so it runs in a plain Vercel build container with no install step.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from site_lib import (chart_card, code, fig_img, flow, hbar, page, section, stats, table, write_site)  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "docs/results.json").read_text())
assert R["data"] == "synthetic"
S, M, G = R["simulation_test"], R["rul_model_test"], R["agent_golden_scenarios"]
usd = lambda v: f"${v:,.0f}"  # noqa: E731

hero = stats(
    [
        (f'{S["failures_baseline"]} to {S["failures_policy"]}', f'failures on the same {S["devices_in_scope"]} devices, run to failure vs predictive dispatch ({S["prevention_rate"]:.1%} prevented)'),
        (f'{S["downtime_h_avoided"]:,.0f} h', "unplanned downtime avoided over the test window"),
        (f'{M["mae_days"]:.2f} vs {M["baseline_constant_mae_days"]:.2f}', "days of RUL error: model vs a constant baseline"),
        (f'{G["adk_offline"]["tool_calls_correct"]}/{G["adk_offline"]["tool_calls_expected"]}', "agent tool calls correct on 9 golden scenarios, offline model through the ADK runner"),
    ]
)

arch = flow(
    nodes={
        "fleet": ("Simulated fleet", "1,200 devices, three failure modes", 0, 0),
        "feat": ("Windowed features", "trailing 7 and 14 day stats only", 1, 0),
        "rul": ("RUL model", "gradient boosting, time-based split", 2, 0),
        "cal": ("Calibration", "P(failure within 21 days)", 2, 1),
        "pol": ("Policy", "risk threshold, P1 / P2 / P3 bands", 1, 1),
        "diag": ("Diagnosis", "which signals drifted, so which skill", 0, 1),
        "agent": ("ADK agent, four tools", "health, RUL, work order, assign", 0, 2),
        "sim": ("Work orders + simulation", "vs run to failure", 1, 2),
    },
    edges=[("fleet", "feat", None), ("feat", "rul", None), ("rul", "cal", None), ("cal", "pol", None), ("feat", "diag", None), ("pol", "agent", None), ("diag", "agent", None), ("agent", "sim", None)],
    mobile_order=["fleet", "feat", "rul", "cal", "pol", "diag", "agent", "sim"],
)

fail_svg = hbar(
    [("run to failure", S["failures_baseline"], "#e0707a"), ("predictive dispatch", S["failures_policy"], "#6d9bff")],
    vmax=S["failures_baseline"], title="Failures in the test window", fmt="{:.0f}", label_w=190,
)
cost_svg = hbar(
    [("run to failure", S["cost_baseline"], "#e0707a"), ("predictive dispatch", S["cost_policy"], "#6d9bff")],
    vmax=S["cost_baseline"], title="Cost under the stated assumptions", fmt="${:,.0f}", label_w=190,
)
rul_svg = hbar(
    [("model, all rows", M["mae_days"], "#6d9bff"), ("constant, all rows", M["baseline_constant_mae_days"], "#e0707a"), ("model, RUL <= 14 d", M["mae_days_true_rul_le_14"], "#6d9bff"), ("constant, RUL <= 14 d", M["baseline_constant_mae_days_true_rul_le_14"], "#e0707a")],
    vmax=40, title="RUL mean absolute error in days", fmt="{:.2f}", unit=" d", label_w=190,
)
sim_tbl = table(
    ["Metric", "Run to failure", "Predictive dispatch"],
    [
        ["Failures", S["failures_baseline"], f'<strong>{S["failures_policy"]}</strong> ({S["failures_prevented"]} prevented, {S["prevention_rate"]:.1%})'],
        ["Unplanned downtime hours", f'{S["unplanned_downtime_h_baseline"]:,.0f}', f'{S["unplanned_downtime_h_policy"]:,.0f} ({S["downtime_h_avoided"]:,.0f} avoided)'],
        ["Truck rolls", f'{S["truck_rolls_baseline"]}, all emergency', f'{S["truck_rolls_policy"]} ({S["planned_visits"]} planned, {S["truck_rolls_policy"] - S["planned_visits"]} emergency)'],
        ["Cost under the stated assumptions", usd(S["cost_baseline"]), usd(S["cost_policy"])],
    ],
)

body = ""
body += section("plain", "In plain language", "<p>Equipment tends to break before anyone is sent out, so repairs become costly emergency visits. This project predicts how many days each device has left, turns the riskiest ones into work orders, and has an AI agent assign a technician with the right skill in the right region. On a simulated fleet of 703 devices, failures fell from 615 when every device ran to failure to 15 with predictive dispatch, avoiding 27,550 hours of unplanned downtime. These are simulation results, not field results. The point is how a prediction becomes a scheduled job instead of a report nobody acts on.</p>")
body += section(
    "what",
    "What it does",
    "<p>Equipment breaks before anyone is sent out: a compressor seizes, a lock controller's battery collapses, a gateway drops off the network, and the first sign is a customer complaint. The fix arrives as an emergency truck roll. "
    "Predicting failure is half the job. The other half is deciding which devices get a technician, how urgently, with which skill and from which region.</p>"
    "<p>This repo runs that whole path on a simulated fleet: telemetry, a remaining-useful-life model with an honest time-based split, a policy that converts risk into prioritized work orders, "
    "and a Google ADK agent that executes the policy with four tools and routes each order to a technician. It runs offline with no API key.</p>",
)
body += section("arch", "Architecture", arch, "Routing only considers technicians with the required skill, then prefers the earliest free slot, with a penalty for travelling out of region. The west region has no network-skilled technician on purpose, so those faults must route out of region.")
body += section(
    "results",
    "Results",
    hero
    + "<p>Seed-7 simulated fleet: 1,200 devices over 365 days. Training uses only labels knowable by day 150, calibration and threshold tuning use days 151-200, and the test window is days 200-364: 703 devices alive at day 200 and 54,101 scored device-days.</p>"
    + chart_card("Failures in the test window, same 703 devices", fail_svg)
    + sim_tbl
    + "<ul class=\"tight\">"
    + f'<li><strong>Truck rolls go up, not down.</strong> Dispatch makes {S["truck_rolls_policy"] - S["truck_rolls_baseline"]} more rolls than waiting because it visits every flagged device. They are planned rolls at a lower cost, and the dollar line reflects that.</li>'
    + "<li><strong>The 15 remaining failures.</strong> 14 happened in the first five test days, before the first visits could land, on devices already inside their last days when monitoring started. This is a cold-start effect of replaying from a fixed day, not a steady-state miss rate.</li>"
    + f'<li><strong>Routing.</strong> {S["orders_created"]} work orders, mean {S["mean_days_order_to_visit"]:.1f} days from order to visit, {S["out_of_region_assignments"]} assigned out of region, {S["misrouted_visits"]} misrouted visit, {S["diagnosis_accuracy"]:.1%} of orders with the correct skill. Early replacements: {S["early_replacements"]}.</li>'
    + "</ul>"
    + chart_card("Cost under the stated assumptions", cost_svg, "Assumptions are inputs, editable in policy.Costs: 48 h downtime per unplanned failure, 2 h per planned repair, $120 per downtime hour, $400 per emergency roll, $180 per planned roll.")
    + "<h3>RUL model, test window</h3>"
    + chart_card("Mean absolute error of remaining useful life (days, capped at 45)", rul_svg)
    + "<h3>Agent tool-call correctness</h3>"
    + table(
        ["Runner", "Scenarios passed", "Tool calls correct"],
        [["Direct tool calls", f'{G["direct"]["scenarios_passed"]} / {G["direct"]["scenarios"]}', f'{G["direct"]["tool_calls_correct"]} / {G["direct"]["tool_calls_expected"]}'],
         ["Through the ADK runner, offline model", f'{G["adk_offline"]["scenarios_passed"]} / {G["adk_offline"]["scenarios"]}', f'{G["adk_offline"]["tool_calls_correct"]} / {G["adk_offline"]["tool_calls_expected"]}']],
        numeric=(1, 2),
    )
    + "<p>The scenarios pin the RUL predictions so they test tool selection, arguments and routing, not the model. Scoring is position by position, so an extra, missing or wrong call fails the scenario. "
    "Live-model mode is implemented but was not exercised for these results: no API key was used.</p>"
    + fig_img("img/results.png", "Predictive dispatch results chart"),
    "Simulated fleet, simulated failures and a stated cost model. These are not production results.",
    synthetic=True,
)
body += section(
    "run",
    "Run it",
    code(
        "git clone https://github.com/cdtalley/predictive-maintenance-dispatch.git\n"
        "cd predictive-maintenance-dispatch\n"
        "python -m venv .venv && source .venv/bin/activate\n"
        'pip install -e ".[dev]"\n\n'
        "pm-dispatch golden --adk              # 9 golden scenarios through the ADK runner, offline\n"
        "pm-dispatch simulate --out docs       # train, tune, replay the test window, write results\n"
        "pm-dispatch agent --day 260 --limit 6 # agent triages the 6 riskiest devices that day"
    ),
)

html_text = page(
    repo="predictive-maintenance-dispatch",
    title="predictive-maintenance-dispatch: from failure prediction to routed work orders",
    tagline="Predict which devices will fail, then send the right technician before the emergency truck roll.",
    lede="A remaining-useful-life model, a risk-to-priority policy and a Google ADK agent that creates and routes work orders, replayed against run-to-failure on a simulated fleet. All results are from synthetic data.",
    sections=body,
    desc="Predictive maintenance with an RUL model and a Google ADK dispatch agent, simulated against run-to-failure. Synthetic data. By Drake Talley.",
    kicker="predictive-maintenance-dispatch / live demo",
)
write_site(ROOT / "site", html_text, copy=[ROOT / "docs/results.png"])
print("wrote site/index.html", len(html_text), "bytes")
