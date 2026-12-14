# predictive-maintenance-dispatch

**[Live demo: https://predictive-maintenance-dispatch.vercel.app](https://predictive-maintenance-dispatch.vercel.app)** — interactive browser demo on committed synthetic data (no API key).

[![Live demo page: top of the page, desktop](docs/demo-screenshot.png)](https://predictive-maintenance-dispatch.vercel.app)

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Google ADK](https://img.shields.io/badge/agent-Google%20ADK-4285F4)
![Runs offline](https://img.shields.io/badge/LLM-optional%20(offline%20by%20default)-lightgrey)

**Predict which devices will fail, then turn the prediction into a prioritized, skill-matched, region-routed work order before the truck has to roll in an emergency. A Google ADK agent runs the dispatch, fully offline with no API key.**

[![Interactive dispatch demo](docs/demo.png)](https://predictive-maintenance-dispatch.vercel.app)

## Client story (illustrative scenario · not a named customer)

1. **The situation.** An IoT / HVAC operator with regional field crews wants fewer unplanned outages without sending a truck for every noisy sensor spike.
2. **What breaks.** Devices fail quietly until a customer complains; the visit becomes an emergency roll—often the wrong skill or region—and downtime has already started. A RUL score alone does not decide who goes when.
3. **What I built.** Drake Talley built a remaining-useful-life model with calibrated P(fail ≤ 21d), a risk-threshold policy (P1/P2/P3), and a Google ADK agent that opens skill-matched work orders and routes technicians—offline, no API key.
4. **How you know it works.** Synthetic seed-7 held-out window (703 devices alive at day 200): failures 615 → 15; RUL MAE 2.68 d vs 10.03 d constant baseline; 26/26 golden ADK tool calls offline.

**Roles this maps to:** Forward Deployed Engineer, AI Engineer, Data Scientist, ML Engineer.

## In plain language

Equipment tends to break before anyone is sent out, so repairs become costly emergency visits. This project predicts how many days each device has left, turns the riskiest ones into work orders, and has an AI agent assign a technician with the right skill in the right region. The synthetic fleet has 1,200 devices over a year; the published comparison uses the 703 still alive at the start of the test window. Failures on those 703 fell from 615 when every device ran to failure to 15 with predictive dispatch, avoiding 27,550 hours of unplanned downtime. These are simulation results, not field results. The point is how a prediction becomes a scheduled job instead of a report nobody acts on.

## The business problem

Equipment breaks down before anyone gets sent out. A compressor seizes, a lock controller's battery collapses, a gateway drops off the network, and the first sign is a customer complaint. The fix then arrives as an emergency truck roll: slow to schedule, expensive, and long on downtime. Predicting failure is half the job. The other half is the part most prediction projects skip: deciding **which** devices get a technician, **how urgently**, **with which skill**, and **from which region**, without flooding the schedule with false alarms.

This repository is that whole path on a simulated fleet: telemetry, a remaining-useful-life (RUL) model with an honest time-based split, a policy that converts risk into work orders, and an agent that executes the policy with four tools and routes each order to a technician.

## Who it is for

- **Owners of IoT device fleets** (locks, sensors, gateways, meters) paying for cloud and field time on every failure.
- **HVAC and field-service companies** that sell uptime and carry the cost of emergency calls.
- **Facilities teams** with a fixed number of technicians and more equipment than they can inspect.

![Cumulative failures and RUL error](docs/results.png)

## Production context

At SentriLock (2022–2025), Drake Talley owned the data science and analytics on IoT device telemetry and access-event data. That production work delivered **50% lower cloud cost, 80% fewer failures, and 35% less downtime**.

Those are results from production work, not from this repository. Everything in [Results](#results-synthetic-data) below comes from running this code on a synthetic fleet. Related repositories: [iot-incident-agent](https://github.com/cdtalley/iot-incident-agent) (detecting and costing incidents in IoT telemetry), [Google-ADK-Portfolio](https://github.com/cdtalley/Google-ADK-Portfolio) (Google ADK multi-agent apps), and [leakage-audit](https://github.com/cdtalley/leakage-audit) (the label-leakage checks that shaped the split used here).

---

## System design

```mermaid
flowchart LR
    A[Synthetic fleet<br/>1,200 devices,<br/>battery, motor,<br/>connectivity decay] --> B[Windowed features<br/>7 and 14 day stats,<br/>slope, baseline z-scores]
    B --> C[RUL model<br/>gradient boosting,<br/>time-based split]
    C --> D[Calibration<br/>P of failure within<br/>21 days]
    D --> E[Policy<br/>risk threshold,<br/>P1 P2 P3 bands]
    B --> F[Diagnosis<br/>which signals drifted,<br/>so which skill]
    E & F --> G{ADK agent}
    G --> T1[get_device_health]
    G --> T2[estimate_rul]
    G --> T3[create_work_order]
    G --> T4[assign_technician<br/>skill, then region,<br/>then load]
    T3 & T4 --> H[Work orders and<br/>technician schedule]
    H --> I[Simulation<br/>vs run to failure]
```

| Module | Role |
| --- | --- |
| `synthetic.py` | Fleet generator: Weibull lifetimes, three failure modes with accelerating degradation curves, per-device baselines, sensor dropouts, transient false-alarm episodes |
| `features.py` | Trailing-window features (never the future), capped RUL labels, and the label-maturity mask used to build the training set |
| `rul.py` | Histogram gradient boosting regressor plus empirical calibration from predicted RUL to `P(fail within horizon)` |
| `policy.py`, `dispatch.py` | Risk-to-priority policy, technician roster, scheduler and routing heuristic |
| `env.py`, `agent.py` | The four tools, the deterministic planner, the ADK agent and the offline model |
| `simulate.py`, `golden.py` | Run-to-failure comparison and golden tool-call scenarios |

**The four agent tools**

| Tool | What it returns |
| --- | --- |
| `get_device_health(device_id)` | status, condition, suspected fault and required skill, per-signal z-scores, region, any open work order |
| `estimate_rul(device_id)` | RUL estimate in days, risk of failure within the horizon, `dispatch_recommended`, and the priority to use |
| `create_work_order(device_id, priority, skill, reason, est_rul_days)` | a work order, or `duplicate` / `error` (invalid priority, skill or device) |
| `assign_technician(work_order_id)` | technician, region, whether they travel from another region, and the visit day |

**Routing heuristic.** Only technicians with the required skill qualify. Each candidate is scored by days until their first free slot, plus a 1.5-day penalty if they are outside the device's region (an out-of-region visit also takes one extra travel day). The lowest score wins. The west region has no network-skilled technician on purpose, so connectivity faults there have to route out of region.

**Offline mode.** Workflow rules live in one function, `plan_next`. With `GOOGLE_API_KEY` (or Vertex AI) configured, a Gemini model drives the ADK `LlmAgent` under the same rules. Without a key, the *same* ADK agent, tools and runner run with `PlannerLlm`, a model stand-in that emits tool calls from `plan_next`. Nothing is mocked below the model: the tools, session and runner are ADK's own.

## Tradeoffs I chose

- **Synthetic fleet instead of NASA C-MAPSS.** C-MAPSS has no regions, skills, battery or connectivity faults, so it cannot exercise routing. Generating the fleet keeps ground truth for every device and removes any download step. The cost: the degradation curves here are cleaner than real ones.
- **Labels are only used once they are knowable.** A training row from day *t* is labeled only if the device had already failed, or at least 45 days of life remained after *t* (the label is then the cap). Rows that would need future failures to label are dropped, not guessed. Device age is excluded as a feature because, under this censoring, the newest training rows all come from devices that already failed, so age learns "old means doomed" and extrapolates badly later.
- **Capped RUL (45 days).** Nobody schedules differently for 90 versus 120 days left. The cap concentrates model capacity on the window where decisions happen.
- **Point estimate plus empirical calibration, not a survival model.** The policy needs `P(fail within 21 days)`. Binning predicted RUL and reading the observed rate from data the model never trained on gives a usable probability without a distributional assumption.
- **Threshold tuned on days before the test window.** The grid minimizes simulated cost on days 151–200 only. The test window is replayed once with the frozen model, policy and scheduler.
- **A deterministic planner behind a real agent interface.** The decision numbers (RUL, risk, priority, skill) come from tools, and the agent cannot override them. That makes the agent testable with exact tool-call traces, and a live model is held to the same rules by its instruction.
- **Costs are inputs.** Downtime hours and dollar costs are stated assumptions in `policy.Costs`, never presented as measurements.

## Results (synthetic data)

All numbers below come from `pm-dispatch simulate` on the seed-7 synthetic fleet (1,200 devices, 365 days, 1,112 failures within the year). They are not production results. Full output: [`docs/results.json`](docs/results.json).

**Split.** Train on labels knowable by day 150 (112,827 rows). Calibrate and tune the threshold on days 151–200 (9,638 rows). Test on days 200–364: 703 devices alive at day 200 and 54,101 scored device-days.

**RUL model (test window)**

| Metric | Model | Constant baseline |
| --- | --- | --- |
| MAE, all rows (days, capped at 45) | **2.68** | 10.03 |
| MAE where true RUL is 14 days or less | **4.36** | 37.64 |

**Dispatch simulation vs run to failure (test window, same 703 devices)**

| Metric | Run to failure | Predictive dispatch |
| --- | --- | --- |
| Failures | 615 | **15** (600 prevented, 97.6%) |
| Unplanned downtime hours | 29,520 | 1,970 (**27,550 avoided**) |
| Truck rolls | 615, all emergency | 641 (626 planned, 15 emergency) |
| Cost under the stated assumptions | $3,788,400 | $355,080 |

- **Truck rolls go up, not down.** Dispatch makes 26 more rolls than waiting (641 against 615) because it visits every flagged device. They are planned rolls at a lower cost, and the dollar line reflects that.
- **Where the 15 remaining failures are.** 14 of them happened in the first five test days, before the first visits could land, on devices already inside their last days when monitoring started. One more failure occurred after day 205. This is a cold-start effect of replaying from a fixed day, not a steady-state miss rate.
- **Routing.** 638 work orders, mean 1.4 days from order to visit, 51 assigned out of region (the west network gap), 1 misrouted visit, and 99.8% of orders carried the correct skill. 12 orders were too late (the device died before the visit).
- **Early replacement.** 0 visits happened more than 45 days before the failure.

**Cost assumptions** (inputs, edit in `policy.Costs`): 48 h downtime per unplanned failure, 2 h per planned repair, $120 per downtime hour, $400 per emergency roll, $180 per planned roll.

**Threshold choice** (tuning window only, simulated cost): thresholds 0.3 and 0.4 gave $202,720 over 390 orders, 0.5 to 0.7 gave $182,680 over 340 orders, and 0.8 gave $170,320 over 311 orders, all preventing the same 209 failures. The policy uses 0.8.

**Agent tool-call correctness (9 golden scenarios, 26 expected tool calls)**

| Runner | Scenarios passed | Tool calls correct |
| --- | --- | --- |
| Direct tool calls | 9 / 9 | 26 / 26 |
| Through the ADK runner, offline model | 9 / 9 | 26 / 26 |

The scenarios pin the RUL predictions so they test tool selection, arguments and routing, not the model: healthy device (no order), imminent battery failure (P1, electrical, local technician), motor wear (P2, mechanical), connectivity in the west (routed out of region), risk under threshold (no order), open order exists (no duplicate), unknown id (clean error), too little history (skipped), and a mixed batch. Scoring is position by position, so an extra, missing or wrong call fails the scenario. Live-model mode is implemented but was **not** exercised for these results: no API key was used.

**Example run** (`pm-dispatch agent --day 260 --limit 6`, offline): six highest-risk devices, six P1 orders.

```text
create_work_order(device_id='D0032', priority='P1', skill='electrical', est_rul_days=1.6)
assign_technician(work_order_id='WO-00001')
...
Created 6 work order(s): WO-00001 D0032 P1 (electrical) -> W1 on day 261; WO-00002 D0041 P1 (electrical) -> N1 on day 261; WO-00003 D0230 P1 (network) -> E1 on day 262; ...
```

## Quickstart

```bash
git clone https://github.com/cdtalley/predictive-maintenance-dispatch.git
cd predictive-maintenance-dispatch
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pm-dispatch golden --adk                   # 9 golden scenarios through the ADK runner, offline
pm-dispatch simulate --out docs            # train, tune, replay the test window, write results
pm-dispatch agent --day 260 --limit 6      # agent triages the 6 riskiest devices that day
pytest
```

`simulate` takes roughly 10 to 40 seconds. If the machine is heavily oversubscribed, set `OMP_NUM_THREADS=1`; on a shared box the gradient boosting fit went from minutes to seconds with it.

With a Gemini model (optional):

```bash
export GOOGLE_API_KEY=...             # or configure Vertex AI
export PM_DISPATCH_MODEL=gemini-3.5-flash   # optional, this is the default
pm-dispatch agent --day 260 --limit 6
```

Use the tools in your own code:

```python
from pm_dispatch.agent import run_adk
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.env import DispatchEnv, ModelPredictor
from pm_dispatch.simulate import run_experiment

exp = run_experiment()
day_rows = exp.features[exp.features["day"] == 260]
env = DispatchEnv(
    exp.fleet.devices,
    exp.fleet.telemetry,
    exp.features,
    ModelPredictor(exp.model, day_rows, exp.policy.horizon_days),
    Scheduler(),
    exp.policy,
    as_of=260,
)
run = run_adk(env, ["D0032", "D0041"])  # offline without a key, Gemini with one
print(run.final_text)
```

## Tests and tooling

- `pytest`: 41 tests covering the generator, leakage-free features, the label-maturity mask, the time split, calibration, routing and capacity, the four tools, ADK-versus-direct trace equality, golden scoring (including a check that a wrong trace fails), agent-versus-policy agreement on a real day, and the CLI.
- `ruff check . && ruff format --check .` for lint and format. Packaging is `pyproject.toml`, Python 3.11 or newer.

## Limitations

- The synthetic degradation is smooth and monotone with 30–60 days of warning, and transients are the only false alarms. A 97.6% prevention rate is what that setup allows, not a forecast for a real fleet, where noisier signals, abrupt failures and missed telemetry will lower it.
- Each repaired device is assumed fully fixed and removed from the failure process. Repair quality, spare-part stock and repeat failures are not modeled.
- Technicians never call in sick, and travel is one flat day. A real router would use distances, shifts and parts.
- Downtime hours and dollar costs are assumptions. Change them in `policy.Costs` and the cost lines change; the failure counts do not.
- The model is frozen after day 200. A production system would retrain on a schedule and watch for drift.

## License

MIT. Built by [Drake Talley](https://github.com/cdtalley).
