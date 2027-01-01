// The referees. Each question gets the animal that suits it, standing on its
// line. All are original, drawn here in code, facing left with their feet at
// (72, 185). They share one rig, so every mood works for every animal:
// w-upper breathes, w-head turns, w-wing lifts, w-crest shows alarm.
"use strict";
const CAST = (() => {            // the brushes stay in here
const OUTLINE = "#17202b";
const at = (x, y) => `style="transform-origin:${x}px ${y}px"`;
const eye = (x, y, r = 6.8, lid = "#b9c8d3") => `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff" stroke="${OUTLINE}" stroke-width="1.5"/>
  <g class="w-pupil"><circle cx="${x - 1}" cy="${y}" r="${r * .55}" fill="${OUTLINE}"/><circle cx="${x - 2.3}" cy="${y - 1.5}" r="${r * .2}" fill="#fff"/></g>
  <path class="w-lid" ${at(x, y - r)} d="M${x - r - .4} ${y} a${r + .4} ${r + .4} 0 0 1 ${2 * r + .8} 0z" fill="${lid}"/>`;
const brow = (x, y, c, w = 12) => `<path class="w-brow" ${at(x, y)} d="M${x - w / 2} ${y + .5} L${x + w / 2} ${y - .5}" stroke="${c}" stroke-width="2.8" stroke-linecap="round" fill="none"/>`;
const pencil = (x, y) => `<g transform="translate(${x - 12} ${y - 42})"><g class="w-pencil"><path d="M6 24 L24 60" stroke="#c9252d" stroke-width="6.500"/><path d="M24 60 l4.500 9 l-10 -6z" fill="#f0d3a4"/><path d="M28.500 69 l-3.600 -2.200 l2.400 -1.400z" fill="#c9252d"/><path d="M6 24 l-2 -4" stroke="#8d969e" stroke-width="6.500"/></g></g>`;
const whistle = (x, y, w = 26) => `<path d="M${x - w / 2} ${y - 12} Q${x} ${y + 6} ${x + w / 2} ${y - 12}" fill="none" stroke="${OUTLINE}" stroke-width="2"/>
  <g class="w-swing" ${at(x, y - 3)}><g transform="translate(${x - 50} ${y - 99})"><path d="M45 97 h10 a6.500 6.500 0 1 1 -6.500 6.500 v-2 h-3.500z" fill="#e7b22f" stroke="${OUTLINE}" stroke-width="1.6"/><circle cx="55" cy="103.500" r="2" fill="${OUTLINE}"/></g></g>`;
const blush = (x, y) => `<ellipse cx="${x}" cy="${y}" rx="4.800" ry="3" fill="#f3a9a0" opacity=".75"/>`;
const line = (d, c, w) => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const shape = (d, c) => `<path d="${d}" fill="${c}"/>`;

const penguin = look => {
  const dark = "#2c3a49", beak = look === "gentoo" ? "#e8862f" : "#3b3436", feet = look === "gentoo" ? "#eda63a" : "#e79a86";
  return `<g class="w-legs"><g class="w-toes">${shape("M48 185 C48 176 66 174 68 183 L68 186 L48 186Z", feet)}${shape("M76 185 C76 176 96 174 97 183 L97 186 L76 186Z", feet)}</g></g>
  <g class="w-upper">${shape("M104 160 L122 177 L98 173Z", dark)}
    <path d="M40 134 C38 96 58 84 76 84 C100 84 114 108 112 140 C110 166 96 180 74 180 C52 180 41 164 40 134Z" fill="${dark}"/>
    <path d="M42 136 C40 108 54 94 68 96 C84 100 90 120 88 142 C86 164 78 176 66 176 C50 174 43 158 42 136Z" fill="#fbfdfe"/>
    <g class="w-wing" ${at(92, 106)}>${shape("M86 102 C100 104 112 124 112 152 C110 158 104 156 102 150 C96 134 86 122 84 110Z", "#3f5266")}</g>
    ${whistle(62, 106, 34)}
    <g class="w-head" ${at(70, 92)}>
      <g class="w-crest" ${at(80, 46)}>${line("M76 47 C82 40 88 40 92 43 M79 49 C86 45 92 47 95 51", dark, 4)}</g>
      <path d="M42 70 C42 50 56 42 70 43 C88 44 96 58 94 74 C92 92 78 98 66 97 C50 96 42 86 42 70Z" fill="${dark}"/>
      ${look === "chinstrap" ? shape("M42 72 C42 62 50 58 60 60 C74 62 80 72 78 82 C74 92 64 96 58 95 C48 92 42 84 42 72Z", "#fbfdfe") + line("M45 84 C56 92 70 90 80 76", dark, 2.6) : shape("M44 84 C52 80 64 82 74 92 C68 97 62 98 58 96 C50 94 46 90 44 84Z", "#fbfdfe")}
      ${look === "gentoo" ? shape("M52 58 C58 46 72 44 84 52 C76 52 68 54 62 62Z", "#fbfdfe") : ""}
      ${pencil(28, 78)}
      <path class="w-jaw" ${at(46, 77)} d="M46 76 L27 79 L47 83Z" fill="${look === "gentoo" ? "#c96d20" : "#5b5153"}"/><path d="M47 68 C38 69 30 73 22 78 L48 78Z" fill="${beak}"/>
      ${look === "adelie" ? `<circle cx="59" cy="68" r="10" fill="#fff"/>` : ""}${blush(64, 80)}${eye(59, 68, 6.8, look === "chinstrap" ? "#d5dde3" : "#54687c")}${brow(59, 56, look === "gentoo" ? dark : "#dfe8ee")}
    </g></g>`;
};

return {
  heron: { name: "Wade", animal: "heron", on: "rivers, weather and anything nobody else claims", fluff: "#56728a", hello: "Rivers and weather? Mine.", poke: ["One leg. It's a heron thing.", "Don't look at me. Look at the dots."], art: () => `  <g class="w-legs" fill="none" stroke="#c9822b" stroke-linecap="round" stroke-linejoin="round">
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
` },
  penguin: { name: "Pip", animal: "penguin", on: "birds, animals and the wild", fluff: "#2c3a49", hello: "Birds? I know some birds.", poke: ["I did not come from Antarctica to be poked.", "I huddle with the evidence."], art: penguin, looks: { gentoo: /gentoo/i, chinstrap: /chinstrap/i } },
  mouse: { name: "Moss", animal: "mouse", on: "labs and experiments", fluff: "#b39c8b", hello: "A lab question. I have views.", poke: ["Once per mouse, please.", "Count me once. Just once."], art: () => `
    <path d="M104 166 C132 170 142 150 130 138 C122 130 114 140 122 146" fill="none" stroke="#d8a79c" stroke-width="4.600" stroke-linecap="round"/>
    <g class="w-legs"><g class="w-toes">${shape("M44 186 C42 177 62 175 72 180 L72 186Z", "#d8a79c")}${shape("M76 186 C76 176 96 175 102 181 L102 186Z", "#d8a79c")}</g></g>
    <g class="w-upper"><path d="M46 150 C46 122 60 106 78 106 C100 108 112 130 110 154 C108 174 96 181 78 181 C58 181 47 172 46 150Z" fill="#a98f7e"/>
      <path d="M49 152 C49 130 58 118 68 118 C82 122 88 140 84 160 C80 174 72 179 64 178 C54 174 49 166 49 152Z" fill="#efe2d6"/>
      <g class="w-wing" ${at(86, 124)}>${line("M88 126 C92 140 82 148 70 146", "#a98f7e", 9)}${line("M70 146 l-6 -3 M70 146 l-7 1 M70 146 l-5 4", "#d8a79c", 3)}</g>${whistle(62, 124, 30)}
      <g class="w-head" ${at(70, 110)}><g class="w-crest" ${at(80, 78)}><circle cx="92" cy="60" r="20" fill="#a98f7e"/><circle cx="92" cy="61" r="13" fill="#e7b9ae"/></g><circle cx="60" cy="56" r="18" fill="#a98f7e"/><circle cx="59" cy="57" r="11.500" fill="#e7b9ae"/>
        <path d="M18 98 C26 84 42 70 62 70 C84 70 94 84 92 98 C90 112 74 118 58 116 C42 115 26 108 18 98Z" fill="#a98f7e"/><path d="M19 99 C32 98 46 102 58 115 C42 115 27 108 19 99Z" fill="#efe2d6"/>
        ${pencil(26, 104)}<path class="w-jaw" ${at(42, 106)} d="M28 104 Q36 112 44 106" fill="none" stroke="${OUTLINE}" stroke-width="2" stroke-linecap="round"/>
        ${line("M34 100 L10 108 M34 97 L8 98 M35 94 L12 88", "#7a6658", 1.5)}<circle cx="18" cy="97" r="5.400" fill="#d9827a"/>${blush(62, 102)}${eye(52, 88, 6.8, "#c5ad9c")}${brow(53, 76, "#6d5a4d")}</g></g>` },
  owl: { name: "Olive", animal: "owl", on: "schools and universities", fluff: "#9a7b56", hello: "School matters. Sit up straight.", poke: ["Whom. Not who.", "I marked your p-value. See me."], art: () => `
    <g class="w-legs"><g class="w-toes">${line("M58 176 V183 M58 184 L46 186 M58 184 L58 187 M58 184 L68 186 M90 176 V183 M90 184 L79 186 M90 184 L90 187 M90 184 L101 186", "#d99a3a", 4)}</g></g>
    <g class="w-upper"><path d="M34 126 C34 90 52 74 74 74 C98 74 115 92 114 128 C113 162 98 180 74 180 C50 180 35 162 34 126Z" fill="#8a6a47"/>
      <path d="M46 134 C46 112 58 102 74 102 C90 102 101 114 101 134 C100 160 90 174 74 174 C57 174 47 160 46 134Z" fill="#ecdcc0"/>
      ${line("M58 132 l5 5 l5 -5 M74 132 l5 5 l5 -5 M66 146 l5 5 l5 -5 M82 146 l4 4 l4 -4 M58 158 l5 5 l5 -5 M74 158 l5 5 l5 -5", "#a98a63", 2.6)}
      ${shape("M36 116 C26 132 28 156 42 170 C46 152 46 132 42 112Z", "#6f5337")}
      <g class="w-wing" ${at(108, 114)}>${shape("M112 114 C122 132 120 158 104 170 C101 152 102 130 106 110Z", "#6f5337")}</g>${whistle(74, 112, 34)}
      <g class="w-head" ${at(74, 98)}><g class="w-crest" ${at(74, 56)}>${shape("M40 62 L34 34 L60 50Z", "#6f5337")}${shape("M108 62 L115 34 L89 50Z", "#6f5337")}</g>
        <path d="M34 74 C34 54 52 44 74 44 C97 44 114 54 114 74 C114 94 96 104 74 104 C52 104 34 94 34 74Z" fill="#8a6a47"/><circle cx="56" cy="74" r="20" fill="#ecdcc0"/><circle cx="92" cy="74" r="20" fill="#ecdcc0"/>
        ${pencil(70, 92)}<path class="w-jaw" ${at(74, 88)} d="M69 87 L74 98 L79 87Z" fill="#b87a24"/><path d="M66 80 Q74 74 82 80 L74 93Z" fill="#eda63a"/>
        ${eye(56, 73, 10.5, "#b08f68")}${eye(92, 73, 10.5, "#b08f68")}<g fill="none" stroke="${OUTLINE}" stroke-width="2.600"><circle cx="56" cy="73" r="14.500"/><circle cx="92" cy="73" r="14.500"/><path d="M70.500 71 Q74 68 77.500 71"/></g>${brow(56, 52, "#4d3822", 18)}${brow(92, 52, "#4d3822", 18)}</g></g>` },
  tortoise: { name: "Tilda", animal: "tortoise", on: "age, long lives and history", flat: true, fluff: "#7c8f4e", hello: "Long lives? I'm a hundred and four.", poke: ["No rush, dear.", "I've seen trends come and go."], art: () => `
    <g class="w-legs"><g class="w-toes">${shape("M44 160 h20 v22 q0 4 -4 4 h-14 q-4 0 -4 -4z", "#a3ae6a")}${shape("M96 160 h20 v22 q0 4 -4 4 h-14 q-4 0 -4 -4z", "#a3ae6a")}${shape("M124 166 L142 174 L122 176Z", "#a3ae6a")}</g></g>
    <g class="w-upper" ${at(80, 170)}><g class="w-wing" ${at(80, 168)}><path d="M34 166 C32 124 54 104 82 104 C112 104 132 126 130 166 C104 174 60 174 34 166Z" fill="#6f8043"/><path d="M62 112 L84 106 L104 112 L108 134 L84 144 L58 134Z M58 134 L40 140 L36 162 L62 168 L84 144Z M108 134 L124 140 L128 162 L104 168 L84 144Z" fill="#94a55c" stroke="#56642f" stroke-width="3" stroke-linejoin="round"/><path d="M32 164 C60 174 106 174 132 164" fill="none" stroke="#56642f" stroke-width="5" stroke-linecap="round"/></g>
      <g class="w-head" ${at(42, 150)}><path d="M46 156 C28 156 30 132 30 122" fill="none" stroke="#a3ae6a" stroke-width="19" stroke-linecap="round"/>${line("M26 142 q5 4 11 2 M27 149 q6 4 12 1", "#7f8a4c", 2)}${whistle(33, 148, 20)}
        <path d="M6 106 C6 90 20 82 34 84 C50 86 54 100 50 112 C46 122 32 124 20 121 C10 118 6 114 6 106Z" fill="#a3ae6a"/>${pencil(12, 112)}
        <path class="w-jaw" ${at(28, 112)} d="M8 111 Q18 118 28 112" fill="none" stroke="${OUTLINE}" stroke-width="2.200" stroke-linecap="round"/><circle cx="10" cy="102" r="1.300" fill="${OUTLINE}"/>${blush(38, 110)}${eye(29, 98, 7, "#bcc687")}
        <g fill="none" stroke="${OUTLINE}" stroke-width="2.200"><circle cx="29" cy="98" r="10.500"/><path d="M39.500 97 L50 94"/></g><g class="w-crest" ${at(36, 86)}>${line("M30 84 q3 -8 9 -8 M36 84 q4 -6 10 -4", "#7f8a4c", 3)}</g>${brow(29, 82, "#5d682f")}</g></g>` },
  octopus: { name: "Otto", animal: "octopus", on: "the internet and machines", flat: true, fluff: "#c07a63", hello: "Online things? I have eight tabs open.", poke: ["Mind the arms.", "I can doubt eight things at once."], art: () => `
    <g class="w-legs"><g class="w-toes">${line("M50 148 C38 170 30 180 14 178 C8 177 8 170 14 170", "#a9624c", 12)}${line("M102 148 C112 170 120 182 136 178 C142 176 141 169 135 170", "#a9624c", 12)}${line("M60 150 C56 172 48 182 36 181", "#c67f68", 12)}${line("M92 150 C96 172 104 182 116 181", "#c67f68", 12)}${line("M70 152 C70 170 66 180 58 181 M82 152 C82 170 88 180 95 181", "#c67f68", 12)}</g></g>
    <g class="w-upper" ${at(76, 160)}>
      <g class="w-wing" ${at(104, 146)}>${line("M102 146 C124 146 132 126 124 114 C119 107 111 113 116 119", "#c67f68", 11)}<g fill="#f0c9b8"><circle cx="118" cy="144" r="2.200"/><circle cx="125" cy="136" r="2.200"/><circle cx="127" cy="126" r="2.200"/></g></g>
      <g class="w-head" ${at(76, 152)}><path d="M40 112 C36 78 54 58 78 58 C104 58 120 80 114 112 C111 130 110 140 104 152 C92 162 62 162 50 152 C44 140 42 130 40 112Z" fill="#c67f68"/><g fill="#a9624c"><circle cx="96" cy="76" r="5"/><circle cx="106" cy="92" r="3.500"/><circle cx="82" cy="68" r="3"/></g>
        <g class="w-crest" ${at(70, 62)}></g>${pencil(56, 130)}<path class="w-jaw" ${at(70, 128)} d="M58 128 Q69 138 80 128" fill="none" stroke="${OUTLINE}" stroke-width="2.400" stroke-linecap="round"/>${blush(46, 124)}${blush(93, 124)}${eye(56, 110, 8.5, "#dca18d")}${eye(83, 110, 8.5, "#dca18d")}${brow(56, 95, "#7d4332")}${brow(83, 95, "#7d4332")}</g>${whistle(74, 156, 40)}</g>` },
  snail: { name: "Sheila", animal: "snail", on: "homes and prices", flat: true, fluff: "#c8a05c", hello: "House prices? I never moved out.", poke: ["Shoes off, please.", "Location, location, location."], art: () => `
    <g class="w-legs"><g class="w-toes"><path d="M18 186 C16 172 30 166 44 168 L108 168 C126 168 136 178 146 185 Q146 187 142 187 L22 187 Q18 187 18 186Z" fill="#d9c3a0"/></g></g>
    <g class="w-upper" ${at(84, 176)}><g class="w-wing" ${at(90, 172)}><circle cx="90" cy="136" r="41" fill="#b9854a"/><path d="M87 128 a7 7 0 1 1 11 5 a14 14 0 1 1 -20 -18 a24 24 0 0 1 38 16 a27 27 0 0 1 -7 20" fill="none" stroke="#7d5427" stroke-width="5" stroke-linecap="round"/><path d="M78 177 v-17 a10 10 0 0 1 20 0 v17z" fill="#7d5427"/><circle cx="94" cy="168" r="1.800" fill="#e7b22f"/><path d="M108 104 v-15 h11 v24z" fill="#8f5f33"/></g>
      <g class="w-head" ${at(38, 172)}><path d="M42 178 C26 172 26 146 28 132" fill="none" stroke="#d9c3a0" stroke-width="22" stroke-linecap="round"/>${whistle(30, 156, 24)}
        <g class="w-crest" ${at(28, 122)}>${line("M22 124 L14 100 M34 122 L40 98", "#d9c3a0", 5)}</g>${pencil(18, 138)}<path class="w-jaw" ${at(30, 138)} d="M18 137 Q25 144 33 138" fill="none" stroke="${OUTLINE}" stroke-width="2.200" stroke-linecap="round"/>${blush(34, 132)}${eye(14, 96, 7.5, "#e8d8bd")}${eye(41, 94, 7.5, "#e8d8bd")}${brow(14, 83, "#8c7350")}${brow(41, 81, "#8c7350")}</g></g>` },
  bee: { name: "Bea", animal: "bee", on: "work, money and food", fluff: "#e7b22f", hello: "Work and money. I'm always busy.", poke: ["Bzz. In a meeting.", "Waggle dance says no."], art: () => `
    <g class="w-legs"><g class="w-toes">${line("M62 160 L58 184 L50 185 M80 164 L82 184 L74 185 M94 158 L102 183 L94 185", OUTLINE, 3.600)}</g></g>
    <g class="w-upper"><g class="w-wing" ${at(88, 104)}><path d="M86 104 C82 70 100 52 114 60 C126 68 114 92 90 106Z" fill="#dcebf3" stroke="#9db6c4" stroke-width="2"/><path d="M92 108 C106 84 130 80 136 92 C140 104 118 112 94 112Z" fill="#dcebf3" stroke="#9db6c4" stroke-width="2"/></g>
      <path d="M118 148 L134 156 L116 160Z" fill="${OUTLINE}"/><path d="M46 132 C46 110 64 100 86 104 C110 108 126 130 122 148 C118 164 98 172 78 168 C58 164 46 152 46 132Z" fill="#e7b22f"/><path d="M76 103 C70 124 70 148 76 167 L88 169 C82 148 82 124 90 105Z M102 110 C98 128 97 150 100 166 L111 161 C108 146 109 130 114 118Z" fill="${OUTLINE}"/>${whistle(56, 142, 22)}
      <g class="w-head" ${at(54, 124)}><g class="w-crest" ${at(50, 84)}>${line("M44 84 C40 70 32 64 24 66 M56 82 C56 68 52 60 44 56", OUTLINE, 3)}<circle cx="23" cy="66" r="4" fill="${OUTLINE}"/><circle cx="43" cy="55" r="4" fill="${OUTLINE}"/></g>
        <circle cx="48" cy="104" r="24" fill="#e7b22f"/>${pencil(32, 116)}<path class="w-jaw" ${at(44, 115)} d="M30 114 Q38 123 47 115" fill="none" stroke="${OUTLINE}" stroke-width="2.300" stroke-linecap="round"/>${blush(58, 112)}${eye(44, 100, 8.5, "#f2cf73")}${brow(44, 86, "#7a5a10")}</g></g>` },
  hare: { name: "Hattie", animal: "hare", on: "bodies, sport and growing up", fluff: "#c9ab86", hello: "Bodies and sport. Keep up.", poke: ["I stretch before I doubt.", "Yes, I know about the tortoise."], art: () => `
    <g class="w-legs"><g class="w-toes">${shape("M36 186 C36 176 62 174 76 180 L78 186Z", "#e6d3b8")}${shape("M78 186 C78 176 100 176 108 182 L108 186Z", "#b89468")}</g></g>
    <g class="w-upper"><circle cx="112" cy="162" r="9.500" fill="#f5ecdf"/><path d="M50 148 C50 122 62 108 78 108 C100 110 114 134 110 158 C108 176 94 182 78 182 C60 182 50 170 50 148Z" fill="#c4a077"/><path d="M52 150 C52 130 60 120 70 120 C82 124 86 142 82 162 C78 174 72 180 66 178 C56 174 52 164 52 150Z" fill="#f5ecdf"/>
      <g class="w-wing" ${at(88, 126)}>${line("M90 128 C94 142 84 150 70 146", "#b89468", 9.5)}</g>${whistle(64, 124, 28)}
      <g class="w-head" ${at(70, 110)}><g class="w-crest" ${at(72, 72)}><path d="M70 74 C60 44 62 14 72 8 C84 12 86 46 82 74Z" fill="#c4a077"/><path d="M73 68 C68 46 69 24 73 18 C79 24 80 48 78 68Z" fill="#e9bfae"/><path d="M84 76 C86 46 96 22 108 20 C116 30 106 60 94 80Z" fill="#b89468"/></g>
        <path d="M30 92 C34 76 50 66 68 68 C88 70 96 84 92 98 C88 112 70 118 54 115 C38 112 30 102 30 92Z" fill="#c4a077"/><path d="M30 94 C40 92 54 100 58 115 C42 114 31 106 30 94Z" fill="#f5ecdf"/><path d="M50 70 C62 62 82 64 92 74 L91 81 C80 72 64 70 50 78Z" fill="#c9252d"/>${shape("M90 74 L106 68 L102 80 L110 88 L92 82Z", "#c9252d")}
        ${pencil(34, 104)}<path class="w-jaw" ${at(46, 105)} d="M33 104 Q40 112 48 106" fill="none" stroke="${OUTLINE}" stroke-width="2.200" stroke-linecap="round"/><path d="M36 107 l6 1.500 l-.6 5 l-5.600 -1.500z" fill="#fff" stroke="#c9b9a4" stroke-width=".8"/><ellipse cx="32" cy="93" rx="5" ry="4" fill="#d9827a"/>${blush(68, 102)}${eye(58, 90, 7, "#d9bd98")}</g></g>` },
  fox: { name: "Fern", animal: "fox", on: "people and cities", fluff: "#d2733a", hello: "People and cities. I hear things.", poke: ["I was never here.", "Ask who's missing from the table."], art: () => `
    <path d="M100 176 C136 182 150 150 136 120 C134 138 118 140 104 154Z" fill="#d2733a"/><path d="M136 120 C146 134 144 146 138 154 C132 146 130 138 136 120Z" fill="#fbf3ea"/>
    <g class="w-legs"><g class="w-toes">${shape("M50 186 C50 177 70 176 72 183 L72 186Z", "#4a3328")}${shape("M76 186 C76 177 100 176 104 183 L104 186Z", "#4a3328")}</g></g>
    <g class="w-upper"><path d="M50 182 C46 142 56 108 76 104 C102 106 114 146 108 182Z" fill="#d2733a"/><path d="M54 178 C50 146 56 122 68 114 C80 124 82 152 76 180Z" fill="#fbf3ea"/>
      <g class="w-wing" ${at(84, 126)}>${line("M86 128 C92 146 84 164 78 178", "#bb602c", 11)}</g>${whistle(66, 124, 28)}
      <g class="w-head" ${at(72, 110)}><g class="w-crest" ${at(76, 72)}><path d="M56 76 L54 40 L80 64Z" fill="#d2733a"/><path d="M60 68 L59 51 L72 63Z" fill="#4a3328"/><path d="M84 66 L106 44 L102 80Z" fill="#bb602c"/></g>
        <path d="M14 104 C30 96 40 66 72 64 C98 66 106 86 98 102 C88 118 62 118 46 112 C34 110 22 110 14 104Z" fill="#d2733a"/><path d="M15 105 C34 100 48 100 60 108 C70 114 84 112 96 104 C84 120 60 118 46 112 C34 110 22 110 15 105Z" fill="#fbf3ea"/>
        ${pencil(26, 110)}<path class="w-jaw" ${at(44, 109)} d="M24 107 Q36 114 46 109" fill="none" stroke="${OUTLINE}" stroke-width="2.200" stroke-linecap="round"/><ellipse cx="15" cy="102" rx="5" ry="4.200" fill="${OUTLINE}"/>${blush(70, 102)}${eye(58, 88, 7, "#e59b6c")}${brow(59, 75, "#7b3a16")}</g></g>` },
  parrot: { name: "Percy", animal: "parrot", on: "music, film and language", fluff: "#3f9a78", hello: "Culture! I repeat: culture!", poke: ["I only repeat what replicates.", "Who's a pretty average?"], art: () => `
    ${shape("M92 150 L128 188 L112 190 L82 166Z", "#2b7057")}${shape("M98 150 L134 178 L128 188 L88 162Z", "#d9a13b")}
    <g class="w-legs"><g class="w-toes">${line("M62 172 V183 M62 184 L50 186 M62 184 L72 186 M82 172 V183 M82 184 L71 186 M82 184 L93 186", "#8a8f94", 4)}</g></g>
    <g class="w-upper"><path d="M42 126 C40 96 56 80 76 82 C100 84 112 110 108 138 C104 164 90 176 72 176 C52 176 43 154 42 126Z" fill="#3f9a78"/><path d="M44 130 C43 108 52 98 62 100 C76 106 80 126 76 148 C72 164 66 172 60 170 C50 164 45 148 44 130Z" fill="#f0c95a"/>
      <g class="w-wing" ${at(86, 104)}><path d="M80 100 C102 102 116 126 112 160 C96 158 82 140 78 116Z" fill="#2b7057"/>${line("M92 126 C98 136 104 144 109 150 M88 112 C98 120 106 130 110 138", "#57b894", 3)}</g>${whistle(60, 108, 32)}
      <g class="w-head" ${at(70, 92)}><g class="w-crest" ${at(78, 46)}>${shape("M66 48 C66 30 76 20 88 20 C82 30 82 38 84 46Z", "#d9a13b")}${shape("M78 48 C82 32 94 26 104 30 C96 36 94 42 92 52Z", "#c9593f")}</g>
        <path d="M44 70 C44 50 58 42 72 43 C90 44 98 58 94 76 C91 92 78 98 66 97 C52 96 44 86 44 70Z" fill="#3f9a78"/><path d="M46 64 C52 56 66 56 70 68 C72 80 64 88 54 86 C47 82 44 72 46 64Z" fill="#fbf7ee"/>${pencil(36, 84)}
        <path class="w-jaw" ${at(48, 84)} d="M48 82 C42 84 38 88 40 94 C46 94 52 90 53 84Z" fill="#4a4f55"/><path d="M52 62 C36 62 26 74 30 92 C36 84 44 82 52 82Z" fill="#6a7077"/>${blush(66, 84)}${eye(60, 70, 6.8, "#dcd6c6")}${brow(60, 57, "#1f5642")}</g></g>` },
};
})();
const suits = (who, text) => { const l = (CAST[who] || CAST.heron).looks; return l ? Object.keys(l).find(k => l[k].test(text)) || "adelie" : ""; };
const portrait = (who, look) => `<svg class="wade-bird" viewBox="0 0 150 190" width="150" height="190" aria-hidden="true">${CAST[who].art(look || "adelie")}</svg>`;
