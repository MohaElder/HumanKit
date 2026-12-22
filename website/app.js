const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const cast = {
  elias: ["Elias", "Retired pilot · 176 cm", "swept gray hair and a rust T-shirt"],
  maya: ["Maya", "Botanist · 169 cm", "short curls and a forest green T-shirt"],
  kai: ["Kai", "Chef · 182 cm", "short black hair and a slate blue T-shirt"],
};
let selected = "elias",
  yaw = 10;
const portrait = $("#portrait"),
  art = $(".art"),
  readout = $(".rotation");
const count = 80;
const wrap = (n) => ((Math.round(n) % count) + count) % count;
const snap = [0, 10, 20];
let move = null,
  animation = 0,
  serial = 0,
  settle = 0;
const ring = new Map();
function file(n) {
  return "media/" + selected + "/" + String(wrap(n)).padStart(3, "0") + ".webp";
}
function load(n) {
  const url = file(n);
  if (ring.has(url)) return ring.get(url);
  const im = new Image();
  im.decoding = "async";
  im.src = url;
  ring.set(url, im);
  if (ring.size > 24) ring.delete(ring.keys().next().value);
  return im;
}
function warm(dir) {
  if (navigator.connection?.saveData) return;
  for (let i = 1; i < 5; i++) load(yaw + i * dir);
  load(yaw - dir);
}
function press(button) {
  for (const b of button.parentElement.querySelectorAll("button"))
    b.setAttribute("aria-pressed", String(b === button));
}
function paint(n, still = false) {
  yaw = wrap(n);
  const degrees = yaw * 4.5;
  const [name, job, look] = cast[selected];
  const id = ++serial;
  let next = load(yaw);
  const label = { 0: "Front", 45: "Three-quarter", 90: "Profile", 180: "Rear" }[degrees] || degrees + "°";
  if (still && snap.includes(yaw)) {
    next = new Image();
    next.src = "media/" + selected + "-" + degrees + ".webp";
  }
  const present = () => {
    if (id !== serial) return;
    portrait.src = next.src;
    portrait.alt = label + " Cycles portrait of " + name + " with " + look;
  };
  if (next.complete && next.naturalWidth) present();
  else
    next
      .decode()
      .then(present)
      .catch(() => {
        if (id === serial && next.naturalWidth) present();
      });
  $(".id strong").textContent = name;
  $(".id span").textContent = job;
  art.setAttribute("aria-valuenow", degrees);
  art.setAttribute("aria-valuetext", name + ", " + degrees + " degrees");
  readout.textContent = degrees + "°";
  for (const b of $$("[data-angle]"))
    b.setAttribute("aria-pressed", String(Number(b.dataset.angle) === degrees));
}
function stop() {
  cancelAnimationFrame(animation);
  clearTimeout(settle);
  art.classList.remove("turning");
}
function land() {
  paint(yaw, true);
  settle = setTimeout(() => art.classList.remove("turning"), 540);
}
function turn(to) {
  stop();
  const start = yaw;
  const delta = wrap(to - start + 40) - 40;
  if (!delta || matchMedia("(prefers-reduced-motion:reduce)").matches) {
    paint(to, true);
    return;
  }
  const t = performance.now();
  const ms = 160 + Math.abs(delta) * 11;
  art.classList.add("turning");
  function run(now) {
    const a = Math.min(1, Math.max(0, (now - t) / ms));
    const n = wrap(start + delta * a * a * (3 - 2 * a));
    if (n !== yaw) {
      paint(n);
      warm(Math.sign(delta));
    }
    if (a < 1) animation = requestAnimationFrame(run);
    else land();
  }
  animation = requestAnimationFrame(run);
}
for (const button of $$("[data-actor]"))
  button.onclick = () => {
    stop();
    selected = button.dataset.actor;
    press(button);
    paint(yaw, true);
  };
for (const button of $$("[data-angle]")) button.onclick = () => turn(Number(button.dataset.angle) / 4.5);
art.addEventListener("pointerenter", () => warm(1));
art.onpointerdown = (e) => {
  if (e.button !== 0 || !e.isPrimary) return;
  stop();
  move = { x: e.clientX, first: yaw, id: e.pointerId };
  art.setPointerCapture(e.pointerId);
  art.classList.add("turning");
  warm(-1);
};
art.onpointermove = (e) => {
  if (!move || move.id !== e.pointerId) return;
  const n = wrap(move.first + (move.x - e.clientX) / Math.max(4, art.clientWidth / 62));
  if (n !== yaw) {
    const dir = wrap(n - yaw) < 40 ? 1 : -1;
    paint(n);
    warm(dir);
  }
};
art.onlostpointercapture = (e) => {
  if (move?.id === e.pointerId) {
    move = null;
    land();
  }
};
art.onkeydown = (e) => {
  const step = e.shiftKey ? 10 : 1;
  const dest = {
    ArrowLeft: yaw + step,
    ArrowRight: yaw - step,
    ArrowUp: yaw + step,
    ArrowDown: yaw - step,
    Home: 0,
    End: 79,
  }[e.key];
  if (dest === undefined) return;
  e.preventDefault();
  stop();
  art.classList.add("turning");
  paint(dest);
  warm(e.key === "ArrowLeft" ? 1 : -1);
  settle = setTimeout(land, 140);
};
const stages = [
  [["sheet"], "Generated body reference", ["Full-length front, side and back reference for body fitting"]],
  [["front", "side", "back"], "Fitted body · Cycles", ["Front view", "Side view", "Back view"]],
  [
    ["0", "45", "90"],
    "Finished portraits · Cycles",
    ["Front portrait", "Three-quarter portrait", "Profile portrait"],
  ],
];
for (const b of $$("[data-step]"))
  b.onclick = () => {
    press(b);
    const [keys, caption, alts] = stages[b.dataset.step];
    $(".sheet").replaceChildren(
      ...keys.map((key, i) => {
        const im = new Image();
        im.alt = alts[i] + " of Maya";
        im.src = "media/maya-" + key + ".webp";
        return im;
      }),
    );
    $("figcaption").textContent = "Maya · " + caption;
  };
const menu = $("#menu"),
  links = $("#links");
function toggle(open) {
  links.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
}
menu.onclick = () => toggle(!links.classList.contains("open"));
document.addEventListener("click", (e) => {
  if (!menu.contains(e.target)) toggle(false);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && links.classList.contains("open")) {
    toggle(false);
    menu.focus();
  }
});
const dialog = $("dialog"),
  video = $("video");
const captions = new Blob(
  [
    "WEBVTT\n\n00:00:00.740 --> 00:00:01.940\nMaya: I'm Maya.\n\n00:00:03.000 --> 00:00:05.000\n[Electronic music builds]\n",
  ],
  { type: "text/vtt" },
);
const track = document.createElement("track");
track.kind = "captions";
track.label = "English";
track.srclang = "en";
track.src = URL.createObjectURL(captions);
video.append(track);
$("#watch").onclick = (e) => {
  if (!dialog.showModal) return;
  e.preventDefault();
  dialog.showModal();
  video.currentTime = 0;
  video.play().catch(() => {});
};
$("#close").onclick = () => dialog.close();
dialog.addEventListener("click", (e) => {
  if (e.target === dialog) dialog.close();
});
dialog.addEventListener("close", () => video.pause());
$("#copy").onclick = async () => {
  const text = $("#brief").innerText;
  try {
    await navigator.clipboard.writeText(text);
    $("#notice").textContent = "Copied";
  } catch {
    const range = document.createRange();
    range.selectNodeContents($("#brief"));
    const s = getSelection();
    s.removeAllRanges();
    s.addRange(range);
    $("#notice").textContent = "Use Copy to save the selection.";
  }
};
