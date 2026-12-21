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
  const item = { who, text, start: now(), until: 0, audio: false, pending: false, at: 0, when: 0 };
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
    item.until = item.start + Math.max(2.6, text.length * 0.075);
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
      item.start = item.when = now();
    };
    u.onboundary = (e) => {
      if (item === active && item.audio && e.name === "word") {
        item.at = e.charIndex;
        item.when = now();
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
  let open = 0,
    purse = 0,
    wide = 0;
  if (a && a.who === who) {
    if ((a.until && t > a.until) || t - a.start > Math.max(15, a.text.length * 0.22)) stop();
    else if (a.clip && a.curve && !a.done) {
      const frame = a.curve[Math.floor(a.clip.currentTime * 50)] || [0, 0, 0];
      open = frame[0] * 0.01;
      purse = frame[1] * 0.01;
      wide = frame[2] * 0.01;
    } else if (!a.pending && !a.done) {
      const age = t - a.start;
      const i = a.audio ? a.at + Math.floor((t - a.when) * 13) : Math.floor(age / 0.075);
      const c = a.text[i % a.text.length].toLowerCase();
      const osc = 0.52 + 0.48 * Math.sin(age * 28 - 1);
      open = /[mbp.,?! ]/.test(c) ? 0.02 : /[aeiouy]/.test(c) ? 0.39 + 0.46 * osc : 0.09 + 0.39 * osc;
      purse = /[ouwq]/.test(c) ? 0.67 : 0;
      wide = /[iey]/.test(c) ? 0.53 : 0.08;
    }
  }
  const k = 1 - Math.exp(-27 * dt);
  vec.x += (open - vec.x) * k;
  vec.y += (purse - vec.y) * k;
  vec.z += (wide - vec.z) * k;
}
window.addEventListener("pagehide", stop);
