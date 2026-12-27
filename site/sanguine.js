(function () {
  "use strict";

  // The numbers in MODES, LUMA and SLOTS come from core/look.blood and core/day.blood.
  // tools/site_tests.mjs fails when they differ.
  const LUMA = [0.2126, 0.7152, 0.0722];

  const MODES = {
    true: { name: "True color", white: [1.0, 1.0, 1.0], gray: 0, dim: 0, dark: false },
    newsprint: { name: "Newsprint", white: [0.96, 0.877, 0.763], gray: 100, dim: 4, dark: false },
    dusk: { name: "Dusk", white: [1.0, 0.79, 0.53], gray: 50, dim: 0, dark: false },
    lamp: { name: "Lamp", white: [1.0, 0.7, 0.35], gray: 100, dim: 0, dark: false },
    candle: { name: "Candle", white: [0.7, 0.38, 0.0], gray: 100, dim: 30, dark: true },
    darkroom: { name: "Darkroom", white: [0.8, 0.0, 0.0], gray: 100, dim: 20, dark: true }
  };

  const SLOTS = [
    { minute: 420, mode: "newsprint" },
    { minute: 1140, mode: "lamp" },
    { minute: 1320, mode: "candle" }
  ];

  const DAY = 1440;
  const TOP = { gray: 100, dim: 90 };

  // Every `now` and `at` is a local minute counted from the start of 1970, as in core/day.blood.
  const since = (slot, now) => (now - slot.minute) % DAY;
  const slotAt = (now) => SLOTS.reduce((best, s) => (since(s, now) < since(best, now) ? s : best));
  const nextStart = (now) => SLOTS.reduce((best, s) => (since(s, now) > since(best, now) ? s : best)).minute;
  const slotStarted = (at, now) => SLOTS.some((s) => since(s, now) < now - at);

  function clock(minute) {
    const h = Math.floor(minute / 60) % 24;
    return `${h % 12 || 12}:${String(minute % 60).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
  }

  const light = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

  function blend(mode, dials) {
    const m = MODES[mode];
    const gray = dials.gray / 100;
    const bright = (100 - dials.dim) / (100 - m.dim);
    return [0, 1, 2].flatMap((to) =>
      [0, 1, 2].map((from) => light(m.white[to] * bright) * (gray * LUMA[from] + (1 - gray) * (to === from ? 1 : 0)))
    );
  }

  const start = () => ({
    on: true,
    peek: false,
    follow: true,
    pick: null,
    dials: Object.fromEntries(Object.entries(MODES).map(([k, m]) => [k, { gray: m.gray, dim: m.dim }]))
  });

  function modeAt(s, now) {
    if (s.pick && !(s.follow && slotStarted(s.pick.at, now))) return s.pick.mode;
    return slotAt(now).mode;
  }

  function press(s, act, now) {
    switch (act.kind) {
      case "power": return { ...s, on: !s.on, peek: false };
      case "quit": return { ...s, on: false, peek: false };
      case "choose": return { ...s, on: true, peek: false, pick: { mode: act.mode, at: now } };
      case "peek": return s.on ? { ...s, peek: !s.peek } : s;
      // Turning the schedule off keeps the mode that is showing.
      case "follow": return { ...s, follow: !s.follow, pick: s.follow ? { mode: modeAt(s, now), at: now } : null };
      case "turn": {
        const mode = modeAt(s, now);
        const to = Math.max(0, Math.min(TOP[act.dial], Math.round(act.to)));
        return { ...s, dials: { ...s.dials, [mode]: { ...s.dials[mode], [act.dial]: to } } };
      }
    }
  }

  function toQuery(s, now) {
    const q = new URLSearchParams();
    const mode = modeAt(s, now);
    if (!s.on) q.set("on", "0");
    if (s.peek) q.set("peek", "1");
    if (!s.follow) q.set("follow", "0");
    if (s.pick && s.pick.mode === mode) q.set("mode", mode);
    for (const dial of ["gray", "dim"]) {
      if (s.dials[mode][dial] !== MODES[mode][dial]) q.set(dial, s.dials[mode][dial]);
    }
    return q.toString();
  }

  function fromQuery(search, now) {
    const q = new URLSearchParams(search);
    let s = start();
    if (Object.hasOwn(MODES, q.get("mode") ?? "")) s = press(s, { kind: "choose", mode: q.get("mode") }, now);
    if (q.get("follow") === "0") s = { ...s, follow: false, pick: s.pick ?? { mode: modeAt(s, now), at: now } };
    if (modeAt(s, now) !== "true") {
      for (const dial of ["gray", "dim"]) {
        if (/^\d+$/.test(q.get(dial) ?? "")) s = press(s, { kind: "turn", dial, to: Number(q.get(dial)) }, now);
      }
    }
    if (q.get("on") === "0") s = press(s, { kind: "quit" }, now);
    if (q.get("peek") === "1") s = press(s, { kind: "peek" }, now);
    return s;
  }

  if (typeof module !== "undefined") {
    module.exports = { MODES, SLOTS, LUMA, blend, clock, nextStart, start, modeAt, press, toQuery, fromQuery };
    return;
  }

  const all = (selector) => [...document.querySelectorAll(selector)];
  const one = (selector) => document.querySelector(selector);
  const root = document.documentElement;
  const page = one("#page-tint");
  const matrix = one("#sg-matrix");
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  function wallMinute() {
    const d = new Date();
    return Math.floor(d.getTime() / 60000) - d.getTimezoneOffset();
  }

  let state = fromQuery(location.search, wallMinute());

  // ---- The menu ----

  const SAME = [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const value = (x) => (x <= 0.0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - 0.055);

  /** What `n` turns the drawn color `rgb` into, both as 0 to 255. */
  function tint(n, rgb) {
    const l = rgb.map((v) => light(v / 255));
    return [0, 3, 6].map((r) => Math.round(255 * Math.min(1, value(n[r] * l[0] + n[r + 1] * l[1] + n[r + 2] * l[2]))));
  }

  function words(mode, now) {
    const name = MODES[mode].name;
    const until = clock(nextStart(now));
    if (!state.on) return ["Off", "Sanguine is off. This page shows true color."];
    if (state.peek) return ["True color until you press the shortcut again", `Showing true color. Press Show true color again to bring ${name} back.`];
    if (!state.follow) return [`${name} until you change it`, `This page is in ${name} until you change it.`];
    if (state.pick) return [`${name} until ${until}`, `You picked ${name}. It lasts until ${until}.`];
    return [`${name} until ${until}`, `It is ${clock(now % DAY)}. This page is in ${name} until ${until}.`];
  }

  // The filter goes on each window instead of the whole page. A moving picture then redraws only the
  // window it is in, and the desktop between them, which moves too, is painted already tinted.
  const tinted = all(".menubar, .window, .menu-stage, .site-footer");

  function render() {
    const now = wallMinute();
    const mode = modeAt(state, now);
    const live = state.on && !state.peek && mode !== "true";
    const dials = state.dials[mode];
    const dark = live && MODES[mode].dark;
    const n = live ? blend(mode, dials) : SAME;

    matrix.setAttribute("values", [0, 3, 6].map((r) => `${n[r]} ${n[r + 1]} ${n[r + 2]} 0 0`).join(" ") + " 0 0 0 1 0");
    for (const el of tinted) el.style.filter = live ? "url(#sg-filter)" : "";
    root.toggleAttribute("data-dark", dark);
    desk.dress(
      dark
        ? { ground: tint(n, [11, 11, 11]), grain: tint(n, [58, 58, 56]), red: tint(n, [204, 0, 0]), ink: tint(n, [255, 255, 255]) }
        : { ground: tint(n, [242, 241, 238]), grain: tint(n, [214, 211, 204]), red: tint(n, [204, 0, 0]), ink: tint(n, [11, 11, 11]) }
    );

    one("[data-sg-glyph]").dataset.sgGlyph = !state.on ? "off" : live ? "on" : "peek";
    one("[data-sg-clock]").textContent = clock(now % DAY);
    for (const b of all("[data-sg-mode]")) b.setAttribute("aria-pressed", state.on && b.dataset.sgMode === mode);
    one('[data-sg-act="power"]').setAttribute("aria-pressed", state.on);
    one('[data-sg-act="follow"]').setAttribute("aria-pressed", state.follow);
    const peek = one('[data-sg-act="peek"]');
    peek.setAttribute("aria-pressed", state.peek);
    peek.disabled = !state.on;
    for (const input of all("[data-sg-dial]")) {
      const dial = input.dataset.sgDial;
      input.value = dials[dial];
      input.disabled = !live;
      input.style.setProperty("--at", dials[dial] / TOP[dial]);
      one(`[data-sg-out="${dial}"]`).textContent = dials[dial];
    }
    const [status, line] = words(mode, now);
    one("[data-sg-status]").textContent = status;
    one("[data-sg-now]").textContent = line;
    drop.paint();
    word.paint();
    shownMode = live ? mode : "true";
  }

  let shownMode = null;

  /** Renders, and when the mode on show changes, lets it spread from `from` as a dithered wave. */
  function show(from) {
    const now = wallMinute();
    const next = state.on && !state.peek ? modeAt(state, now) : "true";
    if (next === shownMode) return render();
    const box = from.getBoundingClientRect();
    const x = box.left + box.width / 2;
    const y = Math.max(0, Math.min(innerHeight, box.top + box.height / 2));
    if (calm.matches || !document.startViewTransition || document.hidden) return render();
    root.style.setProperty("--wave-x", `${x}px`);
    root.style.setProperty("--wave-y", `${y}px`);
    root.style.setProperty("--wave-reach", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`);
    // Turning the tint off draws it back into the control that did it.
    root.dataset.wave = next === "true" ? "in" : "out";
    document.startViewTransition(() => {
      desk.renew();
      render();
    }).ready.catch(() => {});
    desk.ripple(x, y, 1);
    drop.shake(9);
  }

  function keepUrl(how) {
    const q = toQuery(state, wallMinute());
    if (q !== location.search.slice(1)) history[how](null, "", location.pathname + (q && `?${q}`) + location.hash);
  }

  function act(action, from) {
    state = press(state, action, wallMinute());
    keepUrl("pushState");
    show(from);
  }

  function tick() {
    if (state.pick && state.follow && slotStarted(state.pick.at, wallMinute())) {
      state = { ...state, pick: null };
      keepUrl("replaceState");
    }
    show(one("[data-sg-clock]"));
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.sgMode) act({ kind: "choose", mode: b.dataset.sgMode }, b);
    if (b.dataset.sgAct) act({ kind: b.dataset.sgAct }, b);
    if (b.dataset.copy) {
      navigator.clipboard.writeText(one(b.dataset.copy).textContent.trim()).then(() => {
        b.textContent = "Copied";
        setTimeout(() => { b.textContent = "Copy"; }, 1400);
      });
    }
  });

  document.addEventListener("input", (e) => {
    const dial = e.target.dataset.sgDial;
    if (!dial) return;
    state = press(state, { kind: "turn", dial, to: Number(e.target.value) }, wallMinute());
    keepUrl("replaceState");
    render();
  });

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.altKey && e.metaKey && e.code === "Digit0") {
      e.preventDefault();
      act({ kind: "peek" }, one('[data-sg-act="peek"]'));
    }
  });

  // A link to a section fires this too, with the same query, and must not restart a pick.
  addEventListener("popstate", () => {
    const now = wallMinute();
    if (location.search.slice(1) !== toQuery(state, now)) state = fromQuery(location.search, now);
    show(one("[data-sg-clock]"));
  });

  // ---- Motion ----

  // Each moving picture is an object whose `step` answers whether it still moves. When none does,
  // no frame is asked for: everything comes to rest by itself a few seconds after the last nudge.
  const moving = new Set();
  let frame = 0;

  function wake(picture) {
    if (calm.matches) return;
    moving.add(picture);
    if (!frame) frame = requestAnimationFrame(run);
  }

  let last = 0;
  function run(now) {
    const dt = Math.min(0.05, (now - last) / 1000 || 0.016);
    last = now;
    for (const m of moving) if (calm.matches || !m.step(dt)) moving.delete(m);
    frame = moving.size ? requestAnimationFrame(run) : 0;
  }

  // The 8 by 8 ordered dither: a tone from 0 to 1 is lit where it is above the cell's threshold.
  const BAYER = (() => {
    let m = [[0]];
    while (m.length < 8) {
      const n = m.length;
      m = Array.from({ length: n * 2 }, (_, y) =>
        Array.from({ length: n * 2 }, (_, x) => 4 * m[y % n][x % n] + [[0, 2], [3, 1]][y < n ? 0 : 1][x < n ? 0 : 1])
      );
    }
    return Float32Array.from(m.flat(), (v) => (v + 0.5) / 64);
  })();
  const threshold = (x, y) => BAYER[(y & 7) * 8 + (x & 7)];

  // A canvas pixel is four bytes, red first, which reads as this number on every little-endian chip.
  const pixel = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;

  /** The desktop: slow dithered weather that takes ink from the pointer and rings from a press. */
  const desk = (() => {
    // Larger cells on a large screen keep the work per frame about the same.
    let CELL = 4;
    let canvas = one("#desk");
    let ctx = canvas.getContext("2d");
    const rings = [];
    let colors, w, h, image, out, ink, time = 0, energy = 0, wet = false;

    function size() {
      CELL = innerWidth * innerHeight > 2e6 ? 6 : 4;
      w = Math.ceil(innerWidth / CELL);
      h = Math.ceil(innerHeight / CELL);
      canvas.width = w;
      canvas.height = h;
      canvas.style.width = `${w * CELL}px`;
      canvas.style.height = `${h * CELL}px`;
      image = ctx.createImageData(w, h);
      out = new Uint32Array(image.data.buffer);
      ink = new Float32Array(w * h);
    }

    function draw() {
      const ground = pixel(colors.ground), grain = pixel(colors.grain), red = pixel(colors.red);
      const shift = scrollY * 0.12 / CELL;
      const wave = new Float32Array(w);
      for (let x = 0; x < w; x++) wave[x] = Math.sin(x * 0.021 + time * 0.5) * 2.2;
      for (let y = 0, i = 0; y < h; y++) {
        const yy = y + shift;
        for (let x = 0; x < w; x++, i++) {
          let tone = 0.4 + 0.2 * Math.sin(x * 0.037 - time * 0.8 + Math.sin(yy * 0.03) * 1.8) + 0.2 * Math.sin(yy * 0.05 + time * 0.6 + wave[x]);
          let blood = ink[i];
          for (const r of rings) {
            const d = Math.hypot(x - r.x, y - r.y) - r.at;
            if (d > -26 && d < 3) {
              const lift = (d > 0 ? 1 - d / 3 : 1 + d / 26) * r.power;
              tone += lift * 0.7;
              blood += lift * 0.55;
            }
          }
          const t = threshold(x, y);
          out[i] = blood > t ? red : tone > t ? grain : ground;
        }
      }
      ctx.putImageData(image, 0, 0);
    }

    const me = {
      dress(c) {
        colors = c;
        root.style.setProperty("--desk-a", `rgb(${c.grain})`);
        root.style.setProperty("--desk-b", `rgb(${c.ground})`);
        root.style.setProperty("--desk-ink", `rgb(${c.ink})`);
        draw();
      },
      paint: draw,
      resize() { size(); draw(); },
      // Safari's picture of the page before a wave goes on reading this canvas, so painting the new
      // colors on it would show them ahead of the wave. The next colors go on a new one.
      renew() {
        const fresh = canvas.cloneNode();
        canvas.replaceWith(fresh);
        canvas = fresh;
        ctx = canvas.getContext("2d");
      },
      stir(much) {
        energy = Math.min(1, energy + much);
        wake(me);
      },
      stain(cx, cy, dx, dy) {
        const speed = Math.min(1, Math.hypot(dx, dy) / 40);
        const steps = Math.ceil(Math.hypot(dx, dy) / CELL / 2) || 1;
        const R = 5;
        for (let s = 0; s < steps; s++) {
          const px = (cx - (dx * s) / steps) / CELL, py = (cy - (dy * s) / steps) / CELL;
          for (let y = Math.max(0, Math.floor(py - R)); y <= Math.min(h - 1, py + R); y++) {
            for (let x = Math.max(0, Math.floor(px - R)); x <= Math.min(w - 1, px + R); x++) {
              const near = 1 - Math.hypot(x - px, y - py) / R;
              if (near > 0) ink[y * w + x] = Math.min(1, Math.max(ink[y * w + x], near * (0.5 + speed)));
            }
          }
        }
        wet = true;
        me.stir(0.05);
      },
      ripple(cx, cy, power) {
        if (calm.matches) return;
        rings.push({ x: cx / CELL, y: cy / CELL, at: 0, power });
        if (rings.length > 4) rings.shift();
        me.stir(0.5);
      },
      step(dt) {
        time += dt * energy * 1.6;
        energy *= 0.5 ** (dt / 0.75);
        for (const r of rings) {
          r.at += dt * 190;
          r.power -= dt * 0.75;
        }
        while (rings.length && rings[0].power <= 0) rings.shift();
        if (wet) {
          // Ink sinks a little as it dries, so a stain runs down before it goes.
          wet = false;
          const keep = 0.5 ** (dt / 0.35);
          for (let i = ink.length - 1; i >= 0; i--) {
            const above = i >= w ? ink[i - w] : 0;
            const v = (ink[i] * 0.72 + above * 0.28) * keep;
            ink[i] = v > 0.008 ? v : 0;
            if (ink[i]) wet = true;
          }
        }
        draw();
        return energy > 0.03 || rings.length > 0 || wet;
      }
    };
    size();
    return me;
  })();

  /** Turns an SVG path made only of "M h v" boxes into its cells on the 16 by 16 grid. */
  function cells(path) {
    const grid = new Uint8Array(256);
    for (const [, x, y, w, h] of path.getAttribute("d").matchAll(/M(\d+) (\d+)h(\d+)v(\d+)/g)) {
      for (let j = 0; j < h; j++) grid.fill(1, (+y + j) * 16 + +x, (+y + j) * 16 + +x + +w);
    }
    return grid;
  }

  /** The mark, four times finer, with liquid in it. */
  const drop = (() => {
    const N = 64;
    const canvas = one("#drop");
    const ctx = canvas.getContext("2d");
    const image = ctx.createImageData(N, N);
    const out = new Uint32Array(image.data.buffer);
    const wall = cells(one(".hero-mark path"));
    const whole = cells(one(".glyph-on path"));
    const REST = 33;
    const up = new Float32Array(N);
    const speed = new Float32Array(N);
    let falling = [], spray = [], extra = 0;

    const inside = (x, y) => {
      const c = (y >> 2) * 16 + (x >> 2);
      return x >= 0 && y >= 0 && x < N && y < N && whole[c] && !wall[c];
    };

    function push(x, force, reach) {
      for (let i = 0; i < N; i++) speed[i] += force * Math.exp(-(((i - x) / reach) ** 2));
    }

    const me = {
      paint() {
        const dark = root.hasAttribute("data-dark");
        const line = pixel(dark ? [255, 255, 255] : [11, 11, 11]);
        const empty = pixel(dark ? [11, 11, 11] : [255, 255, 255]);
        const red = pixel([204, 0, 0]);
        for (let y = 0, i = 0; y < N; y++) {
          for (let x = 0; x < N; x++, i++) {
            const c = (y >> 2) * 16 + (x >> 2);
            if (!whole[c]) out[i] = 0;
            else if (wall[c]) out[i] = line;
            else {
              const deep = y - (REST - extra - up[x]);
              out[i] = deep >= 0 && 0.3 + deep / 22 > threshold(x, y) ? red : empty;
            }
          }
        }
        for (const p of [...falling, ...spray]) {
          for (let j = 0; j < p.tall; j++) {
            for (let k = 0; k < 2; k++) {
              const x = Math.round(p.x) + k, y = Math.round(p.y) + j;
              if (inside(x, y)) out[y * N + x] = red;
            }
          }
        }
        ctx.putImageData(image, 0, 0);
      },
      drip() {
        if (calm.matches) return;
        falling.push({ x: 31, y: 7, v: 0, tall: 4 });
        wake(me);
      },
      shake(force) {
        if (calm.matches) return;
        for (let i = 0; i < N; i++) speed[i] += ((i - N / 2) / N) * force * 2;
        wake(me);
      },
      slosh(x, force) {
        push(x, force, 7);
        wake(me);
      },
      splash(x) {
        push(x, -26, 6);
        for (let i = 0; i < 14; i++) {
          spray.push({ x: x - 1, y: REST - 2, vx: (Math.random() - 0.5) * 46, v: -40 - Math.random() * 60, tall: 2 });
        }
        wake(me);
      },
      step(dt) {
        const STEPS = 4;
        const t = dt / STEPS;
        for (let s = 0; s < STEPS; s++) {
          for (let i = 0; i < N; i++) {
            const l = up[Math.max(0, i - 1)], r = up[Math.min(N - 1, i + 1)];
            speed[i] = (speed[i] + ((l + r - 2 * up[i]) * 900 - up[i] * 42) * t) * (1 - 3 * t);
          }
          for (let i = 0; i < N; i++) up[i] = Math.max(-16, Math.min(16, up[i] + speed[i] * t));
        }
        for (const p of falling) {
          p.v += 190 * dt;
          p.y += p.v * dt;
          if (p.y + p.tall >= REST - extra - up[31]) {
            p.done = true;
            me.splash(31);
            extra = Math.min(5, extra + 1.5);
          }
        }
        for (const p of spray) {
          p.v += 190 * dt;
          p.y += p.v * dt;
          p.x += p.vx * dt;
          p.done = p.v > 0 && p.y > REST;
        }
        falling = falling.filter((p) => !p.done);
        spray = spray.filter((p) => !p.done);
        extra *= 0.5 ** (dt / 1.5);
        me.paint();
        return falling.length + spray.length > 0 || extra > 0.2 || speed.some((v) => Math.abs(v) > 0.6);
      }
    };
    return me;
  })();

  /** The name across the footer: loose pixels that rain into place and scatter from the pointer. */
  const word = (() => {
    const canvas = one("#word");
    const ctx = canvas.getContext("2d");
    const mouse = { x: -1e3, y: -1e3, push: 0 };
    let cell = 4, w = 0, h = 0, bits = [], started = false;

    const me = {
      async build() {
        await document.fonts.load('600 40px "Pixelify Sans"');
        const wide = canvas.parentElement.clientWidth;
        cell = wide < 600 ? 2 : 4;
        w = Math.floor(wide / cell);
        const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
        const font = (px) => `600 ${px}px "Pixelify Sans"`;
        probe.font = font(100);
        const px = Math.floor((w / probe.measureText("Sanguine").width) * 98);
        h = Math.ceil(px * 0.98);
        probe.canvas.width = w;
        probe.canvas.height = h;
        probe.font = font(px);
        probe.fillText("Sanguine", 0, Math.round(px * 0.74));
        const seen = probe.getImageData(0, 0, w, h).data;
        canvas.width = w;
        canvas.height = h;
        bits = [];
        for (let y = 0; y < h; y++) {
          for (let x = 0; x < w; x++) {
            if (seen[(y * w + x) * 4 + 3] < 128) continue;
            // The mark's fill: a dither that closes to solid red at the bottom.
            const red = (y / h - 0.28) * 2.2 > threshold(x, y);
            bits.push({ hx: x, hy: y, x, y, vx: 0, vy: 0, wait: 0, red });
          }
        }
        if (!calm.matches && !started) for (const b of bits) b.y = -9;
        me.paint();
      },
      start() {
        if (started) return;
        started = true;
        for (const b of bits) {
          b.y = -4 - Math.random() * 20;
          b.wait = (1 - b.hy / h) * 0.55 + (b.hx / w) * 0.35 + Math.random() * 0.12;
        }
        wake(me);
      },
      paint() {
        ctx.clearRect(0, 0, w, h);
        const ink = root.hasAttribute("data-dark") ? "#FFFFFF" : "#0B0B0B";
        for (const red of [false, true]) {
          ctx.fillStyle = red ? "#CC0000" : ink;
          for (const b of bits) if (b.red === red) ctx.fillRect(Math.round(b.x), Math.round(b.y), 1, 1);
        }
      },
      touch(cx, cy, much) {
        if (!started) return;
        const box = canvas.getBoundingClientRect();
        mouse.x = (cx - box.left) / cell;
        mouse.y = (cy - box.top) / cell;
        mouse.push = much;
        wake(me);
      },
      step(dt) {
        let busy = false;
        const R = 15;
        for (const b of bits) {
          if (b.wait > 0) {
            b.wait -= dt;
            busy = true;
            continue;
          }
          const dx = b.x - mouse.x, dy = b.y - mouse.y;
          const d = Math.hypot(dx, dy) || 1;
          if (mouse.push && d < R) {
            const f = (1 - d / R) * mouse.push * 260;
            b.vx += (dx / d) * f + (Math.random() - 0.5) * f * 0.5;
            b.vy += (dy / d) * f + (Math.random() - 0.5) * f * 0.5;
          }
          b.vx = (b.vx + (b.hx - b.x) * 70 * dt) * (1 - 11 * dt);
          b.vy = (b.vy + (b.hy - b.y) * 70 * dt) * (1 - 11 * dt);
          b.x += b.vx * dt;
          b.y += b.vy * dt;
          if (Math.abs(b.x - b.hx) + Math.abs(b.y - b.hy) > 0.3 || Math.abs(b.vx) + Math.abs(b.vy) > 1) busy = true;
          else {
            b.x = b.hx;
            b.y = b.hy;
          }
        }
        mouse.push = 0;
        me.paint();
        return busy;
      }
    };
    return me;
  })();

  // The classic Mac OS opening: outlines grow from what was pressed, then the window is there.
  function zoomOpen(el, from, delay) {
    const to = el.getBoundingClientRect();
    for (let i = 0; i < 4; i++) {
      const ghost = document.createElement("div");
      ghost.className = "ghost";
      page.append(ghost);
      const at = (r) => ({ left: `${r.left + scrollX}px`, top: `${r.top + scrollY}px`, width: `${r.width}px`, height: `${r.height}px` });
      ghost.animate([{ ...at(from), opacity: 1 }, { ...at(to), opacity: 1 }], {
        duration: 420, delay: delay + i * 55, easing: "steps(9)", fill: "backwards"
      }).finished.finally(() => ghost.remove());
    }
    el.animate([{ opacity: 0 }, { opacity: 0 }], { duration: delay + 430, easing: "steps(1)" });
    setTimeout(() => el.classList.add("open"), delay + 430);
    el.classList.remove("shut");
  }

  function openWindows() {
    const windows = all(".window");
    if (calm.matches || !("IntersectionObserver" in window)) return;
    const seed = () => {
      const g = one(".brand-mark").getBoundingClientRect();
      return g.bottom > 0 ? g : { left: innerWidth / 2 - 20, top: innerHeight, width: 40, height: 12 };
    };
    for (const el of windows) el.classList.add("shut");
    let order = 0;
    let settle = 0;
    const seen = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        seen.unobserve(e.target);
        zoomOpen(e.target, seed(), 90 * order++);
      }
      clearTimeout(settle);
      settle = setTimeout(() => { order = 0; }, 100);
    }, { rootMargin: "0px 0px -8% 0px" });
    for (const el of windows) seen.observe(el);
    one(".menu-stage").classList.add("unroll");
    addEventListener("beforeprint", () => all(".shut").forEach((el) => el.classList.remove("shut")));
  }

  // Drag a window by its title bar and let go: it puts itself back.
  document.addEventListener("pointerdown", (e) => {
    const bar = e.target.closest(".window-titlebar");
    if (!bar || e.pointerType !== "mouse" || e.button !== 0 || calm.matches) return;
    e.preventDefault();
    const el = bar.parentElement;
    let dx = 0, dy = 0;
    el.classList.add("held");
    bar.setPointerCapture(e.pointerId);
    const move = (m) => {
      dx = m.clientX - e.clientX;
      dy = m.clientY - e.clientY;
      el.style.translate = `${dx}px ${dy}px`;
    };
    const release = () => {
      bar.removeEventListener("pointermove", move);
      el.style.translate = "";
      const back = el.animate([{ translate: `${dx}px ${dy}px` }, { translate: "0px 0px" }], { duration: 520, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
      back.finished.finally(() => el.classList.remove("held"));
      if (Math.hypot(dx, dy) > 4) {
        const box = bar.getBoundingClientRect();
        desk.ripple(box.left + box.width / 2, box.top + box.height / 2, 0.7);
      }
    };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("lostpointercapture", release, { once: true });
  });

  let px = null, py = null;
  addEventListener("pointermove", (e) => {
    if (calm.matches) return;
    const dx = px === null ? 0 : e.clientX - px, dy = py === null ? 0 : e.clientY - py;
    px = e.clientX;
    py = e.clientY;
    desk.stain(px, py, dx, dy);
    if (e.target.closest(".hero-window")) {
      const box = one("#drop").getBoundingClientRect();
      drop.slosh(Math.max(6, Math.min(58, ((px - box.left) / box.width) * 64)), Math.max(-14, Math.min(14, dx * 0.7)));
    }
    if (e.target.closest(".site-footer")) word.touch(px, py, Math.min(1, 0.15 + Math.hypot(dx, dy) / 30));
  }, { passive: true });

  addEventListener("pointerdown", (e) => {
    if (calm.matches) return;
    if (e.target.id === "drop") {
      const box = e.target.getBoundingClientRect();
      drop.splash(((e.clientX - box.left) / box.width) * 64);
      drop.drip();
    }
    if (e.target.closest(".site-footer")) word.touch(e.clientX, e.clientY, 2.4);
    if (!e.target.closest(".window, .menu-stage, .menubar")) desk.ripple(e.clientX, e.clientY, 0.9);
  });

  let lastScroll = scrollY;
  addEventListener("scroll", () => {
    if (calm.matches) return;
    const by = scrollY - lastScroll;
    lastScroll = scrollY;
    desk.stir(0.12);
    if (scrollY < innerHeight) drop.shake(Math.max(-6, Math.min(6, by * 0.12)));
  }, { passive: true });

  let wide = innerWidth;
  addEventListener("resize", () => {
    desk.resize();
    if (innerWidth !== wide) word.build();
    wide = innerWidth;
  });

  // A graphics reset empties every canvas, and a picture at rest would stay blank until the next tick.
  // The event does not bubble, so it is caught on the way down.
  document.addEventListener("contextrestored", () => {
    for (const picture of [desk, drop, word]) picture.paint();
  }, true);

  // ---- Start ----

  // Browsers offer the clipboard only over https and on localhost.
  root.classList.add("js");
  if (navigator.clipboard) root.classList.add("can-copy");
  render();
  openWindows();
  word.build().then(() => {
    if (!calm.matches) new IntersectionObserver(([e]) => e.isIntersecting && word.start(), { threshold: 0.5 }).observe(one("#word"));
  });
  desk.stir(1);
  setTimeout(() => drop.drip(), 900);
  setTimeout(() => drop.drip(), 1500);

  setInterval(tick, 5000);
  // Browsers hold timers back in a hidden tab, so catch up when it is shown.
  document.addEventListener("visibilitychange", tick);
})();
