"use strict";
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const FAIL = new Set(["broke", "cannot_tell"]), ASIDE = new Set(["blunt", "idle", "refused"]);
const plot = new Plot($("plot"));
let demos = [], src = null, sentence = "", runNo = 0, parts = [], struck = new Set(), base = null, rush = false;

const sleep = ms => new Promise(r => { const t0 = performance.now(); (function tick() { rush || CALM || performance.now() - t0 >= ms ? r() : setTimeout(tick, 40); })(); });
const luck = p => p == null ? "" : p < 0.001 ? "less than 0.1%" : p < 0.1 ? (p * 100).toFixed(1).replace(/\.0$/, "") + "%" : Math.round(p * 100) + "%";

async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Something went wrong. Try again in a moment.");
  return d;
}

// ---- the sentence and the red pencil
function setSentence(s, ps) {
  sentence = s; parts = ps || []; struck = new Set();
  const h = $("sentence"); h.textContent = ""; let at = 0;
  parts.forEach((p, i) => { if (p.at > at) h.append(s.slice(at, p.at)); const e = el("span", "part", p.text); e.dataset.i = i; h.append(e); at = p.at + p.text.length; });
  h.append(s.slice(at)); $("pencil").textContent = "";
}
function pencil(i, animate) {
  const span = $("sentence").querySelector(`[data-i="${i}"]`), box = $("claim").getBoundingClientRect(); if (!span) return;
  span.classList.add("struck");
  [...span.getClientRects()].forEach((r, k) => {
    const x = r.left - box.left - 5, y = r.top - box.top + r.height * 0.55, w = r.width + 10;
    for (const pass of [0, 1]) {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "path"), t = pass ? 3 : -2;
      p.setAttribute("d", `M${x + pass * 7} ${y + t} C${x + w * .3} ${y - 5 + t} ${x + w * .62} ${y + 5 + t} ${x + w - pass * 9} ${y - 3 + t}`);
      p.setAttribute("stroke-width", pass ? 2.2 : 4.2); p.setAttribute("opacity", pass ? .55 : .92); $("pencil").append(p);
      const len = p.getTotalLength();
      if (animate && !CALM) p.animate([{ strokeDasharray: len, strokeDashoffset: len }, { strokeDasharray: len, strokeDashoffset: 0 }], { duration: 420, delay: 180 * k + 120 * pass, fill: "backwards", easing: "ease-out" });
    }
  });
}
function strike(list) { for (const i of list || []) if (!struck.has(i)) { struck.add(i); pencil(i, true); } }
addEventListener("resize", () => { $("pencil").textContent = ""; struck.forEach(i => pencil(i, false)); });

// ---- notes in the margin
function status(text, bad) { const s = $("status"); s.textContent = text || ""; s.classList.toggle("bad", bad === true); s.classList.toggle("gemini", /^Gemini/.test(text || "")); }
function note(f) {
  const fail = FAIL.has(f.verdict), b = el("button", "note" + (fail ? " fail" : ASIDE.has(f.verdict) ? " aside" : ""));
  b.type = "button";
  if (f.noticed) b.append(el("p", "seen", f.noticed));
  if (f.did) b.append(el("p", "did", f.did + "."));
  b.append(el("p", "result", f.note));
  const p = f.after && f.after.p;
  if (f.verdict === "broke" && !f.reversed && f.held == null && p != null && p > 0.05)
    b.append(el("p", "exam", `Luck alone would do this ${luck(base.p)} of the time before, ${luck(p)} after.`));
  if (f.exam && f.exam.planted != null && !ASIDE.has(f.verdict)) {
    const e = f.exam, t = [`Exam passed: it kept a real effect we planted ${Math.round(e.planted * 100)}% of the time`];
    if (e.placebo != null && e.placebo >= 0.8) t.push(`and random rows removed instead did harm only ${Math.round((1 - e.placebo) * 100)}% of the time`);
    b.append(el("p", "exam", t.join(", ") + "."));
  }
  b.onclick = () => replay(f, b);
  $("notes").append(b); return b;
}
function key(names) { const k = $("key"); k.textContent = ""; (names || []).forEach((n, i) => { const s = el("span"), d = el("i"); d.style.background = HUES[i % HUES.length]; s.append(d, words(n)); k.append(s); }); }
function caption(t) { $("caption").textContent = t || ""; }
function calmCaption() {
  key();
  if (base && base.p != null) caption(base.holds ? `${base.n} rows. If there were nothing going on, luck alone would do this ${luck(base.p)} of the time.` : "");
}
async function act(f, b) {
  document.querySelectorAll(".note.playing").forEach(n => n.classList.remove("playing")); b.classList.add("playing");
  await plot.reset(300); key(f.frame && f.frame.names); caption(f.did ? f.did + "." : "");
  return plot.play(f, caption);
}
async function replay(f, b) { if (busy) return; if (f.frame && await act(f, b)) caption(f.note); }

// ---- a run
let busy = false, decisive = null;
function lock(on) { busy = on; $("run").disabled = on; $("skip").hidden = !on; document.querySelectorAll("#list button,#own button").forEach(x => { x.disabled = on; }); }

async function run() {
  const id = ++runNo; rush = false; decisive = null; lock(true); $("skip").hidden = true;
  $("notes").textContent = ""; $("answer").hidden = true; setSentence(sentence);
  const t0 = Date.now(), clock = setInterval(() => status(`Gemini is reading the sentence and deciding what to test. ${Math.round((Date.now() - t0) / 1000)} seconds.`), 500);
  status("Gemini is reading the sentence and deciding what to test.");
  if (innerWidth <= 1020) $("status").scrollIntoView({ behavior: "smooth", block: "center" });
  try {
    const d = await post("/api/plan", { ...src, sentence }); clearInterval(clock); if (id !== runNo) return;
    base = d.base; setSentence(sentence, d.parts); $("figure").hidden = false; plot.load(d.plot); calmCaption();
    if (!d.stands) {
      status(""); const a = $("answer"); a.textContent = ""; a.hidden = false;
      a.append(el("p", "truer", "This data does not show that, even before any check."));
      a.append(el("p", "why", base.p < 0.05 ? "The pattern in the data points the other way." : `Luck alone would produce a pattern like this ${luck(base.p)} of the time.`));
      return;
    }
    $("skip").hidden = false;
    let last = null;
    const more = post("/api/followup", { ...src, ticket: d.ticket }).catch(() => ({ findings: [], ticket: d.ticket }))
      .then(m => { last = post("/api/verdict", { ticket: m.ticket }).catch(() => null); return m; });
    if (innerWidth <= 1020) $("claim").scrollIntoView({ behavior: "smooth", block: "start" });
    const order = f => FAIL.has(f.verdict) ? 0 : ASIDE.has(f.verdict) ? 2 : 1;
    const show = async list => {
      for (const f of [...list].sort((a, b) => order(a) - order(b))) {
        if (id !== runNo) return;
        const b = note(f);
        if (!decisive && FAIL.has(f.verdict) && f.frame) decisive = [f, b];
        if (!rush && f.frame && !ASIDE.has(f.verdict)) { if (innerWidth > 1020) b.scrollIntoView({ behavior: "smooth", block: "nearest" }); await act(f, b); }
        strike(f.strikes);
        if (FAIL.has(f.verdict)) caption(f.note);
        await sleep(FAIL.has(f.verdict) ? 2100 : ASIDE.has(f.verdict) ? 150 : 700);
      }
    };
    status("Code is running every check on the data."); await show(d.findings);
    status("Gemini has seen the results and is deciding what to ask next.");
    const m = await more; if (id !== runNo) return;
    if (m.findings.length) { status("Gemini asked a follow-up."); await show(m.findings); }
    status("Gemini is writing what this data does support.");
    const v = await last; if (id !== runNo) return;
    const all = [...d.findings, ...m.findings], ran = all.filter(f => f.verdict !== "refused").length, bad = all.filter(f => FAIL.has(f.verdict)).length;
    status(`${ran} checks run. ${bad ? bad + (bad === 1 ? " broke" : " broke") + " the conclusion." : "None broke the conclusion."} Press any note to see it again.`);
    answer(v, bad);
    if (decisive && (rush || bad > 1)) setTimeout(() => { if (id === runNo && !busy) replay(...decisive); }, 900);
  } catch (e) { status(e.message, true); }
  finally { clearInterval(clock); if (id === runNo) { lock(false); $("run").textContent = "Run it again"; } }
}
function answer(v, bad) {
  const a = $("answer"); a.textContent = ""; a.hidden = false;
  if (!bad) { a.append(el("p", "truer stands", "It stands. Nothing we tried could break it.")); if (v && v.why && v.model) a.append(el("p", "why", v.why)); return; }
  if (!v) { a.append(el("p", "truer", "This data does not settle it.")); return; }
  a.append(el("p", "truer", v.sentence)); if (v.why) a.append(el("p", "why", v.why)); if (v.next) a.append(el("p", "next", "To settle it: " + v.next[0].toLowerCase() + v.next.slice(1)));
  const c = el("button", "plain", "Copy this sentence"); c.type = "button"; c.style.marginTop = "12px";
  c.onclick = async () => { try { await navigator.clipboard.writeText(v.sentence); c.textContent = "Copied"; } catch (e) { c.textContent = "Select the sentence to copy it"; } };
  a.append(c);
}

// ---- choosing what to test
function choose(d) {
  runNo++; lock(false); src = { demo: d.key }; base = d.base; $("about").textContent = d.about + ".";
  $("run").textContent = "Try to break it"; $("answer").hidden = true; $("notes").textContent = ""; $("figure").hidden = false;
  status("Press “Try to break it”. Gemini will look for a reason this sentence might be wrong, and code will test it on the data.");
  setSentence(d.sentence); plot.load(d.plot); calmCaption();
  const ul = $("list"); ul.textContent = "";
  demos.filter(x => x.key !== d.key).forEach(x => { const li = el("li"), b = el("button", "plain", x.sentence); b.type = "button"; b.onclick = () => { choose(x); scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); }; li.append(b, el("span", "", " " + x.about + ".")); ul.append(li); });
}
$("run").onclick = run;
$("skip").onclick = () => { rush = true; plot.token++; };
$("ownToggle").onclick = () => { const o = $("own"); o.hidden = !o.hidden; $("ownToggle").setAttribute("aria-expanded", !o.hidden); if (!o.hidden) $("ownSentence").focus(); };
$("pick").onclick = () => $("file").click();
$("file").onchange = async e => { const f = e.target.files[0]; if (f) $("ownData").value = await f.text(); e.target.value = ""; };
$("own").onsubmit = e => {
  e.preventDefault(); const s = $("ownSentence").value.trim(), t = $("ownData").value.trim();
  if (s.length < 8) { $("ownSentence").focus(); return status("Write the conclusion first, as one sentence.", true); }
  if (!t) { $("ownData").focus(); return status("Add the data: paste a table, choose a CSV file, or link a Google Sheet.", true); }
  src = /^https:\/\/docs\.google\.com\//.test(t) ? { sheet: t } : { csv: t };
  $("about").textContent = "Your sentence, your data."; $("figure").hidden = true; base = null; setSentence(s);
  scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); run();
};
fetch("/api/demos").then(r => r.json()).then(d => { demos = d.demos; choose(demos[0]); $("run").disabled = false; })
  .catch(() => status("The examples did not load. Refresh the page to try again.", true));
