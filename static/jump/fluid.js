// Homepage hero: a small GPU fluid simulation. The pointer pushes ink through
// the water and the ink uncovers the next painting. Without WebGL2, or with
// reduced motion, the painting set as the hero's CSS background stays in place.
(() => {
  "use strict";
  const hero = document.querySelector("#home");
  const canvas = document.querySelector("#waves");
  const logo = document.querySelector("#heroLogo");
  if (!hero || !canvas || matchMedia("(prefers-reduced-motion: reduce)").matches)
    return;

  const SIM = 128; // velocity grid, short side
  const INK = 512; // ink grid, short side
  const PRESSURE_STEPS = 14;
  const COVERED = 0.62; // share uncovered before the water finishes the job
  const FINISH = 1.6; // seconds to uncover the rest
  const IDLE = 2.5; // seconds without a pointer before the current moves itself

  const VERTEX = `#version 300 es
    in vec2 corner; out vec2 uv;
    void main() { uv = corner * .5 + .5; gl_Position = vec4(corner, 0., 1.); }`;
  const HEAD = `#version 300 es
    precision highp float; precision highp sampler2D;
    in vec2 uv; out vec4 color;`;
  const SHADERS = {
    splat: `uniform sampler2D field; uniform float aspect, radius; uniform vec2 from, to; uniform vec4 value;
      void main() {
        vec2 p = uv - from, d = to - from; p.x *= aspect; d.x *= aspect;
        float along = clamp(dot(p, d) / max(dot(d, d), 1e-8), 0., 1.);
        p -= d * along;
        color = texture(field, uv) + value * exp(-dot(p, p) / radius);
      }`,
    advect: `uniform sampler2D velocity, field; uniform float dt, aspect, fade, limit;
      void main() {
        vec2 v = texture(velocity, uv).xy; v.x /= aspect;
        color = min(texture(field, uv - v * dt) * fade, vec4(limit));
      }`,
    curl: `uniform sampler2D velocity; uniform vec2 texel;
      void main() {
        float l = texture(velocity, uv - vec2(texel.x, 0.)).y, r = texture(velocity, uv + vec2(texel.x, 0.)).y;
        float b = texture(velocity, uv - vec2(0., texel.y)).x, t = texture(velocity, uv + vec2(0., texel.y)).x;
        color = vec4(r - l - t + b, 0., 0., 1.);
      }`,
    swirl: `uniform sampler2D velocity, curl; uniform vec2 texel; uniform float dt, strength;
      void main() {
        float l = texture(curl, uv - vec2(texel.x, 0.)).x, r = texture(curl, uv + vec2(texel.x, 0.)).x;
        float b = texture(curl, uv - vec2(0., texel.y)).x, t = texture(curl, uv + vec2(0., texel.y)).x;
        vec2 force = vec2(abs(t) - abs(b), abs(l) - abs(r));
        force *= strength * texture(curl, uv).x / (length(force) + 1e-4);
        color = vec4(clamp(texture(velocity, uv).xy + force * dt, -4., 4.), 0., 1.);
      }`,
    divergence: `uniform sampler2D velocity; uniform vec2 texel;
      void main() {
        vec2 c = texture(velocity, uv).xy;
        float l = texture(velocity, uv - vec2(texel.x, 0.)).x, r = texture(velocity, uv + vec2(texel.x, 0.)).x;
        float b = texture(velocity, uv - vec2(0., texel.y)).y, t = texture(velocity, uv + vec2(0., texel.y)).y;
        if (uv.x < texel.x) l = -c.x; if (uv.x > 1. - texel.x) r = -c.x;
        if (uv.y < texel.y) b = -c.y; if (uv.y > 1. - texel.y) t = -c.y;
        color = vec4(.5 * (r - l + t - b), 0., 0., 1.);
      }`,
    pressure: `uniform sampler2D pressure, divergence; uniform vec2 texel;
      void main() {
        float sum = texture(pressure, uv - vec2(texel.x, 0.)).x + texture(pressure, uv + vec2(texel.x, 0.)).x
          + texture(pressure, uv - vec2(0., texel.y)).x + texture(pressure, uv + vec2(0., texel.y)).x;
        color = vec4((sum - texture(divergence, uv).x) * .25, 0., 0., 1.);
      }`,
    project: `uniform sampler2D pressure, velocity; uniform vec2 texel;
      void main() {
        float l = texture(pressure, uv - vec2(texel.x, 0.)).x, r = texture(pressure, uv + vec2(texel.x, 0.)).x;
        float b = texture(pressure, uv - vec2(0., texel.y)).x, t = texture(pressure, uv + vec2(0., texel.y)).x;
        color = vec4(texture(velocity, uv).xy - .5 * vec2(r - l, t - b), 0., 1.);
      }`,
    measure: `uniform sampler2D ink;
      void main() { color = vec4(smoothstep(.12, .5, texture(ink, uv).x)); }`,
    show: `uniform sampler2D ink, velocity, now, next; uniform vec2 texel, nowFit, nextFit; uniform float time, fill, aspect;
      float cover(vec2 p) { return max(smoothstep(.12, .5, texture(ink, p).x), fill); }
      vec3 look(sampler2D art, vec2 p, vec2 fit) {
        p = (p - .5) * fit * .94 + .5;
        return texture(art, vec2(p.x, 1. - p.y)).rgb;
      }
      void main() {
        float mask = cover(uv);
        vec2 e = texel * 2.5;
        // The ink's edge acts as the curved lip of the water.
        vec2 lip = vec2(cover(uv + vec2(e.x, 0.)) - cover(uv - vec2(e.x, 0.)),
                        cover(uv + vec2(0., e.y)) - cover(uv - vec2(0., e.y)));
        vec2 push = texture(velocity, uv).xy;
        push /= 1. + length(push);
        vec2 swell = vec2(sin(uv.y * 5.7 + uv.x * 2.2 + time * .55) * .009 + sin(uv.y * 9.2 - time * .35) * .003,
                          cos(uv.x * 6.8 + uv.y * 2.1 - time * .42) * .009);
        vec2 bend = swell - push * .075 - lip * .035;
        bend.x /= aspect;
        vec3 art = mix(look(now, uv + bend, nowFit), look(next, uv + bend, nextFit), mask);
        float glint = pow(clamp(dot(lip, normalize(vec2(-.6, .8))), 0., 1.), 1.6);
        float shade = clamp(dot(lip, normalize(vec2(.6, -.8))), 0., 1.);
        art = art * (1. - shade * .45) + vec3(.80, .93, .92) * glint * .38;
        color = vec4(art, 1.);
      }`,
  };

  let gl, programs, art, fields, covered;
  let width = 1, height = 1, aspect = 1, quality = 1;
  let frame = 0, last = 0, clock = 0, visible = true, ready = false, still = false;
  let current = 0, fill = 0, finishing = false, measured = false, ticks = 0, slow = 0;
  let pointer = null, lastMove = -Infinity, drift = null;

  function program(source) {
    const made = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, HEAD + source]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      gl.attachShader(made, shader);
    }
    gl.bindAttribLocation(made, 0, "corner");
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS))
      throw new Error(gl.getProgramInfoLog(made) || "Hero shader failed");
    const at = {};
    const total = gl.getProgramParameter(made, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < total; i++) {
      const info = gl.getActiveUniform(made, i);
      at[info.name] = { where: gl.getUniformLocation(made, info.name), type: info.type };
    }
    return { made, at };
  }

  function target(w, h, precise = true) {
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, precise ? gl.RGBA16F : gl.RGBA8, w, h, 0, gl.RGBA,
      precise ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
    for (const [key, value] of [
      [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    ]) gl.texParameteri(gl.TEXTURE_2D, key, value);
    const buffer = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, buffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE)
      throw new Error("Hero needs renderable half-float textures");
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    return { texture, buffer, w, h };
  }
  const pair = (w, h) => ({ read: target(w, h), write: target(w, h) });
  function wipe(field) {
    for (const side of [field.read, field.write]) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, side.buffer);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  }

  // Draw one full-screen pass. `into` may be a pair, a single target or the canvas (null).
  function pass(name, into, values) {
    const { made, at } = programs[name];
    gl.useProgram(made);
    let unit = 0;
    for (const key in values) {
      if (!at[key]) continue;
      const { where, type } = at[key], value = values[key];
      if (type === gl.SAMPLER_2D) {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, value);
        gl.uniform1i(where, unit++);
      } else if (type === gl.FLOAT) gl.uniform1f(where, value);
      else if (type === gl.FLOAT_VEC2) gl.uniform2f(where, ...value);
      else gl.uniform4f(where, ...value);
    }
    const out = into?.write || into;
    gl.bindFramebuffer(gl.FRAMEBUFFER, out ? out.buffer : null);
    gl.viewport(0, 0, out ? out.w : width, out ? out.h : height);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (into?.write) [into.read, into.write] = [into.write, into.read];
  }

  function painting(url) {
    const entry = { texture: null, ratio: 1 };
    const image = new Image();
    image.onload = () => {
      if (gl.isContextLost()) return;
      entry.texture = gl.createTexture();
      entry.ratio = image.naturalWidth / image.naturalHeight;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, entry.texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT);
      wake();
    };
    image.src = url;
    return entry;
  }

  function grid(short) {
    return aspect > 1 ? [Math.round(short * aspect), short] : [short, Math.round(short / aspect)];
  }
  function size() {
    const box = hero.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const scale = Math.min(devicePixelRatio || 1, 1.5, 1920 / box.width) * quality;
    const w = Math.round(box.width * scale), h = Math.round(box.height * scale);
    if (w === width && h === height) return;
    const before = aspect;
    width = canvas.width = w;
    height = canvas.height = h;
    aspect = w / h;
    // Mobile browser bars change the height slightly while scrolling. Keep the water then.
    if (!fields || Math.abs(aspect / before - 1) > 0.2) {
      if (fields)
        for (const side of [fields.velocity, fields.ink, fields.pressure].flatMap((f) => [f.read, f.write])
          .concat(fields.curl, fields.divergence)) {
          gl.deleteTexture(side.texture);
          gl.deleteFramebuffer(side.buffer);
        }
      const sim = grid(SIM), ink = grid(INK);
      fields = {
        velocity: pair(...sim), pressure: pair(...sim), ink: pair(...ink),
        curl: target(...sim), divergence: target(...sim),
      };
    }
    if (ready) render();
  }

  function stroke(from, to, dt, strength = 1, amount = 1) {
    let vx = ((to.x - from.x) * aspect) / dt, vy = (to.y - from.y) / dt;
    const speed = Math.hypot(vx, vy), cap = Math.min(1, 2.6 / (speed || 1));
    vx *= cap * strength;
    vy *= cap * strength;
    const small = Math.min(1, aspect); // keep the brush in proportion on phones
    const line = { aspect, from: [from.x, from.y], to: [to.x, to.y] };
    pass("splat", fields.velocity, { ...line, field: fields.velocity.read.texture,
      radius: 0.0035 * small, value: [vx * 0.55, vy * 0.55, 0, 0] });
    pass("splat", fields.ink, { ...line, field: fields.ink.read.texture,
      radius: 0.0042 * small, value: [Math.min(0.55, 0.12 + speed * 0.3) * amount, 0, 0, 0] });
  }

  // With no pointer (phones, or a resting mouse) a slow current uncovers the painting.
  function wander(dt) {
    const t = clock * 0.62;
    const to = {
      x: 0.5 + 0.4 * Math.sin(t * 1.13 + 0.6) + 0.07 * Math.sin(t * 3.1),
      y: 0.5 + 0.34 * Math.sin(t * 1.71 + 2.1) + 0.08 * Math.cos(t * 2.7),
    };
    if (drift) {
      drift.ease = Math.min(1, drift.ease + dt * 0.6); // rise gently rather than appear
      stroke(drift, to, dt, 0.9 * drift.ease, drift.ease);
    }
    drift = { ...to, ease: drift?.ease || 0 };
  }

  function step(dt) {
    const { velocity, pressure, ink, curl, divergence } = fields;
    const texel = [1 / curl.w, 1 / curl.h];
    if (pointer?.to) {
      stroke(pointer.from, pointer.to, Math.max(dt, 0.012));
      pointer = { from: pointer.to, to: null };
    }
    if (clock - lastMove > IDLE) wander(dt);
    else drift = null;

    pass("curl", curl, { velocity: velocity.read.texture, texel });
    pass("swirl", velocity, { velocity: velocity.read.texture, curl: curl.texture, texel, dt, strength: 5 });
    pass("divergence", divergence, { velocity: velocity.read.texture, texel });
    for (let i = 0; i < PRESSURE_STEPS; i++)
      pass("pressure", pressure, { pressure: pressure.read.texture, divergence: divergence.texture, texel });
    pass("project", velocity, { pressure: pressure.read.texture, velocity: velocity.read.texture, texel });
    pass("advect", velocity, { velocity: velocity.read.texture, field: velocity.read.texture,
      dt, aspect, fade: Math.exp(-dt * 0.95), limit: 4 });
    pass("advect", ink, { velocity: velocity.read.texture, field: ink.read.texture, dt, aspect, fade: 1, limit: 1 });

    if (finishing) {
      fill = Math.min(1, fill + dt / FINISH);
      if (fill === 1) {
        // The uncovered painting becomes the surface and the water starts clean.
        current = (current + 1) % art.length;
        wipe(ink);
        fill = 0;
        finishing = measured = false;
      }
    } else if (++ticks % 24 === 0 && art[(current + 2) % art.length].texture) {
      pass("measure", covered, { ink: ink.read.texture });
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, covered.copy);
      gl.readPixels(0, 0, covered.w, covered.h, gl.RGBA, gl.UNSIGNED_BYTE, 0);
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
      measured = true;
    } else if (measured && ticks % 24 === 12) {
      // Collected half a cycle later, so the page never waits for the GPU.
      const cells = new Uint8Array(covered.w * covered.h * 4);
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, covered.copy);
      gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, cells);
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
      measured = false;
      let sum = 0;
      for (let i = 0; i < cells.length; i += 4) sum += cells[i];
      finishing = sum / (255 * covered.w * covered.h) > COVERED;
    }
  }

  function render() {
    const now = art[current], next = art[(current + 1) % art.length];
    const fit = ({ ratio }) => [Math.min(1, aspect / ratio), Math.min(1, ratio / aspect)];
    pass("show", null, {
      ink: fields.ink.read.texture, velocity: fields.velocity.read.texture,
      now: now.texture, next: next.texture, nowFit: fit(now), nextFit: fit(next),
      texel: [1 / fields.ink.read.w, 1 / fields.ink.read.h],
      time: clock, fill: fill * fill * (3 - 2 * fill), aspect,
    });
  }

  function loop(stamp) {
    frame = 0;
    if (!visible || document.hidden || still || gl.isContextLost()) {
      last = 0;
      return;
    }
    const gap = last ? (stamp - last) / 1000 : 0;
    last = stamp;
    if (gap > 0) {
      // On slow graphics hardware give up sharpness first, then motion.
      // Phones in low-power mode run at 30 frames a second, which is fine.
      slow = gap > 0.042 ? slow + 1 : Math.max(0, slow - 1);
      if (slow > 30) {
        slow = 0;
        if (quality < 0.5) {
          still = true;
          canvas.classList.remove("ready");
          return;
        }
        quality *= 0.7;
        size();
      }
      const dt = Math.min(gap, 1 / 30);
      clock += dt;
      step(dt);
      render();
      if (!ready) {
        ready = true;
        canvas.classList.add("ready");
      }
    }
    frame = requestAnimationFrame(loop);
  }
  function wake() {
    if (!frame && visible && !still && !document.hidden && art?.[0].texture && art[1].texture)
      frame = requestAnimationFrame(loop);
  }

  function start() {
    fields = covered = null;
    ready = false;
    width = height = 1;
    current = fill = 0;
    finishing = measured = false;
    // Allow half-float render targets where only the narrower extension exists.
    gl.getExtension("EXT_color_buffer_float") || gl.getExtension("EXT_color_buffer_half_float");
    programs = {};
    for (const name in SHADERS) programs[name] = program(SHADERS[name]);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    covered = target(16, 9, false);
    covered.copy = gl.createBuffer();
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, covered.copy);
    gl.bufferData(gl.PIXEL_PACK_BUFFER, covered.w * covered.h * 4, gl.STREAM_READ);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    art = canvas.dataset.paintings.split(" ").map(painting);
    size();
  }

  function track(event) {
    const box = hero.getBoundingClientRect();
    const at = {
      x: (event.clientX - box.left) / box.width,
      y: 1 - (event.clientY - box.top) / box.height,
    };
    if (event.pointerType !== "touch")
      logo.style.transform =
        `perspective(1100px) translate3d(${(at.x - 0.5) * 13}px,${(at.y - 0.5) * 10}px,0) ` +
        `rotateY(${(at.x - 0.5) * 5}deg) rotateX(${(at.y - 0.5) * 4}deg)`;
    lastMove = clock;
    pointer = pointer ? { from: pointer.from, to: at } : { from: at, to: null };
  }
  const release = () => { pointer = null; };

  gl = canvas.getContext("webgl2", {
    alpha: false, antialias: false, depth: false, stencil: false,
    failIfMajorPerformanceCaveat: true, // no software rendering: keep the still painting
  });
  if (!gl) return;
  try {
    start();
  } catch (error) {
    console.warn("Hero animation disabled:", error);
    return;
  }
  hero.addEventListener("pointermove", track, { passive: true });
  hero.addEventListener("pointerdown", (event) => { release(); track(event); }, { passive: true });
  hero.addEventListener("pointerleave", () => { release(); logo.style.transform = ""; });
  hero.addEventListener("pointercancel", release);
  canvas.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    canvas.classList.remove("ready");
  });
  canvas.addEventListener("webglcontextrestored", () => {
    try {
      start();
    } catch (error) {
      console.warn("Hero animation disabled:", error);
    }
  });
  new ResizeObserver(() => { if (!gl.isContextLost()) size(); }).observe(hero);
  new IntersectionObserver((entries) => {
    visible = entries[entries.length - 1].isIntersecting;
    wake();
  }).observe(hero);
  document.addEventListener("visibilitychange", wake);
})();
