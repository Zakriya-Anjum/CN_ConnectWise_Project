const $ = id => document.getElementById(id);

// Windows 10 netsh garbles the curly apostrophe in names like "Ali’s iPhone". Display only; stored IDs stay as they are.
const clean = text => String(text).replace(/\uFFFD\?T/g, "\u2019");

function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  el.textContent = clean(text);
  if (cls) el.className = cls;
  parent.appendChild(el);
  return el;
}

async function scan(rescan) {
  $("scan").disabled = true;
  try {
    const res = await fetch(rescan === true ? "/api/status?rescan=1" : "/api/status");
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    const now = data.current;
    $("current").textContent = now
      ? `Connected to ${clean(now.ssid)} (${now.rssi_dbm == null ? "?" : now.rssi_dbm.toFixed(0)} dBm${now.rssi_estimated ? ", estimated" : ""})`
      : "Not connected to Wi-Fi";
    $("list").textContent = data.networks.length ? "" : "No networks found.";
    for (const n of data.networks) {
      const active = now && now.ssid === n.id;
      const row = add($("list"), "div", "", "row" + (active ? " active" : n.samples ? " known" : ""));
      add(row, "b", n.id);
      add(row, "span", `${n.rssi.toFixed(0)} dBm`);
      add(row, "span", n.samples
        ? `Past quality ${n.quality.toFixed(2)}, confidence ${n.confidence.toFixed(2)} (${n.samples} sample${n.samples > 1 ? "s" : ""})`
        : "No history yet");
    }
  } catch (err) {
    $("current").textContent = err.message;
    $("list").textContent = "";
  }
  $("scan").disabled = false;
}

function bar(parent, label, value, cls) {
  const row = add(parent, "div", "", "meter " + cls);
  add(row, "span", label);
  add(add(row, "div", ""), "i", "").style.width = `${Math.max(0, Math.min(1, value)) * 100}%`;
  add(row, "span", value.toFixed(3));
}

function showDecision(d) {
  const box = $("decision");
  box.textContent = "";
  add(box, "h2", d.switch ? `Switch to ${d.selected}` : "Stay connected");
  add(box, "p", d.reason);
  const past = d.candidates.filter(c => c.num_observations > 0);
  const best = d.candidates.find(c => d.switch && c.network_id === d.selected)
    || past.sort((a, b) => (b.gain - b.margin) - (a.gain - a.margin))[0];
  if (!best || d.current_quality == null) {
    add(box, "p", "No visible alternative with history to compare.");
    return;
  }
  bar(box, "Current, measured now", d.current_quality, "now");
  bar(box, `${best.network_id}, estimated`, best.q_hat, "other");
  bar(box, "Improvement", best.gain, "other");
  bar(box, "Needed to switch", best.margin, "now");
  add(box, "p", `Confidence ${best.confidence.toFixed(2)} from ${best.num_observations} past measurement(s).`);
  explain(box, d, best);
}

function explain(box, d, c) {
  const p = d.params;
  const more = add(box, "details", "");
  add(more, "summary", "How was this decided?");
  const steps = add(more, "ol", "");
  [
    `Current network was measured just now: quality ${d.current_quality.toFixed(3)}.`,
    `${c.network_id} is not connected, so only its ${c.num_observations} stored measurement(s) are used. Older ones count less (time constant ${(p.tau_s / 60).toFixed(0)} min), giving an effective count of ${c.n_c.toFixed(2)}.`,
    `Confidence in that history is ${c.confidence.toFixed(2)} (prior strength ${p.n0}).`,
    `Its estimated quality is ${c.q_hat.toFixed(3)}, pulled towards the typical stored quality of ${p.q_prior.toFixed(3)} when confidence is low.`,
    `Margin needed: base ${p.m0}, plus up to ${p.k} for low confidence, plus switching cost ${p.p_sw.toFixed(3)}. Total ${c.margin.toFixed(3)}.`,
    `Improvement is ${c.gain.toFixed(3)}, which ${c.passes ? "reaches" : "does not reach"} the margin of ${c.margin.toFixed(3)}.`
  ].forEach(text => add(steps, "li", text));
}

async function measure() {
  $("measure").disabled = true;
  $("decision").textContent = "";
  let seconds = 0;
  const tick = () => $("result").textContent = `Testing ping and speed, ${seconds++}s. Stay on this network.`;
  tick();
  const timer = setInterval(tick, 1000);
  let message;
  try {
    const res = await fetch("/api/measure", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const m = await res.json();
    if (m.error) throw new Error(m.error);
    message = `Saved for ${m.network}: quality ${m.quality.toFixed(2)}, latency ${m.latency.toFixed(0)} ms, loss ${m.loss.toFixed(0)}%, down ${m.download.toFixed(1)} Mbps, up ${m.upload.toFixed(1)} Mbps`;
    showDecision(m.decision);
    scan();
    showHistory();
  } catch (err) {
    message = err.message;
  }
  clearInterval(timer);
  $("result").textContent = message;
  $("measure").disabled = false;
}

function svg(parent, tag, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  parent.appendChild(el);
  return el;
}

const when = t => new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

async function showHistory() {
  const box = $("history");
  try {
    const { networks } = await (await fetch("/api/history")).json();
    box.textContent = "";
    for (const [name, points] of Object.entries(networks)) {
      const last = points[points.length - 1];
      add(box, "p", `${name}: ${points.length} measurement(s), latest ${last.quality.toFixed(2)} on ${when(last.time)}`);
      const chart = svg(box, "svg", { viewBox: "0 0 600 90", class: "chart" });
      for (const q of [0, 0.5, 1]) {
        const y = 80 - q * 70;
        svg(chart, "line", { x1: 30, x2: 590, y1: y, y2: y });
        svg(chart, "text", { x: 0, y: y + 4 }).textContent = q.toFixed(1);
      }
      const span = last.time - points[0].time || 1;
      const xy = points.map(p => [40 + (p.time - points[0].time) / span * 540, 80 - p.quality * 70]);
      svg(chart, "polyline", { points: xy.join(" ") });
      xy.forEach(([cx, cy], i) => svg(svg(chart, "circle", { cx, cy, r: 4 }), "title", {}).textContent =
        `${points[i].quality.toFixed(3)} on ${when(points[i].time)}`);
    }
    if (!box.children.length) box.textContent = "No measurements yet.";
  } catch (err) {
    box.textContent = "History not available.";
  }
}

async function showComparison() {
  try {
    const { experiments } = await (await fetch("/api/results")).json();
    if (!experiments.length) throw new Error();
    const pick = $("experiment"), cond = $("condition");
    experiments.forEach((e, i) => add(pick, "option", e.name).value = i);
    const columns = [
      ["poor_time_pct_mean", "Time on poor network (%)"], ["unnecessary_switches_mean", "Unnecessary switches"],
      ["num_switches_mean", "Total switches"], ["decision_accuracy_pct_mean", "Decision accuracy (%)"], ["n_runs", "Runs"]];
    const draw = () => {
      const box = $("comparison");
      box.textContent = "";
      const table = add(box, "table", "");
      const head = add(table, "tr", "");
      add(head, "th", "Algorithm");
      columns.forEach(([, label]) => add(head, "th", label));
      for (const row of experiments[pick.value].conditions[cond.value]) {
        const tr = add(table, "tr", "", row.algorithm.startsWith("D: ConnectWise") ? "ours" : "");
        add(tr, "td", row.algorithm);
        columns.forEach(([key]) => add(tr, "td",
          row[key] == null ? "not available" : key === "n_runs" ? row[key] : Number(row[key]).toFixed(2)));
      }
    };
    const fill = () => {
      cond.textContent = "";
      Object.keys(experiments[pick.value].conditions).forEach(name => add(cond, "option", name));
      draw();
    };
    pick.onchange = fill;
    cond.onchange = draw;
    fill();
  } catch (err) {
    $("comparison").textContent = "Results not available.";
  }
}

showComparison();
$("measure").onclick = measure;
$("scan").onclick = () => scan(true);
scan();
showHistory();
