// Talking to whoever is on the line. The browser speaks to Gemini Live itself,
// with a token that lasts a few minutes and has the instructions locked inside.
// The voice can start a test, lock in a guess or skip ahead. It cannot decide
// anything: it only hears results that code has already worked out, through tell().
"use strict";
const talk = { ws: null, ready: false, ctx: null, mic: null, sounds: new Set(), at: 0, you: "", they: "", turn: 0 };
const box = $("talk"), caps = { you: $("talkYou"), they: $("talkThey") };
const b64 = buf => { const u = new Uint8Array(buf); let s = ""; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); };
const send = m => { if (talk.ws && talk.ws.readyState === 1 && talk.ready) talk.ws.send(JSON.stringify(m)); };
const talkSays = t => { $("talkState").textContent = t; };

tell = text => {
  let first = ""; if (talk.ready && talk.name !== wade.name) { talk.name = wade.name; first = `${wade.name} the ${wade.cast.animal} has hopped onto the line to take this question. From now on you are ${wade.name}. `; }
  send({ realtimeInput: { text: "[page] " + first + text } });
};          // app.js calls this with computed results only

function scene() {
  const s = [`On screen now: ${$("about").textContent} The sentence being questioned: "${sentence}".`];
  if (busy) s.push("The page is testing it at this moment."); else if (!$("answer").hidden) s.push(`It has been tested. What the page concluded: ${$("answer").querySelector(".truer").textContent}`); else s.push("It has not been tested yet.");
  return s.join(" ");
}

// ---- sound out
function hushNow() { talk.sounds.forEach(s => { s.onended = null; try { s.stop(); } catch (e) { /* not started */ } }); talk.sounds.clear(); talk.at = 0; wade.talking(false); }
function playBack(data) {
  const raw = atob(data), n = raw.length >> 1; if (!n || !talk.ctx) return;
  const buf = talk.ctx.createBuffer(1, n, 24000), ch = buf.getChannelData(0);
  for (let i = 0; i < n; i++) { const v = raw.charCodeAt(2 * i) | raw.charCodeAt(2 * i + 1) << 8; ch[i] = (v > 32767 ? v - 65536 : v) / 32768; }
  const s = talk.ctx.createBufferSource(); s.buffer = buf; s.connect(talk.ctx.destination);
  talk.at = Math.max(talk.at, talk.ctx.currentTime + .06); s.start(talk.at); talk.at += buf.duration; talk.sounds.add(s); wade.talking(true);
  s.onended = () => { talk.sounds.delete(s); if (!talk.sounds.size) wade.talking(false); };
}

// ---- sound in: whatever rate the microphone runs at, sent as 16 kHz
async function listen() {
  const media = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  talk.mic = media;
  const code = "registerProcessor('ear',class extends AudioWorkletProcessor{process(i){if(i[0][0])this.port.postMessage(i[0][0].slice());return true}})";
  const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" })); await talk.ctx.audioWorklet.addModule(url); URL.revokeObjectURL(url);
  const ear = new AudioWorkletNode(talk.ctx, "ear", { numberOfOutputs: 0 }), rate = talk.ctx.sampleRate, step = rate / 16000; let held = [], n = 0, at = 0;
  ear.port.onmessage = e => {
    if (!talk.mic) return; held.push(e.data); n += e.data.length; if (n < rate / 12) return;
    const all = new Float32Array(n); let o = 0; held.forEach(h => { all.set(h, o); o += h.length; });
    const out = []; let loud = 0;
    for (; at + step <= n; at += step) { let sum = 0, c = 0; for (let j = Math.floor(at); j < at + step && j < n; j++) { sum += all[j]; c++; } const v = Math.max(-1, Math.min(1, sum / c)); loud += v * v; out.push(Math.round(v * 32767)); }
    const rest = Math.floor(at); held = rest < n ? [all.slice(rest)] : []; n = n - rest; at -= rest;
    $("ear").style.setProperty("--loud", Math.min(1, Math.sqrt(loud / (out.length || 1)) * 7).toFixed(2));
    send({ realtimeInput: { audio: { data: b64(new Int16Array(out).buffer), mimeType: "audio/pcm;rate=16000" } } });
  };
  talk.ctx.createMediaStreamSource(media).connect(ear);
}

// ---- the conversation
const DO = {
  test_claim({ claim, about }) {
    const s = String(claim || "").trim().slice(0, 300);
    if (busy) return "The page is still testing the last sentence. Ask them to wait a moment.";
    if (s.length < 8) return "That was not a whole sentence. Ask for one.";
    if (about === "the_world" && !$("world").hidden) { $("worldText").value = s; setTimeout(() => $("world").requestSubmit(), 0); return "The page is looking for public data on this. It can take half a minute. Say so briefly. The result will come later from the page."; }
    if (!src) return "There is no data on screen for that.";
    if (s === sentence) setTimeout(() => $("run").click(), 0);
    else { if ($("ask").hidden) { setSentence(s); setTimeout(run, 0); } else { $("askText").value = s; setTimeout(() => $("ask").requestSubmit(), 0); } }
    return "The page is testing it now. Say so briefly. The result will come later from the page.";
  },
  lock_guess({ number }) { const b = $("guess"), n = Math.round(+number); if (!b.lock || !(n > 0)) return "There is no guess to make right now."; b.lock(n); return `Their guess of ${n} is locked in. The answer will come from the page.`; },
  skip_ahead() { const b = $("guess"); if (b.lock) { b.lock(null); return "No guess. The page is moving on."; } if (!$("skip").hidden) { $("skip").click(); return "Skipping to the answer."; } return "There is nothing to skip right now."; },
};
function hearing(m) {
  if (m.toolCall) send({ toolResponse: { functionResponses: (m.toolCall.functionCalls || []).map(f => ({ id: f.id, name: f.name, response: { result: DO[f.name] ? DO[f.name](f.args || {}) : "The page cannot do that." } })) } });
  if (m.goAway) talkSays("The line is about to close.");
  const c = m.serverContent; if (!c) return;
  if (c.interrupted) { hushNow(); talk.they = ""; }
  if (c.inputTranscription && c.inputTranscription.text) { if (talk.turn !== 1) { talk.you = ""; talk.turn = 1; } talk.you += c.inputTranscription.text; if (!/^\s*\[page\]/.test(talk.you)) caps.you.textContent = "You: " + talk.you.trim(); }
  if (c.outputTranscription && c.outputTranscription.text) { if (talk.turn !== 2) { talk.they = ""; talk.turn = 2; } talk.they += c.outputTranscription.text; caps.they.textContent = `${talk.name}: ${talk.they.trim()}`; }
  ((c.modelTurn && c.modelTurn.parts) || []).forEach(p => { if (p.inlineData) playBack(p.inlineData.data); });
  if (c.turnComplete) talk.turn = 0;
}
function connect(line) {             // resolves once Gemini says the line is open
  return new Promise((ok, no) => {
    const ws = new WebSocket(`wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.${line.version}.GenerativeService.BidiGenerateContentConstrained?access_token=${encodeURIComponent(line.token)}`);
    const late = setTimeout(() => { no(new Error("no answer")); ws.close(); }, 9000); talk.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ setup: { model: "models/" + line.model, generationConfig: { responseModalities: ["AUDIO"] }, inputAudioTranscription: {}, outputAudioTranscription: {} } }));
    ws.onmessage = async e => { const m = JSON.parse(typeof e.data === "string" ? e.data : await e.data.text()); if (m.setupComplete) { clearTimeout(late); talk.ready = true; ok(); } else hearing(m); };
    ws.onclose = e => { clearTimeout(late); console.info("live line closed", e.code, e.reason); if (talk.ws !== ws) return; if (talk.ready) hangUp("The line closed."); else no(new Error(e.reason || "closed")); };
  });
}
function hangUp(why) {
  const ws = talk.ws; talk.ws = null; talk.ready = false; clearTimeout(talk.timer); hushNow(); if (ws) ws.close();
  if (talk.mic) talk.mic.getTracks().forEach(t => t.stop()); talk.mic = null; if (talk.ctx) talk.ctx.close().catch(() => 0); talk.ctx = null;
  $("ear").classList.remove("on"); $("talkBtn").setAttribute("aria-expanded", "false"); nameThem();
  if (why) { talkSays(why); $("talkForm").hidden = true; } else box.hidden = true;
}
async function pickUp() {
  const call = talk.call = (talk.call || 0) + 1, gone = () => call !== talk.call || box.hidden;
  talk.name = wade.name; talk.ctx = new (window.AudioContext || window.webkitAudioContext)(); talk.ctx.resume();
  box.hidden = false; $("talkForm").hidden = true; $("dictate").hidden = true; caps.you.textContent = caps.they.textContent = ""; $("talkBtn").setAttribute("aria-expanded", "true"); $("talkLabel").textContent = "Hang up";
  talkSays(`Calling ${talk.name}. Your browser may ask to use the microphone.`);
  let heard = true; try { await listen(); } catch (e) { heard = false; } if (gone()) return;
  let why = "";
  for (let attempt = 0; attempt < 3; attempt++) {
    let line; try { line = await post("/api/voice", { who: wade.who, attempt }); } catch (e) { why = why || e.message; if (attempt) break; if (/all the calls/.test(e.message)) break; continue; }
    if (gone()) return;
    try { await connect(line); } catch (e) { talk.ws = null; continue; }
    if (gone()) return;
    $("ear").classList.toggle("on", heard); $("talkForm").hidden = false;
    talkSays(heard ? `${talk.name} is listening. Say a conclusion, or ask what happened.` : `No microphone here, so type to ${talk.name}. You will hear the answers.`);
    talk.timer = setTimeout(() => hangUp("Time is up on this call. Call again any time."), line.minutes * 60000);
    tell(scene() + " Greet them in one short sentence, and ask what they have concluded lately or whether to test this one."); return;
  }
  talk.ws = null; hangUp(`${why || "Google's live line did not answer."} You can still say or type a conclusion here, and the page will test it.`); byHand();
}
// No live line: the browser takes dictation, and the page does the rest.
function byHand() {
  $("dictate").hidden = false; const Rec = window.SpeechRecognition || window.webkitSpeechRecognition; $("say").hidden = !Rec; $("handWorld").hidden = $("world").hidden;
  $("say").onclick = () => { const r = new Rec(); r.lang = navigator.language || "en-GB"; $("say").textContent = "Listening..."; r.onresult = e => { $("handText").value = e.results[0][0].transcript; }; r.onend = () => { $("say").textContent = "Say it"; }; r.start(); };
  const go = about => { const s = DO.test_claim({ claim: $("handText").value, about }); talkSays(/^The page is (testing|looking)/.test(s) ? "On it." : "Write a whole sentence, and wait for the last test to finish."); };
  $("handHere").onclick = () => go("this_data"); $("handWorld").onclick = () => go("the_world");
}
$("talkBtn").onclick = () => { if (talk.ws || (talk.ctx && !box.hidden)) { talk.call++; hangUp(); } else pickUp(); };
$("talkForm").onsubmit = e => { e.preventDefault(); const t = $("talkText").value.trim().slice(0, 500); if (!t) return; $("talkText").value = ""; hushNow(); caps.you.textContent = "You: " + t; talk.turn = 0; send({ realtimeInput: { text: t.replace(/^\[page\]/i, "") } }); };
addEventListener("pagehide", () => { if (talk.ws) hangUp(); });
// Nobody is listening in a tab that is out of sight, and calls are rationed.
let away = 0;
document.addEventListener("visibilitychange", () => { clearTimeout(away); if (document.hidden) away = setTimeout(() => { if (talk.ws) hangUp("Hung up, because you were away from this tab. Call again any time."); }, 20000); });
