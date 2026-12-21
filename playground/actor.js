import * as T from "./three.module.min.js";

const shader = {
  vertexShader: /* glsl */ `
  uniform float height;
  uniform mat4 bones[13];
  uniform vec4 pose;
  attribute float tag;
  attribute vec3 jaw, roundLip, smile, lid;
  varying vec4 poseUV;
  varying vec3 rest, norm;
  varying float region;
  void main(){
    region=tag;
    poseUV=vec4(jaw.xy,lid.xy)/.42;
    rest=position;
    norm=normal;
    vec4 p=vec4(position+jaw*pose.x+roundLip*pose.y+smile*pose.z+lid*pose.w,1.);
    float u=p.y*1.76/height;
    float w=abs(p.x)*1.76/height;
    vec4 torso=bones[0]*p;
    vec4 v;
    if(tag>10.5){
      int i=p.x>0.?6:9;
      vec4 thigh=bones[i]*p;
      vec4 shin=bones[i+1]*p;
      v=mix(shin,thigh,smoothstep(.42,.58,u));
      v=mix(bones[i+2]*p,v,smoothstep(.085,.18,u));
      float join=smoothstep(.78,.99,u);
      v=mix(v,bones[12]*p,max(join,(1.-smoothstep(.001,.072,w))*smoothstep(.68,.86,u)));
      v=mix(v,torso,smoothstep(.95,1.06,u));
    } else if(tag<.5 || tag>9.5) {
      int i=p.x>0.?2:4;
      vec4 arm=mix(bones[i+1]*p,bones[i]*p,smoothstep(1.13,1.27,u));
      float sleeve=smoothstep(.141,.212,w)*(1.-smoothstep(1.36,1.49,u));
      if(tag<.5 && u<1.34) sleeve=1.;
      v=mix(torso,arm,sleeve);
      v=mix(v,bones[1]*p,smoothstep(1.47,1.57,u));
    } else {
      v=mix(torso,bones[1]*p,smoothstep(1.47,1.57,u));
    }
    gl_Position=projectionMatrix*modelViewMatrix*v;
  }
`,
  fragmentShader: /* glsl */ `
  uniform sampler2D frontMap, rightMap, leftMap, backMap, closedMap, vowelMap, bodyA, bodyB;
  varying vec4 poseUV;
  uniform vec3 skin, shirt, pants;
  uniform vec4 pose;
  uniform float height, eye;
  varying vec3 rest,norm;
  varying float region;
  vec3 capture(vec3 p){
    vec2 f=.5+p.xy/.42;
    vec2 s=.5+vec2(-p.z,p.y)/.42;
    vec4 a=texture2D(frontMap,f);
    vec4 b=texture2D(backMap,vec2(1.-f.x,f.y));
    vec4 c=texture2D(rightMap,s);
    vec4 d=texture2D(leftMap,vec2(1.-s.x,s.y));
    vec4 side=p.x>0.?c:d;
    float eyeBand=1.-smoothstep(.013,.032,abs(rest.y-eye));
    float blinking=eyeBand*smoothstep(.25,.88,pose.w);
    a=mix(a,texture2D(closedMap,f+poseUV.zw),blinking);
    float mouth=(1.-smoothstep(.027,.046,abs(p.x)))*(1.-smoothstep(.016,.027,abs(p.y+.053)));
    a=mix(a,texture2D(vowelMap,f+poseUV.xy),mouth*smoothstep(.02,.45,pose.x));
    float z=p.z+.016;
    float x=abs(p.x);
    float front=smoothstep(-.012,.055,z-.49*x);
    float back=smoothstep(.017,.071,-z-.27*x);
    if(region>8.5 && region<9.5) front=1.;
    if(region<9.5) front=max(front,(1.-smoothstep(.042,.059,x))*smoothstep(.067,.09,z));
    vec3 wt=vec3(front,back,max(.0,1.-front-back))*vec3(a.a,b.a,side.a);
    // Preserve the far ear and hair at a silhouette without pulling in background pixels.
    vec3 fallback=mix(skin*.84,vec3(.18,.146,.135),smoothstep(.058,.114,p.y));
    return (a.rgb*wt.x+b.rgb*wt.y+side.rgb*wt.z+fallback*.002)/(dot(wt,vec3(1.))+.002);
  }
  void main(){
    vec3 p=rest-vec3(0.,height-.13,.02);
    vec3 n=normalize(norm);
    vec3 color;
    if(region>1.5 && region<8.5){
      float k=clamp((rest.z-.107)/.04,.0,1.);
      color=region>3.5?vec3(.72,.626,.55)*(.2+k*.62):vec3(.235,.061,.055)*(.31+k*.52);
      vec3 intra=texture2D(vowelMap,.5+p.xy/.42+poseUV.xy).rgb;
      color=mix(color,intra,.88);
    } else if(region>12.5 || (region<9.5 && p.y>-.085)){
      color=capture(p);
      if(region>12.5) color*=.85+.15*norm.y;
    } else {
      vec2 uv=vec2(.5+rest.x,.5+(rest.y-height*.5)*.5);
      vec4 a=texture2D(bodyA,uv);
      vec4 b=texture2D(bodyB,vec2(1.-uv.x,uv.y));
      vec3 base=(region<9.5 || region>11.5)?skin:(region<10.5?shirt:pants);
      float l=.86+.17*n.y+.105*n.z-.046*n.x;
      color=base*l;
      float w=smoothstep(-.45,.45,n.z);
      vec4 tex=mix(b,a,w);
      float confidence=smoothstep(.13,.60,abs(n.z))*tex.a;
      // Reject a shirt pixel projecting onto the neck (or vice versa) at the neckline.
      confidence*=1.-smoothstep(.095,.25,distance(tex.rgb,color));
      if(region<.5){
        float collar=smoothstep(-.30,-.15,p.y);
        confidence*=1.-collar*smoothstep(.04,.135,distance(tex.rgb,skin*.92));
      }
      if(region>9.5 && region<10.5)
        confidence*=1.-smoothstep(.07,.18,distance(tex.rgb,shirt));
      if(region>11.5) confidence*=.32;
      color=mix(color,tex.rgb,confidence*.91);
      color*=1.-.32*(1.-smoothstep(.0,.10,rest.y));
      if(region<9.5 && p.y>-.149){
        float center=1.-smoothstep(.061,.10,abs(rest.x));
        color=mix(color,capture(p),mix(smoothstep(-.117,-.085,p.y),smoothstep(-.149,-.085,p.y),center));
      }
    }
    gl_FragColor=vec4(color,1.);
  }
`,
};

const TAU = Math.PI * 2;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const V = T.Vector3,
  M = T.Matrix4;
function pivot(out, parent, j, x = 0, y = 0, z = 0) {
  out.makeRotationFromEuler(new T.Euler(x, y, z, "YXZ"));
  const delta = j.clone().sub(j.clone().applyMatrix4(out));
  out.setPosition(delta);
  if (parent) out.premultiply(parent);
}
async function get(url) {
  const r = await fetch(url);
  if (!r.ok) throw Error("Missing asset " + url);
  return r;
}
async function geometry(path) {
  const r = await get(path + "/mesh.bin");
  const data = await new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  let pos = 0;
  function read(Type, n) {
    const result = new Type(data, pos, n);
    pos += Type.BYTES_PER_ELEMENT * n;
    return result;
  }
  const [version, count, n, nh] = read(Uint32Array, 4);
  if (version !== 1) throw Error("Unknown mesh version");
  const mesh = new T.BufferGeometry();
  mesh.setIndex(new T.BufferAttribute(read(Uint32Array, n), 1));
  function field(name, type, scale, size = 3) {
    const value = read(type, count * size);
    mesh.setAttribute(
      name,
      new T.BufferAttribute(
        Float32Array.from(value, (x) => x / scale),
        size,
      ),
    );
  }
  field("position", Int16Array, 14000);
  field("normal", Int8Array, 127);
  field("tag", Uint8Array, 1, 1);
  for (const key of ["jaw", "roundLip", "smile", "lid"]) field(key, Int8Array, 5500);
  const xyz = read(Int16Array, nh * 18);
  const hair = new T.BufferGeometry(),
    edges = [];
  for (let i = 0; i < nh * 6; i += 6) for (let j = i; j < i + 5; j++) edges.push(j, j + 1);
  hair.setIndex(edges);
  hair.setAttribute(
    "position",
    new T.BufferAttribute(
      Float32Array.from(xyz, (x) => x / 14000),
      3,
    ),
  );
  hair.setAttribute("tag", new T.BufferAttribute(new Float32Array(nh * 6).fill(13), 1));
  const lighting = new Float32Array(nh * 18);
  for (let i = 0; i < nh; i++) {
    const light = 0.25 + ((i * 137.37) % 1) * 1.4;
    for (let j = 0; j < 6; j++) lighting[i * 18 + 3 * j + 1] = light;
  }
  hair.setAttribute("normal", new T.BufferAttribute(lighting, 3));
  return { mesh, hair };
}
const textures = new T.TextureLoader();
const texNames = {
  frontMap: "front",
  rightMap: "right",
  leftMap: "left",
  backMap: "back",
  closedMap: "blink",
  vowelMap: "vowel",
  bodyA: "a",
  bodyB: "b",
};
export async function loadPerson(path) {
  const maps = {};
  const [info, geo] = await Promise.all([
    get(path + "/rig.json").then((r) => r.json()),
    geometry(path),
    ...Object.entries(texNames).map(async ([k, f]) => {
      const t = await textures.loadAsync(path + "/" + f + ".webp");
      t.anisotropy = 4;
      maps[k] = { value: t };
    }),
  ]);
  return new Person(info, geo, maps);
}

function shadow(w, h, strength) {
  const material = new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { strength: { value: strength } },
    vertexShader:
      "varying vec2 p; void main(){p=uv-.5; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader:
      "varying vec2 p; uniform float strength; void main(){gl_FragColor=vec4(.085,.12,.17,strength*max(.0,exp(-21.*dot(p,p))-.006));}",
  });
  const obj = new T.Mesh(new T.PlaneGeometry(w, h), material);
  obj.rotation.x = -Math.PI / 2;
  obj.position.y = 0.0006;
  return obj;
}
class Person {
  constructor(info, geo, maps) {
    this.h = info.h;
    this.eye = info.joints[122][1];
    this.j = Object.fromEntries(Object.entries(info.joints).map(([k, j]) => [k, new V(...j)]));
    this.bones = Array.from({ length: 13 }, () => new M());
    this.pose = new T.Vector4(0, 0, 0, 0);
    const cloth = (hex) => new T.Color(hex).convertLinearToSRGB().multiplyScalar(0.96).addScalar(0.098);
    const material = new T.ShaderMaterial({
      ...shader,
      side: T.DoubleSide,
      uniforms: {
        ...maps,
        height: { value: this.h },
        eye: { value: this.eye },
        shirt: { value: cloth(info.wardrobe.knit) },
        pants: { value: cloth(info.wardrobe.chino) },
        skin: { value: new T.Color(...info.skin).convertLinearToSRGB().multiplyScalar(1.08) },
        bones: { value: this.bones },
        pose: { value: this.pose },
      },
    });
    for (const name of ["jaw", "roundLip", "smile", "lid"]) material.defaultAttributeValues[name] = [0, 0, 0];
    this.root = new T.Group();
    this.mesh = new T.Mesh(geo.mesh, material);
    this.hair = new T.LineSegments(geo.hair, material);
    this.mesh.frustumCulled = this.hair.frustumCulled = false;
    const soft = shadow(2.4, 1.18, 0.23);
    soft.position.set(0.06, 0, -0.07);
    const cast = shadow(1.08, 2.4, 0.095);
    cast.position.set(0.18, 0, -0.46);
    cast.rotation.order = "YXZ";
    cast.rotation.y = -0.36;
    this.feet = [shadow(0.285, 0.62, 0.52), shadow(0.285, 0.62, 0.52)];
    this.root.add(soft, cast, ...this.feet, this.mesh, this.hair);
  }
  // Solve hip and knee to keep the stance foot grounded as the pelvis travels.
  leg(index, phase, amount, bob, sway) {
    const b = this.bones,
      j = this.j;
    const i = index ? 9 : 6,
      hip = index ? 18 : 2;
    const a = j[hip],
      k = j[hip + 1],
      foot = j[hip + 2];
    const q = (phase + index * 0.5) % 1;
    const u = Math.max(0, (q - 0.56) / 0.44);
    const lift = Math.sin(u * Math.PI);
    const stride = q < 0.56 ? 1 - (2 * q) / 0.56 : -Math.cos(u * Math.PI);
    const reach = (amount * stride * 0.245 * this.h) / 1.76;
    const dy = amount * lift * 0.116;
    const len = (a, k) => Math.hypot(a.y - k.y, k.z - a.z);
    const L = len(a, k),
      R = len(k, foot);
    const dz = foot.z + reach - a.z,
      down = a.y + bob - foot.y - dy;
    const bend = Math.acos(clamp((down * down + dz * dz - L * L - R * R) / (2 * L * R), -1, 1));
    const tilt = -Math.atan2(dz, down) - Math.atan2(R * Math.sin(bend), L + R * Math.cos(bend));
    const top = Math.atan2(a.z - k.z, a.y - k.y),
      base = Math.atan2(k.z - foot.z, k.y - foot.y);
    const thigh = tilt - top,
      shin = tilt + bend - base;
    pivot(b[i], b[12], a, thigh, 0, -sway / 0.86);
    pivot(b[i + 1], b[i], k, shin - thigh);
    pivot(b[i + 2], b[i + 1], foot, -shin + lift * 0.32 * amount);
    const plant = foot.clone().applyMatrix4(b[i + 2]);
    // Small overreach at heel strike is absorbed by the ankle and sole.
    b[i + 2].elements[13] += foot.y + dy - plant.y;
    const patch = this.feet[index];
    patch.position.set(plant.x, 0.001, plant.z + 0.05);
    patch.material.uniforms.strength.value = 0.56 * Math.exp(-dy * 14);
  }
  move(t, q, amount, talk, attentive) {
    const j = this.j,
      b = this.bones;
    const cycle = TAU * q,
      swing = Math.cos(cycle - 0.21) * amount;
    const sway = -Math.sin(cycle) * 0.023 * amount;
    const bob = -(0.022 + 0.015 * Math.cos(cycle * 2)) * amount;
    b[12].makeTranslation(sway, bob, 0);
    pivot(
      b[0],
      b[12],
      j[1],
      0.018 * amount + 0.006 * Math.sin(2.3 * t),
      -0.074 * swing,
      0.012 * Math.cos(t * 1.4) + sway * 0.24,
    );
    pivot(
      b[1],
      b[0],
      j[110],
      0.014 * Math.sin(1.7 * t) + talk.x * 0.046,
      0.07 * swing + Math.sin(t * 1.25) * 0.046,
      0.02 * Math.cos(t * 0.96),
    );
    for (let i = 0; i < 2; i++) {
      const side = i ? -1 : 1,
        offset = i ? 4 : 2;
      const upper = i ? 39 : 75;
      pivot(
        b[offset],
        b[0],
        j[upper],
        0.05 + side * (swing * 0.235 + 0.027 * Math.sin(t * 2)),
        0,
        side * (0.016 * amount + 0.012 * Math.sin(1.8 * t)),
      );
      pivot(b[offset + 1], b[offset], j[upper + 1], -0.075 - amount * 0.09 + side * swing * 0.065);
      this.leg(i, q, amount, bob, sway);
    }
    const blink = Math.pow(Math.max(0, 1 - Math.abs((t % 4.41) - 2.75) / 0.118), 0.65);
    this.pose.set(talk.x, talk.y, (attentive ? 0.28 : 0.105) + 0.072 * Math.sin(t * 1.7) + talk.z, blink);
    this.hair.geometry.setDrawRange(0, attentive ? Infinity : 21500);
  }
}
