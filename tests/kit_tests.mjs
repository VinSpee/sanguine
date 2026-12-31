import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { basename } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { appleId, files, holds, manifest, sha256, shortcut, source } from "../tools/kit.mjs";

const kit = createRequire(import.meta.url)("../site/kit.js");
const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const body = (text, name) => text.split(`fn ${name}(`)[1].split("\n}")[0];
const row = (id) => kit.SHORTCUTS.find((r) => r.id === id);

// Source: the plan for the kit, its table of the settings each mode turns on.
const TABLE = {
  "True color": [],
  Newsprint: ["gray"],
  Dusk: ["warm"],
  Lamp: ["gray", "warm"],
  Candle: ["gray", "warm", "dim", "dark"],
  Darkroom: ["gray", "red", "dim", "dark"]
};
const SWITCHES = ["gray", "warm", "red", "dim"];

// ---- A stand-in for the phone ----

const AX = "com.apple.AccessibilityUtilities.AXSettingsShortcuts.";
const TOGGLES = { [`${AX}AXToggleZoomIntent`]: "gray", [`${AX}AXToggleColorFiltersIntent`]: "red", [`${AX}AXToggleWhitePointIntent`]: "dim" };

/**
 * Runs a shortcut's steps on `phone` and yields after each one, so a caller can also stop halfway. It does
 * what the Shortcuts app of iOS 27.0 was seen to do with these steps in a simulator, and throws on any
 * other step, so a new kind of step has to be looked at there first.
 */
function* run(actions, phone, input) {
  const made = {};
  const variable = (v) => (v.Type === "ExtensionInput" ? input : made[v.OutputUUID]);
  const text = (t) => {
    if (typeof t === "string") return t;
    assert.equal(t.WFSerializationType, "WFTextTokenString");
    return Object.entries(t.Value.attachmentsByRange).reduce((s, [, v]) => s.replace("\uFFFC", variable(v) ?? ""), t.Value.string);
  };
  const jump = (from, group, modes) =>
    actions.findIndex((a, i) => i > from && a.WFWorkflowActionParameters.GroupingIdentifier === group && modes.includes(a.WFWorkflowActionParameters.WFControlFlowMode));
  const holds = (p) => {
    const value = variable(p.WFInput.Variable.Value);
    if (p.WFCondition === 100) return value !== undefined;
    if (p.WFCondition === 101) return value === undefined;
    assert.equal(p.WFCondition, 4);
    return value === (p.WFNumberValue ?? text(p.WFConditionalActionString));
  };

  for (let at = 0; at < actions.length; at++) {
    const { WFWorkflowActionIdentifier: id, WFWorkflowActionParameters: p } = actions[at];
    const name = id.replace("is.workflow.actions.", "");
    if (name === "exit") return;
    else if (id in TOGGLES) phone.on[TOGGLES[id]] = p.state === 1;
    else if (name === "nightshift.set") phone.on.warm = p.OnValue;
    else if (name === "appearance") phone.dark = p.style === "dark";
    else if (name === "getdevicedetails") made[p.UUID] = p.WFDeviceDetail === "Device Name" ? "a phone" : phone.dark;
    else if (name === "properties.appearance") made[p.UUID] = made[p.WFInput.Value.OutputUUID] ? "1" : "0";
    else if (name === "setstoredcontent") phone.stored[text(p.WFStoredContentKey)] = text(p.WFInput);
    else if (name === "getstoredcontent") made[p.UUID] = phone.stored[text(p.WFStoredContentKey)];
    else if (name === "deletestoredcontent") delete phone.stored[text(p.WFStoredContentKey)];
    else if (name === "conditional") {
      if (p.WFControlFlowMode === 0 && !holds(p)) at = jump(at, p.GroupingIdentifier, [1, 2]);
      else if (p.WFControlFlowMode === 1) at = jump(at, p.GroupingIdentifier, [2]);
    } else assert.ok(["comment", "delay"].includes(name), `no one has looked at what ${id} does`);
    yield;
  }
}

const STEPS = Object.fromEntries(kit.SHORTCUTS.map((r) => [r.id, shortcut(r, 0).WFWorkflowActions]));
const newPhone = (dark = false) => ({ on: { gray: false, warm: false, red: false, dim: false }, dark, stored: {} });
const copy = (phone) => ({ on: { ...phone.on }, dark: phone.dark, stored: { ...phone.stored } });
const both = (phone) => phone.on.warm && phone.on.red;
const keyOf = (phone, ...more) =>
  JSON.stringify([SWITCHES.map((s) => Number(phone.on[s])), phone.dark, Object.entries(phone.stored).sort(), ...more]);

/** Runs one shortcut to its end on a copy of the phone. */
function after(phone, id, input) {
  const next = copy(phone);
  for (const _ of run(STEPS[id], next, input)) assert.ok(!both(next), `${id} had Night Shift and Color Filters on together`);
  return next;
}
const screen = (phone) => [...SWITCHES.filter((s) => phone.on[s]), ...(phone.dark ? ["dark"] : [])];

const APPS = ["Photos", "Camera"];
const HAND = kit.MODES.filter((m) => m.id !== "true-color");

// ---- The rules ----

// Source: the plan for the kit. "Every mode shortcut sets all switches", "a mode shortcut stores its name
// first and leaves the screen alone while an app left alone is in front", "the next scheduled time takes
// over from a hand pick", and True color pressed again brings the mode back. Also: the phone's own
// appearance comes back when a dark mode ends, and Night Shift and Color Filters are never on together.
//
// Every state that any order of whole runs can reach is visited, so the order and number of events has no limit.
test("after any order of events the phone shows the mode it should", () => {
  const start = (dark) => ({ phone: newPhone(dark), mode: "True color", pressed: false, front: null, own: dark });
  const shown = (s) => (s.pressed || s.front ? [] : TABLE[s.mode]);
  const check = (s, path) => {
    const want = shown(s);
    const dark = want.includes("dark") || s.own;
    assert.deepEqual(screen(s.phone), [...want.filter((w) => w !== "dark"), ...(dark ? ["dark"] : [])], path.join(", "));
  };

  const events = (s) => {
    const next = [];
    for (const m of HAND) {
      const phone = after(s.phone, m.id);
      if (s.front) assert.deepEqual(screen(phone), screen(s.phone), `${m.name} changed the screen while ${s.front} was open`);
      next.push([m.name, { ...s, phone, mode: m.name, pressed: false }]);
    }
    next.push(["True color", { ...s, phone: after(s.phone, "true-color"), pressed: !s.pressed }]);
    for (const app of APPS) {
      if (app === s.front) next.push([`close ${app}`, { ...s, phone: after(s.phone, "app-closed", app), front: null }]);
      else if (!s.front) next.push([`open ${app}`, { ...s, phone: after(s.phone, "app-opened", app), front: app }]);
      else {
        const opened = after(after(s.phone, "app-opened", app), "app-closed", s.front);
        const closed = after(after(s.phone, "app-closed", s.front), "app-opened", app);
        next.push([`${s.front} to ${app}`, { ...s, phone: opened, front: app }], [`${s.front} to ${app}, closed first`, { ...s, phone: closed, front: app }]);
      }
    }
    // The page asks people to run both app shortcuts once by hand, where iOS passes no app.
    if (!s.front) next.push(["both app shortcuts by hand", { ...s, phone: after(after(s.phone, "app-opened"), "app-closed") }]);
    // A person changes the appearance in Settings while no dark mode holds it.
    if (!shown(s).includes("dark")) next.push(["other appearance", { ...s, phone: { ...copy(s.phone), dark: !s.phone.dark }, own: !s.own }]);
    return next;
  };

  const seen = new Set();
  const queue = [[start(false), ["light"]], [start(true), ["dark"]]];
  while (queue.length) {
    const [s, path] = queue.shift();
    const key = keyOf(s.phone, s.mode, s.pressed, s.front, s.own);
    if (seen.has(key)) continue;
    seen.add(key);
    check(s, path);
    for (const [name, next] of events(s)) queue.push([next, [...path, name]]);
  }
  // Six modes, pressed or not, no app or one of two in front, and a light or dark appearance of one's own.
  assert.equal(seen.size, 6 * 2 * 3 * 2);
});

// Source: the plan for the kit, "a run cut short": iOS can stop a shortcut at any step. Also the page's way
// out when the modes do nothing: a person can tap one app shortcut without the other. Every state that any
// number of cut and whole runs can reach is visited, and each one must have a way back.
test("after runs that were cut short, the next mode sets everything right", () => {
  const seen = new Set();
  const queue = [false, true].map((own) => ({ phone: newPhone(own), front: null, own, stuck: false }));
  const add = (s) => {
    assert.ok(!both(s.phone), "Night Shift and Color Filters were on together");
    const key = keyOf(s.phone, s.front, s.own, s.stuck);
    if (!seen.has(key)) {
      seen.add(key);
      queue.push(s);
    }
  };
  let ways = 0;
  while (queue.length) {
    const s = queue.shift();

    // The way back. A cut helper, or app opened by hand, can leave an app stored, so open a listed app and
    // close it. Then run any mode. An app that is open keeps true color until it closes.
    let phone = s.phone;
    let open = s.front;
    if (s.stuck) {
      if (open) phone = after(phone, "app-closed", open);
      phone = after(after(phone, "app-opened", "Camera"), "app-closed", "Camera");
      open = null;
    }
    for (const m of HAND) {
      const ran = after(phone, m.id);
      const done = open ? after(ran, "app-closed", open) : ran;
      const want = [...TABLE[m.name].filter((w) => w !== "dark"), ...(TABLE[m.name].includes("dark") || s.own ? ["dark"] : [])];
      assert.deepEqual(screen(done), want, `${m.name} from ${keyOf(s.phone, s.front, s.own, s.stuck)}`);
      ways++;
    }

    const each = (id, input, change) => {
      const now = copy(s.phone);
      const steps = run(STEPS[id], now, input);
      let step;
      do {
        // A state before the last step is a cut run. Cutting a helper can leave its app stored.
        step = steps.next();
        add({ ...s, ...change, phone: copy(now), stuck: step.done ? change.stuck ?? s.stuck : s.stuck || id.startsWith("app-") });
      } while (!step.done);
    };
    for (const m of HAND) each(m.id, undefined, {});
    each("true-color", undefined, {});
    if (s.front) each("app-closed", s.front, { front: null });
    else {
      for (const app of APPS) each("app-opened", app, { front: app, stuck: false });
      each("app-opened", undefined, { stuck: true });
      each("app-closed", undefined, {});
    }
  }
  assert.ok(ways > 5000, `only ${ways} ways back were tried`);
});

// ---- The table against the app ----

// Source: the goal, "Node tests that fail when the kit disagrees with core/look.blood or core/day.blood".
test("the kit has the app's modes, in its order, with its grays, dark modes and times", () => {
  const look = read("core/look.blood");
  const order = look.match(/MODES: \[Mode; 6\] = \[(.+)\]/)[1].match(/\w+/g);
  const names = Object.fromEntries([...body(look, "Mode.name").matchAll(/\.(\w+) => "(.+)"/g)].map(([, m, name]) => [m, name]));
  const grays = Object.fromEntries([...body(look, "Mode.start").matchAll(/\.(\w+) => Dials \{ gray: (\d+)/g)].map(([, m, gray]) => [m, Number(gray)]));
  const darks = [...body(look, "Mode.dark").matchAll(/\.(\w+)(?= [|}])/g)].map((m) => m[1]);
  assert.deepEqual(kit.MODES.map((m) => m.name), order.map((m) => names[m]));

  const slots = [...read("core/day.blood").match(/fn start_slots\(\)[^]*?\n\}/)[0].matchAll(/Slot \{ minute: (\d+), mode: \.(\w+) \}/g)].map(([, minute, m]) => [names[m], Number(minute)]);
  assert.deepEqual(kit.MODES.filter((m) => m.minute !== undefined).map((m) => [m.name, m.minute]), slots);

  for (const m of order) {
    const phone = after(newPhone(), kit.MODES.find((r) => r.name === names[m]).id);
    assert.equal(phone.on.gray, grays[m] === 100, `${names[m]} and gray`);
    assert.equal(phone.dark, darks.includes(m), `${names[m]} and dark appearance`);
  }
});

// Source: the plan's times, 7:00 AM, 7:00 PM and 10:00 PM, wherever the page is opened, and the ask for
// shortcuts that are labelled. iOS shows a trigger's stored moment on the phone's own clock.
test("in every time zone the page picks files whose triggers show the app's times", () => {
  const home = process.env.TZ;
  const day = [["newsprint", "7:00 AM"], ["lamp", "7:00 PM"], ["candle", "10:00 PM"]];
  for (const [id, want] of day) {
    assert.equal(row(id).at, want, `the page's time for ${id}`);
    assert.ok(row(id).turnOn.endsWith(`every day at ${want}.`), `the question iOS asks about ${id}: ${row(id).turnOn}`);
  }
  const zones = Intl.supportedValuesOf("timeZone");
  try {
    for (const zone of zones) {
      process.env.TZ = zone;
      const path = kit.fileOf(row("lamp"), kit.offsetHere());
      const file = files().find((f) => f.path === path);
      assert.ok(file, `${zone} has no file at ${path}`);
      for (const [id, want] of day) {
        const [trigger] = shortcut(row(id), file.offset).WFWorkflowTriggers;
        const got = trigger.WFTriggerSerializedParameters.WFTime.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
        assert.equal(got.replace(/\s/g, " "), want, `${id} in ${zone}`);
      }
    }
  } finally {
    if (home === undefined) delete process.env.TZ;
    else process.env.TZ = home;
  }
  assert.ok(zones.length > 400, `only ${zones.length} time zones were tried`);
});

// Source: the ask for shortcuts that are easy to install. A trigger arrives turned off unless its shortcut
// asks about it, and the first question is the one a person sees first.
test("a shortcut with a trigger first asks to turn it on", () => {
  const timed = kit.SHORTCUTS.filter((r) => shortcut(r, 0).WFWorkflowTriggers.length);
  assert.deepEqual(timed.map((r) => r.title), ["Sanguine Newsprint", "Sanguine Lamp", "Sanguine Candle", "Sanguine app opened", "Sanguine app closed"]);
  for (const r of timed) {
    const { WFWorkflowTriggers: [trigger], WFWorkflowImportQuestions: [first] } = shortcut(r, 0);
    assert.deepEqual([first.ParameterKey, first.TriggerUUID], ["__enabled__", trigger.WFTriggerUUID], r.title);
  }
});

// Source: the goal, signed files in site/kit/, and the wish that they name no developer account. appleId
// throws when a signature names anyone but Apple.
test("every shortcut is signed as it is built now, by Apple and no one else", () => {
  const signed = manifest();
  const KIT = new URL("../site/kit/", import.meta.url);
  const all = files();
  for (const file of all) {
    const url = new URL(file.path, KIT);
    assert.ok(existsSync(url), `${file.path} is missing. Run tools/kit.sh.`);
    assert.equal(signed[file.path]?.source, sha256(source(file)), `${file.path} changed after it was signed. Run tools/kit.sh.`);
    assert.equal(signed[file.path].id, appleId(readFileSync(url)), `${file.path} is not the file its link opens`);
    assert.equal(basename(file.path), `Sanguine ${file.row.name}.shortcut`);
  }
  const kept = readdirSync(KIT, { recursive: true }).filter((f) => f.endsWith(".shortcut"));
  assert.deepEqual(kept.sort(), all.map((f) => f.path).sort());
});

// Source: a bug. Ten files came back from signing with the start time of another time zone, or damaged.
const mac = process.platform === "darwin";
test("every signed file holds its own shortcut", { skip: !mac && "only a Mac has the tools that open a signed file" }, () => {
  const wrong = files().filter((file) => !holds(fileURLToPath(new URL(`../site/kit/${file.path}`, import.meta.url)), source(file)));
  assert.deepEqual(wrong.map((file) => file.path), []);
});
