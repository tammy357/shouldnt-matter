"use strict";
// The same Gemini, asked alone and asked with code to check it. A real answer from round 2 of the benchmark.
(async () => {
  const d = await fetch("/web/alone.json").then(r => r.json()).catch(() => null), go = $("aloneGo");
  if (!d) { go.remove(); $("alonePlot").closest("figure").remove(); return; }
  const chart = new Plot($("alonePlot")), cap = t => { $("aloneCap").textContent = t; }, names = $("aloneKey");
  const start = "All the streets together: more trees, less noise.";
  chart.load(d.plot); cap(start);
  if (document.fonts) document.fonts.load("15px Atkinson").then(() => chart.draw());
  go.onclick = async () => {
    go.disabled = true; names.textContent = "";
    await chart.reset(300); cap(start);
    d.finding.frame.names.forEach((n, i) => { const s = el("span"), k = el("i"); k.style.background = HUES[i % HUES.length]; s.append(k, n); names.append(s); });
    cap("Now compare streets only inside the same district.");
    await chart.play(d.finding, cap);
    cap("It reverses: inside each district, the streets with more trees are louder.");
    go.disabled = false; go.textContent = "Show me again";
  };
})();
