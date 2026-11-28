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
(function () {
  const BASE = new URL('vendor/mediapipe/', document.baseURI).href;
  const STICKERS = { 'Sunglasses': 'sunglasses', 'Moustache': 'moustache', 'Party Hat': 'hat', 'Dog': 'dog', 'Googly Eyes': 'googly' };
  const PAINTS = ['Santa Hat', 'Cat Eyes', 'Zombie', 'Demon'];
  const FUNNY = ['Big Eyes', 'Tiny Mouth', 'Big Head', 'Squash'];
  const LOOKS = [...Object.keys(STICKERS), ...PAINTS, ...FUNNY, 'Face Swap'];
  const everyFace = l => !!STICKERS[l] || PAINTS.includes(l);  // looks that suit a face of any size
  const SPOOKY = ['Zombie', 'Demon'];  // a Silly Faces rule that takes in 31 October gets these, and only it does
  const BIG = 0.07;  // eye to eye, as a share of the photo's shorter side, for a face big enough to warp
  const EYE_L = [33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246];
  const EYE_R = [263,249,390,373,374,380,381,382,362,398,384,385,386,387,388,466];
  const LIPS = [61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185];
  const MOUTH_IN = [78,95,88,178,87,14,317,402,318,324,308,415,310,311,312,13,82,81,80,191];
  const OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109];
  let tracker = null, lastLook = null;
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

  // ---------- one look per photo ----------
  // big: how many faces are big enough for a funny face; halloween: the rule takes in 31 October
  function pickLook(big, rnd = Math.random, halloween = false) {
    const can = LOOKS.filter(l => l !== lastLook && SPOOKY.includes(l) === halloween &&
      (everyFace(l) || (FUNNY.includes(l) && big > 0) || (l === 'Face Swap' && big > 1)));
    lastLook = can[Math.floor(rnd() * can.length)];
    return lastLook;
  }
  // The look a phone asked for (jukebox.py), if these faces can take it; else one picked as usual,
  // and a note saying so (a funny face needs a big face, Face Swap two).
  function chooseLook(asked, big, halloween = false) {
    if (asked && LOOKS.includes(asked) &&
        (everyFace(asked) || (FUNNY.includes(asked) && big > 0) || (asked === 'Face Swap' && big > 1))) {
      lastLook = asked;
      return [asked, ''];
    }
    const look = pickLook(big, Math.random, halloween);
    return [look, asked ? `asked for ${asked}, but no face here is big enough, so ${look}: ` : ''];
  }
  // What each face gets for a look: the look itself, or null (a small face in a funny-face photo is left as it is).
  function assign(look, bigs) {
    return bigs.map(b => (everyFace(look) || look === 'Face Swap' || b) ? look : null);
  }
  function isBig(F) { return F.d >= BIG * Math.min(cv.width, cv.height); }
  function paint(look) {
    const F = faces.map((f, i) => Object.assign(frame(f), { i }));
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
    if (p.silly) {
      const lm = await load();
      faces = detect(lm);
      if (faces.length) {
        const [look, why] = chooseLook(p.look, faces.filter(f => isBig(frame(f))).length, !!p.halloween);
        notes.push('silly: ' + why + paint(look));
      } else notes.push('silly: no face found');
    }
    return { src: cv.toDataURL('image/jpeg', 0.92), note: notes.join(', '), width: cv.width, height: cv.height, faces: p.silly ? faces.length : null };
  }

  // A look painted on faces already found, on a canvas of your own (the tests use it with a drawn face).
  function dress(canvas, found, look) {
    cv = canvas; ctx = canvas.getContext('2d', { willReadFrequently: true }); faces = found;
    return paint(look);
  }

  window.Silly = { prepare, load, pickLook, chooseLook, assign, dress, LOOKS };
})();
