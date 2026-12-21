import assert from "node:assert/strict";
import test from "node:test";
import { advancePlan, plan, sample } from "../playground/locomotion.js";

const { PI, sin, cos, hypot } = Math;
const origin = { x: -1.14, z: 0.36 };

// Track two points on each sole. Tracking only an ankle would miss
// the foot spinning around the planted heel.
function sole(motion, i, z) {
  const f = motion.feet[i];
  const x = i ? -0.11 : 0.11;
  const a = motion.yaw;
  const b = a + f.yaw;
  return [
    motion.x + f.x * cos(a) + f.z * sin(a) + x * cos(b) + z * sin(b),
    motion.z - f.x * sin(a) + f.z * cos(a) - x * sin(b) + z * cos(b),
  ];
}

function run(m, stopEarly = false) {
  const contacts = [null, null];
  const steps = [];
  let pose = sample(m);
  for (let frame = 0; frame < 500; frame++) {
    assert.ok(pose.feet.some((f) => f.lift === 0));
    for (const [i, foot] of pose.feet.entries()) {
      if (foot.lift) {
        if (contacts[i]) steps.push(i);
        contacts[i] = null;
        continue;
      }
      const imprint = [...sole(pose, i, -0.11), ...sole(pose, i, 0.15)];
      if (contacts[i]) {
        assert.ok(imprint.every((x, k) => Math.abs(x - contacts[i][k]) < 1e-8), "sliding sole");
      } else contacts[i] = imprint;
    }
    if (m.u === m.n + 1) break;
    if (stopEarly && m.u > 1.3) m.n = 2;
    pose = advancePlan(m, [1/60, 1/30, 1/45, 1/90][frame % 4]);
  }
  assert.equal(m.u, m.n + 1);
  assert.equal(steps.length, m.n + 1);
  assert.ok(steps.every((foot, i) => i === 0 || steps[i-1] !== foot));
  assert.ok(pose.feet.every((f) => !f.lift && !f.pitch && !f.yaw && !f.x && !f.z));
  assert.equal(pose.weight, 0);
  return pose;
}

test("both turn directions, from small corrections through a half turn", () => {
  for (const height of [1.61, 1.76, 1.92]) {
    for (const angle of [-PI, -2.1, -0.2, 0.05, PI/2, PI]) {
      const end = run(plan(origin, 0, angle, height));
      assert.equal(end.x, origin.x);
      assert.equal(end.z, origin.z);
      assert.ok(Math.abs(end.yaw - angle) < 1e-8);
    }
  }
});

test("turn takes the short arc across the angle wrap and leads with the head", () => {
  const m = plan(origin, PI - .6, -PI + .8, 1.76);
  const pose = sample({...m, u: .45});
  assert.ok(pose.neck > pose.chest && pose.chest > 0);
  assert.ok(pose.feet[0].lift > 0 && pose.sway < 0);
  assert.ok(Math.abs(run(m).yaw - (PI + .8)) < 1e-8);
});

test("walking reaches the mark or gathers both feet when interrupted", () => {
  for (const early of [false,true]) {
    const m = plan(origin, -.22, -.36, 1.76, 1.4, .85, -1);
    const end = run(m, early);
    assert.ok(Math.abs(hypot(end.x-origin.x,end.z-origin.z) - (early ? .7 : 1.4)) < 1e-8);
  }
});
