// Price history graph for the Stats page
function lineChart(box, series) {
  const row = document.createElement("div"), out = document.createElement("div"), svg = document.createElement("div");
  row.style.cssText = "display:flex;gap:8px";
  box.append(out, svg, row);
  function draw(days) {
    const d = series.slice(-days), v = d.map(p => p[1]);
    if (!d.length) { out.textContent = "Not enough history yet."; svg.replaceChildren(); return; }
    const lo = Math.min(...v) * .95, hi = Math.max(...v) * 1.05 || 1;
    const x = i => i / Math.max(1, d.length - 1) * 300, y = n => 150 - (n - lo) / (hi - lo || 1) * 140;
    const line = d.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p[1]).toFixed(1)).join("");
    const change = v.at(-1) - v[0];
    const pct = v[0] ? " (" + (change / v[0] * 100).toFixed(2) + "%)" : "";
    const label = () => out.innerHTML = `<div class="big">${rand(v.at(-1))}</div><div>${change < 0 ? "▼ -" : "▲ +"}${rand(Math.abs(change))}${pct} since ${d[0][0]}</div>`;
    label();
    svg.innerHTML = `<svg viewBox="0 0 300 150" style="width:100%;touch-action:pan-y;margin-top:8px" role="img" aria-label="Price history"><path d="${line}L300 150L0 150Z" fill="#ffd00d" opacity=".25"/><path d="${line}" fill="none" stroke="var(--accent)" stroke-width="2"/>${d.length === 1 ? `<circle cx="0" cy="${y(v[0]).toFixed(1)}" r="5" fill="var(--accent)" transform="translate(150 0)"/>` : ""}</svg><div style="display:flex;justify-content:space-between;font-size:.8rem"><span>${d[0][0]}</span><span>low ${rand(Math.min(...v))}, high ${rand(Math.max(...v))}</span><span>${d.at(-1)[0]}</span></div>`;
    const s = svg.firstChild;
    s.onpointermove = s.onpointerdown = e => {
      const r = s.getBoundingClientRect();
      const p = d[Math.max(0, Math.min(d.length - 1, Math.round((e.clientX - r.left) / r.width * (d.length - 1))))];
      out.innerHTML = `<div class="big">${rand(p[1])}</div><div>${p[0]}</div>`;
    };
    s.onpointerleave = label;
  }
  for (const [text, days] of [["1 month", 30], ["3 months", 90], ["1 year", 365]]) {
    const b = document.createElement("button");
    b.textContent = text;
    b.onclick = () => draw(days);
    row.append(b);
  }
  draw(90);
}

let historyIndex;
async function drawHistory(card, box) {
  try {
    historyIndex ||= await (await fetch("history/index.json")).json();
    const plain = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
    const num = s => String(s).split("/")[0].replace(/^0+/, "").toLowerCase();
    const setName = card.set && card.set.name || "";
    const hit = historyIndex.find(([name, number, set]) => num(number) === num(card.localId) &&
      plain(name).startsWith(plain(card.name)) && plain(set).includes(plain(setName)));
    const all = hit && (await (await fetch(`history/${hit[4]}.json`)).json())[hit[3]];
    if (!all) return box.append("No history saved for this card yet.");
    for (const [type, series] of Object.entries(all)) {
      const h = document.createElement("p");
      h.textContent = type;
      box.append(h);
      if (!rate) { box.append("Rand prices are unavailable right now."); continue; }
      lineChart(box, series.map(([day, usd]) => [day, toRand(usd, "USD")]));
    }
  } catch {
    box.append("Price history isn’t available yet.");
  }
}
