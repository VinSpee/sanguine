import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { STEPS, setUp } from "../site/android/setup.js";

/** The line and the address that the app itself shows until it has its permission. */
const screen = readFileSync(new URL("../android/ui/screen.blood", import.meta.url), "utf8");
const GRANT = screen.match(/GRANT: str = "(.+)"/)[1];
const PAGE = screen.match(/PAGE: str = "(.+)"/)[1];

/** Runs the setup against a phone that answers as `phone` says, and keeps what the phone was asked to do. */
async function setUpWith(phone = {}) {
  const asked = [];
  const answer = (name, value) => { if (phone[name] instanceof Error) throw phone[name]; return phone[name] ?? value; };
  const adb = {
    subprocess: { noneProtocol: { spawnWaitText: async (line) => { asked.push(line); return answer(line.split(" ")[0], ""); } } },
    close: async () => { asked.push("close"); }
  };
  const library = {
    Adb: function () { return adb; },
    AdbDaemonTransport: { authenticate: async () => answer("allow") },
    AdbWebCredentialStore: class {},
    PackageManager: class { async pushAndInstallStream() { asked.push("install"); answer("install"); } }
  };
  const picked = { serial: "serial", connect: async () => ({}), raw: { close: async () => { asked.push("close"); } } };
  const usb = { requestDevice: async () => ("picked" in phone ? phone.picked : picked) };
  const steps = [];
  let stopped = null;
  try {
    for await (const step of setUp(usb, library, async () => new Blob())) steps.push(step);
  } catch (e) {
    stopped = e.message;
  }
  return { steps, asked, stopped };
}

// The words of Android 16's own `dumpsys package` for an app that has the permission, and for one that has not.
const GRANTED = "    install permissions:\n      android.permission.WRITE_SECURE_SETTINGS: granted=true\n";
const NOT_GRANTED = "    install permissions:\n      android.permission.RECEIVE_BOOT_COMPLETED: granted=true\n";

// Source: the request for a page that "installs the app and grants the permission over USB", and the app's own line.
test("the page installs the app, gives it the app's own permission, and opens it", async () => {
  const { steps, asked, stopped } = await setUpWith({ dumpsys: GRANTED });
  assert.equal(stopped, null);
  assert.deepEqual(steps, STEPS);
  assert.deepEqual(asked.map((a) => `adb shell ${a}`).filter((a) => a.includes(" pm ")), [GRANT]);
  assert.ok(asked.indexOf("install") < asked.findIndex((a) => a.startsWith("pm ")));
  assert.equal(asked.at(-1), "close");
});

// Source: the app's setup screen names this page, and an installed copy keeps the address it was built with.
test("the address that the app names is the setup page's own", () => {
  const { host, pathname } = new URL(`https://${PAGE}/`);
  assert.equal(host, "sanguine.vinspee.me");
  assert.ok(existsSync(new URL(`../site${pathname}setup.js`, import.meta.url)));
});

// Source: the same request. A phone that refuses must not be told that it is ready.
test("the setup stops at the step that the phone refuses, and lets go of the phone", async () => {
  const refusals = [
    [{ picked: undefined }, "choose", ""],
    [{ allow: new Error("closed") }, "allow", "closed"],
    [{ install: new Error("INSTALL_FAILED_USER_RESTRICTED") }, "install", "INSTALL_FAILED_USER_RESTRICTED"],
    [{ pm: "java.lang.SecurityException", dumpsys: NOT_GRANTED }, "permit", "java.lang.SecurityException"],
    [{ dumpsys: GRANTED, am: "Error type 3" }, "open", "Error type 3"]
  ];
  for (const [phone, at, words] of refusals) {
    const { steps, asked, stopped } = await setUpWith(phone);
    assert.equal(steps.at(-1), at);
    assert.equal(stopped, words, at);
    if (at !== "choose") assert.equal(asked.at(-1), "close", at);
    if (["choose", "allow", "install"].includes(at)) assert.ok(!asked.some((a) => a.startsWith("pm ")), at);
  }
});
