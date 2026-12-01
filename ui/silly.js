// Silly Faces, and photos turned the right way up (Ben, 27 and 28 Nov 2026; DECISIONS).
//
// The show page hands Silly.prepare() a photo that has a turn (R in the show) or is silly (a rule
// with Silly Faces ticked is running and Amazon found a face in it). It draws the photo turned,
// and on a silly photo finds the faces with Google's MediaPipe face tracker, bundled in
// ui\vendor\mediapipe and run on the PC only, then paints one look on every face. The page shows
// the result like any other photo, so every transition still works. A photo with no face found
// shows as it is.
//
// The looks are the 27 Nov mock-up's (ui\mock_faces.html) without the clown (Ben, 28 Nov). One look
// per photo, never the same twice running, and every face in the photo gets that one: a funny face
// is never mixed with a sticker (Ben, 28 Nov: "consistent, rather than mixing it up"). The funny
// faces only show on a big face (28 Nov shots: on a small face Big Eyes looked like nothing had
// happened), so a small face in a funny-face photo is left as it is, and a photo of small faces
// only gets a sticker. Face Swap needs two big faces (on two small ones it came out as a smudge).
//
// Santa Hat, Cat Eyes, Zombie and Demon came after (Ben, 28 Nov, from the new-looks mock-up). They
// go on every face, small ones too, like the stickers. Zombie and Demon recolour the skin, keeping
// its light and texture, with a soft edge that fades at the hairline and leaves the eyes and teeth
// alone. The hat and horns sit on the head rather than the face, allowing for which way it's
// turned, and get a shadow and the photo's light so they don't look pasted on.
//
// Cut Out (Ben, 29 Nov 2026, from the mock-up on our photos): Mugshot and Wanted, "for farting and
// other silly crimes". The biggest face looking at the camera is cut out roughly, on purpose, with a
// wobbly white scissor edge, and pasted into a scene drawn here, which replaces the photo. The scene
// names the person when the photo has one face and one named person in it. A turned head cut badly in
// the mock-up, so a photo with no big face looking at the camera gets another look.
//
// Pick On's faces (Ben, 30 Nov 2026): a photo of one person alone whose card has no clear face yet
// comes with face_for, and prepare() hands back a square crop of the face with the photo (faceCrop).
//
// Speech Bubble (Ben, 30 Nov 2026, from the mock-up on our photos): the biggest face says one of our
// lines in a comic bubble, its tail at the mouth; two faces about as big have a two-line chat, left
// first. Lines only from here, never typed on a phone. A photo with one of Amazon's tags below
// (pizza, a hat, a cup) gets that tag's line half the time. Any face will do, like the stickers: on our
// photos a bubble read well on a face too small for a funny face.
(function () {
  const BASE = new URL('vendor/mediapipe/', document.baseURI).href;
  const STICKERS = { 'Sunglasses': 'sunglasses', 'Moustache': 'moustache', 'Party Hat': 'hat', 'Dog': 'dog', 'Googly Eyes': 'googly' };
  const PAINTS = ['Santa Hat', 'Cat Eyes', 'Zombie', 'Demon'];
  const FUNNY = ['Big Eyes', 'Tiny Mouth', 'Big Head', 'Squash'];
  const CUTOUT = ['Mugshot', 'Wanted'];
  const SPEECH = 'Speech Bubble';
  const LOOKS = [...Object.keys(STICKERS), ...PAINTS, ...FUNNY, 'Face Swap', ...CUTOUT, SPEECH];
  const CRIMES = ['Farting in the car', 'Farting in a lift', 'Blaming the dog for a fart', 'Eating the last biscuit',
    'Hiding broccoli under the plate', 'Wiping bogeys on the sofa', 'Stealing the duvet', 'Not flushing',
    'Leaving Lego on the stairs', 'Excessive giggling', 'Tickling without a licence', 'Sweets before tea',
    'Singing in the bath after bedtime', 'Being far too cute'];
  const REWARDS = ['Three chocolate buttons', 'One packet of crisps', 'A slightly used sock', 'Two jelly babies', 'A big hug'];
  const LEVEL = 0.35;  // radians, about twenty degrees: a head tilted further than this isn't cut out
  const FRONT = 0.2;
  const NOD = 0.9;  // the nose tip's share of the way from the eyes to the mouth: about seven tenths face on, more looking down  // nose off the middle of the eyes, as a share of eye to eye: more than this is a turned head
  const everyFace = l => !!STICKERS[l] || PAINTS.includes(l);  // looks that suit a face of any size
  const SPOOKY = ['Zombie', 'Demon'];  // a Silly Faces rule that takes in 31 October gets these, and only it does
  const BIG = 0.07;  // eye to eye, as a share of the photo's shorter side, for a face big enough to warp
  const EYE_L = [33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246];
  const EYE_R = [263,249,390,373,374,380,381,382,362,398,384,385,386,387,388,466];
  const LIPS = [61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185];
  const MOUTH_IN = [78,95,88,178,87,14,317,402,318,324,308,415,310,311,312,13,82,81,80,191];
  const OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109];
  const SAY = ['Is it bedtime yet?', 'I can smell biscuits', 'Has anyone seen my other sock?', "I've done a little burp",
    'Can we get a dog?', 'This is my best side', "I didn't do it", "I'm not tired. YOU'RE tired.", 'Who turned the telly off?',
    'Is it Christmas yet?'];
  const CHAT = [['Did you just fart?', 'It was the dog.'], ['Are we there yet?', 'No.'], ["You're it!", "No, YOU'RE it!"],
    ['Who ate the last biscuit?', 'Not me. *burp*'], ['Can I have some?', 'No.'], ["I'm hungry", 'You just had breakfast!'],
    ['Is that a spider on my head?', "I'm not telling you."], ['Say cheese!', 'Cheeeese... wait, why?']];
  // Amazon's tag, the line for one face, the chat for two: the first tag in this order the photo has
  const TAGGED = [
    ['pizza', 'Nobody touch my pizza', ['Can I have a slice?', 'Not a chance.']],
    ['cake', 'Is that cake for me?', ['Is that cake for me?', "It's for the grown-ups."]],
    ['food', "I'll eat yours if you don't want it", ['Are you going to eat that?', 'Yes. All of it.']],
    ['beach', "I've got sand in my pants", ["Where's the sea gone?", "It's gone home."]],
    ['sea', "I've got sand in my pants", ["Where's the sea gone?", "It's gone home."]],
    ['playground', 'Push me higher!', ['Push me higher!', 'My arms are tired.']],
    ['amusement_park', 'Again! Again!', ['Again! Again!', 'I think I might be sick.']],
    ['car', 'Are we there yet?', ['Are we there yet?', 'No.']],
    ['bed', 'Five more minutes!', ['Get up!', 'Five more minutes!']],
    ['hat', 'Do you like my hat?', ['Do you like my hat?', 'I do not like your hat.']],
    ['sunglasses', 'I look cool. I know.', ['Do I look cool?', 'No.']],
    ['glasses', 'I can see you', ['I can see you.', 'I can see you too.']],
    ['cup', 'Is there sugar in this?', ['Is there sugar in this?', 'Drink it and find out.']],
    ['flower', 'Smell this. Go on.', ['Smell this.', 'Achoo!']],
    ['tree', 'I can see my house from here', ['I can see my house from here!', "We're not that high up."]],
  ];
  let tracker = null, lastLook = null, lastCrime = null, lastReward = null, lastLine = null;
  let cv = null, ctx = null, faces = [];

  // ---------- the tracker, loaded once, from files beside the page ----------
  // WebView2 runs the page from a file URL with file access allowed (pywebview's ALLOW_FILE_URLS),
  // where fetch() won't read files but XMLHttpRequest will, so the model is handed over as bytes.
  function bytes(url) {
    return new Promise((ok, no) => {
      const r = new XMLHttpRequest(); r.open('GET', url); r.responseType = 'arraybuffer';
      r.onload = () => (r.status === 0 || r.status === 200) && r.response ? ok(new Uint8Array(r.response)) : no(new Error('could not read ' + url));
      r.onerror = () => no(new Error('could not read ' + url));
      r.send();
    });
  }
  function load() {
    if (!tracker) {
      tracker = (async () => {
        const mp = await import(BASE + 'vision_bundle.mjs');
        const model = await bytes(BASE + 'face_landmarker.task');
        const files = await mp.FilesetResolver.forVisionTasks(BASE + 'wasm');
        return mp.FaceLandmarker.createFromOptions(files, {
          baseOptions: { modelAssetBuffer: model, delegate: 'CPU' },
          runningMode: 'IMAGE', numFaces: 8, minFaceDetectionConfidence: 0.4, minFacePresenceConfidence: 0.4 });
      })();
      tracker.catch(() => { tracker = null; });  // tried again on the next silly photo
    }
    return tracker;
  }

  // ---------- geometry ----------
  const P = (f, i) => ({ x: f[i].x * cv.width, y: f[i].y * cv.height });
  const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  function frame(f) {
    const e1 = mid(P(f, 33), P(f, 133)), e2 = mid(P(f, 263), P(f, 362));
    const L = e1.x < e2.x ? e1 : e2, R = e1.x < e2.x ? e2 : e1;
    const d = dist(L, R), a = Math.atan2(R.y - L.y, R.x - L.x);
    return { L, R, d, a, eyes: mid(L, R), nose: P(f, 1), under: P(f, 2), lip: P(f, 0), chin: P(f, 152), top: P(f, 10),
             mouth: mid(P(f, 61), P(f, 291)), mw: dist(P(f, 61), P(f, 291)), w: dist(P(f, 234), P(f, 454)), h: dist(P(f, 10), P(f, 152)) };
  }

  // ---------- finding faces: the whole photo, then overlapping tiles for small faces ----------
  function detectOn(lm, source, ox, oy, sw, sh) {
    return lm.detect(source).faceLandmarks.map(f => f.map(p => ({ x: (ox + p.x * sw) / cv.width, y: (oy + p.y * sh) / cv.height, z: p.z })));
  }
  function detect(lm) {
    const found = detectOn(lm, cv, 0, 0, cv.width, cv.height);
    const tile = document.createElement('canvas'), tw = Math.round(cv.width * 0.6), th = Math.round(cv.height * 0.6);
    tile.width = tw; tile.height = th;
    const tc = tile.getContext('2d');
    for (const [fx, fy] of [[0, 0], [0.4, 0], [0, 0.4], [0.4, 0.4], [0.2, 0.2]]) {
      const ox = Math.round(cv.width * fx), oy = Math.round(cv.height * fy);
      tc.clearRect(0, 0, tw, th); tc.drawImage(cv, ox, oy, tw, th, 0, 0, tw, th);
      for (const f of detectOn(lm, tile, ox, oy, tw, th)) {
        const n = f[1], w = Math.abs(f[234].x - f[454].x);
        if (!found.some(g => Math.hypot(g[1].x - n.x, g[1].y - n.y) < w * 0.5)) found.push(f);
      }
    }
    return found;
  }

  // ---------- stickers ----------
  function inFrame(F, draw) { ctx.save(); ctx.translate(F.eyes.x, F.eyes.y); ctx.rotate(F.a); draw(F.d); ctx.restore(); }
  const STICK = {
    sunglasses(F) { inFrame(F, d => {
      ctx.lineWidth = d * 0.06; ctx.strokeStyle = '#111';
      for (const s of [-1, 1]) {
        ctx.beginPath(); ctx.ellipse(s * d / 2, 0, d * 0.42, d * 0.33, 0, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(15,15,25,0.92)'; ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.ellipse(s * d / 2 - d * 0.15, -d * 0.12, d * 0.09, d * 0.05, -0.5, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(255,255,255,0.55)'; ctx.fill();
      }
      ctx.beginPath(); ctx.moveTo(-d * 0.1, -d * 0.05); ctx.quadraticCurveTo(0, -d * 0.15, d * 0.1, -d * 0.05); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-d * 0.92, -d * 0.05); ctx.lineTo(-d * 1.15, -d * 0.1); ctx.moveTo(d * 0.92, -d * 0.05); ctx.lineTo(d * 1.15, -d * 0.1); ctx.stroke();
    }); },
    moustache(F) {
      const c = mid(F.under, F.lip), w = F.mw * 1.5;
      ctx.save(); ctx.translate(c.x, c.y); ctx.rotate(F.a); ctx.fillStyle = '#3b2414';
      for (const s of [-1, 1]) {
        ctx.beginPath(); ctx.moveTo(0, -w * 0.05);
        ctx.bezierCurveTo(s * w * 0.2, -w * 0.22, s * w * 0.45, -w * 0.12, s * w * 0.55, -w * 0.02);
        ctx.bezierCurveTo(s * w * 0.62, w * 0.04, s * w * 0.66, -w * 0.12, s * w * 0.6, -w * 0.18);
        ctx.bezierCurveTo(s * w * 0.72, -w * 0.08, s * w * 0.62, w * 0.12, s * w * 0.48, w * 0.1);
        ctx.bezierCurveTo(s * w * 0.3, w * 0.08, s * w * 0.12, w * 0.02, 0, w * 0.06);
        ctx.fill();
      }
      ctx.restore();
    },
    hat(F) {
      const up = { x: Math.sin(F.a), y: -Math.cos(F.a) }, base = { x: F.top.x + up.x * F.h * 0.05, y: F.top.y + up.y * F.h * 0.05 };
      const hw = F.w * 0.34, hh = F.h * 0.95;
      ctx.save(); ctx.translate(base.x, base.y); ctx.rotate(F.a + 0.18);
      ctx.beginPath(); ctx.moveTo(-hw, 0); ctx.lineTo(0, -hh); ctx.lineTo(hw, 0); ctx.closePath();
      ctx.fillStyle = '#e0457b'; ctx.fill(); ctx.save(); ctx.clip();
      ctx.fillStyle = '#ffd23f';
      for (let i = 1; i < 6; i++) { ctx.save(); ctx.translate(0, -hh * i / 6); ctx.rotate(-0.5); ctx.fillRect(-hw * 2, -hh * 0.03, hw * 4, hh * 0.06); ctx.restore(); }
      ctx.restore();
      ctx.beginPath(); ctx.arc(0, -hh, hw * 0.28, 0, Math.PI * 2); ctx.fillStyle = '#fff'; ctx.fill();
      ctx.restore();
    },
    dog(F) {
      const up = { x: Math.sin(F.a), y: -Math.cos(F.a) };
      for (const s of [-1, 1]) {
        const side = { x: Math.cos(F.a) * s, y: Math.sin(F.a) * s };
        const at = { x: F.top.x + side.x * F.w * 0.36 + up.x * F.h * 0.12, y: F.top.y + side.y * F.w * 0.36 + up.y * F.h * 0.12 };
        ctx.save(); ctx.translate(at.x, at.y); ctx.rotate(F.a + s * 0.45);
        ctx.beginPath(); ctx.ellipse(s * F.w * 0.08, F.h * 0.12, F.w * 0.16, F.h * 0.34, 0, 0, Math.PI * 2); ctx.fillStyle = '#7a4a26'; ctx.fill();
        ctx.beginPath(); ctx.ellipse(s * F.w * 0.08, F.h * 0.14, F.w * 0.09, F.h * 0.24, 0, 0, Math.PI * 2); ctx.fillStyle = '#c98f66'; ctx.fill();
        ctx.restore();
      }
      ctx.save(); ctx.translate(F.nose.x, F.nose.y); ctx.rotate(F.a);
      ctx.beginPath(); ctx.ellipse(0, 0, F.d * 0.26, F.d * 0.18, 0, 0, Math.PI * 2); ctx.fillStyle = '#1a1a1a'; ctx.fill();
      ctx.beginPath(); ctx.ellipse(-F.d * 0.08, -F.d * 0.07, F.d * 0.07, F.d * 0.04, 0, 0, Math.PI * 2); ctx.fillStyle = 'rgba(255,255,255,0.5)'; ctx.fill();
      ctx.restore();
      const lo = P(faces[F.i], 17);
      ctx.save(); ctx.translate(lo.x, lo.y); ctx.rotate(F.a);
      ctx.beginPath(); ctx.ellipse(0, F.d * 0.25, F.mw * 0.28, F.d * 0.32, 0, 0, Math.PI * 2); ctx.fillStyle = '#ef6f8b'; ctx.fill();
      ctx.beginPath(); ctx.moveTo(0, F.d * 0.02); ctx.lineTo(0, F.d * 0.4); ctx.lineWidth = F.d * 0.03; ctx.strokeStyle = '#c64a68'; ctx.stroke();
      ctx.restore();
    },
    googly(F) {
      for (const [e, k] of [[F.L, 0.7], [F.R, -0.4]]) {
        const r = F.d * 0.36;
        ctx.beginPath(); ctx.arc(e.x, e.y, r, 0, Math.PI * 2); ctx.fillStyle = '#fff'; ctx.fill(); ctx.lineWidth = r * 0.08; ctx.strokeStyle = '#222'; ctx.stroke();
        ctx.beginPath(); ctx.arc(e.x + Math.cos(k) * r * 0.45, e.y + Math.sin(k + 1) * r * 0.45, r * 0.42, 0, Math.PI * 2); ctx.fillStyle = '#111'; ctx.fill();
      }
    },
  };

  // ---------- Santa Hat, Cat Eyes, Zombie and Demon ----------
  function path(g, f, idx, shrink = 1, c = null) {
    c = c || mid(frame(f).eyes, frame(f).mouth);
    g.beginPath();
    idx.forEach((i, n) => { const p = P(f, i), x = c.x + (p.x - c.x) * shrink, y = c.y + (p.y - c.y) * shrink; n ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.closePath();
  }
  function eyePath(g, f, idx, grow = 1) {
    const pts = idx.map(i => P(f, i)), c = pts.reduce((a, p) => ({ x: a.x + p.x / pts.length, y: a.y + p.y / pts.length }), { x: 0, y: 0 });
    g.beginPath(); pts.forEach((p, n) => { const x = c.x + (p.x - c.x) * grow, y = c.y + (p.y - c.y) * grow; n ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath();
    return c;
  }
  // Whatever `fn` paints on a copy of the photo shows only inside the face, with a soft edge.
  function onFace(f, fn, keepEyes = true) {
    const F = frame(f), layer = document.createElement('canvas'); layer.width = cv.width; layer.height = cv.height;
    const g = layer.getContext('2d'); g.drawImage(cv, 0, 0); fn(g, F);
    const mask = document.createElement('canvas'); mask.width = cv.width; mask.height = cv.height;
    const m = mask.getContext('2d');
    // the face, a little inside its outline, with a soft edge in proportion to the face
    m.filter = `blur(${Math.max(1.5, F.w * 0.035)}px)`; m.fillStyle = '#fff'; path(m, f, OVAL, 0.93); m.fill();
    // fade out over the top of the forehead, so it never meets the hairline with a line
    m.filter = 'none'; m.globalCompositeOperation = 'destination-in';
    const up = { x: Math.sin(F.a), y: -Math.cos(F.a) }, brow = mid(P(f, 105), P(f, 334));
    const fade = m.createLinearGradient(brow.x, brow.y, brow.x + up.x * F.h * 0.38, brow.y + up.y * F.h * 0.38);
    fade.addColorStop(0, 'rgba(255,255,255,1)'); fade.addColorStop(1, 'rgba(255,255,255,0)');
    m.fillStyle = fade; m.fillRect(0, 0, cv.width, cv.height);
    // the whites of the eyes and the teeth stay as they are
    m.globalCompositeOperation = 'destination-out'; m.filter = `blur(${Math.max(1, F.d * 0.03)}px)`; m.fillStyle = '#000';
    if (keepEyes) for (const idx of [EYE_L, EYE_R]) { eyePath(m, f, idx, 0.95); m.fill(); }
    path(m, f, MOUTH_IN, 1, mid(P(f, 13), P(f, 14))); m.fill();
    g.globalCompositeOperation = 'destination-in'; g.drawImage(mask, 0, 0);
    ctx.drawImage(layer, 0, 0);
  }
  function sockets(g, f, F, colour, r = 0.5) {
    for (const idx of [EYE_L, EYE_R]) {
      const c = eyePath(g, f, idx);
      const grad = g.createRadialGradient(c.x, c.y, F.d * 0.05, c.x, c.y, F.d * r);
      grad.addColorStop(0, colour); grad.addColorStop(1, 'rgba(0,0,0,0)');
      g.globalCompositeOperation = 'multiply'; g.fillStyle = grad; g.fillRect(c.x - F.d, c.y - F.d, F.d * 2, F.d * 2);
    }
    g.globalCompositeOperation = 'source-over';
  }
  function slitEyes(f, F, inner, outer, glow, grow = 1.05) {
    for (const [idx, iris] of [[EYE_L, 468], [EYE_R, 473]]) {
      ctx.save(); eyePath(ctx, f, idx, grow); ctx.clip();
      const c = P(f, iris), r = F.d * 0.3;
      const grad = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, r * 1.6);
      grad.addColorStop(0, inner); grad.addColorStop(1, outer);
      ctx.fillStyle = grad; ctx.fillRect(c.x - r * 3, c.y - r * 3, r * 6, r * 6);
      ctx.translate(c.x, c.y); ctx.rotate(F.a);
      ctx.beginPath(); ctx.ellipse(0, 0, r * 0.18, r * 1.1, 0, 0, Math.PI * 2); ctx.fillStyle = '#050505'; ctx.fill();
      ctx.beginPath(); ctx.ellipse(-r * 0.35, -r * 0.4, r * 0.12, r * 0.08, 0, 0, Math.PI * 2); ctx.fillStyle = 'rgba(255,255,255,0.7)'; ctx.fill();
      ctx.restore();
      if (glow) {
        ctx.save(); ctx.globalCompositeOperation = 'lighter';
        const g2 = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, F.d * 0.45);
        g2.addColorStop(0, glow); g2.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g2; ctx.fillRect(c.x - F.d, c.y - F.d, F.d * 2, F.d * 2); ctx.restore();
      }
    }
  }
  function head(f, F) {
    const ux = { x: Math.cos(F.a), y: Math.sin(F.a) }, up = { x: Math.sin(F.a), y: -Math.cos(F.a) };
    const on = q => q.x * ux.x + q.y * ux.y;
    const a = on(P(f, 234)), b = on(P(f, 454)), half = Math.max(1, Math.abs(b - a) / 2);
    // the nose tip sits about a cheek's half-width in front of the line between the cheeks
    const yaw = Math.atan2(on(P(f, 1)) - (a + b) / 2, half);
    const W = F.h * 0.85;   // a head is about as wide as 85 hundredths of brow-top to chin, whichever way it's turned
    const at = (X, Z, U) => {   // X across the head, Z back from the forehead, U up from point 10
      const t = X * Math.cos(yaw) - Z * Math.sin(yaw);
      return { x: F.top.x + ux.x * t + up.x * U, y: F.top.y + ux.y * t + up.y * U };
    };
    return { yaw, W, at, ux, up, far: X => X * Math.sin(yaw) > 0 };
  }
  function santa(f, F) {
    {
      // the brim goes round the head just below where the forehead meets the hair, so its middle is behind the forehead
      const H = head(f, F), ra = H.W * 0.56, rb = H.W * 0.68;
      const base = H.at(0, rb * 0.92, -F.h * 0.05);
      const w = Math.hypot(ra * Math.cos(H.yaw), rb * Math.sin(H.yaw)), h = F.h * 0.8;
      ctx.save(); ctx.translate(base.x, base.y); ctx.rotate(F.a);
      ctx.beginPath(); ctx.moveTo(-w, 0); ctx.bezierCurveTo(-w * 0.7, -h * 0.7, w * 0.2, -h * 1.05, w * 1.25, -h * 0.55);
      ctx.bezierCurveTo(w * 0.6, -h * 0.55, w * 0.85, -h * 0.25, w, 0); ctx.closePath();
      const red = ctx.createLinearGradient(-w, -h, w, 0); red.addColorStop(0, '#e0242c'); red.addColorStop(1, '#a80f17');
      ctx.fillStyle = red; ctx.fill();
      const fur = (x, y, rx, ry) => { const gr = ctx.createRadialGradient(x - rx * 0.3, y - ry * 0.5, 0, x, y, Math.max(rx, ry));
        gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.7, '#ece7df'); gr.addColorStop(1, '#cfc7bb'); return gr; };
      ctx.beginPath(); ctx.ellipse(0, -h * 0.02, w * 1.08, h * 0.13, 0, 0, Math.PI * 2); ctx.fillStyle = fur(0, -h * 0.02, w * 1.08, h * 0.13); ctx.fill();
      ctx.beginPath(); ctx.arc(w * 1.25, -h * 0.55, w * 0.2, 0, Math.PI * 2); ctx.fillStyle = fur(w * 1.25, -h * 0.55, w * 0.2, w * 0.2); ctx.fill();
      ctx.restore();
    }
  }
  function zombie(f) {
    {
      onFace(f, (g, F) => {
        g.globalCompositeOperation = 'color'; g.fillStyle = 'rgba(118,150,104,0.8)'; g.fillRect(0, 0, cv.width, cv.height);
        g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgb(222,228,210)'; g.fillRect(0, 0, cv.width, cv.height);
        g.globalCompositeOperation = 'source-over';
        sockets(g, f, F, 'rgba(70,40,80,0.9)', 0.6);
        g.filter = `blur(${Math.max(0.5, F.d * 0.02)}px)`; path(g, f, LIPS); g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgba(110,80,110,0.75)'; g.fill();
        g.filter = 'none'; g.globalCompositeOperation = 'source-over';
      });
      // stitches across a cheek
      const F = frame(f), a = P(f, 234), b = P(f, 61), s = { x: a.x + (b.x - a.x) * 0.2, y: a.y + (b.y - a.y) * 0.2 }, e = { x: a.x + (b.x - a.x) * 0.85, y: a.y + (b.y - a.y) * 0.85 };
      sticker(F, () => {
        ctx.save(); ctx.lineCap = 'round'; ctx.strokeStyle = 'rgba(70,20,25,0.85)'; ctx.lineWidth = Math.max(1, F.d * 0.03);
        ctx.beginPath(); ctx.moveTo(s.x, s.y); ctx.lineTo(e.x, e.y); ctx.stroke();
        const n = 5, ang = Math.atan2(e.y - s.y, e.x - s.x) + Math.PI / 2, k = F.d * 0.08;
        for (let i = 1; i < n; i++) { const t = i / n, x = s.x + (e.x - s.x) * t, y = s.y + (e.y - s.y) * t;
          ctx.beginPath(); ctx.moveTo(x - Math.cos(ang) * k, y - Math.sin(ang) * k); ctx.lineTo(x + Math.cos(ang) * k, y + Math.sin(ang) * k); ctx.stroke(); }
        ctx.restore();
      });
    }
  }
  function demon(f) {
    {
      onFace(f, (g, F) => {
        g.globalCompositeOperation = 'color'; g.fillStyle = 'rgba(200,40,30,0.85)'; g.fillRect(0, 0, cv.width, cv.height);
        g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgb(255,200,190)'; g.fillRect(0, 0, cv.width, cv.height);
        g.globalCompositeOperation = 'source-over';
        sockets(g, f, F, 'rgba(60,10,10,0.9)', 0.55);
      }, false);
      const F = frame(f);
      slitEyes(f, F, '#fff3a0', '#ff5a00', 'rgba(255,90,0,0.55)');
      // horns grow from the top of the head either side of the middle, the far one drawn first and a touch smaller
      const H = head(f, F);
      const sides = [-1, 1].sort((p, q) => (H.far(q * H.W) ? 1 : 0) - (H.far(p * H.W) ? 1 : 0));
      sticker(F, () => { for (const s of sides) {
        const at = H.at(s * H.W * 0.27, H.W * 0.12, F.h * 0.04), shrink = H.far(s * H.W) ? 0.9 : 1;
        const lean = s * Math.max(0.35, Math.cos(H.yaw));
        ctx.save(); ctx.translate(at.x, at.y); ctx.rotate(F.a);
        const w = H.W * 0.075 * shrink, h = F.h * 0.36 * shrink;
        // up and out, the tip curling back in
        ctx.beginPath(); ctx.moveTo(-w, 0); ctx.bezierCurveTo(-w + lean * w * 1.6, -h * 0.45, lean * w * 2.2, -h * 0.8, lean * w * 1.3, -h);
        ctx.bezierCurveTo(lean * w * 2.6, -h * 0.65, w + lean * w * 1.8, -h * 0.35, w, 0); ctx.closePath();
        const grad = ctx.createLinearGradient(0, 0, s * w, -h); grad.addColorStop(0, '#5a0a0a'); grad.addColorStop(1, '#1a0202');
        const sheen = ctx.createLinearGradient(-w, 0, w, 0); sheen.addColorStop(0, 'rgba(255,255,255,0)'); sheen.addColorStop(0.35, 'rgba(255,200,190,0.25)'); sheen.addColorStop(0.6, 'rgba(255,255,255,0)');
        ctx.fillStyle = grad; ctx.fill(); ctx.fillStyle = sheen; ctx.fill(); ctx.restore();
      } });
    }
  }
  let grain = null;
  function grainPattern(g) {
    if (!grain) {
      grain = document.createElement('canvas'); grain.width = grain.height = 128;
      const gg = grain.getContext('2d'), d = gg.createImageData(128, 128);
      for (let i = 0; i < d.data.length; i += 4) { const v = 128 + (Math.random() - 0.5) * 70; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; }
      gg.putImageData(d, 0, 0);
    }
    return g.createPattern(grain, 'repeat');
  }
  function faceLight(F) {  // how bright the face is, 0 to 1, from a box around the eyes and nose
    const x = Math.max(0, Math.round(F.eyes.x - F.d * 0.6)), y = Math.max(0, Math.round(F.eyes.y - F.d * 0.2));
    const w = Math.max(1, Math.min(cv.width - x, Math.round(F.d * 1.2))), h = Math.max(1, Math.min(cv.height - y, Math.round(F.d * 0.8)));
    const d = ctx.getImageData(x, y, w, h).data; let sum = 0;
    for (let i = 0; i < d.length; i += 4) sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
    return sum / (d.length / 4) / 255;
  }
  function sticker(F, draw) {
    const light = faceLight(F);
    const layer = document.createElement('canvas'); layer.width = cv.width; layer.height = cv.height;
    const g = layer.getContext('2d');
    const keep = ctx; ctx = g; draw(); ctx = keep;
    g.globalCompositeOperation = 'source-atop'; g.globalAlpha = 0.18; g.fillStyle = grainPattern(g); g.fillRect(0, 0, cv.width, cv.height);
    g.globalAlpha = 1;
    // shadow first, then the sticker in the photo's light, very slightly soft
    ctx.save();
    ctx.filter = `blur(${Math.max(1, F.d * 0.08)}px) brightness(0)`; ctx.globalAlpha = 0.35;
    ctx.drawImage(layer, F.d * 0.03, F.d * 0.06);
    ctx.globalAlpha = 1;
    ctx.filter = `blur(${Math.max(0.3, F.d * 0.006)}px) brightness(${Math.min(1.05, Math.max(0.6, 0.55 + light * 0.7)).toFixed(2)})`;
    ctx.drawImage(layer, 0, 0);
    ctx.restore();
  }
  const PAINT = {
    'Santa Hat'(f, F) { sticker(F, () => santa(f, F)); },
    'Cat Eyes'(f, F) { slitEyes(f, F, '#fbff7a', '#2fbf3a', 'rgba(120,255,90,0.45)', 1.35); },
    'Zombie'(f) { zombie(f); },
    'Demon'(f) { demon(f); },
  };

  // ---------- warps ----------
  function warp(fields) {
    if (!fields.length) return;
    const W = cv.width, H = cv.height, src = ctx.getImageData(0, 0, W, H), out = ctx.getImageData(0, 0, W, H);
    const s = src.data, o = out.data;
    for (const fd of fields) {
      const x0 = Math.max(0, Math.floor(fd.c.x - fd.rx)), x1 = Math.min(W - 1, Math.ceil(fd.c.x + fd.rx));
      const y0 = Math.max(0, Math.floor(fd.c.y - fd.ry)), y1 = Math.min(H - 1, Math.ceil(fd.c.y + fd.ry));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const q = fd.map(x, y); if (!q) continue;
        const qx = Math.min(W - 2, Math.max(0, q.x)), qy = Math.min(H - 2, Math.max(0, q.y));
        const ix = qx | 0, iy = qy | 0, fx = qx - ix, fy = qy - iy, i = (iy * W + ix) * 4, j = (y * W + x) * 4;
        for (let ch = 0; ch < 3; ch++)
          o[j + ch] = (s[i + ch] * (1 - fx) + s[i + 4 + ch] * fx) * (1 - fy) + (s[i + W * 4 + ch] * (1 - fx) + s[i + W * 4 + 4 + ch] * fx) * fy;
      }
      s.set(o);  // the next field warps what this one made
    }
    ctx.putImageData(out, 0, 0);
  }
  function bulge(c, R, a) {
    return { c, rx: R, ry: R, map(x, y) {
      const dx = x - c.x, dy = y - c.y, r = Math.hypot(dx, dy) / R; if (r >= 1) return null;
      const k = 1 - a * (1 - r) * (1 - r); return { x: c.x + dx * k, y: c.y + dy * k };
    } };
  }
  function squash(F, amt) {
    const c = mid(F.eyes, F.mouth), rx = F.w * 0.75, ry = F.h * 0.95, cs = Math.cos(-F.a), sn = Math.sin(-F.a);
    return { c, rx: Math.max(rx, ry), ry: Math.max(rx, ry), map(x, y) {
      const dx = x - c.x, dy = y - c.y, u = dx * cs - dy * sn, v = dx * sn + dy * cs;
      const r2 = (u / rx) ** 2 + (v / ry) ** 2; if (r2 >= 1) return null;
      const w = (1 - r2) ** 2, v2 = v * (1 + amt * w);
      return { x: c.x + u * Math.cos(F.a) - v2 * Math.sin(F.a), y: c.y + u * Math.sin(F.a) + v2 * Math.cos(F.a) };
    } };
  }
  const WARPS = {
    'Big Eyes': F => { const f = faces[F.i]; return [bulge(P(f, 468), F.d * 0.7, 0.8), bulge(P(f, 473), F.d * 0.7, 0.8)]; },
    'Tiny Mouth': F => [bulge(F.mouth, F.mw * 1.2, -0.9)],
    'Big Head': F => [bulge(mid(F.nose, F.eyes), F.h * 1.1, 0.7)],
    'Squash': F => [squash(F, 0.7)],
  };

  // ---------- face swap: each face takes the next one's ----------
  function affine(s, t) {  // three source points onto three target points, as canvas setTransform(a, b, c, d, e, f)
    const [p0, p1, p2] = s;
    const det = p0.x * (p1.y - p2.y) - p0.y * (p1.x - p2.x) + (p1.x * p2.y - p2.x * p1.y);
    const solve = (v0, v1, v2) => [
      (v0 * (p1.y - p2.y) - p0.y * (v1 - v2) + (v1 * p2.y - v2 * p1.y)) / det,
      (p0.x * (v1 - v2) - v0 * (p1.x - p2.x) + (p1.x * v2 - p2.x * v1)) / det,
      (p0.x * (p1.y * v2 - p2.y * v1) - p0.y * (p1.x * v2 - p2.x * v1) + v0 * (p1.x * p2.y - p2.x * p1.y)) / det];
    const [a, c, e] = solve(t[0].x, t[1].x, t[2].x), [b, d, f] = solve(t[0].y, t[1].y, t[2].y);
    return [a, b, c, d, e, f];
  }
  function ovalPath(g, f, shrink) {
    const F = frame(f), c = mid(F.eyes, F.mouth);
    g.beginPath();
    OVAL.forEach((i, n) => { const p = P(f, i), x = c.x + (p.x - c.x) * shrink, y = c.y + (p.y - c.y) * shrink; n ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.closePath();
  }
  function swapFaces() {
    const W = cv.width, H = cv.height, base = document.createElement('canvas'); base.width = W; base.height = H;
    base.getContext('2d').drawImage(cv, 0, 0);
    const order = faces.map((_, i) => (i + 1) % faces.length);
    const layers = faces.map((tf, ti) => {
      const sf = faces[order[ti]], S = frame(sf), T = frame(tf);
      const layer = document.createElement('canvas'); layer.width = W; layer.height = H;
      const g = layer.getContext('2d', { willReadFrequently: true });
      g.setTransform(...affine([S.L, S.R, S.mouth], [T.L, T.R, T.mouth])); g.drawImage(base, 0, 0); g.setTransform(1, 0, 0, 1, 0, 0);
      const mask = document.createElement('canvas'); mask.width = W; mask.height = H;
      const m = mask.getContext('2d', { willReadFrequently: true }); m.filter = `blur(${Math.max(2, T.w * 0.05)}px)`; m.fillStyle = '#fff'; ovalPath(m, tf, 0.86); m.fill();
      // match the colour of the face it lands on
      const bx = Math.max(0, Math.floor(T.eyes.x - T.w)), by = Math.max(0, Math.floor(T.top.y - T.h * 0.3));
      const bw = Math.max(1, Math.min(W - bx, Math.ceil(T.w * 2))), bh = Math.max(1, Math.min(H - by, Math.ceil(T.h * 1.6)));
      const L = g.getImageData(bx, by, bw, bh), B = base.getContext('2d').getImageData(bx, by, bw, bh), M = m.getImageData(bx, by, bw, bh);
      const sl = [0, 0, 0], sb = [0, 0, 0]; let n = 0;
      for (let i = 0; i < M.data.length; i += 4) if (M.data[i + 3] > 200) { for (let k = 0; k < 3; k++) { sl[k] += L.data[i + k]; sb[k] += B.data[i + k]; } n++; }
      if (n) {
        const gain = sl.map((v, k) => Math.min(1.5, Math.max(0.67, sb[k] / Math.max(1, v))));
        for (let i = 0; i < L.data.length; i += 4) for (let k = 0; k < 3; k++) L.data[i + k] = Math.min(255, L.data[i + k] * gain[k]);
        g.putImageData(L, bx, by);
      }
      g.globalCompositeOperation = 'destination-in'; g.drawImage(mask, 0, 0);
      return layer;
    });
    layers.forEach(l => ctx.drawImage(l, 0, 0));
  }

  // ---------- Cut Out: a head cut out and pasted into a Mugshot or a Wanted poster ----------
  // Looking at the camera: not turned, tilted over or looking down, each measured along the face's own eye
  // line (29 Nov 2026, on our photos: a head lying on its side, and one looking down, were cut with their hair
  // going sideways). Looking down shows as the nose tip dropping towards the mouth; looking up cut fine.
  const across = (F, p) => (-(p.x - F.eyes.x) * Math.sin(F.a) + (p.y - F.eyes.y) * Math.cos(F.a));
  const facing = F => Math.abs((F.nose.x - F.eyes.x) * Math.cos(F.a) + (F.nose.y - F.eyes.y) * Math.sin(F.a)) / F.d < FRONT &&
    Math.abs(F.a) < LEVEL && across(F, F.nose) < NOD * across(F, F.mouth);
  const another = (list, last) => { const can = list.filter(x => x !== last); return can[Math.floor(Math.random() * can.length)]; };
  function cutHead(f, height) {
    const pts = OVAL.map(i => P(f, i));
    const c = pts.reduce((s, p) => ({ x: s.x + p.x / pts.length, y: s.y + p.y / pts.length }), { x: 0, y: 0 });
    const outline = pts.map((p, i) => {  // pushed out, and up to take in the hair, with a wobbly scissor line
      const wob = 1 + 0.035 * Math.sin(i * 2.7), up = p.y < c.y ? (c.y - p.y) * 0.55 : 0;
      return { x: c.x + (p.x - c.x) * 1.22 * wob, y: c.y + (p.y - c.y) * 1.12 * wob - up };
    });
    const xs = outline.map(p => p.x), ys = outline.map(p => p.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const k = height / (y1 - y0), pad = 14, head = document.createElement('canvas');
    head.width = Math.ceil((x1 - x0) * k + pad * 2); head.height = Math.ceil(height + pad * 2);
    const g = head.getContext('2d');
    const path = () => { g.beginPath(); outline.forEach((p, i) => { const X = (p.x - x0) * k + pad, Y = (p.y - y0) * k + pad; i ? g.lineTo(X, Y) : g.moveTo(X, Y); }); g.closePath(); };
    path(); g.lineWidth = 16; g.strokeStyle = '#fbfbf7'; g.lineJoin = 'round'; g.stroke();
    g.save(); path(); g.clip();
    g.drawImage(cv, x0 - pad / k, y0 - pad / k, head.width / k, head.height / k, 0, 0, head.width, head.height);
    g.restore();
    const cheek = P(f, 50);
    const px = ctx.getImageData(Math.min(cv.width - 1, Math.max(0, Math.round(cheek.x))), Math.min(cv.height - 1, Math.max(0, Math.round(cheek.y))), 1, 1).data;
    return { cv: head, skin: `rgb(${px[0]},${px[1]},${px[2]})` };
  }
  function fit(g, text, font, size, w) {  // the biggest size up to `size` that fits the width
    for (; size > 12; size -= 2) { g.font = font.replace('#', size + 'px'); if (g.measureText(text).width <= w) return; }
  }
  function wrap(g, text, x, y, w, lh) {
    const words = text.split(' '), lines = []; let line = '';
    for (const wd of words) { const t = line ? line + ' ' + wd : wd; if (g.measureText(t).width > w && line) { lines.push(line); line = wd; } else line = t; }
    lines.push(line); lines.forEach((l, i) => g.fillText(l, x, y + i * lh)); return lines.length;
  }
  function day(iso) {
    if (!iso) return 'DATE UNKNOWN';
    const d = new Date(String(iso).slice(0, 10) + 'T12:00:00');
    return isNaN(d) ? 'DATE UNKNOWN' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }).toUpperCase();
  }
  function mugshot(g, head, name, taken, crime) {
    const W = 1600, H = 900;
    g.fillStyle = '#b9c0c9'; g.fillRect(0, 0, W, H);
    g.strokeStyle = '#59616c'; g.fillStyle = '#3d444d'; g.font = 'bold 26px Arial'; g.textAlign = 'left';
    for (let i = 0; i <= 30; i++) {  // the height chart: a line every inch, a number every foot
      const y = 820 - i * 26, big = i % 12 === 0;
      g.lineWidth = big ? 4 : i % 6 === 0 ? 2.5 : 1.2;
      g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke();
      if (big) { const ft = `${3 + i / 12}'`; g.fillText(ft, 24, y - 8); g.fillText(ft, W - 70, y - 8); }
    }
    const flash = g.createRadialGradient(W / 2, 330, 80, W / 2, 380, 900);
    flash.addColorStop(0, 'rgba(255,255,255,0.35)'); flash.addColorStop(1, 'rgba(0,0,0,0.35)');
    g.fillStyle = flash; g.fillRect(0, 0, W, H);
    const hx = W / 2, hw = head.cv.width, hh = head.cv.height, top = 90;
    g.fillStyle = head.skin; g.fillRect(hx - hw * 0.17, top + hh * 0.8, hw * 0.34, 170);  // the neck
    g.fillStyle = '#e8731f'; g.beginPath();  // an orange jumpsuit
    g.moveTo(hx - 330, H); g.quadraticCurveTo(hx - 320, top + hh + 40, hx - hw * 0.2, top + hh + 30);
    g.lineTo(hx, top + hh + 90); g.lineTo(hx + hw * 0.2, top + hh + 30);
    g.quadraticCurveTo(hx + 320, top + hh + 40, hx + 330, H); g.closePath(); g.fill();
    g.strokeStyle = '#b9541a'; g.lineWidth = 6; g.beginPath();
    g.moveTo(hx - hw * 0.2, top + hh + 30); g.lineTo(hx, top + hh + 90); g.lineTo(hx + hw * 0.2, top + hh + 30); g.stroke();
    g.save(); g.shadowColor = 'rgba(0,0,0,0.45)'; g.shadowBlur = 18; g.shadowOffsetX = 6; g.shadowOffsetY = 8;
    g.drawImage(head.cv, hx - hw / 2, top); g.restore();
    const bw = 560, bh = 200, bx = hx - bw / 2, by = H - bh - 22;  // the board
    g.fillStyle = '#16181b'; g.fillRect(bx, by, bw, bh);
    g.strokeStyle = '#d9d9d9'; g.lineWidth = 3; g.strokeRect(bx + 8, by + 8, bw - 16, bh - 16);
    g.fillStyle = '#f2f2f2'; g.textAlign = 'center';
    g.font = 'bold 26px Arial'; g.fillText('SILLY CRIMES UNIT', hx, by + 44);
    fit(g, name, 'bold # Arial', 44, bw - 60); g.fillText(name, hx, by + 96);
    g.font = 'bold 24px Arial';
    g.fillText(`No. ${String(Math.floor(1000 + Math.random() * 90000)).padStart(5, '0')}     ${day(taken)}`, hx, by + 134);
    g.fillStyle = '#ffcf5a'; const charge = ('Charge: ' + crime).toUpperCase();
    fit(g, charge, 'bold # Arial', 24, bw - 40); g.fillText(charge, hx, by + 172);
  }
  function wanted(g, head, name, crime, reward) {
    const W = 1600, H = 900;
    for (let i = 0; i < 8; i++) {  // wooden planks
      g.fillStyle = i % 2 ? '#5b3a22' : '#644027'; g.fillRect(0, i * 113, W, 113);
      g.fillStyle = 'rgba(0,0,0,0.35)'; g.fillRect(0, i * 113 + 110, W, 3);
    }
    const pw = 600, ph = 840, px = (W - pw) / 2, py = 30, ink = '#3b2714';
    g.save(); g.translate(W / 2, H / 2); g.rotate(-0.015); g.translate(-W / 2, -H / 2);
    g.save(); g.shadowColor = 'rgba(0,0,0,0.6)'; g.shadowBlur = 30; g.shadowOffsetY = 12;
    g.fillStyle = '#e9d6a7'; g.fillRect(px, py, pw, ph); g.restore();
    const age = g.createRadialGradient(W / 2, H / 2, 200, W / 2, H / 2, 560);
    age.addColorStop(0, 'rgba(120,80,30,0)'); age.addColorStop(1, 'rgba(120,80,30,0.45)');
    g.fillStyle = age; g.fillRect(px, py, pw, ph);
    g.fillStyle = ink; g.textAlign = 'center';
    g.font = 'bold 118px Georgia'; g.fillText('WANTED', W / 2, py + 130);
    g.fillRect(px + 50, py + 152, pw - 100, 4);
    g.font = 'bold 30px Georgia'; g.fillText('FOR', W / 2, py + 196);
    g.font = 'bold 40px Georgia'; const lines = wrap(g, crime.toUpperCase(), W / 2, py + 244, pw - 90, 44);
    const fw = 330, fh = 300, fx = W / 2 - fw / 2, fy = py + 244 + lines * 44 - 10;
    g.fillStyle = '#d8c08a'; g.fillRect(fx, fy, fw, fh);
    const sc = Math.min((fw - 20) / head.cv.width, (fh - 10) / head.cv.height);  // the head fills its frame
    g.save(); g.beginPath(); g.rect(fx, fy, fw, fh); g.clip();
    g.filter = 'sepia(1) contrast(1.15) brightness(0.95)';
    g.drawImage(head.cv, W / 2 - head.cv.width * sc / 2, fy + fh - head.cv.height * sc, head.cv.width * sc, head.cv.height * sc);
    g.restore();
    g.strokeStyle = ink; g.lineWidth = 5; g.strokeRect(fx, fy, fw, fh);
    g.fillStyle = ink;
    fit(g, name, 'bold # Georgia', 44, pw - 80); g.fillText(name, W / 2, fy + fh + 58);
    g.font = 'bold 30px Georgia'; g.fillText('REWARD', W / 2, fy + fh + 104);
    g.font = 'italic 30px Georgia'; g.fillText(reward, W / 2, fy + fh + 144);
    g.restore();
  }
  // The scene replaces the photo: 1920 by 1080, drawn at 1600 by 900 and scaled.
  function cutOut(look, F, photo) {
    const face = F.filter(x => isBig(x) && facing(x)).sort((a, b) => b.d - a.d)[0];
    const people = (photo && photo.people) || [];
    const name = (F.length === 1 && people.length === 1 ? people[0] : 'Name unknown').toUpperCase();
    const head = cutHead(faces[face.i], look === 'Mugshot' ? 520 : 420);
    const scene = document.createElement('canvas'); scene.width = 1920; scene.height = 1080;
    const g = scene.getContext('2d'); g.scale(1.2, 1.2);
    lastCrime = another(CRIMES, lastCrime);
    if (look === 'Mugshot') mugshot(g, head, name, photo && photo.taken, lastCrime);
    else wanted(g, head, name, lastCrime, lastReward = another(REWARDS, lastReward));
    cv = scene; ctx = scene.getContext('2d', { willReadFrequently: true });
    return `${look} for ${lastCrime.toLowerCase()}, of ${name === 'NAME UNKNOWN' ? 'the biggest face' : name}` +
      (F.length > 1 ? `, ${F.length - 1} other face${F.length === 2 ? '' : 's'} left out` : '');
  }

  // ---------- Speech Bubble ----------
  // A line for one face or a chat for two: the photo's tag line half the time, else one of the rest,
  // never the same twice running.
  function lineFor(tags, two, rnd = Math.random) {
    const key = l => [].concat(l).join('|'), have = (tags || []).map(t => String(t).toLowerCase());
    const hit = TAGGED.find(([t]) => have.includes(t));
    let pool = two ? CHAT : SAY;
    if (hit && rnd() < 0.5 && key(hit[two ? 2 : 1]) !== lastLine) pool = [hit[two ? 2 : 1]];
    const can = pool.filter(l => key(l) !== lastLine);
    const line = can[Math.floor(rnd() * can.length)];
    lastLine = key(line);
    return line;
  }
  function lines(g, text, maxW) {
    const out = []; let line = '';
    for (const w of text.split(' ')) { const t = line ? line + ' ' + w : w; if (g.measureText(t).width > maxW && line) { out.push(line); line = w; } else line = t; }
    out.push(line); return out;
  }
  // A rounded bubble beside the face, on the side with room (`side` -1 left, 1 right, 0 either), its
  // tail to the mouth. With no room beside it the bubble goes above the head: a thought bubble for one
  // face, and for a chat (`talk`) a speech tail down to the head, since a reply is said, not thought.
  function bubble(g, W, H, F, text, side, talk) {
    const short = Math.min(W, H), full = Math.max(short * 0.055, Math.min(short * 0.08, F.h * 0.24));
    const gap = F.w * 0.25, roomL = F.left - gap, roomR = W - F.right - gap;
    let size, ls, pad, bw, bh, bx, by, above, s;
    // smaller a step at a time until it fits beside the face, or above it clear of the eyes (30 Nov 2026:
    // three lines over a girl whose head was near the top of the photo covered her eyes)
    for (const k of [1, 0.85, 0.7, 0.6]) {
      size = full * k;
      g.font = `bold ${size}px "Comic Sans MS", "Comic Neue", cursive`;
      ls = lines(g, text, Math.max(size * 7, Math.min(W * 0.36, F.w * 2.6)));
      const tw = Math.max(...ls.map(l => g.measureText(l).width));
      pad = size * 0.7; bw = tw + pad * 2; bh = ls.length * size * 1.2 + pad * 1.4;
      s = side || (roomR >= bw ? 1 : roomL >= bw ? -1 : 0);
      above = false;
      if (s === 1 && roomR >= bw * 0.8) bx = Math.min(W - bw - 8, F.right + gap);
      else if (s === -1 && roomL >= bw * 0.8) bx = Math.max(8, F.left - gap - bw);
      else { above = true; bx = Math.min(W - bw - 8, Math.max(8, (F.left + F.right) / 2 - bw / 2)); }
      by = above ? Math.max(8, F.top.y - F.h * 0.5 - bh) : Math.max(8, Math.min(H - bh - 8, F.top.y - bh * 0.6));
      if (above && by + bh > F.top.y) by = Math.max(8, F.top.y - bh - F.h * 0.15);
      if (!above || by + bh <= F.eyes.y - F.h * 0.1) break;
    }
    side = s;
    g.save();
    g.lineWidth = Math.max(3, size * 0.12); g.strokeStyle = '#111'; g.fillStyle = '#fff';
    g.shadowColor = 'rgba(0,0,0,0.35)'; g.shadowBlur = size * 0.4; g.shadowOffsetY = size * 0.12;
    const r = Math.min(bh / 2, size * 1.1), spread = size * 0.55;
    // the tail first, so the bubble covers its root
    if (above && talk) {
      const cx = bx + bw / 2, tip = { x: F.mouth.x, y: F.top.y - F.h * 0.05 };
      g.beginPath(); g.moveTo(cx - spread, by + bh - 2); g.quadraticCurveTo(cx, (by + bh + tip.y) / 2, tip.x, tip.y);
      g.lineTo(cx + spread, by + bh - 2); g.closePath(); g.fill(); g.stroke();
    } else if (above) {
      const cx = bx + bw / 2;
      for (const [k, rr] of [[0.7, 0.16], [0.42, 0.11], [0.18, 0.07]]) {
        const x = cx + ((F.left + F.right) / 2 - cx) * (1 - k), y = by + bh + (F.top.y - by - bh) * (1 - k);
        g.beginPath(); g.arc(x, y, F.w * rr * 0.5 + 4, 0, Math.PI * 2); g.fill(); g.stroke();
      }
    } else {
      const tip = { x: F.mouth.x + (side === 1 ? F.w * 0.18 : -F.w * 0.18), y: F.mouth.y };
      g.beginPath();
      if (tip.y < by + bh - r) {  // the mouth is level with the bubble: the tail comes out of its side
        const ry = Math.max(by + r, Math.min(by + bh - r, tip.y - spread)), rx = side === 1 ? bx + 2 : bx + bw - 2;
        g.moveTo(rx, ry); g.quadraticCurveTo((rx + tip.x) / 2, ry, tip.x, tip.y); g.lineTo(rx, ry + spread * 2);
      } else {
        const root = { x: side === 1 ? bx + r * 0.9 : bx + bw - r * 0.9, y: by + bh - 2 };
        g.moveTo(root.x - spread, root.y); g.quadraticCurveTo((root.x + tip.x) / 2, (root.y + tip.y) / 2 - size * 0.4, tip.x, tip.y);
        g.lineTo(root.x + spread, root.y);
      }
      g.closePath(); g.fill(); g.stroke();
    }
    g.beginPath(); g.roundRect(bx, by, bw, bh, r); g.fill(); g.shadowColor = 'transparent'; g.stroke();
    if (!above || talk) {  // cover the tail's root inside the bubble
      g.fillStyle = '#fff'; g.beginPath(); g.roundRect(bx + 3, by + 3, bw - 6, bh - 6, r * 0.9); g.fill();
    }
    g.fillStyle = '#111'; g.textAlign = 'center'; g.textBaseline = 'middle';
    ls.forEach((l, i) => g.fillText(l, bx + bw / 2, by + pad * 0.7 + size * 0.6 + i * size * 1.2));
    g.restore();
  }
  function speech(F, photo) {
    const at = x => { const a = P(faces[x.i], 234).x, b = P(faces[x.i], 454).x; return Object.assign({}, x, { left: Math.min(a, b), right: Math.max(a, b) }); };
    const most = Math.max(...F.map(x => x.w));
    const talking = F.filter(x => x.w > most * 0.5).sort((a, b) => b.w - a.w).slice(0, 2).map(at);
    const tags = (photo && photo.tags) || [], W = cv.width, H = cv.height;
    if (talking.length === 2) {
      const [a, b] = talking.sort((p, q) => p.mouth.x - q.mouth.x), [one, two] = lineFor(tags, true);
      bubble(ctx, W, H, a, one, -1, true); bubble(ctx, W, H, b, two, 1, true);
      return `${SPEECH}, a chat: "${one}" "${two}"`;
    }
    const line = lineFor(tags, false);
    bubble(ctx, W, H, talking[0], line, 0, false);
    return `${SPEECH}: "${line}"`;
  }

  // ---------- one look per photo ----------
  // big: how many faces are big enough for a funny face; halloween: the rule takes in 31 October;
  // front: how many of the big ones look at the camera, for a Cut Out
  const fits = (l, big, front) => everyFace(l) || l === SPEECH || (FUNNY.includes(l) && big > 0) || (l === 'Face Swap' && big > 1) ||
    (CUTOUT.includes(l) && front > 0);
  function pickLook(big, rnd = Math.random, halloween = false, front = 0) {
    const can = LOOKS.filter(l => l !== lastLook && SPOOKY.includes(l) === halloween && fits(l, big, front));
    lastLook = can[Math.floor(rnd() * can.length)];
    return lastLook;
  }
  // The look a phone asked for (jukebox.py), if these faces can take it; else one picked as usual,
  // and a note saying so (a funny face needs a big face, Face Swap two, a Cut Out one looking at the camera).
  // skip: the show would rather skip this photo than swap the look (Ben, 1 Dec 2026), so no look: [null, why].
  function chooseLook(asked, big, halloween = false, front = 0, skip = false) {
    if (asked && LOOKS.includes(asked) && fits(asked, big, front)) {
      lastLook = asked;
      return [asked, ''];
    }
    const why = CUTOUT.includes(asked) && big > 0 ? 'no big face here looks at the camera' : 'no face here is big enough';
    if (asked && skip) return [null, `asked for ${asked}, but ${why}, so skipped`];
    const look = pickLook(big, Math.random, halloween, front);
    return [look, asked ? `asked for ${asked}, but ${why}, so ${look}: ` : ''];
  }
  // What each face gets for a look: the look itself, or null (a small face in a funny-face photo is left as it is).
  function assign(look, bigs) {
    return bigs.map(b => (everyFace(look) || look === 'Face Swap' || b) ? look : null);
  }
  function isBig(F) { return F.d >= BIG * Math.min(cv.width, cv.height); }
  function paint(look, photo) {
    const F = faces.map((f, i) => Object.assign(frame(f), { i }));
    if (CUTOUT.includes(look)) {
      if (F.some(x => isBig(x) && facing(x))) return cutOut(look, F, photo);
      look = pickLook(F.filter(isBig).length);  // nobody to cut out after all
    }
    if (look === SPEECH) return speech(F, photo);
    const gets = assign(look, F.map(isBig)), on = F.filter((x, k) => gets[k]);
    if (look === 'Face Swap') swapFaces();
    else if (WARPS[look]) warp(on.flatMap(WARPS[look]));
    else if (PAINT[look]) on.forEach(x => PAINT[look](faces[x.i], x));
    else on.forEach(x => STICK[STICKERS[look]](x));
    const left = F.length - on.length;
    return `${look} on ${on.length} face${on.length === 1 ? '' : 's'}` + (left ? `, ${left} too small, left as ${left === 1 ? 'it is' : 'they are'}` : '');
  }

  function image(src) {
    return new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('image failed: ' + src)); i.src = src; });
  }

  // The photo drawn turned (degrees clockwise) and, if silly, with a look on every face.
  // Resolves to { src: a data URL, note: what was done, for the show's log }.
  async function prepare(p) {
    const img = await image(p.src);
    const turn = (((p.turn || 0) % 360) + 360) % 360, side = turn % 180 !== 0;
    cv = document.createElement('canvas');
    cv.width = side ? img.height : img.width; cv.height = side ? img.width : img.height;
    ctx = cv.getContext('2d', { willReadFrequently: true });
    ctx.translate(cv.width / 2, cv.height / 2); ctx.rotate(turn * Math.PI / 180);
    ctx.drawImage(img, -img.width / 2, -img.height / 2);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const notes = turn ? [`turned ${turn} degrees`] : [];
    let face = null;
    if (p.face_for) {  // Pick On's card (faces.py): the crop is taken before any look is painted
      try {
        faces = detect(await load());
        face = faceCrop(faces);
        notes.push(face ? `face for ${p.face_for}` : `no face for ${p.face_for}`);
      } catch (e) { notes.push('face not found: ' + e); faces = null; }
    }
    if (p.silly) {
      const lm = await load();
      if (!p.face_for || !faces) faces = detect(lm);
      // may_skip: a phone's look that can't go on this photo skips it (effects.html's fitting), with face_for's card kept
      const skip = why => ({ skip: true, note: notes.concat('silly: ' + why).join(', '), face });
      if (faces.length) {
        const bigs = faces.map(frame).filter(isBig);
        const [look, why] = chooseLook(p.look, bigs.length, !!p.halloween, bigs.filter(facing).length, !!p.may_skip);
        if (!look) return skip(why);
        notes.push('silly: ' + why + paint(look, p));
      } else if (p.may_skip && p.look) return skip(`asked for ${p.look}, but no face found, so skipped`);
      else notes.push('silly: no face found');
    }
    return { src: cv.toDataURL('image/jpeg', 0.92), note: notes.join(', '), width: cv.width, height: cv.height,
             faces: p.silly ? faces.length : null, face };
  }

  // Pick On's card (Ben, 30 Nov 2026): the biggest face, cut square with room round it, at 240 pixels.
  // Its score is the face's width as a share of the photo's short side, and faces.py keeps the best.
  // On 25 of our photos of the seven people, asking for one face looking at the camera (Cut Out's test)
  // turned down half: the same face was often found twice, and a head a little turned was refused. So a
  // face found again in the same place doesn't count, a second face half as big means someone else is
  // in it after all, and a turned head scores at TURNED of its size, so a face to the front wins.
  const CARD = 240, TURNED = 0.6;
  function faceCrop(found, canvas) {  // the canvas: the tests' own, with a drawn face
    if (canvas) { cv = canvas; ctx = canvas.getContext('2d', { willReadFrequently: true }); }
    if (!found.length) return null;
    const all = found.map(frame).sort((a, b) => b.w - a.w), F = all[0], short = Math.min(cv.width, cv.height);
    if (all.slice(1).some(o => dist(o.nose, F.nose) > F.w * 0.6 && o.w > F.w * 0.5)) return null;
    if (Math.abs(F.a) > LEVEL) return null;
    const side = Math.min(F.h * 1.55, short), half = side / 2;
    const cx = Math.max(half, Math.min(cv.width - half, F.nose.x)), cy = Math.max(half, Math.min(cv.height - half, (F.top.y + F.chin.y) / 2 - F.h * 0.08));
    const c = document.createElement('canvas'); c.width = c.height = CARD;
    c.getContext('2d').drawImage(cv, cx - half, cy - half, side, side, 0, 0, CARD, CARD);
    return { size: F.w / short * (facing(F) ? 1 : TURNED), src: c.toDataURL('image/jpeg', 0.9) };
  }

  // A look painted on faces already found, on a canvas of your own (the tests use it with a drawn face).
  // A Cut Out replaces the canvas with its scene: canvas() gives what was drawn last.
  function dress(canvas, found, look, photo) {
    cv = canvas; ctx = canvas.getContext('2d', { willReadFrequently: true }); faces = found;
    return paint(look, photo);
  }

  window.Silly = { prepare, load, faceCrop, pickLook, chooseLook, assign, dress, lineFor, LOOKS, CRIMES, REWARDS, SAY, CHAT, TAGGED, canvas: () => cv };
})();
