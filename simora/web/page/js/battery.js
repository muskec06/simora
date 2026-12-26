
// ---------- battery (simora/livebattery.py) ----------
const CHIP_STATE = { "chip run": "Chip at work", "chip idle": "Chip awake, waiting", "chip light": "Chip in light sleep", "chip deep": "Chip in deep sleep", radio: "Radio on" };
const batteryWhat = w => CHIP_STATE[w] || w;
const batteryLife = days => days < 2 ? `${(days * 24).toFixed(1)} hours` : days < 730 ? `${days < 10 ? days.toFixed(1) : Math.round(days)} days` : `${(days / 365.25).toFixed(1)} years`;
const batteryMa = ma => ma >= 0.1 ? `${+ma.toPrecision(3)} mA` : `${+(ma * 1000).toPrecision(3)} µA`;
let batteryDrawn = null;
function paintBattery() {
  const m = S.battery, mah = +$("batMah").value, key = [m, mah, S.hello].map(x => x?.vt ?? x?.board ?? x).join();
  if (key === batteryDrawn) return; batteryDrawn = key;
  const now = !!m && !m.unknown, gone = (m?.not_known || []).filter(u => u.startsWith("chip ")), others = (m?.not_known || []).filter(u => !u.startsWith("chip "));
  $("batBox").classList.toggle("hidden", !now); $("batNone").classList.toggle("hidden", now);
  if (!now) { $("batNone").textContent = m?.unknown ? `No estimate: ${m.unknown}.` : S.hello && !S.end ? "The average starts two seconds after the app." : "While the app runs, this shows its average current, how long a battery lasts, and what takes most of it."; return; }
  $("batMean").textContent = gone.length ? "—" : batteryMa(m.average_ma);
  $("batLife").textContent = gone.length ? `the data sheet gives no current for ${gone.map(batteryWhat).join(", ").toLowerCase()}` : mah > 0 && m.average_ma ? `${batteryLife(mah / m.average_ma / 24)} on ${mah} mAh` : "";
  $("batShares").innerHTML = m.shares.map(s => `<div class="share"><span>${esc(batteryWhat(s.what))}</span><i><b style="width:${s.percent}%"></b></i><span class="ma">${batteryMa(s.ma)}</span><span class="pc">${s.percent.toFixed(1)} %</span></div>`).join("");
  const top = m.shares[0];
  $("batTip").textContent = top?.what === "chip idle" && top.percent > 50 ? "The chip waits awake. vr::sleep::light(ms) in place of vr::delay_ms(ms) lets it sleep." : "";
  $("batNote").textContent = `Estimated from data sheets (${m.source}, ${fmt(m.chip_mhz)} MHz) over the last ${Math.round(m.vt - m.from_s)} s, not measured. Without the regulator and the board's own parts.` + (others.length ? ` No current known for: ${others.join(", ")}.` : "");
}
try { $("batMah").value = localStorage.getItem("simora-mah") || 1000; } catch { $("batMah").value = 1000; }
$("batMah").oninput = () => { try { localStorage.setItem("simora-mah", $("batMah").value); } catch { /* storage off */ } paintBattery(); };
$("batAgain").onclick = () => send({ t: "battery" });
