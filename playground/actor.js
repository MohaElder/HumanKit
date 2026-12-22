import * as T from "./three.module.min.js";

const shader = {
  vertexShader: /* glsl */ `
  uniform float height;
  uniform mat4 bones[13];
  uniform vec4 pose;
  attribute float tag,edge;
  attribute vec3 jaw, roundLip, smile, lid;
  attribute vec3 emotion,rise,peak;
  attribute highp vec3 speech;
  vec3 unpackMotion(highp float v){
    return mod(floor(v/vec3(1.,256.,65536.)),256.)-128.;
  }
  uniform vec3 contacts;
  uniform vec2 bite;
  attribute vec4 viewA,viewB;
  uniform float mood;
  uniform vec2 lift;
  varying vec4 poseUV,wa,wb;
  varying vec2 moodUV;
  varying vec3 sight;
  varying vec3 rest, norm;
  varying float region,trim;
  void main(){
    region=tag;trim=edge;
    poseUV=vec4(jaw.xy,lid.xy)/(5000.*.216);
    moodUV=emotion.xy/(5000.*.216);
    wa=viewA;wb=viewB;
    rest=position;
    norm=normal;
    vec3 shift=jaw*pose.x+roundLip*pose.y+smile*pose.z+lid*pose.w;
    shift+=unpackMotion(speech.x)*contacts.x+unpackMotion(speech.y)*contacts.y+unpackMotion(speech.z)*contacts.z;
    float oral=(1.-smoothstep(.023,.052,abs(position.x)))*
      (1.-smoothstep(.015,.052,abs(position.y-bite.x)))*smoothstep(-.075,-.025,position.z-bite.y);
    float release=1.-oral*clamp(contacts.x*3.6+contacts.y*.8,0.,1.);
    shift+=emotion*mood*release+rise*lift.x+peak*lift.y;
    vec4 p=vec4(position+shift/5000.,1.);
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
    sight=(cameraPosition-(modelMatrix*v).xyz)*mat3(modelMatrix*bones[1]);
    gl_Position=projectionMatrix*modelViewMatrix*v;
  }
`,
  fragmentShader: /* glsl */ `
  uniform sampler2D frontMap,rightMap,leftMap,backMap,frMap,flMap,brMap,blMap,crownMap;
  uniform sampler2D closedMap,vowelMap,bodyA,bodyB,expressionMap;
  uniform vec3 skin,shirt,pants,center;
  uniform vec2 bite;
  uniform vec4 pose;
  uniform float height,eye,mood,irisX;
  varying vec4 poseUV,wa,wb;
  varying vec2 moodUV;
  varying vec3 rest,norm,sight;
  varying float region,trim;
  vec4 samplePlate(sampler2D sheet, float u, float weight, float y){
    vec4 ink = texture2D(sheet,.5+vec2(u,y)/.35);
    return vec4(ink.rgb,1.)*(weight*ink.a);
  }
  vec2 faceUV(){return vec2(.5)+vec2(rest.x,rest.y-eye+.035)/.216;}
  vec3 capture(vec3 p){
    // The camera weights live on the undeformed skin, so neither a change
    // in the orbit nor a moving jaw can slide an ear across the cheek.
    float x=p.x,z=p.z,y=p.y;
    float a=(x-z)*.70710678, b=(x+z)*.70710678;
    vec4 sum=samplePlate(frontMap,x,wa.x,y)+samplePlate(frMap,a,wa.y,y)
      +samplePlate(rightMap,-z,wa.z,y)+samplePlate(brMap,-b,wa.w,y)
      +samplePlate(backMap,-x,wb.x,y)+samplePlate(blMap,-a,wb.y,y)
      +samplePlate(leftMap,z,wb.z,y)+samplePlate(flMap,b,wb.w,y);
    vec4 top=texture2D(crownMap,.5+vec2(x,-z)/.35);
    float crown=smoothstep(.051,.104,y)*smoothstep(.31,.87,norm.y);
    vec3 col=sum.rgb/max(sum.a,.0001);
    // Fall back only in deep folds without a clear line of sight.
    vec4 fallback=texture2D(frontMap,.5+p.xy/.35);
    vec3 shade=mix(skin*.77,fallback.rgb,fallback.a*smoothstep(.028,.07,z));
    col=mix(shade,col,smoothstep(.002,.1,sum.a));
    col=mix(col,top.rgb,crown*top.a);
    float dy=rest.y-eye;
    float mask=(1.-smoothstep(.047,.072,abs(x)))*smoothstep(.035,.065,z);
    float lips=(1.-smoothstep(.027,.045,abs(x)))*(1.-smoothstep(.012,.029,abs(rest.y-bite.x)));
    float eyes=(1.-smoothstep(.012,.024,abs(dy)))*smoothstep(.005,.018,abs(x));
    vec2 uv=faceUV();
    vec4 expression=texture2D(expressionMap,uv+moodUV);
    float face=mask*(1.-smoothstep(.077,.101,abs(dy+.035)));
    // Keep the occlusion-tested cheek and nostril colour on grazing facets.
    float frontal=max(smoothstep(.01,.34,wa.x),max(eyes,lips));
    col=mix(col,expression.rgb,face*frontal*expression.a*mood);
    col=mix(col,texture2D(closedMap,uv+poseUV.zw).rgb,eyes*mask*smoothstep(.28,.87,pose.w));
    col=mix(col,texture2D(vowelMap,uv+poseUV.xy).rgb,mask*lips*smoothstep(.045,.60,pose.x));
    // The cheek wall is continuous with the lips. Inside the dental arch,
    // the face cameras see only closed lips. Suppress skin projected into it.
    vec2 oral=vec2(x/.034,(rest.y-bite.x)/.024);
    float arch=rest.z-bite.y+16.*x*x;
    // Bound the back of the cavity too. The nape shares its XY projection.
    float cavity=smoothstep(-.065,-.045,arch)*(1.-smoothstep(-.005,.0015,arch));
    float wall=(1.-smoothstep(.95,1.22,length(oral)))*cavity*smoothstep(.006,.023,z);
    col=mix(col,vec3(.114,.027,.033)*(.75+.2*norm.z),wall);
    vec3 n=normalize(norm);
    vec3 V=normalize(sight);
    float rim=pow(1.-clamp(dot(n,V),0.,1.),3.);
    float spec=pow(max(0.,dot(n,normalize(V+vec3(-.5,.71,.72)))),36.);
    if(region>8.5) {
      // Use the visible sclera in the side view. At the limbus a flat
      // frontal projection otherwise carries eyelid shadows onto the globe.
      vec2 sideUV=.5+vec2(-sign(x)*z,y)/.35;
      vec4 sideEye=x>0.?texture2D(rightMap,sideUV):texture2D(leftMap,sideUV);
      float grazing=smoothstep(.72,.965,abs(V.x))*(1.-mood)*(1.-pose.w);
      col=mix(col,sideEye.rgb,grazing*sideEye.a);
      vec2 iris=vec2(x-sign(x)*irisX,dy)/.014;
      vec3 cornea=normalize(vec3(iris,sqrt(max(.01,1.-dot(iris,iris)))));
      vec3 reflected=reflect(-V,cornea);
      float key=dot(reflected,normalize(vec3(-.47,.69,.85)));
      float fill=dot(reflected,normalize(vec3(.71,.51,.87)));
      col+=vec3(.56,.60,.64)*(smoothstep(.984,.999,key)+.29*smoothstep(.989,.999,fill))*(1.-pose.w);
    }
    return col + (rim*.014+spec*.020)*smoothstep(-.11,-.04,y);
  }
  void main(){
    vec3 p=rest-center;
    vec3 n=normalize(norm);
    vec3 color;
    if(region>1.5 && region<8.5){
      vec3 open=texture2D(vowelMap,faceUV()+poseUV.xy).rgb;
      vec3 expr=texture2D(expressionMap,faceUV()+moodUV).rgb;
      color=mix(open,expr,mood*(1.-smoothstep(.06,.54,pose.x)));
      // Modulate the plate by actual tongue, gum and tooth normals and recess.
      float exposure=smoothstep(-.022,.002,rest.z-bite.y+8.*rest.x*rest.x);
      float incidence=clamp(dot(n,normalize(vec3(-.27,.37,.94))),0.,1.);
      vec3 pigment=region<2.5?vec3(.46,.143,.15):vec3(.34,.084,.086);
      if(region>3.5)pigment=vec3(.79,.737,.653);
      vec3 inner=pigment*(.55+.45*incidence);
      color=mix(inner,color,.12+.49*exposure)*(.235+.765*exposure);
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
      if(region>9.5 && region<10.5 && trim<250.) {
        float seam=(trim-128.)*.25;
        float band=1.-smoothstep(-.6,.6,seam);
        float stitch=1.-smoothstep(.35,1.12,abs(seam+3.3));
        color=mix(color,shirt*l*(.82+.3*stitch),band);
      }
      // Sample the neck through a single branch. A split through fully opaque
      // captures creates a mipmap seam along the boundary on some GPUs.
      if(region<9.5 && p.y>-.175){
        float axis=1.-smoothstep(.061,.10,abs(rest.x));
        color=mix(color,capture(p),mix(smoothstep(-.117,-.085,p.y),smoothstep(-.170,-.110,p.y),axis));
      }
    }
    if(region<1.5) {
      float neck=(1.-smoothstep(-.22,-.135,p.y))*smoothstep(-.38,-.28,p.y);
      color*=1.-.11*neck;
      color*=.65+.35*smoothstep(0.,180.,trim);
    }
    gl_FragColor=vec4(color,1.);
  }
`,
};

const up = new T.Vector3(0, 1, 0);
const V = T.Vector3,
  M = T.Matrix4;
// Rotate the source segment into its solved direction, preserving the
// axial turn of the thigh or calf that follows the knee and the ankle.
function segment(matrix, a, b, start, end, twist) {
  const q = new T.Quaternion().setFromAxisAngle(up, twist);
  const before = b.clone().sub(a).normalize().applyQuaternion(q);
  const after = end.clone().sub(start).normalize();
  q.premultiply(new T.Quaternion().setFromUnitVectors(before, after));
  matrix.makeRotationFromQuaternion(q).setPosition(start.clone().sub(a.clone().applyQuaternion(q)));
}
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
export const moods = ["happy", "sad", "concern", "surprise", "wink"];
const channels = ["jaw", "roundLip", "smile", "lid", ...moods, "rise", "peak"];
async function geometry(path, hd) {
  const r = await get(path + (hd ? "/portrait.bin" : "/mesh.bin"));
  const data = await new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  let pos = 0;
  function read(Type, n) {
    const result = new Type(data, pos, n);
    pos += Type.BYTES_PER_ELEMENT * n;
    return result;
  }
  const [version, count, n, nh, steps, shapes] = read(Uint32Array, 6);
  if (version !== 3 || shapes !== channels.length) throw Error("Unknown mesh version");
  const mesh = new T.BufferGeometry();
  mesh.setIndex(new T.BufferAttribute(read(Uint32Array, n), 1));
  function locations(n) {
    return new T.BufferAttribute(
      Float32Array.from(read(Int16Array, n * 3), (v) => v / 14000),
      3,
    );
  }
  mesh.setAttribute("position", locations(count));
  mesh.setAttribute("normal", new T.BufferAttribute(read(Int8Array, count * 3), 3, true));
  mesh.setAttribute("tag", new T.BufferAttribute(read(Uint8Array, count), 1));
  mesh.setAttribute("edge", new T.BufferAttribute(read(Uint8Array, count), 1));
  for (const k of ["viewA", "viewB"])
    mesh.setAttribute(k, new T.BufferAttribute(read(Uint8Array, count * 4), 4, true));
  for (const k of channels) mesh.setAttribute(k, new T.BufferAttribute(read(Int8Array, count * 3), 3));
  // Bind just one of the five expression channels to the shader at a time.
  mesh.setAttribute("emotion", mesh.attributes.happy);
  const hair = new T.BufferGeometry(),
    edges = new Uint32Array(nh * (steps - 1) * 2);
  let q = 0;
  for (let i = 0; i < nh * steps; i += steps)
    for (let j = i; j < i + steps - 1; j++) {
      edges[q++] = j;
      edges[q++] = j + 1;
    }
  hair.setIndex(new T.BufferAttribute(edges, 1));
  hair.setAttribute("position", locations(nh * steps));
  hair.setAttribute("shade", new T.BufferAttribute(read(Uint8Array, nh * steps * 3), 3, true));
  const extended = pos < data.byteLength;
  if (
    extended &&
    (data.byteLength - pos !== 4 + 9 * count || String.fromCharCode(...read(Uint8Array, 4)) !== "LIP1")
  )
    throw Error("Incorrect character payload");
  // Each component holds three signed bytes exactly in a float32 mantissa.
  // This keeps the full rig below the 16-attribute limit on mobile GPUs.
  const speech = new Float32Array(count * 3);
  if (extended) {
    for (let k = 0; k < 3; k++) {
      const delta = read(Int8Array, count * 3);
      for (let j = 0; j < delta.length; j += 3)
        speech[j + k] = 0x808080 + delta[j] + 256 * delta[j + 1] + 65536 * delta[j + 2];
    }
  } else speech.fill(0x808080);
  mesh.setAttribute("speech", new T.BufferAttribute(speech, 3));
  // Derive the bite plane from the incisor mesh for this actor.
  const p = mesh.attributes.position.array,
    tags = mesh.attributes.tag.array;
  let top = -Infinity,
    bottom = Infinity,
    front = -Infinity;
  for (let i = 0; i < count; i++) {
    if (tags[i] !== 4 || Math.abs(p[3 * i]) > 0.01) continue;
    top = Math.max(top, p[3 * i + 1]);
    bottom = Math.min(bottom, p[3 * i + 1]);
    front = Math.max(front, p[3 * i + 2]);
  }
  if (!Number.isFinite(front)) throw Error("Missing dental arch");
  return { mesh, hair, bite: new T.Vector2((top + bottom) / 2, front) };
}
const textures = new T.TextureLoader();
const views = {
  frontMap: "front",
  frMap: "fr",
  rightMap: "right",
  brMap: "br",
  backMap: "back",
  blMap: "bl",
  leftMap: "left",
  flMap: "fl",
  crownMap: "crown",
};
async function mapsFor(path, hi) {
  const dict = hi ? views : { ...views, closedMap: "blink", vowelMap: "vowel", bodyA: "a", bodyB: "b" };
  const maps = {};
  await Promise.all(
    Object.entries(dict).map(async ([key, name]) => {
      const texture = await textures.loadAsync(
        path + "/" + name + (!hi && key in views ? "-small" : "") + ".webp",
      );
      texture.anisotropy = hi ? 8 : 4;
      maps[key] = { value: texture };
    }),
  );
  return maps;
}
export async function loadPerson(path) {
  const [info, geo, maps] = await Promise.all([
    get(path + "/rig.json").then((r) => r.json()),
    geometry(path, false),
    mapsFor(path, false),
  ]);
  return new Person(path, info, geo, maps);
}
const groom = {
  vertexShader: /* glsl */ `
   uniform mat4 head;
   attribute vec3 shade;
   uniform float segments;
   varying vec4 pigment;
   void main(){
     float tip=mod(float(gl_VertexID),segments+1.)/segments;
     pigment=vec4(shade,.72-.48*smoothstep(.48,1.,tip));
     gl_Position=projectionMatrix*modelViewMatrix*head*vec4(position,1.);
   }`,
  fragmentShader: /* glsl */ `
    varying vec4 pigment;
    void main(){gl_FragColor=pigment;}`,
  transparent: true,
  depthWrite: true,
};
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
  constructor(path, info, geo, maps) {
    this.path = path;
    this.group = { geo, maps };
    this.shown = this.request = this.desired = "";
    this.plates = new Map();
    this.mix = 0;
    this.h = info.h;
    this.eye = info.eye;
    this.j = Object.fromEntries(Object.entries(info.joints).map(([k, j]) => [k, new V(...j)]));
    this.bones = Array.from({ length: 13 }, () => new M());
    this.pose = new T.Vector4(0, 0, 0, 0);
    const cloth = (hex) => new T.Color(hex).convertLinearToSRGB().multiplyScalar(0.96).addScalar(0.098);
    const material = new T.ShaderMaterial({
      ...shader,
      side: T.DoubleSide,
      uniforms: {
        ...Object.fromEntries(Object.entries(maps).map(([k, m]) => [k, { value: m.value }])),
        center: { value: new V(...info.center) },
        mood: { value: 0 },
        lift: { value: new T.Vector2() },
        contacts: { value: new T.Vector3() },
        expressionMap: { value: maps.vowelMap.value },
        height: { value: this.h },
        eye: { value: this.eye },
        bite: { value: geo.bite },
        irisX: { value: Math.abs(info.joints[122][0]) },
        shirt: { value: cloth(info.wardrobe.knit) },
        pants: { value: cloth(info.wardrobe.chino) },
        skin: { value: new T.Color(...info.skin).convertLinearToSRGB().multiplyScalar(1.08) },
        bones: { value: this.bones },
        pose: { value: this.pose },
      },
    });
    this.uniforms = material.uniforms;
    this.root = new T.Group();
    this.mesh = new T.Mesh(geo.mesh, material);
    this.hair = new T.LineSegments(
      geo.hair,
      new T.ShaderMaterial({
        ...groom,
        uniforms: { head: { value: this.bones[1] }, segments: { value: 4 } },
      }),
    );
    this.mesh.frustumCulled = this.hair.frustumCulled = false;
    const soft = shadow(2.4, 1.18, 0.23);
    soft.position.set(0.06, 0, -0.07);
    const cast = shadow(1.08, 2.4, 0.095);
    cast.position.set(0.18, 0, -0.46);
    cast.rotation.order = "YXZ";
    cast.rotation.y = -0.36;
    this.feet = [shadow(0.285, 0.62, 0.52), shadow(0.285, 0.62, 0.52)];
    for (const patch of this.feet) patch.rotation.order = "YXZ";
    this.groundShadow = new T.Group();
    this.groundShadow.add(soft, cast);
    this.root.add(this.groundShadow, ...this.feet, this.mesh, this.hair);
    this.legs = [2, 18].map((id, index) => {
      const a = this.j[id],
        k = this.j[id + 1],
        foot = this.j[id + 2];
      const axis = foot.clone().sub(a).normalize();
      const pole = k.clone().sub(a);
      pole.addScaledVector(axis, -pole.dot(axis));
      if (pole.lengthSq() < 1e-8) pole.set(0, 0, 1);
      return {
        a,
        k,
        foot,
        pole: pole.normalize(),
        thigh: a.distanceTo(k),
        shin: k.distanceTo(foot),
        span: a.distanceToSquared(foot),
        target: new V(),
        bone: 6 + 3 * index,
        patch: this.feet[index],
      };
    });
  }
  // Release close-up buffers when leaving a portrait. The lighter walking
  // version and current expression stay resident across camera changes.
  bind(set) {
    this.mesh.geometry = set.geo.mesh;
    this.uniforms.bite.value = set.geo.bite;
    this.hair.geometry = set.geo.hair;
    this.hair.material.uniforms.segments.value = set === this.group ? 4 : 8;
    for (const k in views) this.uniforms[k].value = set.maps[k].value;
    this.bindFace();
  }
  bindFace() {
    const mesh = this.mesh.geometry;
    mesh.setAttribute("emotion", mesh.attributes[this.shown || "happy"]);
    this.uniforms.expressionMap.value = this.plates.get(this.shown) || this.group.maps.vowelMap.value;
  }
  async detail(on) {
    this.wanted = on;
    if (!on) {
      if (this.large) {
        this.bind(this.group);
        this.release(this.large);
        this.large = null;
      }
      return;
    }
    if (this.loading || this.large) return;
    this.loading = true;
    try {
      const [geo, maps] = await Promise.all([geometry(this.path, true), mapsFor(this.path, true)]);
      if (!this.wanted) {
        this.release({ geo, maps });
        return;
      }
      this.large = { geo, maps };
      this.bind(this.large);
    } finally {
      this.loading = false;
    }
  }
  release(set) {
    set.geo.mesh.dispose();
    set.geo.hair.dispose();
    Object.values(set.maps).forEach((m) => m.value.dispose());
  }
  async setEmotion(name) {
    if (name && !moods.includes(name)) throw Error("Unknown expression");
    this.request = name;
    if (name && !this.plates.has(name)) {
      const map = await textures.loadAsync(this.path + "/" + name + ".webp");
      if (this.plates.has(name)) map.dispose();
      else this.plates.set(name, map);
    }
    if (this.request === name) this.desired = name;
  }
  express(dt, t, talk, still) {
    const u = this.uniforms;
    const speed = still ? 1 : dt * 5.6;
    if (this.shown !== this.desired) {
      this.mix = Math.max(0, this.mix - speed * 1.6);
      if (this.mix === 0) {
        this.shown = this.desired;
        this.bindFace();
      }
    }
    if (this.shown && this.shown === this.desired) this.mix = Math.min(1, this.mix + speed);
    const level = this.mix * this.mix * (3 - 2 * this.mix);
    u.mood.value = level;
    const blink = Math.pow(Math.max(0, 1 - Math.abs((t % 4.41) - 2.75) / 0.118), 0.65);
    // Prevent the closed eyelid and open jaw from overshooting their limits.
    const eye = this.shown === "wink" ? 1 - level : 1;
    const mouth = ["surprise", "happy"].includes(this.shown) ? 1 - 0.45 * level : 1;
    // These are the three measured rig deltas appended by lip_shapes.py.
    const seal = talk.seal || 0,
      bite = talk.bite || 0;
    u.contacts.value.set(0.28 * seal, 0.72 * bite, 0.48 * (talk.tip || 0));
    this.pose.set(talk.x * mouth * (1 - seal), talk.y * (1 - seal), talk.z * 0.75 * (1 - seal), blink * eye);
    const swallow = (t + 3) % 13.7;
    const lift = Math.max(0, 1 - Math.abs(swallow - 0.34) / (swallow < 0.34 ? 0.34 : 0.71));
    const a = lift * lift * (3 - 2 * lift);
    u.lift.value.set(1 - Math.abs(2 * a - 1), Math.max(0, 2 * a - 1));
  }
  // Both legs can swing out of the sagittal plane during a turn. Solve
  // in 3D with a knee pole derived from this actor's neutral leg.
  leg(leg, step) {
    const { a, k, foot, pole, thigh, shin, target, bone: i, patch } = leg;
    const b = this.bones;
    const hip = a.clone().applyMatrix4(b[12]);
    const axis = target.clone().sub(hip);
    const d = axis.length();
    axis.normalize();
    const along = (thigh * thigh - shin * shin + d * d) / (2 * d);
    const bend = Math.sqrt(Math.max(0, thigh * thigh - along * along));
    const aim = pole.clone().applyAxisAngle(up, step.yaw * 0.65);
    aim.addScaledVector(axis, -aim.dot(axis)).normalize();
    const knee = hip.clone().addScaledVector(axis, along).addScaledVector(aim, bend);
    segment(b[i], a, k, hip, knee, step.yaw * 0.42);
    segment(b[i + 1], k, foot, knee, target, step.yaw * 0.83);
    pivot(b[i + 2], null, foot, step.pitch, step.yaw);
    b[i + 2].setPosition(
      new V()
        .setFromMatrixPosition(b[i + 2])
        .add(target)
        .sub(foot),
    );
    patch.position.set(target.x + 0.05 * Math.sin(step.yaw), 0.001, target.z + 0.05 * Math.cos(step.yaw));
    patch.rotation.y = step.yaw;
    patch.material.uniforms.strength.value = 0.56 * Math.exp(-step.lift * 18);
  }
  move(t, motion, talk, dt, still) {
    const j = this.j,
      b = this.bones;
    const { sway, swingArm: swing, weight: amount, chest, neck, feet } = motion;
    let bob = motion.bob;
    // Lower the pelvis at long steps rather than stretching a planted leg.
    for (const [index, leg] of this.legs.entries()) {
      const { a, foot, target, span } = leg,
        step = feet[index];
      target.copy(foot).applyAxisAngle(up, step.yaw);
      target.x += step.x;
      target.y += step.lift;
      target.z += step.z;
      const horizontal = (a.x + sway - target.x) ** 2 + (a.z - target.z) ** 2;
      bob = Math.min(bob, target.y + Math.sqrt(Math.max(0, span - horizontal)) - a.y);
    }
    b[12].makeTranslation(sway, bob, 0);
    // The studio light stays on the same side of the room during a turn.
    this.groundShadow.rotation.y = -motion.yaw;
    this.groundShadow.position.x = sway;
    pivot(
      b[0],
      b[12],
      j[1],
      0.018 * amount + 0.006 * Math.sin(2.3 * t),
      chest,
      0.012 * Math.cos(t * 1.4) + sway * 0.24,
    );
    pivot(
      b[1],
      b[0],
      j[110],
      0.014 * Math.sin(1.7 * t) + talk.x * 0.046,
      neck + Math.sin(t * 1.25) * 0.046,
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
      this.leg(this.legs[i], feet[i]);
    }
    this.express(dt, t, talk, still);
  }
}
