// A footprint is a position and a heading in world space. Each beat moves
// one foot past the supporting foot. The final beat brings the feet level.
function smooth(value) {
  const x = Math.max(0, Math.min(1, value));
  return x * x * (3 - 2 * x);
}
const pi = Math.PI;
export function plan(position, yaw, heading, height, distance = 0, speed = 0, first = 1) {
  const delta = Math.atan2(Math.sin(heading - yaw), Math.cos(heading - yaw));
  const turning = !distance;
  const scale = height / 1.76;
  const n = Math.max(1, Math.ceil(turning ? Math.abs(delta) / (pi / 4) : distance / (0.435 * scale)));
  const stride = distance / n;
  const beat = turning
    ? 0.287 + (0.059 * Math.abs(delta)) / n
    : Math.min(0.53, Math.max(0.35, stride / speed));
  return {
    x: position.x,
    z: position.z,
    yaw,
    scale,
    n,
    beat: beat * Math.sqrt(scale),
    u: 0,
    turning,
    dx: stride * Math.sin(heading),
    dz: stride * Math.cos(heading),
    rotation: delta / n,
    first: turning ? Math.sign(delta) || first : first,
  };
}

export function advancePlan(m, dt) {
  // Load the standing leg, turn briskly through the middle, then take
  // a little longer to settle onto both feet. Integrate a bounded clock.
  const t = m.u / (m.n + 1);
  const cadence = m.turning ? 1 - 0.19 * Math.cos(2 * pi * t) : 1;
  m.u = Math.min(m.n + 1, m.u + (cadence * dt) / m.beat);
  return sample(m);
}

// Keep the pelvis moving through double support. Accelerate on the first
// beat and decelerate on the last without stopping at each contact.
function travel(u, n) {
  if (u < 1) return 0.5 * u * u;
  if (u > n) return n - 0.5 * (n + 1 - u) ** 2;
  return u - 0.5;
}

export function sample(m) {
  const { n, turning, rotation, scale } = m;
  const u = Math.min(m.u, n + 1),
    i = Math.min(Math.floor(u), n);
  const phase = u - i,
    side = i % 2 ? -m.first : m.first;
  const progress = travel(u, n);
  const yaw = m.yaw + progress * rotation;
  const s = Math.sin(yaw),
    c = Math.cos(yaw);
  const amplitude = turning
    ? Math.min(1, Math.abs(rotation) * 1.7)
    : Math.min(1, Math.hypot(m.dx, m.dz) / (0.375 * scale));
  const weight = smooth(u / 0.8) * smooth((n + 1 - u) / 0.8) * amplitude;
  // Feet overlap in support for the start and end of each swing.
  const swing = Math.max(0, Math.min(1, (phase - 0.1) / 0.8));
  const arc = swing === 1 ? 0 : Math.sin(pi * swing) ** 2;
  const from = Math.max(0, i - 1),
    to = Math.min(n, i + 1);
  function foot(sign) {
    const moving = side === sign;
    const step = moving ? from + (to - from) * smooth(swing) : i;
    const offset = step - progress;
    const air = moving ? arc * amplitude * (to - from === 1 ? 0.79 : 1) : 0;
    // Convert the fixed footprint to the moving pelvis frame. The ankle
    // rest offset rotates with the footprint, never with the pelvis.
    return {
      yaw: offset * rotation,
      x: offset * (m.dx * c - m.dz * s) + sign * air * scale * (turning ? 0.026 : 0.009),
      z: offset * (m.dx * s + m.dz * c) + (turning ? 0.017 * air * scale : 0),
      lift: air * scale * (turning ? (side === m.first ? 0.053 : 0.042) : 0.074),
      pitch: air * (turning ? 0.15 : 0.35) * Math.cos(pi * (swing - 0.06)),
    };
  }
  const feet = [foot(1), foot(-1)];
  // Look into the turn first. Shoulders follow, pelvis trails, and the
  // final step carries the trailing foot beneath the new line of sight.
  const look = rotation * (travel(Math.min(u + 1.13, n + 1), n) - progress);
  const lead = look * smooth(u / 0.74);
  const chest = 0.4 * look * smooth(u / 1.2);
  const sway = -side * Math.sin(pi * phase) * scale * amplitude * (turning ? 0.039 : 0.032);
  const swingArm = -m.first * Math.cos(pi * (u - 0.08)) * weight * (turning ? 0.34 : 1);
  return {
    x: m.x + progress * m.dx,
    z: m.z + progress * m.dz,
    yaw,
    feet,
    sway,
    swingArm,
    weight,
    bob:
      -weight *
      scale *
      (turning ? 0.013 + 0.005 * Math.cos(2 * pi * u) : 0.009 + 0.007 * Math.cos(2 * pi * u)),
    chest: chest + 0.075 * swingArm,
    neck: lead - chest - 0.064 * swingArm,
  };
}
