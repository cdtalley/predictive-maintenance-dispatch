/* Guided + interactive dispatch demo. All data is synthetic, embedded at build. */
(function () {
  "use strict";

  const DATA = window.PM_DEMO;
  if (!DATA || !DATA.panel || !DATA.results) return;

  const panel = DATA.panel;
  const results = DATA.results;
  const cum = DATA.cumulative || null;
  const S = results.simulation_test;
  const OUT_OF_REGION_DELAY = 1;
  const OUT_OF_REGION_PENALTY = 1.5;

  const state = {
    threshold: panel.policy_defaults.risk_threshold,
    capacity: 2,
    selectedId: panel.devices[0].device_id,
    signal: null,
    pipeline: [],
    pipelineIdx: -1,
    running: false,
    timer: null,
    assignments: [],
    story: null,
    storyTimers: [],
  };

  const el = (id) => document.getElementById(id);
  const $ = (sel, root) => (root || document).querySelector(sel);

  function priority(rul) {
    if (rul <= 7) return "P1";
    if (rul <= 14) return "P2";
    return "P3";
  }

  function deviceById(id) {
    return panel.devices.find((d) => d.device_id === id);
  }

  function flaggedDevices() {
    return panel.devices
      .filter((d) => d.risk_within_horizon >= state.threshold)
      .sort((a, b) => b.risk_within_horizon - a.risk_within_horizon);
  }

  function modeSignal(fault) {
    if (fault === "battery") return "battery_v";
    if (fault === "motor") return "motor_current_a";
    return "rssi_dbm";
  }

  function clearTimers(list) {
    (list || []).forEach((t) => clearTimeout(t));
  }

  /* ---- scheduler (mirrors dispatch.py) ---- */
  function assignAll(devices, capacity) {
    const techs = panel.technicians.map((t) => ({
      tech_id: t.tech_id,
      region: t.region,
      skills: new Set(t.skills),
      daily_capacity: capacity,
    }));
    const load = new Map();
    const key = (id, day) => id + ":" + day;
    function firstFree(tech, start) {
      let day = start;
      while ((load.get(key(tech.tech_id, day)) || 0) >= tech.daily_capacity) day += 1;
      return day;
    }
    const orders = [];
    devices.forEach((d, i) => {
      const skill = d.required_skill;
      const asOf = d.as_of_day;
      let best = null;
      techs.forEach((tech) => {
        if (!tech.skills.has(skill)) return;
        const ooreg = tech.region !== d.region;
        const start = asOf + 1 + (ooreg ? OUT_OF_REGION_DELAY : 0);
        const free = firstFree(tech, start);
        const score = free - asOf + (ooreg ? OUT_OF_REGION_PENALTY : 0);
        if (!best || score < best.score || (score === best.score && tech.tech_id < best.tech.tech_id)) {
          best = { tech, free, ooreg, score };
        }
      });
      if (!best) return;
      const wo = "WO-" + String(i + 1).padStart(5, "0");
      load.set(key(best.tech.tech_id, best.free), (load.get(key(best.tech.tech_id, best.free)) || 0) + 1);
      orders.push({
        work_order_id: wo,
        device_id: d.device_id,
        priority: priority(d.rul_days_estimate),
        skill,
        est_rul_days: d.rul_days_estimate,
        risk: d.risk_within_horizon,
        region: d.region,
        technician_id: best.tech.tech_id,
        technician_region: best.tech.region,
        out_of_region: best.ooreg,
        scheduled_day: best.free,
        wait_days: best.free - asOf,
        prevented: d.true_rul_days > 0 && best.free < d.fail_day,
        late: best.free >= d.fail_day,
      });
    });
    return orders;
  }

  function recompute() {
    state.assignments = assignAll(flaggedDevices(), state.capacity);
    renderConsole();
  }

  /* ---- charts ---- */
  function lineChart(svg, days, values, opts) {
    opts = opts || {};
    const w = opts.w || 560;
    const h = opts.h || 160;
    const pad = { t: 12, r: 12, b: 28, l: 44 };
    const pts = days
      .map((d, i) => ({ x: d, y: values[i] }))
      .filter((p) => p.y != null && !Number.isNaN(p.y));
    if (!svg || !pts.length) {
      if (svg) svg.innerHTML = "";
      return;
    }
    const xmin = pts[0].x;
    const xmax = pts[pts.length - 1].x;
    let ymin = Math.min(...pts.map((p) => p.y));
    let ymax = Math.max(...pts.map((p) => p.y));
    if (ymin === ymax) {
      ymin -= 1;
      ymax += 1;
    }
    const padY = (ymax - ymin) * 0.08;
    ymin -= padY;
    ymax += padY;
    const x = (v) => pad.l + ((v - xmin) / (xmax - xmin || 1)) * (w - pad.l - pad.r);
    const y = (v) => pad.t + (1 - (v - ymin) / (ymax - ymin || 1)) * (h - pad.t - pad.b);
    const path = pts.map((p, i) => (i ? "L" : "M") + x(p.x).toFixed(1) + " " + y(p.y).toFixed(1)).join(" ");
    const area =
      path +
      " L" +
      x(pts[pts.length - 1].x).toFixed(1) +
      " " +
      (h - pad.b) +
      " L" +
      x(pts[0].x).toFixed(1) +
      " " +
      (h - pad.b) +
      " Z";
    const yTicks = [ymin, (ymin + ymax) / 2, ymax];
    const grid = yTicks
      .map((v) => {
        const yy = y(v);
        return (
          '<line x1="' +
          pad.l +
          '" y1="' +
          yy +
          '" x2="' +
          (w - pad.r) +
          '" y2="' +
          yy +
          '" stroke="#1a2236" stroke-width="1"/>' +
          '<text x="' +
          (pad.l - 6) +
          '" y="' +
          (yy + 3) +
          '" text-anchor="end" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, ui-monospace, monospace">' +
          (Math.abs(v) >= 10 ? v.toFixed(0) : v.toFixed(2)) +
          "</text>"
        );
      })
      .join("");
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.innerHTML =
      grid +
      '<path d="' +
      area +
      '" fill="rgba(109,155,255,0.12)"/>' +
      '<path d="' +
      path +
      '" fill="none" stroke="#6d9bff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="chart-draw"/>' +
      '<text x="' +
      pad.l +
      '" y="' +
      (h - 8) +
      '" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, monospace">day ' +
      xmin +
      '</text><text x="' +
      (w - pad.r) +
      '" y="' +
      (h - 8) +
      '" text-anchor="end" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, monospace">day ' +
      xmax +
      "</text>";
  }

  function dualCumChart(svg) {
    if (!svg || !cum) return;
    const w = 640;
    const h = 200;
    const pad = { t: 16, r: 16, b: 28, l: 40 };
    const days = cum.days;
    const base = cum.cumulative_failures_baseline;
    const pol = cum.cumulative_failures_policy;
    const xmax = days[days.length - 1];
    const xmin = days[0];
    const ymax = Math.max(...base) * 1.05;
    const x = (v) => pad.l + ((v - xmin) / (xmax - xmin)) * (w - pad.l - pad.r);
    const y = (v) => pad.t + (1 - v / ymax) * (h - pad.t - pad.b);
    function pathFor(arr) {
      return arr
        .map((v, i) => (i ? "L" : "M") + x(days[i]).toFixed(1) + " " + y(v).toFixed(1))
        .join(" ");
    }
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.innerHTML =
      '<path d="' +
      pathFor(base) +
      '" fill="none" stroke="#e0707a" stroke-width="2" class="chart-draw"/>' +
      '<path d="' +
      pathFor(pol) +
      '" fill="none" stroke="#6d9bff" stroke-width="2" class="chart-draw"/>' +
      '<text x="' +
      (w - pad.r) +
      '" y="' +
      (y(base[base.length - 1]) - 6) +
      '" text-anchor="end" fill="#e0707a" font-size="11">wait for failure · ' +
      base[base.length - 1] +
      '</text><text x="' +
      (w - pad.r) +
      '" y="' +
      (y(pol[pol.length - 1]) - 6) +
      '" text-anchor="end" fill="#6d9bff" font-size="11">dispatch early · ' +
      pol[pol.length - 1] +
      '</text><text x="' +
      pad.l +
      '" y="' +
      (h - 8) +
      '" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, monospace">day ' +
      xmin +
      '</text><text x="' +
      (w - pad.r) +
      '" y="' +
      (h - 8) +
      '" text-anchor="end" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, monospace">day ' +
      xmax +
      "</text>";
  }

  function tuningChart(svg) {
    if (!svg) return;
    const grid = results.policy.tuning_grid_on_days_before_test;
    const w = 560;
    const h = 160;
    const pad = { t: 20, r: 16, b: 32, l: 56 };
    const costsArr = grid.map((g) => g.cost);
    const vmax = Math.max(...costsArr);
    const vmin = Math.min(...costsArr) * 0.92;
    const barW = (w - pad.l - pad.r) / grid.length - 8;
    const selected = results.policy.risk_threshold;
    const bars = grid
      .map((g, i) => {
        const x = pad.l + i * ((w - pad.l - pad.r) / grid.length) + 4;
        const bh = ((g.cost - vmin) / (vmax - vmin || 1)) * (h - pad.t - pad.b);
        const y = h - pad.b - bh;
        const active = Math.abs(g.threshold - selected) < 1e-9;
        return (
          '<rect x="' +
          x +
          '" y="' +
          y +
          '" width="' +
          barW +
          '" height="' +
          bh +
          '" rx="3" fill="' +
          (active ? "#6d9bff" : "#2a3552") +
          '"/>' +
          '<text x="' +
          (x + barW / 2) +
          '" y="' +
          (h - 12) +
          '" text-anchor="middle" fill="#98a3ba" font-size="10" font-family="IBM Plex Mono, monospace">' +
          g.threshold +
          "</text>" +
          (active
            ? '<text x="' +
              (x + barW / 2) +
              '" y="' +
              (y - 6) +
              '" text-anchor="middle" fill="#e9eef8" font-size="10">$' +
              Math.round(g.cost).toLocaleString() +
              "</text>"
            : "")
        );
      })
      .join("");
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.innerHTML = bars;
  }

  /* ---- agent pipeline ---- */
  function buildPipeline(device) {
    const steps = [];
    steps.push({
      tool: "get_device_health",
      plain: "Read latest sensors and guess the fault type",
      args: { device_id: device.device_id },
      result: {
        status: "ok",
        condition: device.condition,
        suspected_fault: device.suspected_fault,
        required_skill: device.required_skill,
        region: device.region,
        drift_score: device.drift_score,
        open_work_order: null,
      },
    });
    const dispatch = device.risk_within_horizon >= state.threshold;
    const pri = dispatch ? priority(device.rul_days_estimate) : null;
    steps.push({
      tool: "estimate_rul",
      plain: "Estimate days left and whether risk clears the threshold",
      args: { device_id: device.device_id },
      result: {
        status: "ok",
        rul_days_estimate: device.rul_days_estimate,
        risk_within_horizon: device.risk_within_horizon,
        risk_threshold: state.threshold,
        dispatch_recommended: dispatch,
        priority: pri,
      },
    });
    if (!dispatch) return steps;
    const reason =
      device.suspected_fault +
      " degradation: " +
      Math.round(device.risk_within_horizon * 100) +
      "% risk within " +
      device.horizon_days +
      " days, ~" +
      device.rul_days_estimate +
      " days left.";
    const asg = state.assignments.find((a) => a.device_id === device.device_id);
    const wo = asg ? asg.work_order_id : "WO-00001";
    steps.push({
      tool: "create_work_order",
      plain: "Open a prioritized work order with the required skill",
      args: {
        device_id: device.device_id,
        priority: pri,
        skill: device.required_skill,
        est_rul_days: device.rul_days_estimate,
        reason: reason,
      },
      result: { status: "created", work_order_id: wo },
    });
    steps.push({
      tool: "assign_technician",
      plain: "Route to the soonest qualified technician",
      args: { work_order_id: wo },
      result: asg
        ? {
            status: "assigned",
            technician_id: asg.technician_id,
            technician_region: asg.technician_region,
            out_of_region: asg.out_of_region,
            scheduled_day: asg.scheduled_day,
          }
        : { status: "error", error: "no_qualified_technician" },
    });
    return steps;
  }

  function stopPipe() {
    if (state.timer) clearInterval(state.timer);
    state.timer = null;
    state.running = false;
  }

  /* ---- guided story (autoplay) ---- */
  const STORY_STEPS = [
    {
      id: "sense",
      title: "1 · Situation: regional fleet, limited crews",
      beat: "Illustrative IoT / HVAC operator. Trailing sensors on D0165 show motor drift; crews are skill- and region-constrained.",
    },
    {
      id: "risk",
      title: "2 · Break: silent failure → emergency roll",
      beat: "Without a gated visit, the unit fails into an emergency truck roll. RUL + calibrated P(fail ≤ 21d) is what decides whether to open an order.",
    },
    {
      id: "agent",
      title: "3 · Build: RUL → policy → ADK dispatch",
      beat: "Google ADK tool sequence (offline): get_device_health → estimate_rul → create_work_order → assign_technician with skill, then region, then load.",
    },
    {
      id: "payoff",
      title: "4 · Check: held-out 615→15 (synthetic)",
      beat:
        "Synthetic seed-7: 1,200 devices in the year; score uses the 703 alive at day 200. Run-to-failure 615 failures vs 15 under predictive dispatch; RUL MAE 2.68 d vs 10.03 d baseline.",
    },
  ];

  function setStoryStep(idx) {
    const stage = el("story-stage");
    if (!stage) return;
    // Pills live in #story-steps (outside #story-stage).
    document.querySelectorAll("#story-steps .story-step").forEach((n, i) => {
      n.classList.toggle("is-active", i === idx);
      n.classList.toggle("is-done", i < idx);
      n.setAttribute("aria-current", i === idx ? "step" : "false");
    });
    const s = STORY_STEPS[idx];
    el("story-title").textContent = s.title;
    el("story-beat").textContent = s.beat;
    stage.setAttribute("data-step", s.id);
  }

  function animateCount(node, from, to, ms, fmt) {
    if (!node) return;
    const t0 = performance.now();
    function frame(t) {
      const p = Math.min(1, (t - t0) / ms);
      const eased = 1 - Math.pow(1 - p, 3);
      const v = from + (to - from) * eased;
      node.textContent = fmt ? fmt(v) : String(Math.round(v));
      if (p < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function stopStory() {
    clearTimers(state.storyTimers);
    state.storyTimers = [];
    state.story = null;
    const btn = el("btn-story");
    if (btn) {
      btn.textContent = "Run pipeline";
      btn.setAttribute("aria-pressed", "false");
    }
    const status = el("story-status");
    if (status) status.textContent = "Ready · ~18s guided replay";
  }

  function runStory() {
    stopStory();
    stopPipe();
    state.story = { playing: true };
    const btn = el("btn-story");
    btn.textContent = "Running…";
    btn.setAttribute("aria-pressed", "true");
    el("story-status").textContent = "Replaying features → RUL → tools → held-out outcome";

    // Pick the highest-risk device as the protagonist
    const hero = panel.devices.slice().sort((a, b) => b.risk_within_horizon - a.risk_within_horizon)[0];
    state.selectedId = hero.device_id;
    state.signal = modeSignal(hero.suspected_fault);
    state.threshold = 0.8;
    state.capacity = 2;
    el("threshold").value = "0.8";
    el("capacity").value = "2";
    recompute();
    setStoryStep(0);
    renderStoryViz(0, hero);

    const later = (ms, fn) => {
      const id = setTimeout(fn, ms);
      state.storyTimers.push(id);
    };

    // Step 0: sensors
    later(200, () => {
      el("story-status").textContent = "Reading sensors on " + hero.device_id;
      lineChart(el("story-chart"), hero.trace_days, hero.traces[state.signal], { w: 640, h: 180 });
    });

    // Step 1: risk
    later(4200, () => {
      setStoryStep(1);
      el("story-status").textContent =
        "Risk " +
        Math.round(hero.risk_within_horizon * 100) +
        "% · RUL " +
        hero.rul_days_estimate +
        " days · threshold 0.8";
      renderStoryViz(1, hero);
      // briefly dip threshold then restore to show gating
      state.threshold = 0.9;
      recompute();
      later(900, () => {
        state.threshold = 0.8;
        el("threshold").value = "0.8";
        recompute();
        renderStoryViz(1, hero);
      });
    });

    // Step 2: agent tools
    later(8500, () => {
      setStoryStep(2);
      state.pipeline = buildPipeline(hero);
      state.pipelineIdx = -1;
      renderStoryViz(2, hero);
      renderPipeline();
      let i = 0;
      const tick = () => {
        if (i >= state.pipeline.length) return;
        state.pipelineIdx = i;
        el("story-status").textContent = state.pipeline[i].plain;
        renderPipeline();
        renderStoryViz(2, hero);
        i += 1;
        if (i < state.pipeline.length) later(1100, tick);
      };
      later(400, tick);
    });

    // Step 3: payoff
    later(14500, () => {
      setStoryStep(3);
      el("story-status").textContent = "Published seed-7 run · synthetic · same 703 devices";
      renderStoryViz(3, hero);
      animateCount(el("story-fail-from"), 0, S.failures_baseline, 1200, (v) => String(Math.round(v)));
      animateCount(el("story-fail-to"), S.failures_baseline, S.failures_policy, 1400, (v) => String(Math.round(v)));
      animateCount(el("story-down"), 0, S.downtime_h_avoided, 1400, (v) => Math.round(v).toLocaleString() + " h");
      animateCount(el("story-cost"), S.cost_baseline, S.cost_policy, 1400, (v) => "$" + Math.round(v).toLocaleString());
      dualCumChart(el("story-cum"));
    });

    later(18500, () => {
      el("story-status").textContent = "Done · open the policy console below, or replay";
      btn.textContent = "Replay pipeline";
      btn.setAttribute("aria-pressed", "false");
      state.story = null;
      // sync console to final state
      renderConsole();
    });
  }

  function renderStoryViz(stepIdx, hero) {
    const viz = el("story-viz");
    if (!viz) return;
    const dispatch = hero.risk_within_horizon >= state.threshold;
    const asg = state.assignments.find((a) => a.device_id === hero.device_id);

    if (stepIdx === 0) {
      viz.innerHTML =
        '<div class="story-card">' +
        '<div class="story-kicker">' +
        hero.device_id +
        " · " +
        hero.region +
        " · " +
        hero.kind.replace(/_/g, " ") +
        "</div>" +
        '<div class="story-metrics">' +
        metric("Condition", hero.condition, "How healthy the latest window looks") +
        metric("Suspected fault", hero.suspected_fault, "Which failure mode the drifted signals point to") +
        metric("Skill needed", hero.required_skill, "Technician skill the work order will ask for") +
        "</div>" +
        '<div class="chart-box"><svg id="story-chart" role="img" aria-label="Sensor trace"></svg></div>' +
        '<p class="story-caption">Last 45 days of the signal tied to this fault. Synthetic telemetry.</p>' +
        "</div>";
      lineChart(el("story-chart"), hero.trace_days, hero.traces[modeSignal(hero.suspected_fault)], {
        w: 640,
        h: 180,
      });
      return;
    }

    if (stepIdx === 1) {
      viz.innerHTML =
        '<div class="story-card">' +
        '<div class="story-metrics">' +
        metric("RUL estimate", hero.rul_days_estimate.toFixed(1) + " d", "Model’s guess at days until failure") +
        metric(
          "Risk ≤ 21 days",
          Math.round(hero.risk_within_horizon * 100) + "%",
          "Calibrated chance it fails inside the planning horizon"
        ) +
        metric("Threshold", state.threshold.toFixed(1), "Open an order only at or above this risk") +
        metric(
          "Decision",
          dispatch ? priority(hero.rul_days_estimate) + " dispatch" : "watch",
          dispatch ? "Risk clears the bar — create a work order" : "Below the bar — keep watching"
        ) +
        "</div>" +
        '<p class="story-caption">True remaining life on this synthetic device: ' +
        hero.true_rul_days +
        " days. Shown so you can judge the estimate.</p>" +
        "</div>";
      return;
    }

    if (stepIdx === 2) {
      const stepsHtml = (state.pipeline || [])
        .map((s, i) => {
          const on = i <= state.pipelineIdx;
          return (
            '<div class="story-tool' +
            (on ? " is-on" : "") +
            '"><span class="n">' +
            (i + 1) +
            "</span><div><strong>" +
            s.tool +
            '</strong><div class="plain">' +
            s.plain +
            "</div></div></div>"
          );
        })
        .join("");
      viz.innerHTML =
        '<div class="story-card">' +
        '<div class="story-tools">' +
        stepsHtml +
        "</div>" +
        (asg
          ? '<p class="story-caption">Assigned <strong>' +
            asg.technician_id +
            "</strong> on day " +
            asg.scheduled_day +
            (asg.out_of_region ? " (travels from another region)" : " (same region)") +
            ".</p>"
          : "") +
        "</div>";
      return;
    }

    // payoff
    viz.innerHTML =
      '<div class="story-card payoff">' +
      '<div class="payoff-grid">' +
      '<div class="payoff-col before"><div class="label">Run-to-failure baseline</div>' +
      '<div class="big bad" id="story-fail-from">' +
      S.failures_baseline +
      "</div>" +
      '<div class="meaning">Failures in the held-out window with no predictive visits</div></div>' +
      '<div class="payoff-col after"><div class="label">Predictive dispatch policy</div>' +
      '<div class="big ok" id="story-fail-to">' +
      S.failures_policy +
      "</div>" +
      '<div class="meaning">Same 703 devices (alive at day 200) under the frozen policy</div></div>' +
      "</div>" +
      '<div class="story-metrics">' +
      metric("Downtime hours avoided", Math.round(S.downtime_h_avoided).toLocaleString() + " h", "Unplanned hours not spent waiting on a broken unit") +
      metric(
        "Policy cost (stated $)",
        "$" + Math.round(S.cost_policy).toLocaleString(),
        "Down from $" +
          Math.round(S.cost_baseline).toLocaleString() +
          " using the stated $/hour and roll costs"
      ) +
      metric(
        "RUL MAE (days)",
        results.rul_model_test.mae_days.toFixed(2) + " d",
        "vs " +
          results.rul_model_test.baseline_constant_mae_days.toFixed(2) +
          " d constant-baseline MAE on the same test rows"
      ) +
      "</div>" +
      '<div class="chart-box"><svg id="story-cum" role="img" aria-label="Cumulative failures"></svg></div>' +
      '<p class="story-caption">Cumulative failures on those 703 devices over days 200–364. Red = run-to-failure. Blue = predictive dispatch. Fleet size overall: 1,200. Synthetic data.</p>' +
      '<span id="story-down" class="sr-only"></span><span id="story-cost" class="sr-only"></span>' +
      "</div>";
  }

  function metric(label, value, meaning) {
    return (
      '<div class="mcell">' +
      '<div class="k">' +
      label +
      "</div>" +
      '<div class="v">' +
      value +
      "</div>" +
      '<div class="meaning">' +
      meaning +
      "</div></div>"
    );
  }

  /* ---- console render ---- */
  function renderFleet() {
    const list = el("fleet-list");
    if (!list) return;
    const flagged = new Set(flaggedDevices().map((d) => d.device_id));
    list.innerHTML = panel.devices
      .map((d) => {
        const on = flagged.has(d.device_id);
        const sel = d.device_id === state.selectedId ? " is-selected" : "";
        const riskPct = Math.round(d.risk_within_horizon * 100);
        return (
          '<button type="button" class="fleet-row' +
          sel +
          (on ? " is-flagged" : "") +
          '" data-id="' +
          d.device_id +
          '" aria-pressed="' +
          (d.device_id === state.selectedId) +
          '">' +
          '<span class="fleet-id">' +
          d.device_id +
          "</span>" +
          '<span class="fleet-meta">' +
          d.region +
          " · " +
          d.suspected_fault +
          "</span>" +
          '<span class="fleet-risk" style="--r:' +
          riskPct +
          '%"><span class="fleet-risk-bar"></span><span class="fleet-risk-n">' +
          riskPct +
          "%</span></span>" +
          (on ? '<span class="fleet-tag">dispatch</span>' : '<span class="fleet-tag mute">watch</span>') +
          "</button>"
        );
      })
      .join("");
    list.querySelectorAll(".fleet-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedId = btn.getAttribute("data-id");
        state.signal = null;
        state.pipeline = [];
        state.pipelineIdx = -1;
        stopPipe();
        renderConsole();
      });
    });
  }

  function renderDevice() {
    const d = deviceById(state.selectedId);
    if (!d) return;
    const sig = state.signal || modeSignal(d.suspected_fault);
    state.signal = sig;
    el("device-title").textContent = d.device_id;
    el("device-sub").textContent =
      d.kind.replace(/_/g, " ") + " · " + d.region + " · " + d.suspected_fault + " · " + d.condition;
    const dispatch = d.risk_within_horizon >= state.threshold;
    setMetric("metric-rul", d.rul_days_estimate.toFixed(1) + " d", "Model estimate of days until failure");
    setMetric("metric-risk", Math.round(d.risk_within_horizon * 100) + "%", "Chance of failure inside 21 days");
    setMetric(
      "metric-pri",
      dispatch ? priority(d.rul_days_estimate) : "—",
      dispatch ? "Urgency band from estimated RUL" : "Below threshold — no order"
    );
    setMetric("metric-skill", d.required_skill, "Skill the routed technician must have");
    setMetric("metric-true", d.true_rul_days + " d", "Simulator ground truth (synthetic)");
    const action = el("metric-action");
    if (action) {
      action.textContent = dispatch ? "create order" : "no order";
      action.className = "v pill-val " + (dispatch ? "ok" : "mute");
    }
    const actionMean = el("metric-action-m");
    if (actionMean)
      actionMean.textContent = dispatch ? "Risk clears the threshold" : "Keep watching this device";

    const tabs = el("signal-tabs");
    tabs.innerHTML = panel.signals
      .map((s) => {
        const active = s === sig ? " is-active" : "";
        return (
          '<button type="button" class="sig-tab' +
          active +
          '" data-sig="' +
          s +
          '">' +
          (panel.signal_labels[s] || s) +
          "</button>"
        );
      })
      .join("");
    tabs.querySelectorAll(".sig-tab").forEach((b) =>
      b.addEventListener("click", () => {
        state.signal = b.getAttribute("data-sig");
        renderDevice();
      })
    );
    lineChart(el("trace-chart"), d.trace_days, d.traces[sig], { w: 560, h: 168 });
  }

  function setMetric(id, value, meaning) {
    const node = el(id);
    if (node) node.textContent = value;
    const m = el(id + "-m");
    if (m && meaning) m.textContent = meaning;
  }

  function renderPipeline() {
    const box = el("pipeline");
    if (!box) return;
    if (!state.pipeline.length) {
      box.innerHTML =
        '<p class="pipe-empty">Select a device, then Step or Run agent — or press <strong>Run pipeline</strong> above for the guided path.</p>';
      return;
    }
    box.innerHTML = state.pipeline
      .map((step, i) => {
        const done = i <= state.pipelineIdx;
        const current = i === state.pipelineIdx;
        const klass = "pipe-step" + (done ? " is-done" : "") + (current ? " is-current" : "");
        const args = Object.entries(step.args)
          .map(([k, v]) => k + "=" + JSON.stringify(v))
          .join(", ");
        const res = Object.entries(step.result)
          .slice(0, 5)
          .map(([k, v]) => k + ": " + JSON.stringify(v))
          .join(" · ");
        return (
          '<div class="' +
          klass +
          '">' +
          '<div class="pipe-n">' +
          (i + 1) +
          "</div>" +
          '<div class="pipe-body"><div class="pipe-tool">' +
          step.tool +
          "(<span class='pipe-args'>" +
          args +
          "</span>)</div>" +
          '<div class="pipe-plain">' +
          step.plain +
          "</div>" +
          (done ? '<div class="pipe-res">' + res + "</div>" : "") +
          "</div></div>"
        );
      })
      .join("");
  }

  function renderMetrics() {
    const asg = state.assignments;
    const n = asg.length;
    const ooreg = asg.filter((a) => a.out_of_region).length;
    const prevented = asg.filter((a) => a.prevented).length;
    const late = asg.filter((a) => a.late).length;
    const meanWait = n ? asg.reduce((s, a) => s + a.wait_days, 0) / n : 0;
    const p1 = asg.filter((a) => a.priority === "P1").length;
    const p2 = asg.filter((a) => a.priority === "P2").length;
    const p3 = asg.filter((a) => a.priority === "P3").length;

    setLive("live-orders", String(n), "Work orders the policy opens on this panel");
    setLive("live-prevented", String(prevented), "Visits scheduled before the synthetic fail day");
    setLive("live-wait", meanWait.toFixed(1) + " d", "Average days from order to scheduled visit");
    setLive("live-ooreg", String(ooreg), "Assignments that cross region lines");
    setLive("live-late", String(late), "Visits that would land on or after failure");
    setLive("live-bands", "P1 " + p1 + " · P2 " + p2 + " · P3 " + p3, "Urgency mix from estimated RUL");

    const schedule = el("schedule-list");
    if (!asg.length) {
      schedule.innerHTML =
        '<p class="pipe-empty">No devices above this risk threshold. Lower the slider to open orders.</p>';
    } else {
      schedule.innerHTML = asg
        .slice(0, 12)
        .map(
          (a) =>
            '<div class="sched-row"><span class="mono">' +
            a.work_order_id +
            "</span><span>" +
            a.device_id +
            " · " +
            a.priority +
            " · " +
            a.skill +
            "</span><span>→ " +
            a.technician_id +
            (a.out_of_region ? " (out of region)" : "") +
            " · day " +
            a.scheduled_day +
            "</span></div>"
        )
        .join("");
    }
    el("panel-note").textContent =
      n +
      " of " +
      panel.devices.length +
      " panel devices flagged at threshold " +
      state.threshold.toFixed(1) +
      " · capacity " +
      state.capacity +
      "/tech/day · synthetic";
  }

  function setLive(id, value, meaning) {
    const n = el(id);
    if (n) n.textContent = value;
    const m = el(id + "-m");
    if (m) m.textContent = meaning;
  }

  function renderControls() {
    el("threshold-val").textContent = state.threshold.toFixed(1);
    el("capacity-val").textContent = String(state.capacity);
    el("threshold").setAttribute("aria-valuenow", String(state.threshold));
    el("capacity").setAttribute("aria-valuenow", String(state.capacity));
  }

  function renderConsole() {
    renderControls();
    renderFleet();
    renderDevice();
    renderPipeline();
    renderMetrics();
  }

  function renderPublished() {
    dualCumChart(el("cum-chart"));
    tuningChart(el("tune-chart"));
  }

  function bind() {
    el("threshold").addEventListener("input", (e) => {
      state.threshold = parseFloat(e.target.value);
      state.pipeline = [];
      state.pipelineIdx = -1;
      stopPipe();
      recompute();
    });
    el("capacity").addEventListener("input", (e) => {
      state.capacity = parseInt(e.target.value, 10);
      state.pipeline = [];
      state.pipelineIdx = -1;
      stopPipe();
      recompute();
    });
    el("btn-run").addEventListener("click", () => {
      if (state.running) {
        stopPipe();
        el("btn-run").textContent = "Run agent";
        return;
      }
      const device = deviceById(state.selectedId);
      state.pipeline = buildPipeline(device);
      state.pipelineIdx = -1;
      state.running = true;
      el("btn-run").textContent = "Pause";
      renderPipeline();
      state.timer = setInterval(() => {
        if (state.pipelineIdx >= state.pipeline.length - 1) {
          stopPipe();
          el("btn-run").textContent = "Run again";
          return;
        }
        state.pipelineIdx += 1;
        renderPipeline();
      }, 700);
    });
    el("btn-step").addEventListener("click", () => {
      stopPipe();
      el("btn-run").textContent = "Run agent";
      const device = deviceById(state.selectedId);
      if (!state.pipeline.length || state.pipeline[0].args.device_id !== device.device_id) {
        state.pipeline = buildPipeline(device);
        state.pipelineIdx = -1;
      }
      if (state.pipelineIdx < state.pipeline.length - 1) state.pipelineIdx += 1;
      renderPipeline();
    });
    el("btn-reset").addEventListener("click", () => {
      stopPipe();
      state.pipeline = [];
      state.pipelineIdx = -1;
      el("btn-run").textContent = "Run agent";
      renderPipeline();
    });
    el("btn-story").addEventListener("click", () => {
      if (state.story) {
        stopStory();
        return;
      }
      runStory();
    });
  }

  // Init story chrome
  const stepsHost = el("story-steps");
  if (stepsHost) {
    stepsHost.innerHTML = STORY_STEPS.map(
      (s, i) => '<button type="button" class="story-step' + (i === 0 ? " is-active" : "") + '" data-i="' + i + '">' + s.title + "</button>"
    ).join("");
    stepsHost.querySelectorAll(".story-step").forEach((b) =>
      b.addEventListener("click", () => {
        stopStory();
        const i = parseInt(b.getAttribute("data-i"), 10);
        const hero = deviceById(state.selectedId) || panel.devices[0];
        setStoryStep(i);
        if (i === 2) {
          state.pipeline = buildPipeline(hero);
          state.pipelineIdx = state.pipeline.length - 1;
        }
        renderStoryViz(i, hero);
        el("story-status").textContent = "Step " + (i + 1) + " of 4 · press Run pipeline to replay";
      })
    );
  }

  bind();
  recompute();
  renderPublished();
  // Initial story idle state
  setStoryStep(0);
  renderStoryViz(0, panel.devices[0]);
  el("story-status").textContent = "Ready · ~18s guided replay";
})();
