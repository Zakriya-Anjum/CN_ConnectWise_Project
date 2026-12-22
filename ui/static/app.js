const $ = id => document.getElementById(id);

function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (cls) el.className = cls;
  parent.appendChild(el);
  return el;
}

async function scan() {
  $("scan").disabled = true;
  try {
    const res = await fetch("/api/status");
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
        ? `Past quality ${n.quality.toFixed(2)}, confidence ${n.confidence.toFixed(2)} (${n.samples} samples)`
        : "No history yet");
    }
  } catch (err) {
    $("current").textContent = err.message;
    $("list").textContent = "";
  }
  $("scan").disabled = false;
}

async function measure() {
  $("measure").disabled = true;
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
    scan();
  } catch (err) {
    message = err.message;
  }
  clearInterval(timer);
  $("result").textContent = message;
  $("measure").disabled = false;
}

$("measure").onclick = measure;
$("scan").onclick = scan;
scan();
