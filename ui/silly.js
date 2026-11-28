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
(function () {
  const BASE = new URL('vendor/mediapipe/', document.baseURI).href;
  const STICKERS = { 'Sunglasses': 'sunglasses', 'Moustache': 'moustache', 'Party Hat': 'hat', 'Dog': 'dog', 'Googly Eyes': 'googly' };
  const FUNNY = ['Big Eyes', 'Tiny Mouth', 'Big Head', 'Squash'];
  const LOOKS = [...Object.keys(STICKERS), ...FUNNY, 'Face Swap'];
  const BIG = 0.07;  // eye to eye, as a share of the photo's shorter side, for a face big enough to warp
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
  // big: how many faces are big enough for a funny face
  function pickLook(big, rnd = Math.random) {
    const can = LOOKS.filter(l => l !== lastLook && (STICKERS[l] || (FUNNY.includes(l) && big > 0) || (l === 'Face Swap' && big > 1)));
    lastLook = can[Math.floor(rnd() * can.length)];
    return lastLook;
  }
  // What each face gets for a look: the look itself, or null (a small face in a funny-face photo is left as it is).
  function assign(look, bigs) {
    return bigs.map(b => (STICKERS[look] || look === 'Face Swap' || b) ? look : null);
  }
  function isBig(F) { return F.d >= BIG * Math.min(cv.width, cv.height); }
  function paint(look) {
    const F = faces.map((f, i) => Object.assign(frame(f), { i }));
    const gets = assign(look, F.map(isBig)), on = F.filter((x, k) => gets[k]);
    if (look === 'Face Swap') swapFaces();
    else if (WARPS[look]) warp(on.flatMap(WARPS[look]));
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
      notes.push(faces.length ? 'silly: ' + paint(pickLook(faces.filter(f => isBig(frame(f))).length)) : 'silly: no face found');
    }
    return { src: cv.toDataURL('image/jpeg', 0.92), note: notes.join(', '), width: cv.width, height: cv.height, faces: p.silly ? faces.length : null };
  }

  window.Silly = { prepare, load, pickLook, assign, LOOKS };
})();
