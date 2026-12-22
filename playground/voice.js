import { dictionary, sampleTrack, phrase } from "./lipkit.js";
let lexicon = {};
dictionary().then((words) => {
  lexicon = words;
});
// Speech stays with the browser's device voices. Text and visemes work without a voice.
const synth = window.speechSynthesis;
const host = document.querySelector(".caption");
const speak = document.querySelector("#speak");
const icon = speak.querySelector("svg"),
  wave = icon.innerHTML;
const fallback = host.querySelector("small");
const now = () => performance.now() / 1000;
const voices = () => synth?.getVoices().filter((v) => v.localService && /^en[-_]/i.test(v.lang)) || [];
voices();
let active = null;
export function stop() {
  if (!active) return;
  active.clip?.pause();
  active = null;
  synth?.cancel();
  host.hidden = true;
  speak.querySelector("span").textContent = "Speak";
  icon.innerHTML = wave;
}
export function say(who, text, index) {
  stop();
  const item = {
    who,
    text,
    start: now(),
    until: 0,
    audio: false,
    pending: false,
    plan: phrase(text, lexicon, who.rate),
  };
  active = item;
  document.querySelector("#line").textContent = text;
  document.querySelector("#speaker").textContent = who.name;
  host.hidden = false;
  fallback.hidden = true;
  icon.innerHTML = '<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/>';
  speak.querySelector("span").textContent = "Stop";
  function silent() {
    if (item !== active) return;
    item.audio = item.pending = false;
    item.start = now();
    item.until = item.start + Math.max(2.6, item.plan.duration + 0.4);
    fallback.hidden = false;
  }
  if (index >= 0) {
    const src = who.path + "/line" + index;
    const clip = (item.clip = new Audio(src + ".mp3"));
    item.pending = true;
    fetch(src + ".json")
      .then((r) => r.json())
      .then((x) => (item.curve = x))
      .catch(() => {});
    clip.onplaying = () => {
      item.pending = false;
      item.start = now();
    };
    clip.onended = () => {
      item.done = true;
      item.until = now() + 0.48;
    };
    clip.play().catch(() => {
      if (active === item) say(who, text, -1);
    });
    return;
  }
  if (!synth || !window.SpeechSynthesisUtterance) return silent();
  function begin() {
    if (item !== active || !item.pending) return;
    const english = voices();
    if (!english.length) return silent();
    const u = (item.voice = new SpeechSynthesisUtterance(text));
    u.voice = english.find((v) => who.voice.test(v.name)) || english[who.index % english.length];
    u.lang = u.voice.lang;
    u.rate = who.rate;
    u.pitch = who.pitch;
    u.onstart = () => {
      if (item !== active || !item.pending) return;
      item.pending = false;
      item.audio = true;
      item.start = now();
    };
    u.onboundary = (e) => {
      if (item === active && item.audio && e.name === "word") {
        item.plan.boundary(e.charIndex, now() - item.start);
      }
    };
    u.onend = () => {
      if (item === active && item.audio) {
        item.until = now() + 0.52;
        item.audio = false;
        item.done = true;
      }
    };
    u.onerror = () => {
      if (item === active && !item.done) silent();
    };
    try {
      synth.speak(u);
    } catch {
      silent();
    }
  }
  item.pending = true;
  if (!voices().length) setTimeout(begin, 220);
  else begin();
  setTimeout(() => {
    if (item === active && item.pending) {
      synth.cancel();
      silent();
    }
  }, 2700);
}
export function speaking() {
  return active?.who;
}
export function animateVoice(who, vec, dt) {
  const a = active,
    t = now();
  let frame = [0, 0, 0, 0, 0, 0];
  if (a && a.who === who) {
    if ((a.until && t > a.until) || t - a.start > Math.max(15, a.text.length * 0.3)) stop();
    else if (!a.done && !a.pending) {
      if (a.clip && a.curve) frame = sampleTrack(a.curve, a.clip.currentTime + 0.026);
      else frame = a.plan.at(t - a.start);
    }
  }
  const alpha = 1 - Math.exp(-42 * dt);
  const [open, round, spread, seal, bite, tip] = frame;
  vec.x += (open - vec.x) * alpha;
  vec.y += (round - vec.y) * alpha;
  vec.z += (spread - vec.z) * alpha;
  // Do not interpolate a short plosive back into a half-open vowel.
  vec.seal = seal;
  vec.bite = bite;
  vec.tip = tip;
}
