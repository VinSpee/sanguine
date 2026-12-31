import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

const site = createRequire(import.meta.url)("../site/sanguine.js");
const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");

const NAMES = ["true", "newsprint", "dusk", "lamp", "candle", "darkroom"];
const key = (variant) => (variant === "TrueColor" ? "true" : variant.toLowerCase());

/** The body of one function in a Blood source file. */
const body = (source, name) => source.split(`fn ${name}(`)[1].split("\n}")[0];

/** The color value that gives off `x` of the display's light, by the sRGB standard. */
const value = (x) => (x <= 0.0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - 0.055);
const whiteOf = (n) => [0, 3, 6].map((r) => value(n[r] + n[r + 1] + n[r + 2]));

// Source: the site's goal, "the nine numbers from core/look.blood" and the app's own schedule.
test("the page uses the app's own modes, sliders and times", () => {
  const look = read("core/look.blood");
  const whites = [...body(look, "Mode.white").matchAll(/\.(\w+) => Rgb \{ r: ([\d.]+), g: ([\d.]+), b: ([\d.]+) \}/g)];
  const starts = [...body(look, "Mode.start").matchAll(/\.(\w+) => Dials \{ gray: (\d+), dim: (\d+) \}/g)];
  const names = [...body(look, "Mode.name").matchAll(/\.(\w+) => "(.+)"/g)];
  const darks = [...body(look, "Mode.dark").matchAll(/\.(\w+)(?= [|}])/g)].map((m) => key(m[1]));
  const app = {};
  for (const [, m, name] of names) app[key(m)] = { name, dark: darks.includes(key(m)) };
  for (const [, m, ...rgb] of whites) app[key(m)].white = rgb.map(Number);
  for (const [, m, gray, dim] of starts) Object.assign(app[key(m)], { gray: Number(gray), dim: Number(dim) });
  assert.deepEqual(site.MODES, app);

  const luma = look.match(/LUMA: \[f64; 3\] = \[(.+)\]/)[1].split(", ").map(Number);
  assert.deepEqual(site.LUMA, luma);

  const slots = [...read("core/day.blood").match(/fn start_slots\(\)[^]*?\n\}/)[0].matchAll(/Slot \{ minute: (\d+), mode: \.(\w+) \}/g)];
  assert.deepEqual(site.SLOTS, slots.map(([, minute, m]) => ({ minute: Number(minute), mode: key(m) })));
});

// Source: the README's table, "White becomes (red, green, blue)".
test("each mode turns white into the README's percentages", () => {
  const want = {
    true: [100, 100, 100], newsprint: [96, 88, 76], dusk: [100, 79, 53],
    lamp: [100, 70, 35], candle: [70, 38, 0], darkroom: [80, 0, 0]
  };
  for (const mode of NAMES) {
    const got = whiteOf(site.blend(mode, site.start().dials[mode])).map((v) => Math.round(v * 100));
    assert.deepEqual(got, want[mode], mode);
  }
});

// Source: core/look.blood, "Gray, tint and dimming in one step", with 1.0, 0.70 and 0.35 for Lamp.
test("the sliders change gray and brightness the way the app does", () => {
  const near = (got, want) => got.forEach((v, i) => assert.ok(Math.abs(v - want[i]) < 0.0005, `${got} is not ${want}`));
  near(site.blend("lamp", { gray: 0, dim: 0 }), [1, 0, 0, 0, 0.4479, 0, 0, 0, 0.1005]);
  near(site.blend("lamp", { gray: 100, dim: 0 }), [0.2126, 0.7152, 0.0722, 0.0952, 0.3203, 0.0323, 0.0214, 0.0719, 0.0073]);
  near(whiteOf(site.blend("lamp", { gray: 100, dim: 50 })), [0.5, 0.35, 0.175]);
});

// Source: the README, "A mode you pick by hand lasts until the next scheduled time", and its times.
// Every minute of a day to pick at, and every minute of the two days after it.
test("a picked mode lasts until the next scheduled time and not a minute longer", () => {
  const today = 20_000 * 1440;
  const times = [[7 * 60, "newsprint", "7:00 AM"], [19 * 60, "lamp", "7:00 PM"], [22 * 60, "candle", "10:00 PM"]];
  const changes = [-1, 0, 1, 2, 3].flatMap((day) => times.map(([m, mode, label]) => ({ at: today + day * 1440 + m, mode, label })));
  let cases = 0;
  for (let at = today; at < today + 1440; at++) {
    const end = changes.find((c) => c.at > at);
    const picked = site.press(site.start(), { kind: "choose", mode: "darkroom" }, at);
    assert.equal(site.clock(site.nextStart(at)), end.label);
    for (let now = at; now <= at + 2 * 1440; now++) {
      const scheduled = changes.findLast((c) => c.at <= now).mode;
      if (site.modeAt(site.start(), now) !== scheduled) assert.fail(`schedule at minute ${now - today}`);
      if (site.modeAt(picked, now) !== (now < end.at ? "darkroom" : scheduled)) {
        assert.fail(`picked at minute ${at - today}, seen at ${now - today}`);
      }
      cases++;
    }
  }
  assert.equal(cases, 1440 * 2881);
});

// Source: the standing rule that a view of the page can be bookmarked and reloaded.
// Every order of up to four presses, from one minute in each part of the schedule.
test("the address brings back the same view", () => {
  const acts = [
    { kind: "power" }, { kind: "peek" }, { kind: "follow" }, { kind: "quit" },
    { kind: "choose", mode: "true" }, { kind: "choose", mode: "candle" },
    { kind: "turn", dial: "gray", to: 40 }, { kind: "turn", dial: "dim", to: 90 }
  ];
  const view = (s, now) => {
    const mode = site.modeAt(s, now);
    return { on: s.on, peek: s.peek, follow: s.follow, picked: s.pick !== null, mode, dials: s.dials[mode] };
  };
  const walk = (s, now, left, path) => {
    assert.deepEqual(view(site.fromQuery(site.toQuery(s, now), now), now), view(s, now), path.join(", "));
    if (left === 0) return;
    for (const act of acts) {
      // The page switches the sliders off here, as the app's menu does.
      if (act.kind === "turn" && (!s.on || s.peek || site.modeAt(s, now) === "true")) continue;
      walk(site.press(s, act, now), now, left - 1, [...path, act.mode ?? act.dial ?? act.kind]);
    }
  };
  for (const minute of [540, 1200, 1380]) walk(site.start(), 20_000 * 1440 + minute, 4, [`minute ${minute}`]);
});

// Source: the request to count visits on sanguine.vinspee.me in Owlee without cookies or extra views from URL state,
// and the request for a setup page, which downloads the app from the site itself.
test("each page loads Owlee after its own scripts and nginx CSP allows only the site and Owlee for scripts and requests", () => {
  const pages = {
    "site/index.html": ["sanguine.js"],
    "site/android/index.html": ["setup.js"],
    "site/phone/index.html": ["../kit/manifest.js", "../kit.js"]
  };
  let owlee;
  for (const [page, own] of Object.entries(pages)) {
    const scripts = [...read(page).matchAll(/<script\b([^>]*)>/g)].map(([, raw]) =>
      Object.fromEntries([...raw.matchAll(/(?:^|\s)([a-z][a-z0-9-]*)(?:="([^"]*)")?/g)].map(([, k, v]) => [k, v ?? ""]))
    );
    assert.deepEqual(scripts.map((s) => s.src), [...own, "https://owlee.vinspee.me/data.js"], page);

    owlee = scripts.at(-1);
    assert.ok(Object.hasOwn(owlee, "defer"), page);
    assert.equal(owlee["data-site"], "pub_ovCKIt3C1tFmZ03NEMCe", page);
    assert.equal(owlee["data-domains"], "sanguine.vinspee.me", page);
    assert.equal(owlee["data-exclude-search"], "true", page);
    assert.equal(owlee["data-exclude-hash"], "true", page);
  }

  const nginx = read("nginx.conf");
  const cspMatch = nginx.match(/add_header\s+Content-Security-Policy\s+"([^"]+)"\s*;/);
  assert.ok(cspMatch);
  const directives = new Map(
    cspMatch[1].split(";").map((part) => part.trim()).filter(Boolean).map((part) => {
      const [name, ...sources] = part.split(/\s+/);
      return [name, new Set(sources)];
    })
  );

  const allowsOrigin = (directive, url) => {
    const sources = directives.get(directive) ?? directives.get("default-src") ?? new Set();
    if (sources.has("'none'")) return false;
    const origin = new URL(url).origin;
    return sources.has(origin) || (sources.has("'self'") && origin === "https://sanguine.vinspee.me");
  };

  const reportUrl = new URL("/api/receive", owlee.src).href;
  assert.equal(allowsOrigin("script-src", "https://sanguine.vinspee.me/sanguine.js"), true);
  assert.equal(allowsOrigin("script-src", owlee.src), true);
  assert.equal(allowsOrigin("connect-src", reportUrl), true);
  assert.equal(allowsOrigin("connect-src", "https://sanguine.vinspee.me/sanguine.apk"), true);
  assert.equal(allowsOrigin("script-src", "https://example.com/data.js"), false);
  assert.equal(allowsOrigin("connect-src", "https://example.com/api/receive"), false);
  assert.equal(allowsOrigin("img-src", "https://owlee.vinspee.me/pixel.gif"), false);
  for (const sources of directives.values()) {
    assert.equal(sources.has("*"), false);
    assert.equal(sources.has("'unsafe-inline'"), false);
    assert.equal(sources.has("'unsafe-eval'"), false);
  }
});
