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
