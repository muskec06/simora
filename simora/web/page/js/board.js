// ---------- board drawing ----------
function boardPins() {
  const set = new Set(S.hello?.watch || []);
  for (const k of [...Object.keys(S.pinHist), ...Object.keys(S.leds), ...Object.keys(S.dac)]) set.add(k);
  return [...set].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
}
let boardKey = "";
function buildBoard() {
  const pins = boardPins(), hw = typeof bench !== "undefined" ? bench.board?.hw : null;
  // before a run (or with another board chosen since): the chosen board with the parts it will get
  const h = S.hello && (!hw || !/^workbench-/.test(S.hello.board || "") || S.hello.board === "workbench-" + bench.board.id) ? S.hello
    : hw ? { gpio_parts: (bench.wiring?.gpio || []).filter(g => g.pin), wired: (bench.wiring?.wires || []).map(w => w.board) } : null;
  const key = pins.join(",") + "|" + (S.hello?.platform || "") + "|" + (hw ? bench.board.id : "") + "|" + (h?.wired ? h.wired + JSON.stringify(h.gpio_parts) : "");
  if (key === boardKey) return; boardKey = key;
  if (h && hw && headerRows(hw).header) return buildHeaderBoard(hw, h.wired ? h.wired : pins, h);
  $("board").setAttribute("viewBox", "0 0 420 300"); $("board").style.minHeight = "";
  const plat = (S.hello?.platform || "").replace(/^(stm32|numicro):/, "").replace(/^.*\/|\.repl$/g, "") || "MCU";
  $("platform").textContent = S.hello ? `${S.hello.engine} · ${plat}` : "";
  const parts = S.hello?.parts || [];
  const svg = $("board");
  const W = 420, H = 300;
  let g = `<defs>
    <linearGradient id="pcb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f3b33"/><stop offset="1" stop-color="#0a2a25"/></linearGradient>
    <linearGradient id="chip" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#20252e"/><stop offset="1" stop-color="#121519"/></linearGradient>
    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect x="10" y="10" width="${W - 20}" height="${H - 20}" rx="14" fill="url(#pcb)" stroke="#1d5a4e" stroke-width="1.2"/>
  <g stroke="#1b5247" stroke-width="1" fill="none" opacity=".75">
    <path d="M150 150 H60 V90"/><path d="M270 150 H360 V210"/><path d="M210 210 V262 H120"/><path d="M210 90 V40 H300"/>
  </g>
  ${[...Array(4)].map((_, i) => `<circle cx="${i % 2 ? W - 26 : 26}" cy="${i < 2 ? 26 : H - 26}" r="5.5" fill="#0a1f1b" stroke="#2a7a68" stroke-width="1.4"/>`).join("")}
  <rect x="150" y="96" width="120" height="108" rx="8" fill="url(#chip)" stroke="#39414d"/>
  ${[...Array(9)].map((_, i) => `<rect x="${158 + i * 12}" y="88" width="5" height="8" fill="#9aa3ae"/><rect x="${158 + i * 12}" y="204" width="5" height="8" fill="#9aa3ae"/>`).join("")}
  ${[...Array(8)].map((_, i) => `<rect x="142" y="${104 + i * 12}" width="8" height="5" fill="#9aa3ae"/><rect x="270" y="${104 + i * 12}" width="8" height="5" fill="#9aa3ae"/>`).join("")}
  <text x="210" y="146" text-anchor="middle" fill="#e4e7eb" font-family="IBM Plex Mono, monospace" font-size="13" font-weight="500">${esc(plat)}</text>
  <text x="210" y="166" text-anchor="middle" fill="#949daa" font-family="IBM Plex Sans, sans-serif" font-size="9.5" textLength="${Math.min(108, (S.hello?.board || "").length * 5.4)}" lengthAdjust="spacingAndGlyphs">${esc(S.hello?.board || "")}</text>
  <circle cx="162" cy="108" r="3" fill="#39414d"/>`;
  // header with pins
  const shown = pins.slice(0, 10);
  const hx = 32, hy = 236;
  g += `<rect x="${hx - 8}" y="${hy - 14}" width="${Math.max(1, shown.length) * 36 + 8}" height="44" rx="6" fill="#071a16" stroke="#1d5a4e"/>`;
  shown.forEach((p, i) => {
    const x = hx + 10 + i * 36;
    g += `<g data-pin="${esc(p)}"><circle class="pinled" cx="${x}" cy="${hy}" r="6.5" fill="#20262e" stroke="#3a4657"/>
      <text x="${x}" y="${hy + 22}" text-anchor="middle" fill="#949daa" font-family="IBM Plex Mono, monospace" font-size="8.5">${esc(p.replace("GPIO", "IO"))}</text></g>`;
  });
  if (!shown.length) g += `<text x="${hx + 4}" y="${hy + 4}" fill="#646d7a" font-family="IBM Plex Sans, sans-serif" font-size="10.5">no watched pins</text>`;
  // parts on the bus
  parts.slice(0, 4).forEach((p, i) => {
    const x = 300 + (i % 2) * 54, y = 34 + Math.floor(i / 2) * 50;
    g += `<rect x="${x}" y="${y}" width="46" height="36" rx="5" fill="#141922" stroke="#3a4657"/>
      <text x="${x + 23}" y="${y + 16}" text-anchor="middle" fill="#e4e7eb" font-family="IBM Plex Mono, monospace" font-size="8.5">${esc(p.model.slice(0, 7))}</text>
      <text x="${x + 23}" y="${y + 28}" text-anchor="middle" fill="#45c4dc" font-family="IBM Plex Mono, monospace" font-size="7.5">${esc(p.bus || "")}</text>`;
  });
  if (parts.length) g += `<path d="M270 128 H290 V52 H300" stroke="#45c4dc" stroke-width="1.2" fill="none" opacity=".55"/>`;
  svg.innerHTML = g;
}
function buildHeaderBoard(hw, watched, h) {   // the workbench board: its header rows, each pin lit live
  const { header, schematic } = headerRows(hw), rows = Object.values(header).slice(0, 2);
  const plat = (h.platform || "").replace(/^(stm32|numicro):/, "").replace(/^simora:/, "").replace(/^.*\/|\.repl$/g, "");
  $("platform").textContent = h.engine ? `simulated by ${ENGINE[h.engine] || h.engine}` : "";
  const P = 15, top = 46, n = Math.max(...rows.map(r => r.length)), H = top + n * P + 24, bx = 0, bw = 180, F = 10;
  const used = new Set([...watched, ...(h.gpio_parts || []).map(g => g.pin)]);
  const label = Object.fromEntries((h.gpio_parts || []).map(g => [g.pin, g.name]));
  // room beside the board only for the part names that stand there
  const room = [0, 1].map(s => 8 + Math.max(0, ...(rows[s] || []).map(e => headerKey(e)[0]).filter(k => used.has(k) && label[k]).map(k => label[k].length * F * .6 + 8)));
  let g = `<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
    <rect x="${bx}" y="10" width="${bw}" height="${H - 20}" rx="12" fill="#0d2a22" stroke="#1d5a4e"/>
    <text x="${bx + bw / 2}" y="28" text-anchor="middle" fill="#cfe9df" font-family="IBM Plex Sans, sans-serif" font-size="11" font-weight="600">${esc(bench.board.label)}</text>
    <text x="${bx + bw / 2}" y="${H / 2}" text-anchor="middle" fill="#5f8a7d" font-family="IBM Plex Mono, monospace" font-size="11">${esc(plat)}</text>`;
  if (schematic) g += `<text x="${bx + bw / 2}" y="40" text-anchor="middle" fill="#7f9a90" font-family="IBM Plex Sans, sans-serif" font-size="8.5">pins by label, not by position</text>`;
  rows.forEach((list, side) => list.forEach((e, i) => {
    const [k, lab] = headerKey(e), x = side ? bx + bw - 12 : bx + 12, y = top + i * P, gpio = /^(GPIO\d+|P[A-K]\d+|P[01]\.\d+|GPIO\d_IO\d\d)$/.test(k);
    const on = used.has(k), name = label[k] ? ` ${label[k]}` : "";
    g += gpio ? `<g data-pin="${esc(k)}"><title>${esc(lab)} = ${esc(k)}${esc(name)}</title><circle class="pinled" cx="${x}" cy="${y}" r="${on ? 5.5 : 4}" fill="#20262e" stroke="${on ? chan(k) : "#2d4a43"}"/></g>`
              : `<rect x="${x - 4}" y="${y - 4}" width="8" height="8" rx="1.5" fill="#0a1512" stroke="#2d4a43"/>`;
    g += `<text x="${side ? x - 10 : x + 10}" y="${y + 3.2}" text-anchor="${side ? "end" : "start"}" fill="${on ? "#e4e7eb" : "#6f8a81"}" font-family="IBM Plex Mono, monospace" font-size="${F}">${esc(lab)}</text>`;
    if (on && label[k]) g += `<text x="${side ? bx + bw + 8 : bx - 8}" y="${y + 3.2}" text-anchor="${side ? "start" : "end"}" fill="${chan(k)}" font-family="IBM Plex Mono, monospace" font-size="${F}">${esc(label[k])}</text>`;
  }));
  const onHeader = new Set(rows.flat().map(e => headerKey(e)[0]));
  const leds = (hw.onboard || []).filter(o => o.part === "led"), step = Math.min(52, (bw - 20) / leds.length);
  leds.forEach((o, i) => {   // on-board LEDs (lit with their pin)
    const k = typeof o.pin === "number" ? "GPIO" + o.pin : String(o.pin), x = bx + 18 + i * step, y = H - 22;
    if (onHeader.has(k)) return;
    g += `<g data-pin="${esc(k)}" data-active="${esc(o.active)}"><title>${esc(o.name)} on ${esc(k)}, active ${esc(o.active)}</title><rect class="pinled" x="${x - 6}" y="${y - 4}" width="12" height="8" rx="2" fill="#20262e" stroke="#3d8f7c"/></g>
      <text x="${x + 10}" y="${y + 3}" fill="#6f8a81" font-family="IBM Plex Mono, monospace" font-size="8">${esc(o.name)}</text>`;
  });
  const W = bw + room[0] + room[1];
  $("board").setAttribute("viewBox", `${-room[0]} 0 ${W} ${H}`);
  $("board").style.minHeight = `${Math.round(H * .92)}px`;   // the pin labels stay readable: a long board scrolls instead
  $("board").innerHTML = g;
}
function paintBoard() {
  for (const el of document.querySelectorAll("#board [data-pin]")) {
    const p = el.dataset.pin, led = el.querySelector(".pinled");
    let fill = "#20262e", glow = "";
    if (S.leds[p]) { const c = S.leds[p].find(c => c !== "#000000") || "#20262e"; fill = c; glow = "url(#glow)"; }
    else if (S.pwm[p]) { const d = S.pwm[p].duty_pct / 100; fill = tint(chan(p), 0.25 + 0.75 * d); glow = "url(#glow)"; }
    else if (S.dac[p] !== undefined) { const d = Math.min(1, S.dac[p] / 3300); fill = `rgba(154,166,242,${0.2 + 0.8 * d})`; glow = "url(#glow)"; }
    else if (S.pins[p] === (el.dataset.active === "low" ? 0 : 1)) { fill = chan(p); glow = "url(#glow)"; }
    led.setAttribute("fill", fill); led.setAttribute("filter", glow);
  }
}

