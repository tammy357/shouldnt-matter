// Wade, a heron. He stands on whatever line the data draws, so how steady he
// looks is how steady the conclusion is. He never decides anything: each mood
// is set by a result that code has already computed.
"use strict";
const WADE_SVG = `
<svg class="wade-bird" viewBox="0 0 150 190" width="150" height="190" aria-hidden="true">
  <g class="w-legs" fill="none" stroke="#c9822b" stroke-linecap="round" stroke-linejoin="round">
    <g class="w-up"><path d="M88 128 L101 146 L84 157" stroke-width="4"/><path d="M84 157 l-9 1 M84 157 l-7 6 M84 157 l-1 8" stroke-width="3"/></g>
    <g class="w-down"><path class="w-shin" d="M72 128 L74 154 L72 184" stroke-width="4.6"/><circle cx="74" cy="154" r="3.4" fill="#c9822b" stroke="none"/>
      <g class="w-toes"><path d="M72 184 L55 185 M72 184 L61 181 M72 184 L87 185" stroke-width="3.6"/></g></g>
  </g>
  <g class="w-upper">
    <path d="M118 118 C132 124 143 134 148 146 C134 145 120 142 106 134Z" fill="#3d566b"/>
    <path d="M42 98 C42 76 70 70 96 84 C118 96 130 114 138 134 C114 132 98 140 76 136 C54 132 42 118 42 98Z" fill="#7d98ae"/>
    <path d="M46 108 C50 126 64 134 82 136 C66 128 58 118 56 102Z" fill="#dfe8ee"/>
    <path class="w-neck" d="M58 108 C36 98 32 82 46 70 C58 60 60 50 53 40" fill="none" stroke="#dfe8ee" stroke-width="16" stroke-linecap="round"/>
    <path d="M40 94 C36 86 37 80 43 74 M49 99 l-3 -5 M46 74 l4 -4 M54 64 l2 -4" fill="none" stroke="#3d566b" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M50 104 C44 112 44 120 47 128 M57 108 C52 116 52 122 54 129 M64 110 C60 116 60 122 61 128" fill="none" stroke="#f3f7f9" stroke-width="3.4" stroke-linecap="round"/>
    <g class="w-wing">
      <path d="M62 92 C86 80 110 98 130 130 C106 130 80 128 68 114 C60 105 58 97 62 92Z" fill="#56728a"/>
      <path d="M78 110 C90 118 104 122 118 124 M76 101 C90 108 104 113 116 116" fill="none" stroke="#3d566b" stroke-width="2.4" stroke-linecap="round"/>
    </g>
    <g class="w-whistle"><path d="M40 84 C44 98 54 102 62 92" fill="none" stroke="#17202b" stroke-width="2"/>
      <g class="w-swing"><path d="M45 97 h10 a6.500 6.500 0 1 1 -6.500 6.500 v-2 h-3.500z" fill="#e7b22f" stroke="#17202b" stroke-width="1.6"/><circle cx="55" cy="103.500" r="2" fill="#17202b"/></g></g>
    <g class="w-head">
      <g class="w-crest" fill="none" stroke="#17202b" stroke-linecap="round"><path d="M56 28 C70 22 84 26 96 36" stroke-width="4.4"/><path d="M58 32 C70 30 80 35 88 45" stroke-width="3.2"/></g>
      <path d="M34 36 C34 22 46 17 56 22 C66 27 66 42 58 48 C48 53 35 48 34 36Z" fill="#f3f7f9"/>
      <path d="M38 27 C46 18 60 19 64 32 C56 27 46 26 38 27Z" fill="#17202b"/>
      <g class="w-pencil"><path d="M6 24 L24 60" stroke="#c9252d" stroke-width="6.500"/><path d="M24 60 l4.500 9 l-10 -6z" fill="#f0d3a4"/><path d="M28.500 69 l-3.600 -2.200 l2.400 -1.400z" fill="#c9252d"/><path d="M6 24 l-2 -4" stroke="#8d969e" stroke-width="6.500"/></g>
      <path class="w-jaw" d="M37 42 L8 45.500 L38 48Z" fill="#c9822b"/>
      <path d="M37 32 C24 35 12 39 1 44 L38 44Z" fill="#eda63a"/>
      <ellipse cx="53" cy="42" rx="4.500" ry="2.800" fill="#f3a9a0" opacity=".75"/>
      <circle cx="46" cy="34" r="6.800" fill="#fff" stroke="#17202b" stroke-width="1.500"/>
      <g class="w-pupil"><circle cx="45" cy="34" r="3.700" fill="#17202b"/><circle cx="43.700" cy="32.600" r="1.300" fill="#fff"/></g>
      <path class="w-lid" d="M38.800 34 a7.200 7.200 0 0 1 14.400 0z" fill="#b9c8d3"/>
      <path class="w-brow" d="M39 25.500 L51 24.500" stroke="#f3f7f9" stroke-width="2.600" stroke-linecap="round"/>
    </g>
  </g>
</svg>`;

class Wade {
  constructor(stage) {
    this.stage = stage; this.calm = CALM; this.pokes = 0; this.at = null;
    this.e = document.createElement("div"); this.e.className = "wade"; this.e.dataset.mood = "idle";
    this.e.innerHTML = `<div class="wade-stunt"><button type="button" class="wade-poke" aria-label="Wade the heron. Press to poke him.">${WADE_SVG}</button></div><p class="wade-says" aria-hidden="true"></p>`;
    stage.append(this.e);
    this.stunt = this.e.querySelector(".wade-stunt"); this.bubble = this.e.querySelector(".wade-says");
    this.pupil = this.e.querySelector(".w-pupil"); this.toes = this.e.querySelector(".w-toes");
    this.e.querySelector(".wade-poke").onclick = () => this.poke();
    addEventListener("pointermove", ev => this.look(ev.clientX, ev.clientY), { passive: true });
  }

  // Called on every redraw with the point he is standing on, in page pixels.
  perch(p) {
    if (!p) { this.e.hidden = true; return; }
    this.e.hidden = false; this.at = p;
    const lean = Math.max(-16, Math.min(16, p.angle * 0.35));
    this.e.style.transform = `translate(${p.x}px,${p.y}px)`;
    this.e.style.setProperty("--lean", lean + "deg");
    this.toes.style.transform = `rotate(${Math.max(-40, Math.min(40, p.angle)) - lean}deg)`;
    this.e.classList.toggle("flip-says", p.x > this.stage.clientWidth - 190);
  }

  look(x, y) {
    const r = this.e.getBoundingClientRect(), dx = x - r.left, dy = y - (r.top - 90), d = Math.hypot(dx, dy) || 1;
    this.pupil.style.transform = `translate(${(dx / d * 2.4).toFixed(2)}px,${(dy / d * 2.2).toFixed(2)}px)`;
  }

  mood(name, line, ms) { this.e.dataset.mood = name; if (line !== undefined) this.say(line, ms); }
  strain(k) { this.e.style.setProperty("--strain", k.toFixed(3)); }        // 0 steady, 1 about to go

  say(text, ms = 3200) {
    clearTimeout(this.hush); this.bubble.textContent = text || ""; this.bubble.classList.toggle("on", !!text);
    if (text && ms) this.hush = setTimeout(() => this.bubble.classList.remove("on"), ms);
  }

  poke() {
    const lines = ["Careful. I'm thinking.", "Yes, one leg. It's a heron thing.", "Don't look at me. Look at the dots.", "I only believe the arithmetic.", "Poking me is not evidence."];
    this.say(lines[this.pokes++ % lines.length]);
    if (!this.calm) this.stunt.animate([{ transform: "none" }, { transform: "translateY(-12px) rotate(-5deg)" }, { transform: "none" }, { transform: "translateY(-4px) rotate(3deg)" }, { transform: "none" }], { duration: 520, easing: "ease-out" });
  }

  async fall(floor) {      // tip, slide off, land, look embarrassed
    this.mood("fall", "Whoa!", 1500);
    if (this.calm) return;
    const drop = Math.max(0, floor - this.at.y), s = this.at.x > this.stage.clientWidth - 170 ? -1 : 1, x = 26 * s;   // never off the page
    for (let i = 0; i < 7; i++) {
      const f = document.createElement("i"); f.className = "feather"; this.e.append(f);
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
