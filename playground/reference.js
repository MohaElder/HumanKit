import * as T from "./three.module.min.js";

// Capture a real WebGL frame with the 90 mm lens, square sensor and
// eye-relative framing of portraits.py. No change to the user's orbit,
// expression selection, animation time or current step.
function capture(obj, degrees, renderer, output) {
  const size = matchMedia("(pointer: coarse)").matches ? 1280 : 2048;
  const camera = new T.PerspectiveCamera((2 * Math.atan(0.2) * 180) / Math.PI, 1, 0.01, 4);
  const theta = T.MathUtils.degToRad(degrees);
  const center = new T.Vector3(0, obj.eye - 0.042, 0.026);
  const offset = new T.Vector3(Math.sin(theta), 0, Math.cos(theta));
  camera.position.copy(obj.root.localToWorld(offset.add(center)));
  camera.lookAt(obj.root.localToWorld(center));
  const u = obj.uniforms;
  const contacts = u.contacts.value;
  const bones = u.bones.value;
  const pose = u.pose.value,
    lift = u.lift.value,
    mood = u.mood.value;
  const hair = obj.hair.material.uniforms.head;
  const matrices = bones.map(() => new T.Matrix4());
  const view = renderer.getSize(new T.Vector2());
  const ratio = renderer.getPixelRatio();
  const color = renderer.getClearColor(new T.Color());
  const alpha = renderer.getClearAlpha();
  try {
    u.bones.value = matrices;
    hair.value = matrices[1];
    u.contacts.value = new T.Vector3();
    u.pose.value = new T.Vector4(0, 0, 0, 0);
    u.lift.value = new T.Vector2();
    u.mood.value = 0;
    renderer.setDrawingBufferSize(size, size, 1);
    renderer.setClearColor(0xe6eaf1, 1);
    renderer.render(obj.root, camera);
    output.width = output.height = size;
    output.getContext("2d", { alpha: false }).drawImage(renderer.domElement, 0, 0);
  } finally {
    u.bones.value = bones;
    hair.value = bones[1];
    u.contacts.value = contacts;
    u.pose.value = pose;
    u.lift.value = lift;
    u.mood.value = mood;
    renderer.setClearColor(color, alpha);
    renderer.setDrawingBufferSize(view.x, view.y, ratio);
  }
}

const $ = (selector) => document.querySelector(selector);
const dialog = $("#inspector"),
  preview = $("#reference"),
  thumb = $("#reference img");
const resources = $("#resources");
const downloads = document.querySelectorAll("a.download");
const release = $("#repository").href + "/releases/download/playground-scenes-v1/";
const scenes = {
  pilot: ["Elias.blend", 351],
  botanist: ["Maya.blend", 358],
  chef: ["Kai.blend", 348],
};
const photo = $("#photo"),
  still = $("#cycles"),
  status = $("#renderStatus");
const angles = [...dialog.querySelectorAll("[data-view]")];
const compare = $("#compare"),
  reveal = $("#reveal"),
  division = $("#division");
const divider = $(".divider"),
  output = $("#reveal canvas"),
  magnify = $("#magnify");
const clamp = T.MathUtils.clamp;

export function setupReferences(renderer, beforeOpen, redraw) {
  let person,
    degrees = 0,
    comparing = false,
    split = 50;
  let revision = 0,
    loaded = false,
    cached = false;
  let previewAngle = 0,
    pendingAngle = 0,
    previewTimer;
  let zoom = 1,
    x = 0,
    y = 0;
  const fingers = new Map();

  function place() {
    const limit = ((zoom - 1) * photo.clientWidth) / 2;
    x = clamp(x, -limit, limit);
    y = clamp(y, -limit, limit);
    photo.style.setProperty("--framing", `translate(${x}px, ${y}px) scale(${zoom})`);
    photo.classList.toggle("zoomed", zoom > 1);
    magnify.setAttribute("aria-pressed", String(zoom > 1));
    magnify.title = zoom > 1 ? "Fit portrait" : "Zoom in";
    magnify.setAttribute("aria-label", magnify.title);
  }
  function resize(next, px = 0, py = 0) {
    const scale = clamp(next, 1, 4);
    x = px - ((px - x) * scale) / zoom;
    y = py - ((py - y) * scale) / zoom;
    zoom = scale;
    place();
  }
  function divide(value) {
    split = clamp(value, 0, 100);
    photo.style.setProperty("--split", split + "%");
    divider.setAttribute("aria-valuenow", Math.round(split));
    // Do not label a portion that's completely covered by the other image.
    division.children[0].hidden = split * photo.clientWidth < 9500;
    division.children[1].hidden = (100 - split) * photo.clientWidth < 9500;
  }
  function message(text) {
    status.textContent = text;
    status.hidden = !text;
  }
  function update() {
    const active = comparing && loaded && cached;
    reveal.hidden = division.hidden = !active;
    compare.setAttribute("aria-pressed", String(comparing));
    compare.disabled = !loaded || person.obj.loading;
  }
  function renderCompare() {
    update();
    if (!comparing || !loaded || cached || person.obj.loading) return;
    const ticket = revision;
    message("Preparing WebGL…");
    requestAnimationFrame(() => {
      if (!dialog.open || !comparing || ticket !== revision) return;
      try {
        capture(person.obj, degrees, renderer, output);
        cached = true;
        message("");
      } catch {
        comparing = false;
        message("WebGL comparison unavailable.");
      } finally {
        redraw();
        update();
      }
    });
  }
  async function show(angle) {
    const ticket = ++revision;
    degrees = angle;
    cached = loaded = false;
    resize(1);
    divide(50);
    update();
    for (const b of angles) b.setAttribute("aria-pressed", String(+b.dataset.view === angle));
    const label = angles.find((b) => +b.dataset.view === angle).textContent;
    still.alt = person.name + " · Blender Cycles · " + label;
    still.hidden = true;
    message("Loading portrait…");
    still.src = person.path + "/blender-" + angle + ".webp";
    try {
      await still.decode();
      if (ticket !== revision) return;
      still.hidden = false;
      loaded = true;
      message("");
      renderCompare();
    } catch {
      if (ticket === revision) message("Couldn’t load the render. Tap the angle to retry.");
    }
  }
  preview.onclick = () => {
    beforeOpen();
    $("#renderTitle strong").textContent = person.name;
    dialog.showModal();
    comparing = false;
    show(previewAngle);
  };
  $("#dismiss").onclick = () => dialog.close();
  dialog.onclick = (e) => {
    if (e.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
      dialog.close();
  };
  dialog.onclose = () => {
    revision++;
    fingers.clear();
    still.removeAttribute("src");
    output.width = output.height = 1;
    redraw();
  };
  for (const b of angles) b.onclick = () => show(+b.dataset.view);
  compare.onclick = () => {
    comparing = !comparing;
    message("");
    if (comparing) divide(50);
    renderCompare();
  };
  divider.onkeydown = (e) => {
    const steps = { ArrowLeft: split - 5, ArrowRight: split + 5, Home: 0, End: 100 };
    if (e.key in steps) {
      e.preventDefault();
      divide(steps[e.key]);
    }
  };
  const slide = (e) => {
    const r = photo.getBoundingClientRect();
    divide((100 * (e.clientX - r.left)) / r.width);
  };
  divider.onpointerdown = (e) => {
    e.stopPropagation();
    divider.setPointerCapture(e.pointerId);
    slide(e);
  };
  divider.onpointermove = (e) => {
    if (divider.hasPointerCapture(e.pointerId)) slide(e);
  };
  magnify.onclick = () => resize(zoom > 1 ? 1 : 2.35);
  photo.onwheel = (e) => {
    e.preventDefault();
    const box = photo.getBoundingClientRect();
    resize(
      zoom * Math.exp(clamp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.002), -0.35, 0.35)),
      e.clientX - box.left - box.width / 2,
      e.clientY - box.top - box.height / 2,
    );
  };
  let tap = null;
  const span = () => {
    const [a, b] = fingers.values();
    return Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
  };
  photo.onpointerdown = (e) => {
    if (e.target.closest("button") || e.button !== 0) return;
    photo.setPointerCapture(e.pointerId);
    const point = { x: e.clientX, y: e.clientY };
    fingers.set(e.pointerId, point);
    tap = fingers.size === 1 ? point : null;
  };
  photo.onpointermove = (e) => {
    const prev = fingers.get(e.pointerId);
    if (!prev) return;
    const pinch = fingers.size === 2,
      dist = pinch ? span() : 1;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (tap && Math.hypot(tap.x - e.clientX, tap.y - e.clientY) > 4) tap = null;
    if (pinch) resize((zoom * span()) / dist);
    else if (!tap) {
      x += e.clientX - prev.x;
      y += e.clientY - prev.y;
      place();
    }
  };
  photo.onpointerup = (e) => {
    if (!fingers.delete(e.pointerId)) return;
    if (tap) {
      const r = photo.getBoundingClientRect();
      resize(zoom > 1 ? 1 : 2.35, e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
    }
    tap = null;
  };
  photo.onpointercancel = (e) => {
    fingers.delete(e.pointerId);
    tap = null;
  };
  new ResizeObserver(() => {
    place();
    divide(split);
  }).observe(photo);
  function thumbnail(angle) {
    const actor = person;
    thumb.onload = () => {
      if (actor !== person) return;
      previewAngle = angle;
      preview.hidden = false;
    };
    thumb.onerror = () => {
      preview.hidden = true;
    };
    thumb.src = actor.path + "/blender-" + angle + "-preview.webp";
  }
  return {
    get open() {
      return dialog.open;
    },
    ready() {
      if (dialog.open) renderCompare();
    },
    orbit(radians) {
      // Only follow the side we actually rendered. Never mirror a portrait
      // to stand in for the opposite side of an asymmetric face.
      const angle =
        radians > 0 && radians < Math.PI * 0.75 ? Math.min(90, Math.round((radians * 4) / Math.PI) * 45) : 0;
      if (angle === pendingAngle) return;
      pendingAngle = angle;
      clearTimeout(previewTimer);
      previewTimer = setTimeout(() => thumbnail(angle), 220);
    },
    select(actor) {
      clearTimeout(previewTimer);
      pendingAngle = previewAngle = 0;
      person = actor;
      preview.hidden = true;
      resources.hidden = !actor;
      if (!actor) return;
      const scene = scenes[actor.path];
      for (const link of downloads) {
        link.hidden = !scene;
        if (!scene) continue;
        const [filename, mb] = scene;
        link.href = release + filename;
        link.download = filename;
        link.title = `Download ${filename} (${mb} MB) · Requires GitHub repository access`;
        link.setAttribute("aria-label", link.title);
      }
      preview.setAttribute("aria-label", "View " + actor.name + "’s Blender render");
      thumbnail(0);
    },
  };
}
