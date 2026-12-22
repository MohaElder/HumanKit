// Mouth order shared with lipkit.py: open, round, spread, seal, bite, tongue tip.
const zero = [0, 0, 0, 0, 0, 0];
const poses = {
  _: zero,
  PP: [0, 0, 0, 1, 0, 0],
  FF: [0.13, 0, 0.04, 0, 0.9, 0],
  TH: [0.18, 0, 0.08, 0, 0, 0.85],
  DD: [0.17, 0.01, 0.1, 0, 0, 0.65],
  KK: [0.25, 0.04, 0.08, 0, 0, 0.15],
  CH: [0.13, 0.4, 0.04, 0, 0, 0.18],
  SS: [0.11, 0, 0.33, 0, 0, 0.18],
  RR: [0.2, 0.4, 0.02, 0, 0, 0.14],
  AA: [0.78, 0.03, 0.07, 0, 0, 0],
  EH: [0.42, 0.01, 0.44, 0, 0, 0],
  IY: [0.23, 0.01, 0.52, 0, 0, 0],
  AO: [0.5, 0.65, 0.01, 0, 0, 0],
  UW: [0.18, 0.87, 0, 0, 0, 0],
  AH: [0.39, 0.09, 0.1, 0, 0, 0],
};
const classes = {
  PP: "P B M",
  FF: "F V",
  TH: "TH DH",
  DD: "T D L N",
  KK: "K G NG HH",
  CH: "CH JH SH ZH",
  SS: "S Z",
  RR: "R ER",
  AA: "AA AE",
  EH: "EH",
  IY: "IY IH Y",
  AO: "AO",
  UW: "UW UH W",
  AH: "AH",
  "AA IY": "AY",
  "EH IY": "EY",
  "AA UW": "AW",
  "AO UW": "OW",
  "AO IY": "OY",
};
const lookup = new Map(Object.entries(classes).flatMap(([v, s]) => s.split(" ").map((k) => [k, v])));
const ease = (x) => {
  x = Math.min(1, Math.max(0, x));
  return x * x * (3 - 2 * x);
};
export async function dictionary() {
  const file = new URL("./english.bin", import.meta.url);
  try {
    const response = await fetch(file);
    if (!response.ok) return {};
    return await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).json();
  } catch {
    return {};
  }
}
function fallback(word) {
  const parts =
    word
      .replace(/ph/g, "f")
      .replace(/qu/g, "kw")
      .replace(/([a-z])\1/g, (a, b) => ("eo".includes(b) ? a : b))
      .replace(/([^aeiou])e$/, "$1")
      .match(/th|sh|ch|ee|oo|ow|ou|[a-z]/g) || [];
  const phones = {
    a: "AE",
    e: "EH",
    i: "IH",
    o: "AO",
    u: "AH",
    c: "K",
    x: "S",
    q: "K",
    j: "JH",
    oo: "UW",
    ee: "IY",
    ow: "OW",
    ou: "AW",
    h: "HH",
  };
  return parts.map((k) => phones[k] || k.toUpperCase()).join(" ");
}
export function phrase(text, lexicon = {}, rate = 1) {
  let duration = 0,
    cursor = 0,
    base = 0,
    when = 0,
    scale = 1;
  const words = [],
    keys = [];
  function push(code, len, stress = 1) {
    const span = len / Math.max(0.45, rate);
    const shape = poses[code].slice();
    shape[0] *= stress;
    keys.push({ time: duration + span / 2, shape });
    duration += span;
  }
  push("_", 0.055);
  for (const m of text.matchAll(/[a-z]+(?:['’][a-z]+)*|[.,!?:;]+/gi)) {
    const word = m[0].toLowerCase().replaceAll("’", "'");
    if (!/^[a-z]/.test(word)) {
      push("_", 0.205);
      continue;
    }
    words.push({ index: m.index, start: duration });
    const phones = Object.hasOwn(lexicon, word) ? lexicon[word] : fallback(word);
    for (const token of phones.split(" ")) {
      const phone = token.replace(/[012]/, "");
      const codes = (lookup.get(phone) || "AH").split(" ");
      const vowel = /[012]$/.test(token) || /^(AH|AA|AE|IY|EH|IH|AO|UW|UH|OW|ER|AY|AW|EY|OY)$/.test(phone);
      const span = vowel ? (token.endsWith("1") ? 0.125 : 0.094) : /[MFPVBS]/.test(phone[0]) ? 0.072 : 0.056;
      for (const code of codes) push(code, span / codes.length, token.endsWith("0") ? 0.7 : 1);
    }
  }
  push("_", 0.09);
  return {
    duration,
    words,
    boundary(index, seconds) {
      const w = words.find((s) => s.index === index);
      if (!w || w.start < base || seconds < when) return;
      if (seconds > when + 0.09 && w.start > base + 0.08)
        scale = 0.4 * scale + 0.6 * Math.min(1.7, Math.max(0.55, (w.start - base) / (seconds - when)));
      base = w.start;
      when = seconds;
      cursor = 0;
    },
    at(seconds) {
      const t = base + (seconds - when) * scale + 0.02;
      if (t > duration || seconds < 0) return zero;
      while (cursor > 0 && keys[cursor].time > t) cursor--;
      while (cursor + 1 < keys.length && keys[cursor + 1].time < t) cursor++;
      const a = keys[cursor],
        b = keys[cursor + 1];
      if (!b) return zero;
      const f = ease((t - a.time) / (b.time - a.time));
      return a.shape.map((v, i) => v + (b.shape[i] - v) * f);
    },
  };
}
export function sampleTrack(track, seconds) {
  const x = seconds * 50;
  if (x < 0 || x >= track.length) return zero;
  const i = Math.floor(x),
    f = x - i;
  return zero.map((_, k) => ((track[i]?.[k] || 0) * (1 - f) + (track[i + 1]?.[k] || 0) * f) / 100);
}
