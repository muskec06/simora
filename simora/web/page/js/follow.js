// ---------- an input that follows a signal ----------
// The "∿" button beside a sensor's slider, a pot, an LDR or an NTC opens a small form: a tone with noise, or a recording from a file. The session checks it
// (simora/livefeed.py) and says in the event log what it refuses. Moving the slider ends the signal.
const FOLLOW_FIELDS = [["amp", "Height", "peak, from the centre", 0], ["hz", "Hz", "tone's frequency", 0], ["offset", "Centre", "the value it swings around"], ["noise", "Noise", "RMS value", 0]];
const FOLLOW_FILE = [["rate_hz", "Samples/s", "samples per second of the file", 0], ["column", "Column", "which column of the CSV holds the values", 1], ["scale", "Times", "each value of the file is multiplied by this"]];
const followKey = (part, input) => input ? `${part}.${input}` : part;
function followButton(part, input) {
  return `<button type="button" class="follow" data-follow="${esc(followKey(part, input))}" aria-expanded="false" title="Follow a signal: a tone, noise or a recording" aria-label="${esc(`${part} ${input ? label(input) + " " : ""}follow a signal`)}">∿</button>`;
}
function followForm(button, anchor, { part, input, lo, hi, now, unit, stop }) {   // builds the form below `anchor` when the button is pressed
  const key = followKey(part, input);
  let form = null;
  const build = () => {
    const c = now(), room = Math.min(c - lo, hi - c) > (hi - lo) / 100 ? c : (lo + hi) / 2, amp = Math.min(room - lo, hi - room) / 2;
    const start = { amp: +amp.toPrecision(2), hz: 5, offset: +room.toPrecision(3), noise: 0, rate_hz: 1000, column: 1, scale: 1 };
    const field = ([k, name, tip, min]) => `<label title="${tip}"><span>${name}</span><input type="number" step="any" data-k="${k}"${min === undefined ? "" : ` min="${min}"`} value="${start[k]}"></label>`;
    form = document.createElement("div"); form.className = "followform";
    form.innerHTML = `<div class="ff">${FOLLOW_FIELDS.map(field).join("")}</div>
      <label class="fffile"><span>or a CSV recording</span><input type="file" accept=".csv,.txt"></label>
      <div class="ff filed hidden">${FOLLOW_FILE.map(field).join("")}<label class="ffrep"><input type="checkbox" data-k="repeat" checked> repeat</label></div>
      <div class="ffgo"><small>${esc(`${fmt(lo)} to ${fmt(hi)} ${unit}`)}</small><button type="button" class="btn" data-stop>Stop</button><button type="button" class="btn" data-start>Start</button></div>`;
    anchor.after(form);
    const file = form.querySelector("[type=file]"), val = (k) => +form.querySelector(`[data-k=${k}]`).value || 0;
    const only = (on) => { for (const k of ["amp", "hz"]) form.querySelector(`[data-k=${k}]`).disabled = on; form.querySelector(".filed").classList.toggle("hidden", !on); };
    file.onchange = () => { only(!!file.files.length); form.querySelector("[data-k=offset]").value = file.files.length ? 0 : start.offset; };
    form.querySelector("[data-start]").onclick = async () => {
      const s = { offset: val("offset") };
      if (val("noise") > 0) s.noise = val("noise");
      if (file.files.length) Object.assign(s, { csv: await file.files[0].text(), rate_hz: val("rate_hz"), column: val("column"), scale: val("scale"), repeat: form.querySelector("[data-k=repeat]").checked });
      else if (val("amp")) s.sine = { amp: val("amp"), hz: val("hz") };
      send({ t: "signal", part, ...(input ? { input } : {}), signal: s });
    };
    form.querySelector("[data-stop]").onclick = stop;
  };
  button.onclick = () => {
    if (!form) build(); else form.classList.toggle("hidden");
    button.setAttribute("aria-expanded", !form.classList.contains("hidden")); syncFollow();
  };
  button.dataset.key = key;
}
function syncFollow() {
  const live = mode === "live" && !S.end;
  for (const b of document.querySelectorAll("[data-follow]")) {
    const on = S.follows[b.dataset.follow];
    b.classList.toggle("on", !!on); b.disabled = !live;
  }
  for (const b of document.querySelectorAll(".followform button")) b.disabled = !live;
}
