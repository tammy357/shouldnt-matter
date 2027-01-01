"use strict";
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const FAIL = new Set(["broke", "cannot_tell", "wording"]), ASIDE = new Set(["blunt", "idle", "refused"]);
const plot = new Plot($("plot")), wade = new Wade($("stage"));
plot.onDraw = p => wade.perch(p);
let tell = () => {};                       // talk.js listens here when somebody is on the line
function nameThem() { if ($("talk").hidden || $("talkBtn").getAttribute("aria-expanded") !== "true") $("talkLabel").textContent = `Talk to ${wade.name}`; }
function become(who, text) { const done = wade.become(who, text); wade.ready = done; done.then(nameThem); return done; }
wade.onDress = nameThem;
function mini(who, text) { const s = el("span", "mini"); s.innerHTML = portrait(who, suits(who, text)); return s; }
const many = n => n.toLocaleString("en-GB");
let demos = [], demo = null, thing = "rows", src = null, sentence = "", runNo = 0, parts = [], struck = new Set(), base = null, rush = false;

const sleep = ms => new Promise(r => { const t0 = performance.now(); (function tick() { rush || CALM || performance.now() - t0 >= ms ? r() : setTimeout(tick, 40); })(); });
const luck = p => p == null ? "" : p < 0.001 ? "less than 0.1%" : p < 0.1 ? (p * 100).toFixed(1).replace(/\.0$/, "") + "%" : Math.round(p * 100) + "%";

const post = (path, body) => ask(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
async function ask(path, how) {
  const r = await fetch(path, how);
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
  if (f.noticed) b.append(el("p", "seen", words(f.noticed)));
  if (f.did) b.append(el("p", "did", words(f.did) + "."));
  b.append(el("p", "result", words(f.note)));
  const p = f.after && f.after.p;
  if (f.verdict === "broke" && !f.reversed && f.held == null && p != null && p > 0.05 && plot.p.kind !== "same")
    b.append(el("p", "exam", `Luck alone would do this ${luck(base.p)} of the time before, ${luck(p)} after.`));
  if (f.exam && f.exam.planted != null && !ASIDE.has(f.verdict)) {
    const e = f.exam, t = [plot.p.kind === "same" ? `Exam passed: when we planted two truly equal groups, it left them alone ${Math.round(e.planted * 100)}% of the time` : `Exam passed: it kept a real effect we planted ${Math.round(e.planted * 100)}% of the time`];
    if (e.placebo != null && e.placebo >= 0.8) t.push(`and random rows removed instead did harm only ${Math.round((1 - e.placebo) * 100)}% of the time`);
    if (e.steady != null) t.push(`and a truly steady trend of the same size looked this bad only ${Math.round(e.steady * 100)}% of the time`);
    b.append(el("p", "exam", t.join(", ") + "."));
  }
  b.onclick = () => replay(f, b);
  $("notes").append(b); return b;
}
function key(names) { const k = $("key"); k.textContent = ""; (names || []).forEach((n, i) => { const s = el("span"), d = el("i"); d.style.background = HUES[i % HUES.length]; s.append(d, words(n)); k.append(s); }); }
function caption(t) { $("caption").textContent = t || ""; }
function calmCaption() {
  key();
  if (base && plot.p.kind === "same") return caption(base.holds ? `${base.n} rows. A gap under ${many(plot.p.margin)}, half the usual spread, counts as the same. The data rules out a bigger one.` : "");
  if (base && base.p != null) caption(base.holds ? `${base.n} rows. If there were nothing going on, luck alone would do this ${luck(base.p)} of the time.` : "");
}
async function act(f, b) {
  shown = f;
  document.querySelectorAll(".note.playing").forEach(n => n.classList.remove("playing")); b.classList.add("playing");
  await plot.reset(300); key(f.frame && f.frame.names); caption(f.did ? words(f.did) + "." : "");
  return plot.play(f, caption);
}
async function replay(f, b) { if (busy) return; if (f.frame && await act(f, b)) caption(words(f.note)); }

// ---- the guess: how few rows is this resting on?
let guess = null, guessed = null;
// Beside the chart when there is room, above it on a phone, so the fall is never off screen.
function seat() { const wide = innerWidth > 1020, box = $("guess"); wide ? $("notes").before(box) : $("figure").before(box); wide ? $("notes").parentNode.querySelector("h2").after($("talk"), $("status")) : document.querySelector(".go").after($("status"), $("talk")); }
seat(); addEventListener("resize", seat);
function showChart() { const r = $("figure").getBoundingClientRect(); if (r.top < 0 || r.bottom > innerHeight) $("figure").scrollIntoView({ behavior: CALM ? "auto" : "smooth", block: innerWidth > 1020 ? "nearest" : "center" }); }
function askGuess(n) {          // resolves when they lock one in, or choose not to
  const top = Math.max(2, Math.floor(n / 2)), box = $("guess"), at = v => Math.max(1, Math.round(top ** (v / 100)));
  box.textContent = ""; box.hidden = false; guess = null;
  box.append(el("h2", "", `${wade.name} is standing on ${many(n)} ${thing}. How few would you have to take away before ${wade.name} falls off?`));
  const row = el("div", "pickrow"), s = el("input"), o = el("output", "", many(at(62))), go = el("div", "row");
  s.type = "range"; s.min = 0; s.max = 100; s.step = .5; s.value = 62; s.setAttribute("aria-label", `How many ${thing} to take away`);
  const read = () => { o.textContent = many(at(+s.value)); s.setAttribute("aria-valuetext", o.textContent); }; s.oninput = read; read();
  row.append(o, s);
  const yes = el("button", "primary", "Lock in my guess"), no = el("button", "plain", "No guess, just show me"); yes.type = no.type = "button"; go.append(yes, no);
  box.append(row, el("p", "hint", `${wade.name} falls when the pattern in the sentence is gone: the line lies flat, or the two averages are level.`), go);
  guessed = new Promise(r => { const end = v => { guess = v; s.disabled = true; go.remove(); box.lock = null; r(); }; yes.onclick = () => { end(at(+s.value)); wade.mood("idle", `${many(guess)}? We'll see.`); }; no.onclick = () => end(null); box.release = () => end(guess); box.lock = v => { if (v != null) { v = Math.max(1, Math.min(top, v)); s.value = Math.log(v) / Math.log(top) * 100; o.textContent = many(v); } end(v); }; });
  if (innerWidth <= 1020) box.scrollIntoView({ behavior: "smooth", block: "start" });
  tell(`The guessing game is on screen. The pattern rests on ${n} ${thing}. Ask how few they would have to take away before it is gone. Largest guess allowed: ${top}.`);
  return guessed;
}
async function weighAct(d, id) {
  const box = $("guess"); box.textContent = ""; box.hidden = false;
  const c = el("div", "count"), big = el("b", "", "0"), cap = el("span", "", `of ${many(d.rows)} ${thing} taken away`); c.append(big, cap);
  const told = d.tell ? post("/api/story", { ticket: d.tell }).catch(() => ({})) : Promise.resolve({});
  showChart(); await plot.reset(200); key();
  if (d.k == null) {
    box.append(el("h2", "", `${wade.name} is not going anywhere.`)); wade.strain(0); wade.mood("proud", "Not budging.");
    box.append(el("p", "", d.note)); if (guess != null) box.append(el("p", "hint", `You said ${many(guess)}.`)); tell(`You did not fall. ${d.note}`);
    await sleep(2600); return;
  }
  box.append(c); caption("Each dot that leaves is one that was helping the pattern most."); wade.mood("weigh", "Steady...", 1400);
  let doubted = false;
  if (!rush) await plot.topple(d, f => {
    big.textContent = many(f.n); wade.strain(f.n / d.k);
    if (!doubted && d.doubt && f.n >= d.doubt && f.n < d.k) { doubted = true; wade.say("Ooh. Wobbly.", 1300); }
  });
  if (id !== runNo) return;
  big.textContent = many(d.k); const pct = d.share * 100;
  cap.textContent = `of ${many(d.rows)} ${thing}${d.exact ? "" : ", at most"}. That is ${pct < 10 ? pct.toFixed(1) : Math.round(pct)}% of them.`;
  tell(`You fell off. It took taking away ${d.exact ? "" : "at most "}${d.k} of ${d.rows} ${thing}.${guess != null ? ` They guessed ${guess}.` : ""} Say one short thing about it. The checks are still running.`);
  if (!rush) { const f = wade.fall(plot.floor()); await sleep(1500); await f; }
  if (guess != null) {
    const top = Math.max(2, Math.floor(d.rows / 2)), x = v => Math.max(3, Math.min(97, Math.log(v) / Math.log(top) * 100)), t = el("div", "track");
    const put = (v, cls, text) => { const i = el("i", cls), s = el("span", cls, text), at = x(v); i.style.left = s.style.left = at + "%"; s.style.transform = `translateX(${at < 20 ? -8 : at > 80 ? -92 : -50}%)`; t.append(i, s); };
    put(guess, "", `You said ${many(guess)}`); put(d.k, "real", guess === d.k ? "Exactly right" : `It took ${many(d.k)}`);
    box.append(t);
    const q = guess / d.k; if (guess !== d.k) box.append(el("p", "", q > 1.35 ? "It was leaning on fewer than you thought." : q < .74 ? "It was sturdier than you thought." : "Very close."));
  }
  box.append(el("p", "", d.note));
  const plain = d.who && d.who[0] ? el("p", "", `${many(d.who[0].here)} of them have ${words(d.who[0].column)} ${d.who[0].level}.`) : el("p");
  box.append(plain);
  if (d.places) box.append(el("p", "", `The ones doing most of the work: ${d.places.slice(0, 8).join(", ")}${d.k > 8 ? ", and others" : ""}.`));
  told.then(t => { if (t.story && box.contains(plain)) plain.replaceWith(el("p", "story", t.story)); });
  await sleep(guess != null ? 4000 : 3000);
  await wade.climb(); wade.strain(0); wade.mood("idle", "");
}

// ---- a run
let busy = false, decisive = null, shown = null;   // shown: the check the chart is on now
function lock(on) { busy = on; $("run").disabled = on; $("skip").hidden = !on; document.querySelectorAll("#list button,#own button,#ask button,#world button").forEach(x => { x.disabled = on; }); }

let tourNo = 0;
async function run(how) {
  const show = !!how && how.show === true; if (!show) endTour();
  const id = ++runNo; rush = false; decisive = shown = null; lock(true); $("skip").hidden = true;
  $("notes").textContent = ""; $("answer").hidden = true; $("guess").hidden = true; guess = null; setSentence(sentence);
  wade.climb(); wade.strain(0); wade.mood("think", "Hmm. Let me read that.");
  const own = demo && src.demo === demo.key && sentence === demo.sentence;
  let weigh = null, ready = null;
  if (own && demo.kind !== "same") {       // an example's claim is known, so the guess can fill the wait
    weigh = post("/api/weigh", { ...src }).catch(() => null);
    if (!show) ready = askGuess(demo.plot.rows); wade.mood("guess", "How few would tip me?", 4200);
    if (ready) ready.then(() => { if (id === runNo && $("skip").hidden) wade.mood("think"); });
  }
  const t0 = Date.now(), clock = setInterval(() => status(`Gemini is reading the sentence and deciding what to test. ${(s => s + (s === 1 ? " second" : " seconds"))(Math.round((Date.now() - t0) / 1000))}.`), 500);
  status("Gemini is reading the sentence and deciding what to test.");
  if (innerWidth <= 1020 && !ready) $("claim").scrollIntoView({ behavior: CALM ? "auto" : "smooth", block: "start" });
  try {
    const d = await post("/api/plan", { ...src, sentence, who: (demo && demo.who) || "", saved: show }); clearInterval(clock); if (id !== runNo) return;
    become((demo && demo.who) || d.who, sentence); base = d.base; setSentence(sentence, d.parts); $("figure").hidden = false; plot.load(d.plot); calmCaption();
    if (!d.stands) {
      $("guess").hidden = true; wade.mood("broke", "I can't even stand on that.", 5000);
      status(""); const a = $("answer"); a.textContent = ""; a.hidden = false;
      a.append(el("p", "truer stands", "This data does not show that, even before any check."));
      if (d.plot.kind === "same") a.append(el("p", "why", base.differs ? "There is a clear difference between them." : "No difference shows up, but there is too little data to rule out one that matters. Not finding a difference is not the same as finding there isn't one."));
      else a.append(el("p", "why", base.p < 0.05 ? "The pattern in the data points the other way." : base.p > 0.5 ? "There is next to nothing here. Luck alone would do as much more often than not." : `Luck alone would produce a pattern like this ${luck(base.p)} of the time.`));
      tell(`Result for "${sentence}": ${a.textContent}`);
      return;
    }
    $("skip").hidden = false;
    let last = null;
    const more = post("/api/followup", { ...src, ticket: d.ticket }).catch(() => ({ findings: [], ticket: d.ticket }))
      .then(m => { last = post("/api/verdict", { ticket: m.ticket }).catch(() => null); return m; });
    $("notes").append(el("p", "hint", !d.earlier ? "Live run. Gemini answered just now." : `${show ? "Saved run" : "Google is busy just now, so this is a saved run"}. Gemini wrote its part ${d.saved_on ? "on " + new Date(d.saved_on + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long" }) : "a little earlier"}. Code is running every check again now.`));
    if (!weigh && d.plot.kind !== "same") { weigh = post("/api/weigh", { ...src, ticket: d.ticket }).catch(() => null); ready = askGuess(d.plot.rows); wade.mood("guess", "How few would tip me?", 4200); }
    if (weigh) {
      status("Gemini has chosen its checks. Lock in your guess to go on.");
      await ready; if (id !== runNo) return;
      status("Code is finding the fewest rows that hold this up.");
      const held = await weigh; if (id !== runNo) return;
      if (held) await weighAct(held, id); else $("guess").hidden = true;
      if (id !== runNo) return;
    }
    const order = f => FAIL.has(f.verdict) ? 0 : ASIDE.has(f.verdict) ? 2 : 1;
    const play = async list => {
      for (const f of [...list].sort((a, b) => order(a) - order(b))) {
        if (id !== runNo) return;
        const b = note(f);
        if (!decisive && FAIL.has(f.verdict) && f.frame) decisive = [f, b];
        if (!rush && f.frame && !ASIDE.has(f.verdict)) { if (innerWidth > 1020) b.scrollIntoView({ behavior: "smooth", block: "nearest" }); await act(f, b); }
        if (id !== runNo) return;
        if (f.verdict === "wording") wade.mood("broke", "Says who?");
        else if (FAIL.has(f.verdict)) wade.mood("broke", f.reversed ? "It went the other way!" : "That one got me.");
        else if (ASIDE.has(f.verdict)) { if (f.verdict === "blunt") wade.mood("nod", "Not a fair check."); }
        else wade.mood("nod", "Still standing.");
        strike(f.strikes);
        if (FAIL.has(f.verdict)) caption(words(f.note));
        await sleep(FAIL.has(f.verdict) ? 2100 : ASIDE.has(f.verdict) ? 150 : 700);
      }
    };
    if (innerWidth <= 1020) $("claim").scrollIntoView({ behavior: "smooth", block: "start" });
    wade.mood("idle"); status("Code is running every check on the data."); await play(d.findings);
    status("Gemini has seen the results and is deciding what to ask next."); wade.mood("think");
    const m = await more; if (id !== runNo) return;
    if (m.findings.length) { status("Gemini asked a follow-up."); await play(m.findings); }
    status("Gemini is writing what this data does support."); wade.mood("write", "");
    const v = await last; if (id !== runNo) return;
    const all = [...d.findings, ...m.findings], ran = all.filter(f => f.verdict !== "refused").length, bad = all.filter(f => FAIL.has(f.verdict)).length;
    status(`${ran} ${ran === 1 ? "check" : "checks"} run. ${bad ? bad + (bad === 1 ? " broke" : " broke") + " the conclusion." : "None broke the conclusion."} Press any note to see it again.`);
    answer(v, bad); tell(`Result for "${sentence}": ${ran} checks run, ${bad} broke it. ${bad ? (v ? `The truer sentence now on screen: ${v.sentence} ${v.why || ""}` : "This data does not settle it.") : "It stands. Nothing we tried could break it."} Tell them in your own words, in two short sentences, and offer to test another.`); if ($("claim").getBoundingClientRect().top < 0) $("claim").scrollIntoView({ behavior: CALM ? "auto" : "smooth", block: "start" });
    wade.mood(bad ? "idle" : "proud", bad ? "There. That's truer." : "It stands. So do I.", 5000);
    // End on the picture that broke it, not on whichever check happened to run last.
    if (decisive && shown !== decisive[0]) setTimeout(() => { if (id === runNo && !busy) replay(...decisive); }, 900);
  } catch (e) { if (id === runNo) { $("guess").hidden = true; status(e.message, true); tell(`The test did not finish: ${e.message}`); wade.mood("idle", "Try me again.", 4000); } }
  finally { clearInterval(clock); if (id === runNo) { lock(false); $("run").textContent = "Run it again"; } }
}
// ---- three saved examples, one after the other, for anyone who would rather watch
function endTour() { tourNo++; $("tour").textContent = "Watch three examples"; }
async function tour() {
  if ($("tour").textContent !== "Watch three examples") { endTour(); rush = true; return; }
  endTour(); const t = tourNo, wait = ms => new Promise(r => setTimeout(r, ms)); $("tour").textContent = "Stop the tour";
  for (const k of ["penguins", "berkeley", "gentoo"]) {
    const d = demos.find(x => x.key === k); if (!d) continue;
    choose(d, true); scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); await wait(1800); if (t !== tourNo) return;
    await run({ show: true }); if (t !== tourNo) return;
    await wait(7000); if (t !== tourNo) return;
  }
  endTour(); status("That was three saved runs. Now try one live: press “Run it again”, or claim something of your own below.");
}
$("tour").onclick = tour;
let playing = null;
function hear(v) {
  const b = el("button", "plain", `Hear ${wade.name} read it`); b.type = "button";
  const stop = () => { if (playing) playing(); playing = null; b.textContent = `Hear ${wade.name} read it`; if (wade.e.dataset.mood === "talk") wade.mood("idle"); };
  b.onclick = async () => {
    if (playing) return stop();
    b.textContent = "One moment..."; b.disabled = true; let sound = null;
    try {
      const r = await fetch("/api/say", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ticket: v.voice }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
      sound = new Audio(URL.createObjectURL(await r.blob())); sound.onended = stop; await sound.play(); playing = () => sound.pause();
    } catch (e) {          // the browser's own voice, if Google's is busy
      if (!window.speechSynthesis) { b.textContent = "No voice available just now"; b.disabled = false; return; }
      const u = new SpeechSynthesisUtterance(`${v.sentence} ${v.why || ""}`); u.lang = "en-GB"; u.onend = stop; speechSynthesis.cancel(); speechSynthesis.speak(u);
      if (!b.told) { b.told = true; b.parentNode.after(el("p", "hint", `Google's voice did not answer just now (${e.message}), so this is your browser's.`)); } playing = () => speechSynthesis.cancel();
    }
    b.disabled = false; b.textContent = "Stop"; wade.mood("talk", "");
  };
  return b;
}
function answer(v, bad) {
  const a = $("answer"); a.textContent = ""; a.hidden = false;
  if (!bad) { a.append(el("p", "truer stands", "It stands. Nothing we tried could break it.")); if (v && v.why && v.model) a.append(el("p", "why", v.why)); if (v && v.voice) { const r = el("div", "tools"); r.append(hear(v)); a.append(r); } return; }
  if (!v) { a.append(el("p", "truer", "This data does not settle it.")); return; }
  a.append(el("p", v.model ? "truer" : "truer stands", v.sentence)); if (v.why) a.append(el("p", "why", v.why)); if (v.next) a.append(el("p", "next", "To settle it: " + v.next[0].toLowerCase() + v.next.slice(1)));
  const c = el("button", "plain", "Copy this sentence"); c.type = "button"; const tools = el("div", "tools");
  c.onclick = async () => { try { await navigator.clipboard.writeText(v.sentence); c.textContent = "Copied"; } catch (e) { c.textContent = "Select the sentence to copy it"; } };
  tools.append(c); if (v.voice) tools.append(hear(v)); a.append(tools);
}

// ---- choosing what to test
function choose(d, touring) {
  if (touring !== true) endTour();
  runNo++; lock(false); if (playing) { playing(); playing = null; } demo = d; thing = d.thing || "rows"; $("guess").hidden = true;
  history.replaceState(null, "", d === demos[0] ? location.pathname : "#" + d.key); src = { demo: d.key }; base = d.base; $("about").textContent = d.about + ".";
  $("run").textContent = "Try to break it"; $("answer").hidden = true; $("notes").textContent = ""; $("figure").hidden = false;
  status("Press “Try to break it”. Gemini will look for a reason this sentence might be wrong, and code will test it on the data.");
  setSentence(d.sentence); wade.climb(); become(d.who, d.sentence); plot.load(d.plot); calmCaption(); wade.strain(0); wade.mood("idle", wade.ready ? undefined : ""); wade.ready.then(() => { if (demo === d && !busy) wade.say(wade.cast.hello, 5000); });
  askAbout(d); showSources(null);
  const ul = $("list"); ul.textContent = "";
  demos.filter(x => x.key !== d.key).forEach(x => { const li = el("li"), b = el("button", "plain", x.sentence); b.type = "button"; b.onclick = () => { choose(x); scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); }; const t = el("div"); t.append(b, el("span", "", " " + x.about + ".")); li.append(mini(x.who, x.sentence), t); ul.append(li); });
}
// ---- no data of their own: public numbers, one row per place
const CLAIMS = {
  "People live longer in countries that emit more carbon dioxide per person.": "tortoise",
  "Countries where more people use the internet have fewer children.": "octopus",
  "US states with more college graduates have more expensive homes.": "snail",
  "People in Europe live longer than people on other continents.": "tortoise" };
function showSources(list, what, gap) {
  const box = $("sources"); box.textContent = ""; box.hidden = !list; if (!list) return;
  const ul = el("ul");
  list.forEach(s => {
    const li = el("li"), years = s.from === s.to ? s.to : `${s.from} to ${s.to}`; li.append(el("b", "", words(s.column)), `: ${s.about}, ${years}. `);
    if (s.url) { const a = el("a", "", s.source); a.href = s.url; a.target = "_blank"; a.rel = "noopener"; li.append(a); } else li.append(s.source);
    ul.append(li);
  });
  box.append(ul, el("p", "", `Each dot is one of the ${what}, large and small counted alike. What is true of places need not be true of the people in them.`));
  if (gap) box.append(el("p", "gap", gap));
}
let offered = null;
$("world").onsubmit = async e => {
  e.preventDefault(); if (busy) return; const s = $("worldText").value.trim() || $("worldText").placeholder;
  if (s.length < 8) { $("worldText").focus(); return status("Write a whole sentence about countries or US states.", true); }
  if (offered && offered.offer === s) { const d = offered; $("answer").hidden = true; setSentence(s); return use(d, s); }
  endTour(); const id = ++runNo; lock(true); $("skip").hidden = true; $("notes").textContent = ""; $("answer").hidden = $("guess").hidden = true; showSources(null); key(); caption("");
  $("about").textContent = "Your claim, public data."; setSentence(s); $("figure").hidden = false; scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" });
  plot.blank(); wade.climb(); if (CLAIMS[s]) become(CLAIMS[s], s); wade.mood("think", "I'll go and look that up.", 6000); caption(""); key();
  const t0 = Date.now(), tick = () => status(`Gemini is looking for public numbers that could test this. ${Math.round((Date.now() - t0) / 1000)} seconds.`), clock = setInterval(tick, 500); tick();
  let d = null;
  try { d = await (CLAIMS[s] ? ask("/api/found?claim=" + encodeURIComponent(s)) : post("/api/find", { sentence: s })); } catch (x) { if (id === runNo) { status(`${x.message} The claims listed under “No data?” all have numbers.`, true); tell(`The public data search failed: ${x.message}`); wade.mood("idle", "I couldn't find that one.", 5000); } }
  clearInterval(clock); if (id !== runNo) return; lock(false);
  if (!d) { src = demo = null; askAbout(null); $("run").disabled = true; return; }     // never test it on whatever was here before
  if (d.offer) {                     // the nearest thing with numbers is a different claim, so ask first
    src = demo = null; askAbout(null); $("run").disabled = true; offered = d; plot.blank(); wade.mood("idle", "Close, but not the same.", 5000);
    status(`Google Data Commons has no numbers for ${d.missing} across ${d.thing}. Gemini found the closest claim it can test.`);
    const a = $("answer"), b = el("button", "primary", "Test this instead"); b.type = "button"; a.textContent = ""; a.hidden = false;
    a.append(el("p", "why", `There are no public numbers here for ${d.missing}. The closest claim I can test:`), el("p", "truer", d.offer), b);
    b.onclick = () => { if (busy || offered !== d) return; $("worldText").value = d.offer; a.hidden = true; setSentence(d.offer); use(d, d.offer); };
    tell(`There are no public numbers for ${d.missing}. The closest claim the page can test is: ${d.offer} Ask if they want that one. If yes, call test_claim with exactly those words and the_world.`);
    return;
  }
  use(d, s);
};
function use(d, s) {
  src = { csv: d.csv }; demo = { thing: d.thing, who: CLAIMS[s] || d.who }; become(demo.who, s); thing = d.thing; base = null; askAbout({ thing: d.thing, sentence: s, ask: [] }); showSources(d.sources, d.thing, d.gap);
  $("about").textContent = `${many(d.rows)} ${d.thing}, from Google Data Commons.`; run();
}
Object.keys(CLAIMS).forEach(s => { const b = el("button", "plain", s), d = el("div", "idea"); d.append(mini(CLAIMS[s], s), b); b.type = "button"; b.onclick = () => { $("worldText").value = s; $("world").requestSubmit(); }; $("worldIdeas").append(d); });

function askAbout(d) {        // any sentence, same data
  $("ask").hidden = !d; if (!d) return;
  $("askLabel").textContent = d.thing ? `Ask these ${d.thing} something else` : "Ask this data something else"; $("askText").value = "";
  $("askText").placeholder = (d.ask && d.ask[0]) || d.sentence; const box = $("ideas"); box.textContent = "";
  (d.ask || []).forEach(s => { const b = el("button", "plain", s); b.type = "button"; b.onclick = () => { $("askText").value = s; $("ask").requestSubmit(); }; box.append(b); });
}
$("ask").onsubmit = e => {
  e.preventDefault(); if (busy) return; const s = $("askText").value.trim();
  if (s.length < 8) { $("askText").focus(); return status("Write a whole sentence, such as: " + $("askText").placeholder, true); }
  $("about").textContent = "Your sentence, the same data."; setSentence(s); scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); run();
};
$("run").onclick = run;
$("skip").onclick = () => { rush = true; plot.token++; if ($("guess").release) $("guess").release(); wade.stunt.getAnimations().forEach(x => x.finish()); };
$("ownToggle").onclick = () => { const o = $("own"); o.hidden = !o.hidden; $("ownToggle").setAttribute("aria-expanded", !o.hidden); if (!o.hidden) $("ownSentence").focus(); };
$("pick").onclick = () => $("file").click();
$("file").onchange = async e => { const f = e.target.files[0]; if (f) $("ownData").value = await f.text(); e.target.value = ""; };
$("own").onsubmit = e => {
  e.preventDefault(); const s = $("ownSentence").value.trim(), t = $("ownData").value.trim();
  if (s.length < 8) { $("ownSentence").focus(); return status("Write the conclusion first, as one sentence.", true); }
  if (!t) { $("ownData").focus(); return status("Add the data: paste a table, choose a CSV file, or link a Google Sheet.", true); }
  src = /^https:\/\/docs\.google\.com\//.test(t) ? { sheet: t } : { csv: t };
  $("about").textContent = "Your sentence, your data."; $("figure").hidden = true; demo = null; thing = "rows"; askAbout(null); showSources(null); base = null; setSentence(s);
  scrollTo({ top: 0, behavior: CALM ? "auto" : "smooth" }); run();
};
// ---- meet them all
Object.keys(CAST).forEach(who => {
  const c = CAST[who], li = el("li"), b = el("button"); b.type = "button"; b.setAttribute("aria-pressed", "false"); b.innerHTML = portrait(who); b.append(c.name);
  b.onclick = () => { $("cast").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("castSays").textContent = `${c.name} the ${c.animal} takes questions about ${c.on}. “${c.hello}”`; };
  li.append(b); $("cast").append(li);
});
if (document.fonts) document.fonts.load("15px Atkinson").then(() => plot.draw());     // the chart can be drawn before its lettering arrives
fetch("/api/demos").then(r => r.json()).then(d => { demos = d.demos; $("world").hidden = !d.public_data; choose(demos.find(x => "#" + x.key === location.hash) || demos[0]); $("run").disabled = false; })
  .catch(() => status("The examples did not load. Refresh the page to try again.", true));
