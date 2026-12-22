const $ = id => document.getElementById(id);

function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  el.textContent = text;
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
      ? `Connected to ${now.ssid} (${now.rssi_dbm ?? "?"} dBm${now.rssi_estimated ? ", estimated" : ""})`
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
  } catch (err) {
    message = err.message;
  }
  clearInterval(timer);
  $("result").textContent = message;
  $("measure").disabled = false;
}

$("measure").onclick = measure;
$("scan").onclick = () => scan(true);
scan();
