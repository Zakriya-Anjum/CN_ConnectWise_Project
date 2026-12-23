const $ = id => document.getElementById(id);

function add(parent, tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  parent.appendChild(node);
  return node;
}

function draw(experiments) {
  const box = $("graphs"), metric = $("metric").value;
  const conditions = Object.entries(experiments[$("experiment").value].conditions);
  // One scale for the whole experiment, so conditions can be compared.
  const values = conditions.flatMap(([, rows]) => rows.map(r => r[metric]))
    .filter(v => v !== null).map(Number);
  const top = metric.includes("pct") ? 100 : Math.max(...values, 0) || 1;
  box.textContent = "";
  for (const [label, rows] of conditions) {
    add(box, "h2", label);
    for (const row of rows) {
      const ours = row.algorithm.startsWith("D: ");
      const line = add(box, "div", undefined, ours ? "meter" : "meter rest");
      add(line, "span", row.algorithm);
      const fill = add(add(line, "div"), "i");
      const value = row[metric];
      fill.style.width = value === null ? "0" : (100 * Number(value) / top) + "%";
      add(line, "span", value === null ? "not available" : Number(value).toFixed(2));
    }
  }
}

async function load() {
  try {
    const { experiments } = await (await fetch("/api/results")).json();
    if (!experiments.length) throw new Error();
    experiments.forEach((e, i) => add($("experiment"), "option", e.name).value = i);
    $("experiment").onchange = $("metric").onchange = () => draw(experiments);
    draw(experiments);
  } catch {
    $("graphs").textContent = "Results not available.";
  }
}

load();
