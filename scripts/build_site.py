"""Build the static demo page for predictive-maintenance-dispatch into site/.

Reads committed synthetic outputs (docs/results.json, docs/demo_panel.json,
docs/cumulative.json, docs/results.png). Standard library only, so it runs in a
plain Vercel build container with no install step.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from site_lib import (  # noqa: E402
    chart_card,
    code,
    fig_img,
    flow,
    hbar,
    page,
    section,
    stats,
    table,
    write_site,
)

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "docs/results.json").read_text())
PANEL = json.loads((ROOT / "docs/demo_panel.json").read_text())
CUM = json.loads((ROOT / "docs/cumulative.json").read_text())
assert R["data"] == "synthetic"
assert PANEL["data"] == "synthetic"
assert CUM["data"] == "synthetic"
S, M, G = R["simulation_test"], R["rul_model_test"], R["agent_golden_scenarios"]
usd = lambda v: f"${v:,.0f}"  # noqa: E731
GH = "https://github.com/cdtalley/predictive-maintenance-dispatch"
PORTFOLIO = "https://www.draketalley.ai"

story = f"""
<div class="story" id="demo" aria-label="Guided demo">
  <div class="story-bar">
    <div class="story-steps" id="story-steps" role="tablist" aria-label="Demo steps"></div>
    <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
      <span class="story-status" id="story-status">Ready · ~18s guided replay</span>
      <span class="sim-badge">Synthetic data</span>
    </div>
  </div>
  <div class="story-body" id="story-stage" data-step="sense">
    <div class="story-copy">
      <h3 id="story-title">1 · Situation: regional fleet, limited crews</h3>
      <p class="beat" id="story-beat">Illustrative operator: IoT / HVAC gear across regions, fixed technician capacity.</p>
      <div class="btns" style="margin:0">
        <button type="button" class="btn p xl" id="btn-story">Run pipeline</button>
        <a class="btn" href="#console">Policy console</a>
      </div>
    </div>
    <div class="story-viz" id="story-viz" aria-live="polite"></div>
  </div>
</div>
"""

console = f"""
<div class="console" id="console" aria-label="Policy console: threshold, capacity, ADK tool trace">
  <div class="console-bar">
    <div class="controls">
      <div class="ctrl">
        <label for="threshold">Risk threshold</label>
        <div class="val"><span id="threshold-val">0.8</span> · open an order at or above this P(fail ≤ 21 d)</div>
        <input id="threshold" type="range" min="0.3" max="0.9" step="0.1" value="0.8"
          aria-valuemin="0.3" aria-valuemax="0.9" aria-valuenow="0.8">
      </div>
      <div class="ctrl">
        <label for="capacity">Crew capacity</label>
        <div class="val"><span id="capacity-val">2</span> jobs each technician can take per day</div>
        <input id="capacity" type="range" min="1" max="4" step="1" value="2"
          aria-valuemin="1" aria-valuemax="4" aria-valuenow="2">
      </div>
      <span class="sim-badge">Simulated panel · seed {PANEL["seed"]} · day {PANEL["as_of_day"]}</span>
    </div>
    <div class="console-actions">
      <button type="button" class="btn p" id="btn-run">Run agent</button>
      <button type="button" class="btn" id="btn-step">Step</button>
      <button type="button" class="btn" id="btn-reset">Reset</button>
    </div>
  </div>
  <div class="console-grid">
    <aside class="console-side">
      <div class="side-h"><h3>Scored device panel</h3><span>{len(PANEL["devices"])} devices</span></div>
      <div class="fleet-list" id="fleet-list" role="listbox" aria-label="Devices"></div>
      <div class="live-strip" aria-live="polite">
        <div><div class="v" id="live-orders">0</div><div class="k">orders</div><div class="meaning" id="live-orders-m"></div></div>
        <div><div class="v" id="live-prevented">0</div><div class="k">on-time</div><div class="meaning" id="live-prevented-m"></div></div>
        <div><div class="v" id="live-wait">0 d</div><div class="k">mean wait</div><div class="meaning" id="live-wait-m"></div></div>
        <div><div class="v" id="live-ooreg">0</div><div class="k">out of region</div><div class="meaning" id="live-ooreg-m"></div></div>
        <div><div class="v" id="live-late">0</div><div class="k">too late</div><div class="meaning" id="live-late-m"></div></div>
        <div><div class="v" id="live-bands">—</div><div class="k">priority mix</div><div class="meaning" id="live-bands-m"></div></div>
      </div>
      <div class="sched-wrap"><h4>Scheduler assignments</h4><div id="schedule-list"></div></div>
      <p class="panel-note" id="panel-note"></p>
    </aside>
    <div class="console-main">
      <div class="device-head">
        <div>
          <h3 id="device-title">—</h3>
          <p id="device-sub"></p>
        </div>
      </div>
      <div class="metric-row">
        <div class="mcell"><div class="k">RUL est.</div><div class="v" id="metric-rul">—</div><div class="meaning" id="metric-rul-m"></div></div>
        <div class="mcell"><div class="k">Risk ≤21d</div><div class="v" id="metric-risk">—</div><div class="meaning" id="metric-risk-m"></div></div>
        <div class="mcell"><div class="k">Priority</div><div class="v" id="metric-pri">—</div><div class="meaning" id="metric-pri-m"></div></div>
        <div class="mcell"><div class="k">Skill</div><div class="v" id="metric-skill">—</div><div class="meaning" id="metric-skill-m"></div></div>
        <div class="mcell"><div class="k">True RUL</div><div class="v" id="metric-true">—</div><div class="meaning" id="metric-true-m"></div></div>
        <div class="mcell"><div class="k">Action</div><div class="v pill-val" id="metric-action">—</div><div class="meaning" id="metric-action-m"></div></div>
      </div>
      <div class="signal-tabs" id="signal-tabs" role="tablist" aria-label="Sensor traces"></div>
      <div class="chart-box"><svg id="trace-chart" role="img" aria-label="Sensor trace chart"></svg></div>
      <div class="pipe-wrap">
        <h4>ADK tool-call trace</h4>
        <div id="pipeline"></div>
      </div>
    </div>
  </div>
</div>
<p class="sub" style="margin-top:12px">{PANEL["label"]} Change the sliders to see which devices get orders and how the schedule shifts.</p>
"""

hero_stats = stats(
    [
        (
            f'{S["failures_baseline"]} → {S["failures_policy"]}',
            f'failures on the same {S["devices_in_scope"]} devices — run to failure vs predictive dispatch ({S["prevention_rate"]:.1%} prevented)',
        ),
        (
            f'{S["downtime_h_avoided"]:,.0f} h',
            "unplanned downtime hours avoided in the test window under the stated assumptions",
        ),
        (
            f'{M["mae_days"]:.2f} vs {M["baseline_constant_mae_days"]:.2f}',
            "days of RUL error: model vs guessing a constant remaining life",
        ),
        (
            f'{G["adk_offline"]["tool_calls_correct"]}/{G["adk_offline"]["tool_calls_expected"]}',
            "agent tool calls correct on 9 golden scenarios through the ADK runner, offline",
        ),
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
    edges=[
        ("fleet", "feat", None),
        ("feat", "rul", None),
        ("rul", "cal", None),
        ("cal", "pol", None),
        ("feat", "diag", None),
        ("pol", "agent", None),
        ("diag", "agent", None),
        ("agent", "sim", None),
    ],
    mobile_order=["fleet", "feat", "rul", "cal", "pol", "diag", "agent", "sim"],
)

fail_svg = hbar(
    [
        ("run to failure", S["failures_baseline"], "#e0707a"),
        ("predictive dispatch", S["failures_policy"], "#6d9bff"),
    ],
    vmax=S["failures_baseline"],
    title="Failures in the test window",
    fmt="{:.0f}",
)
cost_svg = hbar(
    [
        ("run to failure", S["cost_baseline"], "#e0707a"),
        ("predictive dispatch", S["cost_policy"], "#6d9bff"),
    ],
    vmax=S["cost_baseline"],
    title="Cost under the stated assumptions",
    fmt="${:,.0f}",
)
rul_svg = hbar(
    [
        ("model, all rows", M["mae_days"], "#6d9bff"),
        ("constant, all rows", M["baseline_constant_mae_days"], "#e0707a"),
        ("model, RUL ≤ 14 d", M["mae_days_true_rul_le_14"], "#6d9bff"),
        ("constant, RUL ≤ 14 d", M["baseline_constant_mae_days_true_rul_le_14"], "#e0707a"),
    ],
    vmax=40,
    title="RUL mean absolute error in days",
    fmt="{:.2f}",
    unit=" d",
)
sim_tbl = table(
    ["Metric", "Run to failure", "Predictive dispatch", "Plain meaning"],
    [
        [
            "Failures",
            S["failures_baseline"],
            f'<strong>{S["failures_policy"]}</strong> ({S["failures_prevented"]} prevented, {S["prevention_rate"]:.1%})',
            "How many devices die in the test window",
        ],
        [
            "Unplanned downtime hours",
            f'{S["unplanned_downtime_h_baseline"]:,.0f}',
            f'{S["unplanned_downtime_h_policy"]:,.0f} ({S["downtime_h_avoided"]:,.0f} avoided)',
            "Hours the fleet sits broken waiting on a visit",
        ],
        [
            "Truck rolls",
            f'{S["truck_rolls_baseline"]}, all emergency',
            f'{S["truck_rolls_policy"]} ({S["planned_visits"]} planned, {S["truck_rolls_policy"] - S["planned_visits"]} emergency)',
            "Visits dispatched; planned rolls cost less than emergencies",
        ],
        [
            "Cost under assumptions",
            usd(S["cost_baseline"]),
            usd(S["cost_policy"]),
            "Stated $/hour and roll costs, not a measured invoice",
        ],
    ],
)

compare = f"""
<div class="compare" aria-label="Before and after on the published synthetic run">
  <div class="col before">
    <div class="label">Run-to-failure baseline</div>
    <div class="big bad" id="pub-fail-base">{S["failures_baseline"]}</div>
    <div class="detail">failures on {S["devices_in_scope"]} devices · cost <span id="pub-cost-base">{usd(S["cost_baseline"])}</span></div>
    <div class="meaning">No predictive visits — every failure is an emergency roll</div>
  </div>
  <div class="col after">
    <div class="label">Predictive dispatch policy</div>
    <div class="big ok" id="pub-fail-pol">{S["failures_policy"]}</div>
    <div class="detail">failures · cost <span id="pub-cost-pol">{usd(S["cost_policy"])}</span> · <span id="pub-down">{S["downtime_h_avoided"]:,.0f} h</span> downtime avoided</div>
    <div class="meaning">Same {S["devices_in_scope"]} devices in the held-out test window</div>
  </div>
</div>
<div class="two">
  <div>
    <div class="chart-box"><svg id="cum-chart" role="img" aria-label="Cumulative failures chart"></svg></div>
    <p class="meaning">Cumulative failures over the test window. Red waits. Blue dispatches early.</p>
  </div>
  <div>
    <div class="chart-box"><svg id="tune-chart" role="img" aria-label="Threshold tuning cost chart"></svg></div>
    <p class="meaning">Tuning-window cost by risk threshold (days 151–200 only). Highlighted bar is the chosen 0.8.</p>
  </div>
</div>
<p class="sub">Synthetic seed-7 fleet: 1,200 devices over the year; the {S["devices_in_scope"]} above are those still alive at day 200, when the test window starts. RUL MAE <span id="pub-mae">{M["mae_days"]:.2f} vs {M["baseline_constant_mae_days"]:.2f}</span> days.</p>
"""

client_story = f"""
<div class="client-story" id="client-story" aria-label="Illustrative client story">
  <div class="client-story-head">
    <h2>Client story</h2>
    <span class="note">Illustrative scenario · not a named customer</span>
  </div>
  <div class="client-story-grid">
    <div class="client-cell">
      <div class="label">1 · The situation</div>
      <p>An IoT / HVAC operator with regional field crews wants fewer unplanned outages without sending a truck for every noisy sensor spike.</p>
    </div>
    <div class="client-cell">
      <div class="label">2 · What breaks</div>
      <p>Devices fail quietly until a customer complains; the visit becomes an emergency roll—often the wrong skill or region—and downtime has already started. A RUL score alone does not decide who goes when.</p>
    </div>
    <div class="client-cell">
      <div class="label">3 · What I built</div>
      <p>Drake Talley built a remaining-useful-life model with calibrated P(fail ≤ 21d), a risk-threshold policy (P1/P2/P3), and a Google ADK agent that opens skill-matched work orders and routes technicians—offline, no API key.</p>
    </div>
    <div class="client-cell">
      <div class="label">4 · How you know it works</div>
      <p>Synthetic seed-7 held-out window ({S["devices_in_scope"]} devices alive at day 200): failures {S["failures_baseline"]} → {S["failures_policy"]}; RUL MAE {M["mae_days"]:.2f} d vs {M["baseline_constant_mae_days"]:.2f} d constant baseline; {G["adk_offline"]["tool_calls_correct"]}/{G["adk_offline"]["tool_calls_expected"]} golden ADK tool calls offline.</p>
    </div>
  </div>
</div>
<p class="client-roles">Roles this maps to: Forward Deployed Engineer, AI Engineer, Data Scientist, ML Engineer.</p>
"""

hero_extra = f"""
<p class="hero-point">Predict days of remaining life, open a skill-matched work order when calibrated risk clears the threshold, and route a technician — offline, no API key. Held-out synthetic test window: <strong>{S["failures_baseline"]} → {S["failures_policy"]} failures</strong> on {S["devices_in_scope"]} devices.</p>
{client_story}
<div class="btns">
  <a class="btn p xl" href="#demo" id="hero-run-link">Run pipeline</a>
  <a class="btn" href="{GH}">GitHub</a>
  <a class="btn" href="{PORTFOLIO}">draketalley.ai</a>
</div>
{story}
"""

sections = f'<div class="wrap">{console}</div>'
sections += section(
    "plain",
    "In plain language",
    f"""
<div class="prose">
<p>Equipment tends to break before anyone is sent out, so repairs become costly emergency visits. This project predicts how many days each device has left, turns the riskiest ones into work orders, and has an AI agent assign a technician with the right skill in the right region.</p>
<p>The synthetic fleet has 1,200 devices over a year. The published comparison uses the {S["devices_in_scope"]} still alive at the start of the test window: failures on those devices fell from {S["failures_baseline"]} when every device ran to failure to {S["failures_policy"]} with predictive dispatch, avoiding {S["downtime_h_avoided"]:,.0f} hours of unplanned downtime. These are simulation results, not field results. The point is how a prediction becomes a scheduled job instead of a report nobody acts on.</p>
<p>The guided replay above walks the same path on a smaller scored panel. Held-out metrics are under Results (synthetic seed-7).</p>
</div>
""",
)
sections += f'<div class="wrap">{compare}</div>'
sections += section(
    "arch",
    "Pipeline: features → RUL → calibration → policy → ADK tools",
    arch,
    "Routing only considers technicians with the required skill, then prefers the earliest free slot, with a penalty for travelling out of region. The west region has no network-skilled technician on purpose, so those faults must route out of region.",
)
sections += section(
    "results",
    "Results (synthetic seed-7): RUL MAE + dispatch simulation",
    hero_stats
    + "<p>Seed-7 simulated fleet: 1,200 devices over 365 days. Training uses only labels knowable by day 150, calibration and threshold tuning use days 151–200, and the test window is days 200–364: 703 devices alive at day 200 and 54,101 scored device-days.</p>"
    + chart_card("Failures in the test window, same 703 devices", fail_svg)
    + sim_tbl
    + '<ul class="tight">'
    + f'<li><strong>Truck rolls go up, not down.</strong> Dispatch makes {S["truck_rolls_policy"] - S["truck_rolls_baseline"]} more rolls than waiting because it visits every flagged device. They are planned rolls at a lower cost, and the dollar line reflects that.</li>'
    + "<li><strong>The 15 remaining failures.</strong> 14 happened in the first five test days, before the first visits could land, on devices already inside their last days when monitoring started. This is a cold-start effect of replaying from a fixed day, not a steady-state miss rate.</li>"
    + f'<li><strong>Routing.</strong> {S["orders_created"]} work orders, mean {S["mean_days_order_to_visit"]:.1f} days from order to visit, {S["out_of_region_assignments"]} assigned out of region, {S["misrouted_visits"]} misrouted visit, {S["diagnosis_accuracy"]:.1%} of orders with the correct skill. Early replacements: {S["early_replacements"]}.</li>'
    + "</ul>"
    + chart_card(
        "Cost under the stated assumptions",
        cost_svg,
        "Assumptions are inputs, editable in policy.Costs: 48 h downtime per unplanned failure, 2 h per planned repair, $120 per downtime hour, $400 per emergency roll, $180 per planned roll.",
    )
    + "<h3>RUL model, test window</h3>"
    + chart_card("Mean absolute error of remaining useful life (days, capped at 45)", rul_svg)
    + "<h3>Golden scenarios: tool-call correctness</h3>"
    + table(
        ["Runner", "Scenarios passed", "Tool calls correct", "Plain meaning"],
        [
            [
                "Direct tool calls",
                f'{G["direct"]["scenarios_passed"]} / {G["direct"]["scenarios"]}',
                f'{G["direct"]["tool_calls_correct"]} / {G["direct"]["tool_calls_expected"]}',
                "Planner calling tools without the ADK runner",
            ],
            [
                "ADK runner, offline model",
                f'{G["adk_offline"]["scenarios_passed"]} / {G["adk_offline"]["scenarios"]}',
                f'{G["adk_offline"]["tool_calls_correct"]} / {G["adk_offline"]["tool_calls_expected"]}',
                "Same tools and session through Google ADK, no API key",
            ],
        ],
        numeric=(1, 2),
    )
    + "<p>The scenarios pin the RUL predictions so they test tool selection, arguments and routing, not the model. Scoring is position by position, so an extra, missing or wrong call fails the scenario. "
    "Live-model mode is implemented but was not exercised for these results: no API key was used.</p>"
    + fig_img("img/results.png", "Predictive dispatch results chart"),
    "Simulated fleet, simulated failures and a stated cost model. These are not production results.",
    synthetic=True,
)
sections += section(
    "run",
    "Reproduce locally",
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
sections += section(
    "build",
    "What I'd build for your team",
    f"""
<div class="prose">
<p>The same pattern maps onto a production fleet when the inputs are your telemetry warehouse, your CMMS or work-order system, and your real technician roster. Concretely:</p>
<ul class="tight">
<li><strong>Ingest and features.</strong> Streaming or daily batches of device signals, trailing-window features only (no future leakage), and a label policy that matches how you learn about failures in the field.</li>
<li><strong>RUL and calibration.</strong> A model scored on a time-based holdout, with risk calibrated on a window the model never trained on, and a threshold tuned against your cost assumptions — not against accuracy alone.</li>
<li><strong>Policy and routing.</strong> Priority bands, skill matching, region and capacity constraints, and an audit trail of why each order was opened or skipped.</li>
<li><strong>Agent or workflow layer.</strong> The same four-tool contract can sit behind an ADK / LLM agent for triage, or behind a deterministic job that your ops team already trusts. Golden scenarios pin tool-call correctness the way this repo does.</li>
<li><strong>Evaluation you can defend.</strong> Run-to-failure vs dispatch on the same devices, downtime and roll costs as stated inputs, and a clear line between synthetic proof-of-path and production KPIs.</li>
</ul>
<p>Drake Talley ships that path as production systems: data contracts, model evaluation, agent tooling, and the monitoring that keeps it honest after go-live.</p>
<div class="btns" style="margin-top:18px">
  <a class="btn p" href="{GH}">View source on GitHub</a>
  <a class="btn" href="{PORTFOLIO}">More work: draketalley.ai</a>
  <a class="btn" href="#demo">Run the demo again</a>
</div>
</div>
""",
)

demo_payload = json.dumps({"panel": PANEL, "results": R, "cumulative": CUM}, separators=(",", ":"))
body_scripts = (
    f"<script>window.PM_DEMO={demo_payload};</script>\n"
    '<script src="/demo.js" defer></script>\n'
    "<script>document.getElementById('hero-run-link')&&document.getElementById('hero-run-link').addEventListener('click',function(e){var b=document.getElementById('btn-story');if(b){e.preventDefault();b.scrollIntoView({behavior:'smooth',block:'center'});setTimeout(function(){b.click()},350);}});</script>\n"
)

html_text = page(
    repo="predictive-maintenance-dispatch",
    title="Remaining-useful-life model driving an agentic dispatch loop",
    tagline="Remaining-useful-life model driving an agentic dispatch loop",
    lede="HistGradientBoosting RUL with time-based split and calibrated P(fail ≤ 21d), risk-threshold policy (P1/P2/P3), skill+region routing, Google ADK tools offline.",
    sections=sections,
    desc="RUL model and Google ADK dispatch agent on synthetic fleet data: calibrated risk, work orders, technician routing. By Drake Talley.",
    kicker="predictive-maintenance-dispatch · live demo",
    hero_extra=hero_extra,
    body_scripts=body_scripts,
)

write_site(
    ROOT / "site",
    html_text,
    copy=[ROOT / "docs/results.png"],
    copy_named=[(ROOT / "scripts/demo.js", "demo.js")],
)
print("wrote site/index.html", len(html_text), "bytes")
