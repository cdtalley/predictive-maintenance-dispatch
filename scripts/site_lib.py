"""Static-site helpers for the demo pages. Standard library only.

Used by scripts/build_site.py. Every published number comes from docs/*.json.
"""
from __future__ import annotations

import html
import shutil
import struct
import zlib
from pathlib import Path

PORTFOLIO = "https://www.draketalley.ai"
AUTHOR = "Drake Talley"
esc = html.escape

CSS = """
:root{
  --bg:#05070c;--bg2:#080b12;--panel:#0a0f1a;--panel2:#0d1320;
  --border:#1a2236;--border2:#243049;
  --fg:#e9eef8;--muted:#98a3ba;--faint:#6b7690;
  --accent:#6d9bff;--accent-d:#1548cf;--accent-soft:rgba(109,155,255,.14);
  --bad:#e0707a;--ok:#6cc59a;--warn:#d9a24b;
  --font:"IBM Plex Sans",ui-sans-serif,system-ui,sans-serif;
  --mono:"IBM Plex Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 var(--font);
  background-image:radial-gradient(1200px 500px at 10% -10%,rgba(109,155,255,.07),transparent 55%),
  radial-gradient(900px 400px at 100% 0%,rgba(21,72,207,.05),transparent 50%),
  linear-gradient(180deg,var(--bg) 0%,var(--bg2) 100%);
  background-attachment:fixed}
a{color:var(--accent)}a:hover{color:#fff}
code,pre,.mono{font-family:var(--mono)}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.wrap-narrow{max-width:760px}

nav{border-bottom:1px solid var(--border);backdrop-filter:blur(10px);background:rgba(5,7,12,.85);position:sticky;top:0;z-index:20}
nav .wrap{display:flex;gap:12px;align-items:center;justify-content:space-between;height:52px;font-size:13.5px}
nav .l{display:flex;gap:14px;align-items:center;flex-wrap:nowrap;overflow:hidden}
nav a{color:var(--muted);text-decoration:none;white-space:nowrap}nav a:hover{color:var(--fg)}
nav .brand{color:var(--fg);font-weight:600;letter-spacing:-.01em;flex-shrink:0}
nav .nav-wide{display:inline}

header.hero{padding:28px 0 6px}
.kicker{font:12.5px/1.3 var(--mono);color:var(--accent);letter-spacing:.04em;text-transform:uppercase}
h1{font-size:clamp(26px,4.2vw,38px);line-height:1.15;margin:8px 0 10px;letter-spacing:-.03em;font-weight:600;max-width:28ch}
.lede{font-size:16px;color:#c9d2e4;max-width:620px;margin:0 0 8px;line-height:1.45}
.hero-point{font-size:14px;color:var(--muted);max-width:620px;margin:0 0 14px;line-height:1.45}
.story{min-height:0}
.btns{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:18px;align-items:center}
.btn{display:inline-block;padding:10px 16px;border:1px solid var(--border);border-radius:8px;text-decoration:none;color:var(--fg);font-size:14px;background:var(--panel);cursor:pointer;font-family:var(--font);font-weight:500}
.btn.p{background:var(--accent-d);border-color:var(--accent-d)}.btn:hover{border-color:var(--accent);color:#fff}
.btn.xl{padding:12px 20px;font-size:15px}
.btn:focus-visible,.fleet-row:focus-visible,.sig-tab:focus-visible,.story-step:focus-visible,input[type=range]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.story-status{font:12.5px var(--mono);color:var(--muted)}

/* ---- client story strip ---- */
.client-story{border:1px solid var(--border);border-radius:12px;background:rgba(10,15,26,.92);margin:0 0 14px;overflow:hidden}
.client-story-head{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:baseline;justify-content:space-between;
  padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)}
.client-story-head h2{margin:0;font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}
.client-story-head .note{font:11.5px var(--mono);color:var(--warn)}
.client-story-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0}
.client-cell{padding:14px 14px 16px;border-right:1px solid var(--border);min-width:0}
.client-cell:last-child{border-right:0}
.client-cell .label{font:11px var(--mono);text-transform:uppercase;letter-spacing:.04em;color:var(--accent);margin:0 0 8px}
.client-cell p{margin:0;font-size:13.5px;line-height:1.45;color:#c9d2e4}
.client-roles{font-size:12.5px;color:var(--muted);margin:0 0 16px;padding:0 2px}

/* ---- guided story ---- */
.story{border:1px solid var(--border);border-radius:14px;background:rgba(10,15,26,.95);overflow:hidden;margin:0 0 10px;
  box-shadow:0 0 0 1px rgba(109,155,255,.05),0 28px 70px rgba(0,0,0,.4)}
.story-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border);background:var(--panel2)}
.story-steps{display:flex;flex-wrap:wrap;gap:6px}
.story-step{font:11.5px var(--mono);padding:6px 10px;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--faint);cursor:pointer}
.story-step.is-active{color:var(--fg);border-color:#3a4d78;background:var(--accent-soft)}
.story-step.is-done{color:var(--accent);border-color:#243560}
.story-step.is-done:not(.is-active){opacity:.85}
.story-body{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:0;min-height:300px}
.story-copy{padding:22px 20px;border-right:1px solid var(--border)}
.story-copy h3{margin:0 0 8px;font-size:20px;letter-spacing:-.02em}
.story-copy .beat{color:#c9d2e4;font-size:15px;line-height:1.5;margin:0 0 14px;max-width:36ch}
.story-viz{padding:16px;min-width:0;background:linear-gradient(180deg,rgba(109,155,255,.03),transparent 40%);overflow:auto;max-height:520px}
.story-card{min-width:0}
.story-kicker{font:12px var(--mono);color:var(--accent);margin-bottom:10px}
.story-metrics{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-bottom:12px}
.story-metrics .mcell{background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:10px 12px}
.story-metrics .k{font:10px var(--mono);color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.story-metrics .v{font:18px/1.15 var(--mono);margin-top:4px;letter-spacing:-.02em}
.meaning{font-size:12px;color:var(--faint);margin-top:4px;line-height:1.35}
.story-caption{font-size:12.5px;color:var(--muted);margin:8px 0 0}
.story-tools{display:flex;flex-direction:column;gap:8px}
.story-tool{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--border);border-radius:8px;opacity:.35;transition:opacity .25s,border-color .25s,background .25s}
.story-tool.is-on{opacity:1;border-color:#2a4578;background:var(--accent-soft)}
.story-tool .n{width:22px;height:22px;border-radius:50%;border:1px solid var(--border2);display:flex;align-items:center;justify-content:center;font:11px var(--mono);flex-shrink:0}
.story-tool.is-on .n{border-color:var(--accent);color:var(--accent)}
.story-tool strong{font:13px var(--mono);font-weight:600}.story-tool .plain{font-size:12.5px;color:var(--muted);margin-top:2px}
.payoff-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}
.payoff-col{border:1px solid var(--border);border-radius:10px;padding:14px;background:var(--bg)}
.payoff-col.before{border-color:#3a2430}.payoff-col.after{border-color:#1e3358}
.payoff-col .label{font:11px var(--mono);text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin-bottom:6px}
.payoff-col .big{font:34px/1 var(--mono);letter-spacing:-.03em;margin:4px 0}
.payoff-col .big.bad{color:var(--bad)}.payoff-col .big.ok{color:var(--accent)}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}

/* ---- console ---- */
.console{border:1px solid var(--border);border-radius:14px;background:rgba(10,15,26,.92);overflow:hidden;margin:8px 0 8px;
  box-shadow:0 0 0 1px rgba(109,155,255,.04),0 24px 60px rgba(0,0,0,.35)}
.console-bar{display:flex;flex-wrap:wrap;gap:14px 20px;align-items:flex-end;justify-content:space-between;
  padding:14px 16px;border-bottom:1px solid var(--border);background:var(--panel2)}
.controls{display:flex;flex-wrap:wrap;gap:16px 22px;align-items:flex-end}
.ctrl{display:flex;flex-direction:column;gap:6px;min-width:140px}
.ctrl label{font:11px var(--mono);color:var(--muted);letter-spacing:.03em;text-transform:uppercase}
.ctrl .val{font:13px var(--mono);color:var(--fg)}
.ctrl input[type=range]{width:min(200px,70vw);accent-color:var(--accent);height:28px}
.console-actions{display:flex;gap:8px;flex-wrap:wrap}
.sim-badge{font:11px var(--mono);color:var(--warn);border:1px solid #3a3120;background:#16120a;padding:3px 8px;border-radius:999px;white-space:nowrap}

.console-grid{display:grid;grid-template-columns:minmax(220px,.9fr) minmax(0,1.4fr);min-height:420px}
.console-side{border-right:1px solid var(--border);display:flex;flex-direction:column;min-width:0}
.console-main{display:flex;flex-direction:column;min-width:0;padding:14px 16px 16px}
.side-h{display:flex;justify-content:space-between;align-items:baseline;padding:12px 14px 8px;border-bottom:1px solid var(--border)}
.side-h h3{margin:0;font-size:13px;font-weight:600;letter-spacing:.02em;text-transform:uppercase;color:var(--muted)}
.side-h span{font:11px var(--mono);color:var(--faint)}

.fleet-list{overflow:auto;max-height:520px;padding:6px;-webkit-overflow-scrolling:touch}
.fleet-row{display:grid;grid-template-columns:64px 1fr auto;grid-template-rows:auto auto;gap:2px 10px;width:100%;
  text-align:left;background:transparent;border:1px solid transparent;border-radius:8px;color:var(--fg);
  padding:10px 10px;cursor:pointer;font:inherit;margin:2px 0}
.fleet-row:hover{background:var(--accent-soft);border-color:transparent}
.fleet-row.is-selected{background:var(--accent-soft);border-color:#2a4578}
.fleet-id{font:13px var(--mono);font-weight:600;grid-row:1}
.fleet-meta{font-size:12px;color:var(--muted);grid-column:2;grid-row:1;align-self:center}
.fleet-risk{grid-column:1/-1;grid-row:2;display:flex;align-items:center;gap:8px;margin-top:4px}
.fleet-risk-bar{flex:1;height:4px;border-radius:2px;background:#151c2e;position:relative;overflow:hidden}
.fleet-risk-bar::after{content:"";position:absolute;inset:0 auto 0 0;width:var(--r,0%);background:var(--accent);border-radius:2px}
.fleet-row.is-flagged .fleet-risk-bar::after{background:var(--warn)}
.fleet-risk-n{font:11px var(--mono);color:var(--muted);min-width:2.8em}
.fleet-tag{grid-column:3;grid-row:1;font:10px var(--mono);color:var(--accent);align-self:center;text-transform:uppercase}
.fleet-tag.mute{color:var(--faint)}

.device-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:baseline;margin-bottom:10px}
.device-head h3{margin:0;font-size:20px;letter-spacing:-.02em;font-family:var(--mono)}
.device-head p{margin:0;color:var(--muted);font-size:13px}
.metric-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0 0 14px}
@media(min-width:1100px){.metric-row{grid-template-columns:repeat(6,minmax(0,1fr))}}
.mcell{background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:8px 10px;min-width:0}
.mcell .k{font:10px var(--mono);color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.mcell .v{font:15px/1.2 var(--mono);margin-top:4px;letter-spacing:-.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mcell .meaning{font-size:11px;color:var(--faint);margin-top:3px;line-height:1.3;white-space:normal}
.pill-val.ok{color:var(--ok)}.pill-val.mute{color:var(--faint)}
.pipe-plain{font-size:12px;color:var(--muted);margin-top:2px}

.signal-tabs{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px}
.sig-tab{font:11.5px var(--mono);padding:5px 9px;border-radius:6px;border:1px solid var(--border);
  background:var(--panel);color:var(--muted);cursor:pointer}
.sig-tab.is-active{color:var(--fg);border-color:#3a4d78;background:var(--accent-soft)}
.chart-box{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:8px;margin-bottom:14px}
.chart-box svg{width:100%;height:auto;display:block}
.chart-draw{stroke-dasharray:1200;stroke-dashoffset:1200;animation:draw 1.1s ease forwards}
@keyframes draw{to{stroke-dashoffset:0}}

.pipe-wrap{border-top:1px solid var(--border);padding-top:12px;margin-top:4px}
.pipe-wrap h4,.sched-wrap h4{margin:0 0 8px;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);font-weight:600}
.pipe-empty{color:var(--muted);font-size:13.5px;margin:0}
.pipe-step{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--border);opacity:.4;transform:translateY(4px);transition:opacity .25s,transform .25s}
.pipe-step.is-done{opacity:1;transform:none}
.pipe-step.is-current{opacity:1;background:var(--accent-soft);margin:0 -8px;padding:8px;border-radius:8px;border-bottom-color:transparent}
.pipe-n{width:22px;height:22px;border-radius:50%;border:1px solid var(--border2);display:flex;align-items:center;justify-content:center;
  font:11px var(--mono);color:var(--muted);flex-shrink:0}
.pipe-step.is-done .pipe-n{border-color:var(--accent);color:var(--accent)}
.pipe-tool{font:12.5px/1.4 var(--mono);color:var(--fg);word-break:break-word}
.pipe-args{color:var(--muted)}.pipe-res{font:12px/1.4 var(--mono);color:var(--ok);margin-top:4px;word-break:break-word}

.live-strip{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:12px 14px;border-top:1px solid var(--border);background:var(--panel2)}
.live-strip .v{font:18px/1.1 var(--mono);letter-spacing:-.02em}.live-strip .k{font:11px var(--mono);color:var(--muted);margin-top:3px}
.live-strip .meaning{font-size:10.5px;color:var(--faint);margin-top:2px;line-height:1.3}
.sched-wrap{padding:0 14px 14px;border-top:1px solid var(--border)}
.sched-row{display:grid;grid-template-columns:90px 1fr 1fr;gap:8px;font:12px/1.4 var(--mono);padding:7px 0;border-bottom:1px solid var(--border);color:#c9d2e4}
.panel-note{font:11.5px var(--mono);color:var(--faint);padding:0 14px 12px}

section{padding:42px 0;border-top:1px solid var(--border)}
h2{font-size:clamp(22px,3vw,28px);margin:0 0 8px;letter-spacing:-.02em;font-weight:600}
h3{font-size:17px;margin:26px 0 8px;font-weight:600}
p{margin:10px 0}.sub{color:var(--muted);margin:0 0 18px;max-width:760px}
.pill{display:inline-block;font:11px var(--mono);padding:2px 9px;border:1px solid #2a3552;border-radius:999px;color:var(--warn);vertical-align:middle;margin-left:8px;white-space:nowrap}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));margin:18px 0}
.stat{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px}
.stat .v{font-size:26px;font-weight:600;letter-spacing:-.02em;line-height:1.1;font-family:var(--mono)}
.stat .k{color:var(--muted);font-size:12.5px;margin-top:6px}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}
.compare .col{border:1px solid var(--border);border-radius:10px;padding:14px;background:var(--panel)}
.compare .col.before{border-color:#3a2430}
.compare .col.after{border-color:#1e3358}
.compare .label{font:11px var(--mono);text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin-bottom:8px}
.compare .big{font:28px/1.1 var(--mono);letter-spacing:-.02em}
.compare .big.bad{color:var(--bad)}.compare .big.ok{color:var(--accent)}
.compare .detail{font-size:13px;color:var(--muted);margin-top:6px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:16px;margin:16px 0}
.card h3{margin-top:0}
.tbl{position:relative;overflow-x:auto;-webkit-overflow-scrolling:touch;margin:16px 0;border:1px solid var(--border);border-radius:10px}
.tbl-hint{display:none;font:12px var(--mono);color:var(--muted);padding:8px 12px 0}
.tbl-fade{pointer-events:none;position:absolute;top:0;right:0;bottom:0;width:28px;border-radius:0 10px 10px 0;background:linear-gradient(to right,transparent,var(--panel));opacity:0}
table{border-collapse:collapse;width:100%;font-size:14px;min-width:520px}
th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}
th{background:var(--panel);color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:0}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
pre{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px 16px;overflow-x:auto;font-size:13px;line-height:1.55;margin:14px 0;max-width:100%;-webkit-overflow-scrolling:touch}
code{font-size:.92em;background:#0d1424;padding:1px 5px;border-radius:4px;word-break:break-word}pre code{background:none;padding:0;white-space:pre;word-break:normal;display:block;max-width:100%}
figure{margin:18px 0}figcaption{color:var(--muted);font-size:13px;margin-top:8px}
svg{display:block;max-width:100%;height:auto}
.fig{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px;overflow:hidden}
.fig img{display:block;width:100%;height:auto;border-radius:6px;background:var(--bg)}
.bars{margin:14px 0 4px}.br{display:grid;grid-template-columns:minmax(120px,240px) 1fr 76px;gap:12px;align-items:center;margin:9px 0}
.bl{font:13.5px var(--mono);color:#c9d2e4}.bt{background:#0f1730;border-radius:5px;height:20px;overflow:hidden}.bf{height:100%;border-radius:5px}.bv{font:14px var(--mono);text-align:right}
th,td{min-width:64px}
.desk{display:block}.mob{display:none}
.two{display:grid;gap:18px;grid-template-columns:1fr 1fr}
ul.tight{padding-left:20px;margin:8px 0}ul.tight li{margin:5px 0}
.prose p{max-width:68ch}
footer{border-top:1px solid var(--border);padding:28px 0 44px;color:var(--muted);font-size:14px}

@media(max-width:860px){
  .client-story-grid{grid-template-columns:1fr}
  .client-cell{border-right:0;border-bottom:1px solid var(--border)}
  .client-cell:last-child{border-bottom:0}
  .story-body{grid-template-columns:1fr}
  .story-copy{border-right:0;border-bottom:1px solid var(--border)}
  .payoff-grid{grid-template-columns:1fr}
  .story-metrics{grid-template-columns:1fr 1fr}
  .console-grid{grid-template-columns:1fr}
  .console-side{border-right:0;border-bottom:1px solid var(--border)}
  .fleet-list{max-height:220px;display:flex;gap:6px;overflow-x:auto;padding:8px;scroll-snap-type:x mandatory}
  .fleet-row{min-width:200px;scroll-snap-align:start;grid-template-columns:1fr auto;flex-shrink:0}
  .fleet-risk{grid-column:1/-1}
  .metric-row{grid-template-columns:repeat(3,minmax(0,1fr))}
  .sched-row{grid-template-columns:1fr;gap:2px}
  .compare{grid-template-columns:1fr}
  .live-strip{grid-template-columns:repeat(2,1fr)}
}
@media(max-width:700px){
  .grid{grid-template-columns:repeat(2,1fr);gap:10px}.stat{padding:12px}.stat .v{font-size:20px}
  .br{grid-template-columns:minmax(0,1fr) auto;gap:4px 10px}.bl{grid-column:1/-1}
  .desk{display:none}.mob{display:block}.two{grid-template-columns:1fr}
  header.hero{padding:22px 0 6px}h2{font-size:21px}
  nav .wrap{height:48px;padding:0 16px;gap:10px}
  nav .l{gap:12px;font-size:12.5px}
  nav .nav-wide{display:none}
  .story-viz{max-height:none}
  .payoff-col .big{font-size:28px}
  .fleet-list{overflow-x:auto;overscroll-behavior-x:contain}
  .tbl-hint{display:block}.tbl-fade{opacity:1}
  table.stack{min-width:0}
  table.stack thead{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}
  table.stack tr{display:block;padding:12px;border-bottom:1px solid var(--border)}
  table.stack tr:last-child{border-bottom:0}
  table.stack td{display:grid;grid-template-columns:1fr;gap:2px;border:0;padding:6px 0;min-width:0;text-align:left}
  table.stack td::before{content:attr(data-label);color:var(--muted);font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em}
  table.stack td.n{text-align:left}
  .tbl:has(table.stack) .tbl-hint,.tbl:has(table.stack) .tbl-fade{display:none}
  .metric-row{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(prefers-reduced-motion:reduce){
  .chart-draw{animation:none;stroke-dasharray:none;stroke-dashoffset:0}
  .pipe-step{transition:none}
  html{scroll-behavior:auto}
}
"""


def pill(text="Synthetic data"):
    return f'<span class="pill">{esc(text)}</span>'


def stat(value, label, synthetic=False):
    s = '<div class="s">Synthetic data</div>' if synthetic else ""
    return f'<div class="stat"><div class="v">{esc(str(value))}</div><div class="k">{label}</div>{s}</div>'


def stats(items, synthetic=False):
    return '<div class="grid">' + "".join(stat(v, k, synthetic) for v, k in items) + "</div>"


def table(headers, rows, numeric=(), stack_on_mobile=True):
    th = "".join(f'<th class="{"n" if i in numeric else ""}">{h}</th>' for i, h in enumerate(headers))
    body = ""
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            label = esc(str(headers[i])) if i < len(headers) else ""
            cells.append(f'<td class="{"n" if i in numeric else ""}" data-label="{label}">{c}</td>')
        body += "<tr>" + "".join(cells) + "</tr>"
    klass = "stack" if stack_on_mobile else ""
    hint = '<div class="tbl-hint">Swipe to see more columns</div>' if not stack_on_mobile else ""
    fade = '<div class="tbl-fade" aria-hidden="true"></div>' if not stack_on_mobile else ""
    return (
        f'<div class="tbl">{hint}'
        f'<table class="{klass}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'
        f"{fade}</div>"
    )


def code(text):
    return f"<pre><code>{esc(text)}</code></pre>"


def fig_img(src, alt, caption=""):
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return f'<figure><div class="fig"><img src="{esc(src)}" alt="{esc(alt)}" loading="lazy" width="1680" height="588"></div>{cap}</figure>'


def hbar(items, vmax=None, title="", unit="", fmt="{:g}", label_w=None, width=None):
    vmax = vmax or max(v for _, v, *_ in items) or 1
    rows = []
    for it in items:
        label, v = it[0], it[1]
        color = it[2] if len(it) > 2 and it[2] else "#6d9bff"
        pct = max(0.5, 100.0 * v / vmax)
        rows.append(
            f'<div class="br"><div class="bl">{esc(label)}</div>'
            f'<div class="bt"><div class="bf" style="width:{pct:.2f}%;background:{color}"></div></div>'
            f'<div class="bv">{esc(fmt.format(v))}{esc(unit)}</div></div>'
        )
    return f'<div class="bars" role="img" aria-label="{esc(title)}">' + "".join(rows) + "</div>"


def chart_card(title, svg, caption=""):
    cap = f'<p class="sub" style="margin:10px 0 0">{caption}</p>' if caption else ""
    return f'<div class="card"><h3>{title}</h3>{svg}{cap}</div>'


def flow(nodes, edges, cols=3, node_w=210, node_h=70, gx=56, gy=46, mobile_order=None):
    def pos(c, r):
        return 12 + c * (node_w + gx), 12 + r * (node_h + gy)

    rows = max(n[3] for n in nodes.values()) + 1
    W = 24 + cols * node_w + (cols - 1) * gx
    H = 24 + rows * node_h + (rows - 1) * gy
    defs = (
        '<defs><marker id="ah%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#6d9bff"/></marker></defs>'
    )

    def node_svg(x, y, label, sub, w=node_w, h=node_h):
        t = (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="#0a0f1a" stroke="#2a3552"/>'
            f'<text x="{x + w / 2}" y="{y + (28 if sub else h / 2 + 5)}" text-anchor="middle" fill="#e9eef8" '
            f'font-size="15" font-weight="600" font-family="IBM Plex Sans,sans-serif">{esc(label)}</text>'
        )
        if sub:
            t += (
                f'<text x="{x + w / 2}" y="{y + 50}" text-anchor="middle" fill="#98a3ba" font-size="12.5" '
                f'font-family="IBM Plex Sans,sans-serif">{esc(sub)}</text>'
            )
        return t

    def build(uid):
        parts = [
            f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Architecture diagram" '
            f'xmlns="http://www.w3.org/2000/svg">',
            defs % uid,
        ]
        for a, b, lab in edges:
            na, nb = nodes[a], nodes[b]
            ax, ay = pos(na[2], na[3])
            bx, by = pos(nb[2], nb[3])
            if na[3] == nb[3]:
                if nb[2] > na[2]:
                    x1, x2 = ax + node_w, bx
                else:
                    x1, x2 = ax, bx + node_w
                y1 = y2 = ay + node_h / 2
                d = f"M{x1} {y1}L{x2 + (-3 if x2 > x1 else 3)} {y2}"
                lx, ly = (x1 + x2) / 2, y1 - 8
            elif na[2] == nb[2]:
                x1 = x2 = ax + node_w / 2
                if nb[3] > na[3]:
                    y1, y2 = ay + node_h, by
                else:
                    y1, y2 = ay, by + node_h
                d = f"M{x1} {y1}L{x2} {y2 + (-3 if y2 > y1 else 3)}"
                lx, ly = x1 + 8, (y1 + y2) / 2 + 4
            else:
                x1, y1 = ax + node_w / 2, ay + node_h
                x2, y2 = bx + node_w / 2, by
                if nb[3] < na[3]:
                    y1, y2 = ay, by + node_h
                ym = (y1 + y2) / 2
                d = f"M{x1} {y1}L{x1} {ym}L{x2} {ym}L{x2} {y2 + (-3 if y2 > y1 else 3)}"
                lx, ly = (x1 + x2) / 2, ym - 6
            parts.append(
                f'<path d="{d}" fill="none" stroke="#6d9bff" stroke-width="1.6" marker-end="url(#ah{uid})"/>'
            )
            if lab:
                parts.append(
                    f'<text x="{lx}" y="{ly}" text-anchor="middle" fill="#98a3ba" font-size="12" '
                    f'font-family="IBM Plex Sans,sans-serif">{esc(lab)}</text>'
                )
        for _nid, (label, sub, c, r) in nodes.items():
            x, y = pos(c, r)
            parts.append(node_svg(x, y, label, sub))
        parts.append("</svg>")
        return "".join(parts)

    order = mobile_order or sorted(nodes, key=lambda k: (nodes[k][3], nodes[k][2]))
    mw, mh, mg = 330, 62, 30
    MH = 24 + len(order) * mh + (len(order) - 1) * mg
    mp = [
        f'<svg viewBox="0 0 {mw + 24} {MH}" role="img" aria-label="Architecture diagram (stacked)" '
        f'xmlns="http://www.w3.org/2000/svg">',
        defs % "m",
    ]
    for i, nid in enumerate(order):
        y = 12 + i * (mh + mg)
        label, sub = nodes[nid][0], nodes[nid][1]
        if i:
            mp.append(
                f'<path d="M{12 + mw / 2} {y - mg}L{12 + mw / 2} {y - 3}" stroke="#6d9bff" '
                f'stroke-width="1.6" marker-end="url(#ahm)"/>'
            )
        mp.append(
            node_svg(12, y, label, sub, mw, mh)
            .replace(f'y="{y + 28}"', f'y="{y + 25}"')
            .replace(f'y="{y + 50}"', f'y="{y + 45}"')
        )
    mp.append("</svg>")
    return f'<div class="fig"><div class="desk">{build("d")}</div><div class="mob">{"".join(mp)}</div></div>'


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _favicon_png(size: int = 32) -> bytes:
    bg = (5, 7, 12, 255)
    accent = (109, 155, 255, 255)
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            m = size // 8
            in_frame = m <= x < size - m and m <= y < size - m
            dx, dy = x - (size - 1) / 2, y - (size - 1) / 2
            in_mark = abs(dx) + abs(dy) < size * 0.28
            px = accent if in_frame and in_mark else bg
            row.extend(px)
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"".join(
        [
            b"\x89PNG\r\n\x1a\n",
            _png_chunk(b"IHDR", ihdr),
            _png_chunk(b"IDAT", zlib.compress(raw, 9)),
            _png_chunk(b"IEND", b""),
        ]
    )


def _favicon_ico() -> bytes:
    png = _favicon_png(32)
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(png), 22)
    return header + entry + png


OG_BASE = "https://predictive-maintenance-dispatch.vercel.app"


def page(
    *,
    repo,
    title,
    tagline,
    lede,
    sections,
    desc,
    kicker=None,
    extra_links=(),
    hero_extra="",
    head_extra="",
    body_scripts="",
):
    gh = f"https://github.com/cdtalley/{repo}"
    links = "".join(f'<a class="btn" href="{esc(u)}">{esc(t)}</a>' for t, u in extra_links)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | {AUTHOR}</title>
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#05070c">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website"><meta property="og:url" content="{OG_BASE}/">
<meta property="og:image" content="{OG_BASE}/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{esc(title)}"><meta name="twitter:description" content="{esc(desc)}"><meta name="twitter:image" content="{OG_BASE}/og.png">
<link rel="canonical" href="{OG_BASE}/">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style>
{head_extra}
</head>
<body>
<<nav><div class="wrap"><a class="brand" href="{PORTFOLIO}">{AUTHOR}</a>
<div class="l"><a href="#demo">Pipeline</a><a href="#console">Console</a><a class="nav-wide" href="#build">For your team</a><a href="#results">Results</a><a href="{gh}">GitHub</a></div></div></nav>
<header class="hero"><div class="wrap">
<div class="kicker">{esc(kicker or repo)}</div>
<h1>{esc(tagline)}</h1>
<p class="lede">{lede}</p>
{hero_extra}
</div></header>
<main>
{sections}
</main>
<footer><div class="wrap">Built by {AUTHOR}. Every result on this page comes from running the code in
<a href="{gh}">{repo}</a> on <strong>synthetic data</strong>; no client data is involved.
&middot; <a href="{PORTFOLIO}">draketalley.ai</a></div></footer>
{body_scripts}
</body></html>"""


def section(id_, heading, body, sub="", synthetic=False, wrap_class="wrap"):
    p = pill() if synthetic else ""
    s = f'<p class="sub">{sub}</p>' if sub else ""
    return f'<section id="{id_}"><div class="{wrap_class}"><h2>{heading}{p}</h2>{s}{body}</div></section>'


def write_site(out: Path, html_text: str, copy=(), copy_named=()):
    """copy: paths copied into site/img/. copy_named: (src, dest_name) into site/."""
    out.mkdir(parents=True, exist_ok=True)
    og = Path(__file__).resolve().parent.parent / "docs" / "og.png"
    if og.exists():
        shutil.copy(og, out / "og.png")
    (out / "index.html").write_text(html_text, encoding="utf-8")
    (out / "favicon.ico").write_bytes(_favicon_ico())
    (out / "img").mkdir(exist_ok=True)
    for src in copy:
        shutil.copy(src, out / "img" / Path(src).name)
    for src, name in copy_named:
        shutil.copy(src, out / name)
