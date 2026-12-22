// ---------- evaluations: models on the task set, graded by the simulator ----------
const ev = { state: null, sel: null, running: false };
function showEval(on) {
  $("evalView").classList.toggle("hidden", !on); $("railEval").classList.toggle("on", on);
  if (on) { $("codeBtn").classList.remove("on"); $("railChat").classList.remove("on"); send({ t: "evals_get" }); }
}
$("railEval").onclick = () => showEval($("evalView").classList.contains("hidden"));
function evalState(m) {
  ev.state = m;
  const models = m.models || [];
  const kept = (id) => { const all = [...document.querySelectorAll(`#${id} input[value]`)]; return all.length ? all.filter(i => i.checked).map(i => i.value) : null; };
  const hadModels = kept("evModels"), hadTasks = kept("evTasks") || [];   // the state comes again on every visit: keep the choice
  const pick = hadModels ? (x) => hadModels.includes(x.id) : models.some(x => x.set === "affordable") ? (x) => x.set === "affordable" : () => true;   // the low-priced set first
  $("evModels").innerHTML = models.length ? models.map(x => `<label title="USD per million tokens, in / out"><input type="checkbox" value="${esc(x.id)}"${pick(x) ? " checked" : ""}> ${esc(x.label.replace(" (OpenRouter)", ""))}<small>$${x.price[0]} / $${x.price[1]}</small></label>`).join("")
    : '<p class="note">No model key on this server. Start <code>simora app</code> with ANTHROPIC_API_KEY, MOONSHOT_API_KEY or OPENROUTER_API_KEY set (any of them); the page never sees the keys.</p>';
  $("evTasks").innerHTML = (m.tasks || []).map(x => `<label><input type="checkbox" value="${esc(x.id)}"${hadTasks.includes(x.id) ? " checked" : ""}> ${esc(x.title)}<small>${esc(x.board)}</small></label>`).join("");
  evalButton();
  renderEval(m.doc);
}
const evalPick = (id) => [...document.querySelectorAll(`#${id} input:checked`)].map(i => i.value);
function evalButton() {   // nothing runs, or costs, that was not chosen: the button says how much it starts
  const n = evalPick("evModels").length * evalPick("evTasks").length, all = document.querySelectorAll("#evTasks input").length;
  $("evRun").disabled = !n || ev.running;
  $("evRun").textContent = n ? `Run ${n} evaluation${n > 1 ? "s" : ""}, stop at $${+$("evMax").value || 3}` : "Choose models and tasks";
  $("evAll").textContent = all && evalPick("evTasks").length === all ? "none" : "all";
}
for (const id of ["evModels", "evTasks", "evMax"]) $(id).addEventListener("input", evalButton);
$("evAll").onclick = () => { const on = $("evAll").textContent === "all"; for (const i of document.querySelectorAll("#evTasks input")) i.checked = on; evalButton(); };
$("evRun").onclick = () => {
  const models = evalPick("evModels"), tasks = evalPick("evTasks");
  if (!models.length || !tasks.length) return;
  ev.running = true; $("evRun").disabled = true; $("evLog").classList.remove("hidden");
  $("evLog").textContent = `${models.length} model(s) × ${tasks.length} task(s): each run builds and simulates, so this takes minutes.\n`;
  send({ t: "eval_run", models, tasks, max_cost: +$("evMax").value || 3 });
};
function evalProgress(m) {
  const log = $("evLog"); log.classList.remove("hidden"); log.textContent += m.text + "\n"; log.scrollTop = log.scrollHeight;
  if (m.done) { ev.running = false; evalButton(); }
}
const pct = (x) => `${Math.round(100 * x)} %`;
function renderEval(doc) {
  const box = $("evResults");
  if (!doc || !(doc.results || []).length) {
    $("evWhen").textContent = "";
    box.innerHTML = `<div class="evempty">No evaluation has run on this server yet. Choose models and tasks on the left and press Run evaluation, or run <code>simora eval --set affordable --max-cost 3</code> (or <code>--models or:claude-sonnet-5.5,or:kimi-k3</code>) in a terminal with the key set; results appear here either way.</div>`;
    return;
  }
  $("evWhen").textContent = doc.when ? doc.when.replace("T", " ").slice(0, 16) : "";
  const tasks = doc.tasks || [], sum = doc.summary || [], res = doc.results || [];
  const label = (id) => (ev.state?.models || []).find(x => x.id === id)?.label || id;
  let h = `<table class="board-tbl"><thead><tr><th></th><th>Model</th><th class="num">Passed</th><th>Score</th><th class="num">Time</th><th class="num">Model calls</th><th class="num">Failed builds</th><th class="num">Cost</th></tr></thead><tbody>`;
  sum.forEach((s, i) => {
    h += `<tr><td class="rank">${i + 1}</td><td>${esc(label(s.model))}</td><td class="num">${s.passed} / ${s.tasks}</td>
      <td><span class="scorebar"><i style="width:${pct(s.score)}"></i></span><span class="mono">${pct(s.score)}</span></td>
      <td class="num">${Math.round(s.seconds)} s</td><td class="num">${s.calls}</td><td class="num">${s.build_failures}</td>
      <td class="num">${s.cost_usd ? "$" + s.cost_usd.toFixed(3) : "—"}</td></tr>`;
  });
  h += `</tbody></table><div class="matrix" style="grid-template-columns: 200px repeat(${tasks.length}, minmax(90px, 1fr)); margin-top: 18px">
    <div></div>${tasks.map(t => `<div class="hd" title="${esc(t.prompt)}">${esc(t.title)}</div>`).join("")}`;
  for (const s of sum) {
    h += `<div class="hd">${esc(label(s.model))}</div>`;
    for (const t of tasks) {
      const rs = res.filter(x => x.model === s.model && x.task === t.id), r = rs.find(x => !x.pass) || rs[0];
      const ok = rs.filter(x => x.pass).length, txt = rs.length > 1 ? `${ok} / ${rs.length} runs` : `${r?.pass ? "pass" : "fail"} · ${pct(r?.score || 0)}`;
      h += !r ? `<div class="cell">—</div>` : `<div class="cell ${ok === rs.length ? "pass" : "fail"}" data-r="${esc(s.model)}|${esc(t.id)}" title="${ok} of ${rs.length} run(s) passed; the details show ${rs.length > 1 && ok < rs.length ? "a failed run" : "the run"}">${txt}</div>`;
    }
  }
  h += `</div><div class="evdetail hidden" id="evDetail"></div>`;
  box.innerHTML = h;
  for (const c of box.querySelectorAll(".cell[data-r]")) c.onclick = () => {
    for (const o of box.querySelectorAll(".cell.sel")) o.classList.remove("sel"); c.classList.add("sel");
    const [mid, tid] = c.dataset.r.split("|"), rs = res.filter(x => x.model === mid && x.task === tid), r = rs.find(x => !x.pass) || rs[0], t = tasks.find(x => x.id === tid);
    const d = $("evDetail"); d.classList.remove("hidden");
    d.innerHTML = `<h4>${esc(label(mid))} on “${esc(t.title)}”</h4>
      <p class="hint" style="margin:0 0 10px">${esc(t.prompt)}</p>
      <ul class="checks">${(r.checks || []).map(k => `<li class="${k.ok ? "" : "bad"}">${esc(k.detail)}</li>`).join("") || `<li class="bad">${r.built ? "no checks ran" : "the model never had a build that ran"}${r.timed_out ? " (stopped at the time limit)" : ""}</li>`}</ul>
      <p class="hint" style="margin:0 0 8px">${r.stats.calls} model calls, ${r.stats.tools} tool calls, ${r.stats.builds} builds (${r.stats.build_failures} failed), ${r.stats.input.toLocaleString()} tokens in, ${r.stats.output.toLocaleString()} out, ${Math.round(r.seconds)} s${r.cost_usd ? ", $" + r.cost_usd.toFixed(4) : ""}</p>
      ${r.app ? `<div style="display:flex; gap:8px; margin-bottom:8px"><button class="btn" id="evOpen">Open this app in the workbench</button></div><pre>${esc(r.app)}</pre>` : ""}`;
    if (r.app) $("evOpen").onclick = () => { showEval(false); benchProject({ board: r.board, files: { "src/app.cpp": r.app }, parts: r.parts || [] }); showTab("code"); };
  };
}
