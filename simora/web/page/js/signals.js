// ---------- signals (logic analyzer) ----------
function paintSignals() {
  const c = $("sig"), dpr = devicePixelRatio || 1, r = c.getBoundingClientRect();
  if (c.width !== Math.round(r.width * dpr) || c.height !== Math.round(r.height * dpr)) { c.width = Math.round(r.width * dpr); c.height = Math.round(r.height * dpr); }
  const ctx = c.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const W = r.width, H = r.height; ctx.clearRect(0, 0, W, H);
  const rows = [...Object.keys(S.pinHist).map(p => ["pin", p]), ...Object.keys(S.dacHist).map(p => ["dac", p])];
  const L = 64, t1 = S.vt, t0 = t1 - WINDOW_S, x = (t) => L + (t - t0) / WINDOW_S * (W - L - 8);
  ctx.font = "11px IBM Plex Mono, monospace";
  // grid
  ctx.strokeStyle = "#262d36"; ctx.lineWidth = 1; ctx.fillStyle = "#646d7a";
  for (let s = Math.ceil(t0); s <= t1; s += 1) { const xx = Math.round(x(s)) + .5; ctx.beginPath(); ctx.moveTo(xx, 0); ctx.lineTo(xx, H - 14); ctx.stroke(); if (s >= 0) ctx.fillText(s + "s", xx + 3, H - 3); }
  if (!rows.length) { ctx.fillStyle = "#646d7a"; ctx.font = "12px IBM Plex Sans, sans-serif"; ctx.fillText(document.body.classList.contains("has-bench") ? "The pins the app drives are traced here while it runs." : "Watched pins and DAC outputs are traced here (simora serve --watch …).", L, H / 2); return; }
  const rh = Math.min(64, (H - 20) / rows.length);
  rows.forEach(([k, p], i) => {
    const y0 = 6 + i * rh, hi = y0 + 6, lo = y0 + rh - 10;
    ctx.fillStyle = "#949daa"; ctx.fillText(p.replace("GPIO", "IO"), 8, (hi + lo) / 2 + 4);
    const cc = chan(p); ctx.strokeStyle = cc; ctx.lineWidth = 1.6; ctx.beginPath();
    if (k === "pin") {
      // segments: a level (0/1) or a PWM band (duty, Hz) from its time to the next entry
      const h = S.pinHist[p], segs = []; let cur = null;
      for (const e of h) { if (e[0] > t1) break; const v = e[1] === "pwm" ? { pwm: e[2], hz: e[3] } : { lv: e[1] }; if (e[0] < t0) { cur = v; continue; } segs.push([t0, cur]); cur = v; segs.push([e[0], v]); }
      const pts = [[t0, cur], ...segs.filter(sg => sg[0] >= t0)];
      ctx.stroke(); ctx.beginPath();
      for (let k = 0; k < pts.length; k++) {
        const [ta, v] = pts[k], tb = k + 1 < pts.length ? pts[k + 1][0] : t1, xa = x(Math.max(ta, t0)), xb = x(tb);
        if (!v) continue;
        if (v.pwm !== undefined) {
          ctx.fillStyle = tint(cc, 0.12 + 0.35 * v.pwm / 100); ctx.fillRect(xa, hi, xb - xa, lo - hi);
          ctx.strokeStyle = tint(cc, .55); ctx.lineWidth = 1; ctx.strokeRect(xa + .5, hi + .5, xb - xa - 1, lo - hi - 1);
          if (xb - xa > 90) { ctx.save(); ctx.beginPath(); ctx.rect(xa, hi, xb - xa - 4, lo - hi); ctx.clip();
            ctx.fillStyle = "#c7f5e2"; ctx.fillText(`${v.pwm.toFixed(1)} % · ${Math.round(v.hz)} Hz`, xa + 8, (hi + lo) / 2 + 4); ctx.restore(); }
        } else {
          ctx.strokeStyle = cc; ctx.lineWidth = 1.6; ctx.beginPath(); const y = v.lv ? hi : lo;
          const prev = k > 0 ? pts[k - 1][1] : null;
          if (prev && prev.lv !== undefined && prev.lv !== v.lv) { ctx.moveTo(xa, prev.lv ? hi : lo); ctx.lineTo(xa, y); } else ctx.moveTo(xa, y);
          ctx.lineTo(xb, y); ctx.stroke();
        }
      }
      ctx.beginPath();
    } else {
      const h = S.dacHist[p], sy = (mv) => lo - (lo - hi) * Math.min(1, mv / 3300); let last = null, started = false;
      for (const [t, mv] of h) { if (t < t0) { last = mv; continue; } if (!started) { ctx.moveTo(L, sy(last ?? mv)); started = true; } ctx.lineTo(x(t), sy(last ?? mv)); ctx.lineTo(x(t), sy(mv)); last = mv; }
      if (last !== null) { if (!started) ctx.moveTo(L, sy(last)); ctx.lineTo(x(t1), sy(last)); }
    }
    ctx.stroke();
    ctx.strokeStyle = "#262d36"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(L, y0 + rh - 2.5); ctx.lineTo(W - 8, y0 + rh - 2.5); ctx.stroke();
  });
}

