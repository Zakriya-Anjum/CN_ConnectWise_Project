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

$("scan").onclick = scan;
scan();
