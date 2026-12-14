"""Page web des sous-titres en direct : 2e écran, OBS ou vMix (source navigateur).

    http://127.0.0.1:8765/captions                      fond noir, 3 lignes
    http://127.0.0.1:8765/captions?bg=transparent       incrustation OBS / vMix
    Paramètres : size (px), lines, bg (black|green|transparent|white), color, names (1|0),
                 align (left|center), font, token (accès réseau)
"""

PAGE = r"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Transcr8 — sous-titres</title>
<style>
  html,body{margin:0;height:100%;overflow:hidden}
  body{display:flex;align-items:flex-end;font-family:var(--font);background:var(--bg)}
  #box{width:100%;padding:2vh 4vw;box-sizing:border-box;color:var(--fg);font-size:var(--size);
       line-height:1.3;font-weight:600;text-align:var(--align);
       text-shadow:var(--shadow)}
  #box .n{color:var(--accent);font-weight:800;margin-right:.35em}
  #box .old{opacity:.75}
  #off{position:fixed;top:8px;right:12px;font:12px sans-serif;color:#888;display:none}
</style></head>
<body><div id="box"><div id="txt"></div></div><div id="off">Transcr8 hors ligne…</div>
<script>
const q = new URLSearchParams(location.search);
const bgs = {black:"#000", green:"#00b140", transparent:"transparent", white:"#fff"};
const bg = q.get("bg") || "black";
const r = document.documentElement.style;
r.setProperty("--bg", bgs[bg] || bg);
r.setProperty("--fg", q.get("color") || (bg === "white" ? "#111" : "#fff"));
r.setProperty("--accent", q.get("accent") || "#ff4d4d");
r.setProperty("--size", (q.get("size") || "48") + "px");
r.setProperty("--align", q.get("align") || "left");
r.setProperty("--font", q.get("font") || "-apple-system,Helvetica,Arial,sans-serif");
r.setProperty("--shadow", bg === "transparent" || bg === "green" ? "0 0 6px #000,0 2px 3px #000" : "none");
const LINES = +(q.get("lines") || 3), NAMES = q.get("names") !== "0";
const tok = q.get("token") ? "&token=" + encodeURIComponent(q.get("token")) : "";
const box = document.getElementById("box"), off = document.getElementById("off");
const esc = s => s.replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let last = "";
const txt = document.getElementById("txt");
function draw(items){
  const key = JSON.stringify(items);
  if (key === last) return;
  last = key;
  // un jeton par mot ; le nom de l'intervenant est un jeton à part
  const toks = [];
  items.forEach((it, i) => {
    const cls = i < items.length - 1 ? "old" : "";
    if (it.new_speaker && toks.length) toks.push("<br>");               // nouvelle voix : nouvelle ligne
    if (NAMES && it.new_speaker && it.speaker) toks.push(`<span class="n">${esc(it.speaker)} :</span>`);
    it.text.split(/\s+/).filter(Boolean).forEach(w => toks.push(`<span class="${cls}">${esc(w)}</span>`));
  });
  const lh = parseFloat(getComputedStyle(txt).lineHeight);
  const fits = () => txt.offsetHeight <= lh * LINES + 2;
  let start = 0;
  txt.innerHTML = toks.join(" ");
  if (!fits()) {             // recherche du premier mot à garder pour remplir exactement LINES lignes
    let lo = 0, hi = toks.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      txt.innerHTML = toks.slice(mid).join(" ");
      if (fits()) hi = mid; else lo = mid + 1;
    }
    start = lo;
    while (toks[start] === "<br>") start++;
    txt.innerHTML = toks.slice(start).join(" ");
  }
}
async function tick(){
  try {
    const r = await fetch("/api/captions?n=8" + tok, {cache:"no-store"});
    const d = await r.json();
    off.style.display = "none";
    draw(d.items || []);
  } catch(e) { off.style.display = "block"; }
  setTimeout(tick, 400);
}
tick();
</script></body></html>
"""
