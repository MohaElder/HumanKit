import * as T from "./three.module.min.js";
import { loadPerson } from "./actor.js";
import { advancePlan, plan, sample } from "./locomotion.js";
import { setupReferences } from "./reference.js";
import { animateVoice, say, speaking, stop } from "./voice.js";

const $ = (q) => document.querySelector(q);
const canvas = $("canvas"),
  hover = $("#hover"),
  form = $("form"),
  input = $("input");
const all = [...document.querySelectorAll("#cast button")];
const people = [
  {
    path: "pilot",
    name: "Elias",
    voice: /Daniel|Alex|Aaron|David/i,
    rate: 0.94,
    pitch: 0.89,
    lines: [
      "I'm Elias. I used to fly planes. Now I mostly walk.",
      "Let’s get a little closer. Can you see the grey in my hair?",
    ],
  },
  {
    path: "botanist",
    name: "Maya",
    voice: /Samantha|Ava|Zira|Serena/i,
    rate: 1,
    pitch: 1.04,
    lines: ["Hey, I'm Maya. Welcome to HumanKit.", "I work with plants. This room could use a few."],
  },
  {
    path: "chef",
    name: "Kai",
    voice: /Tom|Evan|Mark|Fred|Ryan/i,
    rate: 1.01,
    pitch: 0.97,
    lines: ["Hi, I'm Kai. Anyone else getting hungry?", "I think we’ve walked enough. How about lunch?"],
  },
];
const scene = new T.Scene(),
  camera = new T.PerspectiveCamera(29, 1, 0.008, 60);
const V = T.Vector3,
  pi = Math.PI;
const clamp = T.MathUtils.clamp,
  lerp = T.MathUtils.lerp;
const ease = (v) => v * v * (3 - 2 * v);
const angle = (to, from) => Math.atan2(Math.sin(to - from), Math.cos(to - from));
const target = new V(0, innerHeight < 590 ? 0.88 : 0.794, 0);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
let renderer,
  references,
  selected = -1,
  paused = reduced,
  previous = 0,
  ready = false,
  nextVoice = 1;
let yaw = 0,
  tilt = 0.085,
  radius = 4.75,
  goalY = yaw,
  goalT = tilt,
  goalR = radius,
  pan = 0;
function reframing() {
  const focus = selected >= 0;
  const height = innerHeight;
  const fov = height < 590 ? 0.64 : clamp(1 - 282 / height, 0.65, 0.79);
  const frame = focus ? 0.334 : 2.045;
  return Math.max(frame / fov, (focus ? 0.285 : 3.23) / camera.aspect) / 0.5173;
}
function size() {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2, Math.sqrt(2850000 / (innerWidth * innerHeight))));
  renderer.setSize(innerWidth, innerHeight, false);
  goalR = reframing();
  if (!ready) radius = goalR;
}
function studio() {
  const plane = new T.Mesh(
    new T.PlaneGeometry(60, 60),
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      vertexShader:
        "varying vec2 xy; void main(){xy=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
      fragmentShader: `varying vec2 xy;
      void main(){
        vec2 w=xy*2.;
        vec2 g=abs(fract(w+.5)-.5);
        vec2 line=g/max(fwidth(w),vec2(.0005));
        float grid=1.-smoothstep(.02,1.1,min(line.x,line.y));
        float d=length(xy);
        float fade=1.-smoothstep(1.1,5.8,d);
        float dotInk=(1.-smoothstep(.002,.012,length(g)))*.075;
        gl_FragColor=vec4(.38,.46,.55,(.049+.056*grid+dotInk)*fade);
      }`,
    }),
  );
  plane.rotation.x = -pi * 0.5;
  plane.renderOrder = -2;
  scene.add(plane);
}
const expressionButton = $("#emotion");
const tray = $("#expressions");
const options = [...tray.querySelectorAll("button")];
const targets = () => (selected < 0 ? people : [people[selected]]);
function hideTray() {
  tray.hidden = true;
  expressionButton.setAttribute("aria-expanded", "false");
}
function syncTray() {
  const group = targets();
  const first = group[0].emotion;
  const mood = group.every((a) => a.emotion === first) ? first : null;
  const chosen = options.find((b) => b.dataset.mood === mood);
  const who = selected < 0 ? "everyone" : group[0].name;
  for (const b of options) b.setAttribute("aria-pressed", String(b === chosen));
  const state = chosen?.textContent.trim() || "Mixed";
  $("#emotion span").textContent = mood === null ? "Mixed" : mood ? state : "Emotion";
  $("#emotion svg").innerHTML = (chosen || options[1]).querySelector("svg").innerHTML;
  expressionButton.title = "Choose emotion for " + who;
  expressionButton.setAttribute("aria-label", expressionButton.title + ". " + state);
  expressionButton.classList.toggle("active", mood !== "");
  tray.setAttribute("aria-label", "Expression for " + who);
}
let noticeTimer;
function notify(message, delay = 0) {
  clearTimeout(noticeTimer);
  const el = $("#notice");
  el.hidden = !message;
  el.textContent = message;
  if (delay) noticeTimer = setTimeout(() => notify(""), delay);
}
function selectDetail() {
  const i = selected;
  const revision = ++detailRevision;
  notify("");
  if (i >= 0 && !people[i].obj.large) noticeTimer = setTimeout(() => notify("Loading portrait…"), 320);
  people.forEach(async (p, k) => {
    try {
      await p.obj.detail(k === i);
      if (k === i && revision === detailRevision) notify("");
    } catch {
      if (k === i && revision === detailRevision)
        notify("Using standard detail. Select again to retry.", 3500);
    } finally {
      if (k === selected) references.ready();
    }
  });
}
let detailRevision = 0;
function setupExpressions() {
  syncTray();
  expressionButton.onclick = () => {
    if (!tray.hidden) return hideTray();
    closeForm();
    syncTray();
    tray.hidden = false;
    expressionButton.setAttribute("aria-expanded", "true");
    if (expressionButton.matches(":focus-visible"))
      (tray.querySelector('[aria-pressed="true"]') || options[0]).focus();
  };
  for (const button of options)
    button.onclick = () => {
      const value = button.dataset.mood;
      for (const actor of targets()) {
        const previous = actor.emotion;
        actor.emotion = value;
        actor.obj.setEmotion(value).catch(() => {
          if (actor.emotion !== value) return;
          actor.emotion = previous;
          syncTray();
          notify("Expression unavailable. Try again.", 2500);
        });
      }
      syncTray();
      if (innerWidth < 740 || innerHeight < 540) {
        hideTray();
        expressionButton.focus({ preventScroll: true });
      }
    };
}
function closeForm() {
  form.hidden = true;
  $("#write").setAttribute("aria-expanded", "false");
}
function current() {
  return people[selected < 0 ? nextVoice : selected];
}
function focus(i) {
  if (i !== selected) stop();
  hover.hidden = true;
  selected = i;
  references.select(people[i]);
  syncTray();
  selectDetail();
  document.body.classList.toggle("portrait", i >= 0);
  pan = 0;
  goalY = 0;
  goalT = i < 0 ? 0.085 : 0;
  goalR = reframing();
  all.forEach((b) => b.setAttribute("aria-pressed", Number(b.dataset.id) === i));
  $("#name").textContent = current().name;
  if (i >= 0) {
    if (paused) goalY = people[i].yaw;
    people[i].focusHeading = goalY;
  }
}
function toggle() {
  paused = !paused;
  const label = paused ? "Resume walking" : "Pause walking";
  const b = $("#pause");
  b.title = label;
  b.setAttribute("aria-label", label);
  b.querySelector("svg").innerHTML = paused
    ? '<path fill="currentColor" d="m6 4 13 8L6 20z"/>'
    : '<path stroke-width="3.6" d="M8 5v14m8-14v14"/>';
}
function speak(text) {
  const actor = current();
  const index = text ? -1 : actor.turn++ % actor.lines.length;
  if (index >= 0) text = actor.lines[index];
  if (selected < 0) focus(actor.index);
  closeForm();
  hideTray();
  say(actor, text, index);
  nextVoice = (actor.index + 1) % 3;
}
function listen() {
  setupExpressions();
  $("#pause").onclick = toggle;
  if (paused) {
    paused = false;
    toggle();
  }
  $("#reset").onclick = () => {
    closeForm();
    focus(-1);
  };
  all.forEach((b) => (b.onclick = () => focus(+b.dataset.id)));
  $("#speak").onclick = () => {
    if (speaking()) stop();
    else speak();
  };
  $("#write").onclick = () => {
    hideTray();
    if (!form.hidden) return closeForm();
    stop();
    $("#name").textContent = current().name;
    form.hidden = false;
    $("#write").setAttribute("aria-expanded", "true");
    input.focus();
  };
  $(".close").onclick = closeForm;
  form.onsubmit = (e) => {
    e.preventDefault();
    if (input.value.trim()) speak(input.value.trim());
  };
  const expand = $("#expand");
  if (!document.fullscreenEnabled) expand.hidden = true;
  expand.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      expand.hidden = true;
    }
  };
  document.onfullscreenchange = () => {
    const on = !!document.fullscreenElement;
    const label = on ? "Exit fullscreen" : "Enter fullscreen";
    expand.setAttribute("aria-label", label);
    expand.title = label;
    expand
      .querySelector("path")
      .setAttribute("d", on ? "M9 4v5H4m11-5v5h5m0 6h-5v5m-6 0v-5H4" : "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5");
  };
  window.addEventListener("resize", size);
  window.addEventListener("keydown", (e) => {
    if (references.open) return;
    if (e.key === "Escape") {
      if (!tray.hidden) {
        hideTray();
        expressionButton.focus();
      } else if (!form.hidden) closeForm();
      else if (speaking()) stop();
      else focus(-1);
    }
    if (e.target === input || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest("button") && e.key === " ") return;
    if (e.key === " ") {
      toggle();
      e.preventDefault();
    }
    if (e.key === "ArrowLeft") goalY -= 0.16;
    if (e.key === "ArrowRight") goalY += 0.16;
    if (e.key === "ArrowUp") goalT = clamp(goalT + 0.1, -0.39, 1.13);
    if (e.key === "ArrowDown") goalT = clamp(goalT - 0.1, -0.39, 1.13);
    if (e.key === "+" || e.key === "=") zoom(-0.13);
    if (e.key === "-") zoom(0.13);
    if (["0", "1", "2", "3"].includes(e.key)) focus(+e.key - 1);
  });
}

// Hit-test projected body capsules instead of a static rest-pose triangle mesh.
function screen(p) {
  const v = p.clone().project(camera);
  return { x: ((1 + v.x) * innerWidth) / 2, y: ((1 - v.y) * innerHeight) / 2, z: v.z };
}
function pick(x, y) {
  let hit = null,
    nearest = Infinity;
  for (const a of people) {
    if (!a.obj.root.visible) continue;
    const p = a.obj.root.position,
      h = a.obj.h,
      top = screen(p.clone().add(new V(0, h, 0))),
      base = screen(p);
    const t = clamp((y - top.y) / (base.y - top.y), 0, 1);
    const width = clamp((t < 0.14 ? 0.09 : 0.16) * (base.y - top.y), 22, innerWidth * 0.49);
    const dx = x - lerp(top.x, base.x, t),
      dy = y - lerp(top.y, base.y, t);
    if (dx * dx + dy * dy < width * width && top.z < nearest) {
      hit = { a, top };
      nearest = top.z;
    }
  }
  return hit;
}
function zoom(z) {
  goalR = clamp(goalR * Math.exp(z), selected < 0 ? 1.08 : 0.44, Math.max(12, reframing() * 1.5));
}
let dragging = false;
function controls() {
  const pointers = new Map();
  let origin, pinch;
  const spread = () => {
    const [a, b] = [...pointers.values()];
    return Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
  };
  canvas.onpointerdown = (e) => {
    closeForm();
    hideTray();
    hover.hidden = true;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 1) {
      origin = [e.clientX, e.clientY];
      dragging = false;
    } else {
      pinch = spread();
      dragging = true;
    }
  };
  canvas.onpointermove = (e) => {
    const x = e.clientX,
      y = e.clientY,
      last = pointers.get(e.pointerId);
    if (!last) {
      const hit = selected < 0 && pick(x, y);
      canvas.style.cursor = hit ? "pointer" : "grab";
      hover.hidden = !hit;
      if (hit) {
        hover.style.left = hit.top.x + "px";
        hover.style.top = hit.top.y - 10 + "px";
        hover.textContent = hit.a.name;
      }
      return;
    }
    pointers.set(e.pointerId, { x, y });
    if (pointers.size > 1) {
      const d = spread();
      zoom(Math.log(pinch / d));
      pinch = d;
    } else if (dragging || Math.hypot(x - origin[0], y - origin[1]) > 4) {
      dragging = true;
      canvas.style.cursor = "grabbing";
      if (e.buttons === 2 || e.shiftKey)
        pan = clamp(pan + ((y - last.y) * radius * 0.52) / innerHeight, -1.55, 0.9);
      else {
        goalY -= (x - last.x) * 0.007;
        goalT = clamp(goalT + (y - last.y) * 0.005, -0.39, 1.13);
      }
    }
  };
  canvas.onpointerleave = () => (hover.hidden = true);
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onpointerup = (e) => {
    if (!dragging && pointers.has(e.pointerId) && e.button === 0) {
      const hit = pick(e.clientX, e.clientY);
      if (hit && selected < 0) focus(hit.a.index);
      else if (!hit && selected >= 0) focus(-1);
    }
    pointers.delete(e.pointerId);
    canvas.style.cursor = "grab";
  };
  canvas.onpointercancel = (e) => pointers.delete(e.pointerId);
  canvas.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      zoom(clamp(e.deltaY * (e.deltaMode ? 0.035 : e.ctrlKey ? 0.008 : 0.0018), -0.45, 0.45));
    },
    { passive: false },
  );
}
function setup(person, i, obj) {
  const z = [-0.36, 0.01, -0.58][i],
    x = (i - 1) * 1.04;
  Object.assign(person, {
    obj,
    index: i,
    emotion: "",
    turn: 0,
    firstFoot: i === 1 ? -1 : 1,
    yaw: (1 - i) * 0.21,
    talk: new V(),
    local: i * 2.21,
  });
  obj.root.position.set(x, 0, z);
  person.motion = sample(plan(obj.root.position, person.yaw, person.yaw, obj.h));
  scene.add(obj.root);
  // Independent forward, turn, return and rest beats, offset in time.
  person.route = [
    [x + (1 - i) * 0.09, 0.57 - (i % 2) * 0.07, 0.72, 1.26 + i * 0.47],
    [x + (i - 1) * 0.12, -0.83, 0.85, 0.08],
    [x, -0.46, 0.5, 1.8 + i * 0.59],
  ];
  person.stop = 0;
  person.wait = i * 0.28 + 0.35;
}
function advance(a, dt) {
  const p = a.obj.root.position;
  const inspecting = selected === a.index;
  a.local += dt;
  if (!a.plan) {
    const [x, z, speed, wait] = a.route[a.stop];
    const distance = Math.hypot(x - p.x, z - p.z);
    if (!inspecting) {
      if (a.wait > 0) {
        a.wait -= dt;
        return;
      }
      if (distance < 0.002) {
        a.stop = (a.stop + 1) % a.route.length;
        a.wait = wait;
        return;
      }
    }
    const heading = inspecting ? a.focusHeading : Math.atan2(x - p.x, z - p.z);
    const change = Math.abs(angle(heading, a.yaw));
    if (inspecting && change < 0.012) return;
    // Gentle steering can happen within walking steps. Larger changes
    // need a planted step turn before setting off in the new direction.
    const turn = inspecting || change > 0.38;
    a.plan = plan(p, a.yaw, heading, a.obj.h, turn ? 0 : distance, speed, a.firstFoot);
  }
  const m = a.plan;
  // On selection, finish the current footfall and close the trailing
  // foot before turning to the camera. Never reset an airborne foot.
  if (inspecting && !m.turning) m.n = Math.min(m.n, Math.floor(m.u) + 1);
  a.motion = advancePlan(m, dt);
  a.yaw = a.motion.yaw;
  p.set(a.motion.x, 0, a.motion.z);
  if (m.u >= m.n + 1) {
    a.firstFoot = m.n % 2 ? m.first : -m.first;
    a.plan = null;
  }
}
function walk(a, dt) {
  const obj = a.obj;
  if (!paused) advance(a, dt);
  obj.root.rotation.y = a.yaw;
  animateVoice(a, a.talk, dt);
  if (a.talk.lengthSq() < 1e-8) a.talk.set(0, 0, 0);
  obj.move(a.local, a.motion, a.talk, dt, reduced);
}
let stillKey;
function frame(ms) {
  const dt = Math.min(0.066, (ms - previous) / 1000);
  previous = ms;
  if (references.open) {
    requestAnimationFrame(frame);
    return;
  }
  const s = reduced ? 1 : 1 - Math.exp(-8.4 * dt);
  for (const p of people) walk(p, dt);
  const goal = new V(0, innerHeight < 590 ? 0.88 : 0.794, 0);
  if (selected >= 0) {
    const o = people[selected].obj;
    goal.copy(o.root.position).add(new V(0, o.eye - 0.042, 0.026));
  }
  goal.y += pan;
  target.lerp(goal, s);
  radius = lerp(radius, goalR, s);
  yaw += angle(goalY, yaw) * s;
  tilt = lerp(tilt, goalT, s);
  if (selected >= 0) references.orbit(angle(yaw, people[selected].yaw));
  camera.position
    .set(Math.sin(yaw) * Math.cos(tilt), Math.sin(tilt), Math.cos(yaw) * Math.cos(tilt))
    .multiplyScalar(radius)
    .add(target);
  camera.position.y = Math.max(0.06, camera.position.y);
  camera.lookAt(target);
  for (const a of people) {
    a.obj.root.visible = selected < 0 || selected === a.index || radius > 2.7;
  }
  // A paused portrait can have hundreds of thousands of triangles.
  // Repaint on input, LOD swaps and expression changes, then let the GPU sleep.
  const stopped = paused && !speaking();
  if (stopped) {
    const key = [
      selected,
      innerWidth,
      innerHeight,
      ...target.toArray(),
      radius,
      yaw,
      tilt,
      ...people.flatMap(({ obj }) => [
        obj.mesh.geometry.id,
        obj.shown,
        obj.mix,
        ...obj.pose.toArray(),
        ...obj.uniforms.contacts.value.toArray(),
      ]),
    ].join("/");
    if (key !== stillKey) renderer.render(scene, camera);
    stillKey = key;
  } else {
    stillKey = undefined;
    renderer.render(scene, camera);
  }
  requestAnimationFrame(frame);
}
async function init() {
  renderer = new T.WebGLRenderer({
    canvas,
    alpha: true,
    antialias: true,
    powerPreference: "high-performance",
  });
  size();
  studio();
  const objects = await Promise.all(people.map((a) => loadPerson(a.path)));
  people.forEach((p, i) => setup(p, i, objects[i]));
  references = setupReferences(
    renderer,
    () => {
      stop();
      closeForm();
      hideTray();
    },
    () => renderer.render(scene, camera),
  );
  listen();
  controls();
  $("#loading").hidden = true;
  $("footer").hidden = false;
  ready = true;
  requestAnimationFrame(frame);
}
init().catch((error) => {
  console.error(error);
  $("#loading").textContent = renderer
    ? "Couldn’t load the characters. Please reload the page."
    : "This playground needs WebGL 2. Try a browser with hardware acceleration enabled.";
});
