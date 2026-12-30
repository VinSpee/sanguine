// Builds the iPhone shortcuts from the rows in site/kit.js. tools/kit.sh runs this and has Apple sign the files.
import { execFileSync, spawnSync } from "node:child_process";
import { createHash, X509Certificate } from "node:crypto";
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { MODES, SHORTCUTS, DAY, OFFSETS, fileOf } = require("../site/kit.js");
const KIT = new URL("../site/kit/", import.meta.url);

const ACCESSIBILITY = "com.apple.AccessibilityUtilities.AXSettingsShortcuts.";
const APPLE = "is.workflow.actions.";
const SWITCH = {
  gray: (on) => [`${ACCESSIBILITY}AXToggleZoomIntent`, { state: Number(on), ShowWhenRun: false }],
  red: (on) => [`${ACCESSIBILITY}AXToggleColorFiltersIntent`, { state: Number(on), ShowWhenRun: false }],
  dim: (on) => [`${ACCESSIBILITY}AXToggleWhitePointIntent`, { state: Number(on), ShowWhenRun: false }],
  warm: (on) => [`${APPLE}nightshift.set`, { operation: "set", OnValue: on, ShowWhenRun: false }]
};
const appearance = (style) => [`${APPLE}appearance`, { operation: "set", style, ShowWhenRun: false }];

// Night Shift takes away the red of Color Filters, so red goes off before Night Shift goes on, and
// Night Shift goes off before red goes on.
const OFF_ORDER = ["red", "warm", "gray", "dim"];
const ON_ORDER = ["gray", "warm", "red", "dim"];

const HAS_VALUE = 100;
const HAS_NO_VALUE = 101;
const IS = 4;

const attachment = (Value) => ({ Value, WFSerializationType: "WFTextTokenAttachment" });
/** Text with one variable at its end. */
const textWith = (start, variable) => ({
  Value: { string: `${start}\uFFFC`, attachmentsByRange: { [`{${start.length}, 1}`]: variable } },
  WFSerializationType: "WFTextTokenString"
});
const INPUT = { Type: "ExtensionInput" };
const app = (Name, BundleIdentifier) => ({ Name, BundleIdentifier, TeamIdentifier: "0000000000" });

/** Collects the steps of one shortcut. Its identifiers come from the shortcut's id, so the same rows always build the same file. */
function recorder(id) {
  const actions = [];
  let made = 0;
  const uuid = () => {
    const h = createHash("sha256").update(`${id} ${made++}`).digest("hex").toUpperCase();
    return [h.slice(0, 8), h.slice(8, 12), `4${h.slice(13, 16)}`, `8${h.slice(17, 20)}`, h.slice(20, 32)].join("-");
  };
  const add = (WFWorkflowActionIdentifier, params = {}) => {
    const UUID = uuid();
    actions.push({ WFWorkflowActionIdentifier, WFWorkflowActionParameters: { ...params, UUID } });
    return { Type: "ActionOutput", OutputUUID: UUID, OutputName: "Result" };
  };
  const conditional = (GroupingIdentifier, WFControlFlowMode, params) =>
    add(`${APPLE}conditional`, { GroupingIdentifier, WFControlFlowMode, ...params });
  const when = (variable, WFCondition, params, then, otherwise) => {
    const group = uuid();
    conditional(group, 0, { WFInput: { Type: "Variable", Variable: attachment(variable) }, WFCondition, ...params });
    then();
    if (otherwise) {
      conditional(group, 1);
      otherwise();
    }
    conditional(group, 2);
  };
  return { actions, uuid, add, when };
}

/** The steps of one shortcut. */
function steps(row, { actions, add, when }) {
  add(`${APPLE}comment`, { WFCommentActionText: `${row.title}\n${row.about}` });

  // iCloud carries stored values to a person's other devices, so each one carries its device's name.
  const device = add(`${APPLE}getdevicedetails`, { WFDeviceDetail: "Device Name" });
  const at = (name) => ({ WFStoredContentKey: textWith(`Sanguine ${name} on `, device), WFStoredContentGlobalValue: true });
  const store = (name, WFInput) => add(`${APPLE}setstoredcontent`, { ...at(name), WFInput });
  const stored = (name) => add(`${APPLE}getstoredcontent`, at(name));
  const forget = (name) => add(`${APPLE}deletestoredcontent`, at(name));

  const show = (on) => {
    for (const s of OFF_ORDER) if (!on.includes(s)) add(...SWITCH[s](false));
    for (const s of ON_ORDER) if (on.includes(s)) add(...SWITCH[s](true));
    if (on.includes("dark")) {
      const now = add(`${APPLE}getdevicedetails`, { WFDeviceDetail: "Current Appearance" });
      const dark = add(`${APPLE}properties.appearance`, { WFContentItemPropertyName: "Dark Mode Is On", WFInput: attachment(now) });
      when(dark, IS, { WFNumberValue: "1" }, () => {}, () => {
        store("light", "on");
        add(...appearance("dark"));
      });
    } else {
      when(stored("light"), HAS_VALUE, {}, () => {
        add(...appearance("light"));
        forget("light");
      });
    }
  };
  const showStoredMode = () => {
    const mode = stored("mode");
    for (const m of MODES) {
      if (m.id !== "true-color") when(mode, IS, { WFConditionalActionString: m.name }, () => show(m.on));
    }
  };

  if (row.id === "true-color") {
    when(stored("true color"), HAS_VALUE, {}, () => {
      forget("true color");
      when(stored("app"), HAS_NO_VALUE, {}, showStoredMode);
    }, () => {
      store("true color", "on");
      show(row.on);
    });
  } else if (row.id === "app-opened") {
    store("app", textWith("app ", INPUT));
    show([]);
  } else if (row.id === "app-closed") {
    // Going straight from one listed app to another runs both helpers at about the same time, in either
    // order. The wait lets the second app's name be stored first, and then only the app that was opened
    // last ends true color.
    add(`${APPLE}delay`, { WFDelayTime: 1 });
    when(stored("app"), IS, { WFConditionalActionString: textWith("app ", INPUT) }, () => {
      forget("app");
      when(stored("true color"), HAS_NO_VALUE, {}, showStoredMode);
    });
  } else {
    store("mode", row.name);
    forget("true color");
    when(stored("app"), HAS_NO_VALUE, {}, () => show(row.on));
  }

  // iOS draws the Settings icon on a shortcut whose steps all belong to Settings. A step of another app,
  // even one that is never reached, keeps the shortcut's own icon.
  add(`${APPLE}exit`);
  add(`${APPLE}comment`, { WFCommentActionText: "The step below never runs. It keeps this shortcut's own icon in place of the Settings one." });
  add(`${APPLE}openapp`, { WFAppIdentifier: "com.apple.mobilesafari", WFSelectedApp: app("Safari", "com.apple.mobilesafari") });
  return actions;
}

function trigger(row, offset) {
  if (row.minute !== undefined) return ["WFTimeOfDayTrigger", { WFTime: new Date(Date.UTC(...DAY, 0, row.minute - offset)) }];
  if (row.apps) return ["WFAppInFocusTrigger", { WFSelectedApps: row.apps.map((a) => app(...a)), WFAppState: row.when }];
}

/** One shortcut, as the property list an iPhone reads. A scheduled one is for phones `offset` minutes from UTC. */
export function shortcut(row, offset) {
  const record = recorder(row.id);
  const [WFTriggerIdentifier, WFTriggerSerializedParameters] = trigger(row, offset) ?? [];
  const WFTriggerUUID = record.uuid();
  return {
    WFWorkflowActions: steps(row, record),
    WFWorkflowTriggers: WFTriggerIdentifier ? [{ WFTriggerIdentifier, WFTriggerUUID, WFTriggerSerializedParameters }] : [],
    // A trigger arrives turned off unless the shortcut asks about it when it is added. The question cannot
    // start at "on": iOS 27.0 then shows the switch on, yet Skip Setup adds the shortcut with its trigger off.
    WFWorkflowImportQuestions: [["__enabled__", row.turnOn], ["WFSelectedApps", row.choose]]
      .filter(([, Text]) => Text)
      .map(([ParameterKey, Text]) => ({ Category: "Trigger", ParameterKey, Text, TriggerUUID: WFTriggerUUID })),
    WFWorkflowIcon: {
      // A signed 32-bit number: red, green, blue, opacity.
      WFWorkflowIconStartColor: parseInt(`${row.color.slice(1)}FF`, 16) | 0,
      WFWorkflowIconGlyphNumber: row.glyph
    },
    WFWorkflowInputContentItemClasses: row.when ? ["WFAppContentItem"] : [],
    WFWorkflowOutputContentItemClasses: [],
    WFWorkflowTypes: ["WFWorkflowTypeShowInSearch"],
    WFQuickActionSurfaces: [],
    WFWorkflowHasOutputFallback: false,
    WFWorkflowHasShortcutInputVariables: Boolean(row.when),
    WFWorkflowClientVersion: "4711",
    WFWorkflowMinimumClientVersion: 900,
    WFWorkflowMinimumClientVersionString: "900"
  };
}

const escape = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const element = (v) => {
  if (typeof v === "string") return `<string>${escape(v)}</string>`;
  if (typeof v === "boolean") return v ? "<true/>" : "<false/>";
  if (Number.isInteger(v)) return `<integer>${v}</integer>`;
  if (v instanceof Date) return `<date>${v.toISOString().slice(0, 19)}Z</date>`;
  if (Array.isArray(v)) return `<array>${v.map(element).join("")}</array>`;
  return `<dict>${Object.keys(v).sort().map((k) => `<key>${escape(k)}</key>${element(v[k])}`).join("")}</dict>`;
};
/** The unsigned file. */
export const source = ({ row, offset }) =>
  `<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0">${element(shortcut(row, offset))}</plist>\n`;

/** Every file in the kit. */
export const files = () =>
  SHORTCUTS.flatMap((row) => (row.minute === undefined ? [undefined] : OFFSETS).map((offset) => ({ row, offset, path: fileOf(row, offset) })));

export const sha256 = (data) => createHash("sha256").update(data).digest("hex");

/**
 * The certificates of a signed file, the signer's first. The file starts with "AEA1", then at byte 8 the
 * length of a property list that holds them one after another.
 */
function certificates(file) {
  if (file.toString("latin1", 0, 4) !== "AEA1") throw new Error("not a signed shortcut");
  const head = file.subarray(12, 12 + file.readUInt32LE(8));
  const found = [];
  for (let i = 0; i + 4 < head.length; i++) {
    if (head[i] !== 0x30 || head[i + 1] !== 0x82) continue;
    const end = i + 4 + head.readUInt16BE(i + 2);
    try {
      found.push(new X509Certificate(head.subarray(i, end)));
      i = end - 1;
    } catch {
      // These two bytes also turn up inside other data. Only a whole certificate counts.
    }
  }
  return { head, found };
}

/** The id in the iCloud link of a signed file, once its signature is seen to name only Apple. */
export function appleId(file) {
  const { head, found } = certificates(file);
  const names = found.map((c) => c.subject.split("\n"));
  const id = names[0]?.join().match(/^CN=([0-9a-f]{32}),O=Apple Inc\.,C=US$/)?.[1];
  if (!id || names.length !== 3 || !names.every((n) => n.includes("O=Apple Inc.")) || head.includes("AppleID")) {
    throw new Error(`the signature names someone other than Apple: ${JSON.stringify(names)}`);
  }
  return id;
}

/** A property list as text to compare, or undefined when it is damaged. */
function contents(plist) {
  const { error, status, stdout } = spawnSync("plutil", ["-convert", "xml1", "-o", "-", "-"], { input: plist, encoding: "utf8" });
  if (error) throw error;
  if (status !== 0) return undefined;
  // Signing puts in the version of the Mac's own Shortcuts app and leaves out empty lists.
  return stdout.replace(/^\t<key>WFWorkflowClientVersion<\/key>\n.*\n/m, "").replace(/^\t<key>\w+<\/key>\n\t<array\/>\n/gm, "");
}

/** Whether the signed file at `path` holds `text`, its unsigned source. Only a Mac has the tools that open one. */
export function holds(path, text) {
  const want = contents(text);
  if (want === undefined) throw new Error("plutil cannot read the source, so there is nothing to compare a signed file with");
  const scratch = mkdtempSync(join(tmpdir(), "kit-"));
  try {
    const key = join(scratch, "key.pem");
    writeFileSync(key, certificates(readFileSync(path)).found[0].publicKey.export({ type: "spki", format: "pem" }));
    execFileSync("aa", ["extract", "-d", scratch], { input: execFileSync("aea", ["decrypt", "-i", path, "-sign-pub", key]) });
    return contents(readFileSync(join(scratch, "Shortcut.wflow"))) === want;
  } finally {
    rmSync(scratch, { recursive: true });
  }
}

const manifestUrl = new URL("manifest.js", KIT);
export const manifest = () => (existsSync(manifestUrl) ? require(fileURLToPath(manifestUrl)) : {});

/** Writes the unsigned files that differ from the signed ones, and prints their paths. */
function write(folder, paths) {
  const signed = manifest();
  for (const file of files()) {
    const text = source(file);
    if (paths.length && !paths.includes(file.path)) continue;
    if (signed[file.path]?.source === sha256(text) && existsSync(new URL(file.path, KIT))) continue;
    mkdirSync(dirname(join(folder, file.path)), { recursive: true });
    writeFileSync(join(folder, file.path), text);
    console.log(file.path);
  }
}

/**
 * Moves the signed files that hold their source into the site, or none of them when a signature names
 * someone other than Apple.
 */
function accept(folder) {
  const old = manifest();
  const kit = {};
  const added = [];
  const refused = [];
  for (const file of files()) {
    const from = join(folder, file.path);
    const came = existsSync(from);
    if (came && holds(from, source(file))) {
      kit[file.path] = { id: appleId(readFileSync(from)), source: sha256(source(file)) };
      added.push(file.path);
      continue;
    }
    if (came) refused.push(file.path);
    if (old[file.path]) kit[file.path] = old[file.path];
  }
  for (const path of added) {
    const to = fileURLToPath(new URL(path, KIT));
    mkdirSync(dirname(to), { recursive: true });
    copyFileSync(join(folder, path), to);
    // Apple's tool writes files that only their owner can read, and the web server is someone else.
    chmodSync(to, 0o644);
  }
  const lines = Object.entries(kit).map((entry) => JSON.stringify(entry).slice(1, -1).replace(",", ": "));
  writeFileSync(manifestUrl, `// Written by tools/kit.sh. \`id\` ends the file's iCloud link and \`source\` is the unsigned file's SHA-256.
globalThis.SANGUINE_KIT = {
  ${lines.join(",\n  ")}
};
if (typeof module !== "undefined") module.exports = globalThis.SANGUINE_KIT;
`);
  console.log(`${added.length} signed by Apple and no one else.`);
  if (refused.length) {
    console.error(`These came back with other contents and were left out. Run this again to sign them.\n${refused.join("\n")}`);
    process.exitCode = 1;
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [command, folder, ...paths] = process.argv.slice(2);
  if (command === "write") write(folder, paths);
  else if (command === "accept") accept(folder);
  else throw new Error("usage: node tools/kit.mjs write|accept <folder> [path in site/kit ...]");
}
