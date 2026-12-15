(() => {
  "use strict";
  const $ = (s) => document.querySelector(s),
    $$ = (s) => [...document.querySelectorAll(s)];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.documentElement.classList.add("js");
  const nav = $("#nav"),
    menu = $("#menu");
  function navState() {
    nav.classList.toggle("scrolled", scrollY > 24);
  }
  addEventListener("scroll", navState, { passive: true });
  navState();
  function closeMenu() {
    nav.classList.remove("open");
    menu.setAttribute("aria-expanded", "false");
    menu.textContent = "☰";
  }
  menu.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "×" : "☰";
  });
  $$(".navlinks a").forEach((a) => a.addEventListener("click", closeMenu));
  const sections = $$("main section[id]");
  const spy = () => {
    let id = "home";
    for (const s of sections) {
      if (!s.hidden && s.getBoundingClientRect().top <= innerHeight * 0.38)
        id = s.id;
    }
    $$(".navlinks a").forEach((a) =>
      a.classList.toggle("active", a.hash === "#" + id),
    );
  };
  addEventListener("scroll", spy, { passive: true });
  spy();
  const io = new IntersectionObserver(
    (entries) =>
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("visible");
          io.unobserve(e.target);
        }
      }),
    { threshold: 0.08 },
  );
  $$(".reveal").forEach((el) => {
    if (reduced) el.classList.add("visible");
    else io.observe(el);
  });
  // Refract the original hero artwork itself, using an inverse texture-coordinate map.
  const hero = $("#home"),
    canvas = $("#waves"),
    logo = $("#heroLogo");
  if (!canvas) return;
  const ctx = canvas.getContext("2d", { alpha: false });
  canvas.dataset.renderer = "fluid-flow-texture";
  let w = 1,
    h = 1,
    px = 0.5,
    py = 0.5,
    tx = 0.5,
    ty = 0.5,
    visible = true,
    frame = 0,
    lastPoint = -100,
    prevX = -1,
    prevY = -1,
    strokes = [],
    startTime = performance.now(),
    lastDraw = 0,
    texture = null,
    output = null,
    dxs = null,
    dys = null;
  const tex = new Image();
  tex.onload = () => {
    const off = document.createElement("canvas");
    off.width = tex.width;
    off.height = tex.height;
    const c = off.getContext("2d");
    c.drawImage(tex, 0, 0);
    texture = c.getImageData(0, 0, tex.width, tex.height).data;
    draw(performance.now());
  };
  tex.src = canvas.dataset.texture;
  const cell = 6;
  let gw = 0,
    gh = 0;
  function size() {
    const r = hero.getBoundingClientRect(),
      scale = Math.min(1, 840 / r.width, 560 / r.height);
    w = Math.max(1, Math.round(r.width * scale));
    h = Math.max(1, Math.round(r.height * scale));
    canvas.width = w;
    canvas.height = h;
    gw = Math.ceil(w / cell) + 2;
    gh = Math.ceil(h / cell) + 2;
    dxs = new Float32Array(gw * gh);
    dys = new Float32Array(gw * gh);
    output = ctx.createImageData(w, h);
    draw(performance.now());
  }
  // Pointer movement imparts momentum to the pigment. Broad, overlapping wakes
  // drift downstream and decay; no oscillating ring is painted or sampled.
  function pointer(e, force = false) {
    if (reduced) return;
    const r = hero.getBoundingClientRect();
    tx = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    ty = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
    const now = performance.now();
    if (prevX < 0) {
      prevX = tx;
      prevY = ty;
      lastPoint = now;
    }
    const mx = ((tx - prevX) * r.width) / r.height,
      my = ty - prevY,
      dist = Math.hypot(mx, my);
    if (force || (now - lastPoint > 35 && dist > 0.009)) {
      const speed = Math.min(1, dist / 0.105),
        len = Math.max(0.0001, dist);
      strokes.unshift({
        x: tx,
        y: ty,
        t: (now - startTime) * 0.001,
        vx: mx / len,
        vy: my / len,
        power: force ? 0.72 : 0.32 + 0.68 * speed,
        press: force,
      });
      strokes = strokes.slice(0, 22);
      lastPoint = now;
      prevX = tx;
      prevY = ty;
    }
  }
  hero.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "touch" || e.buttons) pointer(e);
  });
  hero.addEventListener("pointerdown", (e) => pointer(e, true));
  hero.addEventListener("pointerleave", () => {
    prevX = prevY = -1;
    tx = ty = 0.5;
  });
  function draw(now) {
    const t = reduced ? 0 : (now - startTime) * 0.001;
    px += (tx - px) * 0.12;
    py += (ty - py) * 0.12;
    if (!texture || !output) {
      ctx.fillStyle = "#0b161b";
      ctx.fillRect(0, 0, w, h);
      return;
    }
    const tw = tex.width,
      th = tex.height,
      aspect = w / h,
      src = texture,
      out = output.data;
    const cropX = Math.min(1, aspect / (tw / th)) * 0.94,
      cropY = Math.min(1, tw / th / aspect) * 0.94;
    strokes = strokes.filter((r) => t - r.t < 2.6);
    const live = reduced ? [] : strokes;
    // Low-frequency ambient movement plus directional, advected wakes. Sample the
    // original texture through this field: all artwork moves as one material.
    for (let iy = 0; iy < gh; iy++)
      for (let ix = 0; ix < gw; ix++) {
        const u = (ix * cell) / w,
          v = (iy * cell) / h;
        let dx = 0,
          dy = 0;
        if (!reduced) {
          dx =
            (Math.sin(v * 5.7 + u * 2.2 + t * 0.55) * 0.009 +
              Math.sin(v * 9.2 - t * 0.35) * 0.003) /
            aspect;
          dy = Math.cos(u * 6.8 + v * 2.1 - t * 0.42) * 0.009;
        }
        for (const r of live) {
          const age = t - r.t;
          if (age < 0) continue;
          const travel = 0.12 * (1 - Math.exp(-age * 1.7));
          const rx = (u - r.x) * aspect - r.vx * travel,
            ry = v - r.y - r.vy * travel;
          const sigma = 0.13 + age * 0.045;
          const env =
            Math.exp(-(rx * rx + ry * ry) / (2 * sigma * sigma)) *
            Math.exp(-age * 1.85) *
            Math.min(1, age / 0.065) *
            r.power;
          if (r.press) {
            const d = Math.hypot(rx, ry);
            const push = (0.025 * env) / (d + 0.1);
            dx -= (rx * push) / aspect;
            dy -= ry * push;
          } else {
            const side = -ry * r.vx + rx * r.vy;
            const curl = 0.1 * side * env;
            dx += (-r.vx * 0.038 * env - r.vy * curl) / aspect;
            dy += -r.vy * 0.038 * env + r.vx * curl;
          }
        }
        const i = iy * gw + ix;
        dxs[i] = (Math.tanh((dx * aspect) / 0.055) * 0.055) / aspect;
        dys[i] = Math.tanh(dy / 0.055) * 0.055;
      }
    for (let yy = 0; yy < h; yy++) {
      const gy = yy / cell,
        iy = Math.floor(gy),
        fy = gy - iy;
      for (let xx = 0; xx < w; xx++) {
        const gx = xx / cell,
          ix = Math.floor(gx),
          fx = gx - ix,
          i = iy * gw + ix;
        const a = (1 - fx) * (1 - fy),
          b = fx * (1 - fy),
          c = (1 - fx) * fy,
          d = fx * fy;
        const du =
            dxs[i] * a + dxs[i + 1] * b + dxs[i + gw] * c + dxs[i + gw + 1] * d,
          dv =
            dys[i] * a + dys[i + 1] * b + dys[i + gw] * c + dys[i + gw + 1] * d;
        let u = (xx / w - 0.5 + du) * cropX + 0.5,
          v = (yy / h - 0.5 + dv) * cropY + 0.5;
        // Mirror at the outer edge instead of stretching a single edge pixel.
        u = Math.abs(u);
        v = Math.abs(v);
        if (u > 1) u = 2 - u;
        if (v > 1) v = 2 - v;
        const sx = u * (tw - 1),
          sy = v * (th - 1),
          x0 = Math.floor(sx),
          y0 = Math.floor(sy),
          fx2 = sx - x0,
          fy2 = sy - y0;
        const j = (y0 * tw + x0) * 4,
          jx = (y0 * tw + Math.min(tw - 1, x0 + 1)) * 4,
          jy = (Math.min(th - 1, y0 + 1) * tw + x0) * 4,
          jxy = (Math.min(th - 1, y0 + 1) * tw + Math.min(tw - 1, x0 + 1)) * 4,
          k = (yy * w + xx) * 4;
        const A = (1 - fx2) * (1 - fy2),
          B = fx2 * (1 - fy2),
          C = (1 - fx2) * fy2,
          D = fx2 * fy2;
        for (let ch = 0; ch < 3; ch++)
          out[k + ch] =
            src[j + ch] * A +
            src[jx + ch] * B +
            src[jy + ch] * C +
            src[jxy + ch] * D;
        out[k + 3] = 255;
      }
    }
    ctx.putImageData(output, 0, 0);
    if (!reduced)
      logo.style.transform = `perspective(1100px) translate3d(${(px - 0.5) * 13}px,${(0.5 - py) * 10}px,0) rotateY(${(px - 0.5) * 5}deg) rotateX(${(0.5 - py) * 4}deg)`;
  }
  function loop(now) {
    if (!visible || document.hidden || reduced) {
      frame = 0;
      return;
    }
    if (now - lastDraw >= 30) {
      draw(now);
      lastDraw = now;
    }
    frame = requestAnimationFrame(loop);
  }
  function restart() {
    if (!frame && visible && !document.hidden && !reduced)
      frame = requestAnimationFrame(loop);
  }
  new ResizeObserver(size).observe(hero);
  new IntersectionObserver((es) => {
    visible = es[0].isIntersecting;
    if (visible) restart();
  }).observe(hero);
  document.addEventListener("visibilitychange", restart);
  size();
  restart();
})();
