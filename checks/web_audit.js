// What a person would trip over in the page as it stands: cut-off text and controls, weak contrast, unnamed controls.
() => {
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden" && e.checkVisibility({ opacityProperty: true }); };
  const name = (e) => `${e.id ? "#" + e.id : e.tagName.toLowerCase() + "." + [...e.classList].join(".")} "${(e.innerText || e.value || "").trim().slice(0, 24)}"`;
  const rgb = (s) => s.match(/[\d.]+/g).map(Number);
  const lum = (c) => { const v = c.map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const back = (e) => { for (; e; e = e.parentElement) { const m = rgb(getComputedStyle(e).backgroundColor); if (m.length < 4 || m[3] > .95) return m.slice(0, 3); } return [0, 0, 0]; };
  const out = new Set(), pen = document.createElement("canvas").getContext("2d");
  if (document.documentElement.scrollWidth > innerWidth) out.add(`the page is ${document.documentElement.scrollWidth - innerWidth} px too wide`);
  for (const e of document.querySelectorAll("body *")) {
    if (e.closest("svg, .CodeMirror, .console, pre") || !seen(e)) continue;
    const r = e.getBoundingClientRect(), control = e.matches("button, select, input, textarea");
    const text = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (text || control) {
      const panel = e.closest(".panel, .side, header.top");
      if (panel && r.right > panel.getBoundingClientRect().right + 2) out.add(`outside its panel: ${name(e)}`);
      for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
        if (getComputedStyle(p).overflowX !== "visible" && r.right > p.getBoundingClientRect().right + 2) { out.add(`cut off: ${name(e)}`); break; }
    }
    if (e.matches("select") && e.selectedOptions[0]) {   // the chosen text beside the arrow
      const c = getComputedStyle(e); pen.font = `${c.fontSize} ${c.fontFamily}`;
      if (pen.measureText(e.selectedOptions[0].text).width > r.width - parseFloat(c.paddingLeft) - 28) out.add(`cut off: select "${e.selectedOptions[0].text}"`);
    }
    if (text && !e.disabled && !e.matches("option, optgroup")) {
      const a = lum(rgb(getComputedStyle(e).color).slice(0, 3)), b = lum(back(e)), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
      if (k < 4.5) out.add(`contrast ${k.toFixed(1)}: ${name(e)}`);
    }
    if (control && !(e.getAttribute("aria-label") || e.title || e.labels?.length || e.placeholder || (e.matches("button") && e.innerText.trim()))) out.add(`no name: ${name(e)}`);
  }
  return [...out];
}
