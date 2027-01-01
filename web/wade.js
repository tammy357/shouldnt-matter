// Whoever is standing on the line. How steady they look is how steady the
// conclusion is. They never decide anything: each mood is set by a result that
// code has already computed. The animals themselves are in cast.js.
"use strict";
class Wade {
  constructor(stage) {
    this.stage = stage; this.calm = CALM; this.pokes = 0; this.at = null;
    this.e = document.createElement("div"); this.e.className = "wade"; this.e.dataset.mood = "idle";
    this.e.innerHTML = `<div class="wade-stunt"><button type="button" class="wade-poke"></button></div><p class="wade-says" aria-hidden="true"></p>`;
    stage.append(this.e);
    this.stunt = this.e.querySelector(".wade-stunt"); this.bubble = this.e.querySelector(".wade-says"); this.button = this.e.querySelector(".wade-poke");
    this.dress("heron", "");
    this.e.querySelector(".wade-poke").onclick = () => this.poke();
    addEventListener("pointermove", ev => this.look(ev.clientX, ev.clientY), { passive: true });
  }

  dress(who, look) {
    this.who = who; this.look_ = look; this.cast = CAST[who]; this.name = this.cast.name; this.e.style.setProperty("--alarm", who === "heron" ? 1 : .3); this.e.style.setProperty("--lift", /tortoise|snail/.test(who) ? .16 : 1);     // shells stay on
    this.button.innerHTML = portrait(who, look); this.button.setAttribute("aria-label", `${this.name} the ${this.cast.animal}. Press to poke.`);
    this.pupils = this.e.querySelectorAll(".w-pupil"); this.toes = this.e.querySelector(".w-toes"); if (this.at) this.perch(this.at);
    if (this.onDress) this.onDress();
  }

  // A new question, and maybe a new animal: one hops off, the next hops on.
  async become(who, text = "") {
    if (!CAST[who]) who = "heron";
    const look = suits(who, text); if (who === this.who && look === this.look_) return;
    const turn = this.turn = (this.turn || 0) + 1, fresh = who !== this.who;
    if (this.calm || this.e.hidden || !this.at) return this.dress(who, look);
    await this.stunt.animate([{ transform: "none" }, { transform: "translateY(-16px) scale(1.04,.96)", offset: .35 }, { transform: "translateY(24px) scale(.1)" }], { duration: 300, easing: "ease-in" }).finished.catch(() => 0);
    if (turn !== this.turn) return;
    this.dress(who, look);
    await this.stunt.animate([{ transform: "translateY(24px) scale(.1)" }, { transform: "translateY(-26px) scale(1.05)", offset: .6 }, { transform: "none" }], { duration: 420, easing: "ease-out" }).finished.catch(() => 0);
    if (fresh && turn === this.turn && !this.bubble.classList.contains("on")) this.say(this.cast.hello, 2600);
  }

  // Called on every redraw with the point he is standing on, in page pixels.
  perch(p) {
    if (!p) { this.e.hidden = true; return; }
    this.e.hidden = false; this.at = p;
    const flat = this.cast.flat, lean = flat ? Math.max(-32, Math.min(32, p.angle)) : Math.max(-16, Math.min(16, p.angle * 0.35));
    this.e.style.transform = `translate(${p.x}px,${p.y}px)`;
    this.e.style.setProperty("--lean", lean + "deg");
    this.toes.style.transform = flat ? "" : `rotate(${Math.max(-40, Math.min(40, p.angle)) - lean}deg)`;
    this.e.classList.toggle("flip-says", p.x > this.stage.clientWidth - 190);
  }

  look(x, y) {
    const r = this.e.getBoundingClientRect(), dx = x - r.left, dy = y - (r.top - 90), d = Math.hypot(dx, dy) || 1;
    this.pupils.forEach(q => { q.style.transform = `translate(${(dx / d * 2.4).toFixed(2)}px,${(dy / d * 2.2).toFixed(2)}px)`; });
  }

  mood(name, line, ms) { this.e.dataset.mood = name; if (line !== undefined) this.say(line, ms); }
  strain(k) { this.e.style.setProperty("--strain", k.toFixed(3)); }        // 0 steady, 1 about to go

  talking(on) { this.e.classList.toggle("talking", on); }

  say(text, ms = 3200) {
    clearTimeout(this.hush); this.bubble.textContent = text || ""; this.bubble.classList.toggle("on", !!text);
    if (text && ms) this.hush = setTimeout(() => this.bubble.classList.remove("on"), ms);
  }

  poke() {
    const lines = [this.cast.poke[0], "I only believe the arithmetic.", this.cast.poke[1], "Poking me is not evidence."];
    this.say(lines[this.pokes++ % lines.length]);
    if (!this.calm) this.stunt.animate([{ transform: "none" }, { transform: "translateY(-12px) rotate(-5deg)" }, { transform: "none" }, { transform: "translateY(-4px) rotate(3deg)" }, { transform: "none" }], { duration: 520, easing: "ease-out" });
  }

  async fall(floor) {      // tip, slide off, land, look embarrassed
    this.mood("fall", "Whoa!", 1500);
    if (this.calm) return;
    const drop = Math.max(0, floor - this.at.y), s = this.at.x > this.stage.clientWidth - 170 ? -1 : 1, x = 26 * s;   // never off the page
    for (let i = 0; i < 7; i++) {
      const f = document.createElement("i"); f.className = "feather"; f.style.background = this.cast.fluff; this.e.append(f);
      f.animate([{ transform: "translate(0,-80px) rotate(0)", opacity: 1 }, { transform: `translate(${(i - 3) * 22}px,${-130 + (i % 3) * 18}px) rotate(${i * 70}deg)`, opacity: 1, offset: .35 },
        { transform: `translate(${(i - 3) * 34}px,${drop}px) rotate(${i * 190}deg)`, opacity: 0 }], { duration: 1900 + i * 90, easing: "ease-out" }).onfinish = () => f.remove();
    }
    const a = this.stunt.animate([
      { transform: "rotate(0)", easing: "ease-in" }, { transform: `rotate(${-14 * s}deg)`, offset: .12, easing: "ease-in-out" }, { transform: `rotate(${20 * s}deg)`, offset: .28, easing: "ease-in" },
      { transform: `translate(${x}px,${drop}px) rotate(${96 * s}deg)`, offset: .62, easing: "ease-out" }, { transform: `translate(${x}px,${drop - 9}px) rotate(${90 * s}deg)`, offset: .72, easing: "ease-in" },
      { transform: `translate(${x}px,${drop}px) rotate(${94 * s}deg)`, offset: .8 }, { transform: `translate(${x}px,${drop}px) rotate(${94 * s}deg)` }], { duration: 1500, fill: "forwards" });
    await a.finished.catch(() => 0);
  }

  async climb() {          // back on his feet, then a hop up to the line
    const now = this.stunt.getAnimations(); if (!now.length || this.calm) return;
    const from = getComputedStyle(this.stunt).transform; now.forEach(a => a.cancel());
    await this.stunt.animate([{ transform: from }, { transform: "translate(8px,-34px) rotate(-6deg)", offset: .65 }, { transform: "none" }], { duration: 620, easing: "ease-in-out" }).finished.catch(() => 0);
  }
}
