// Installs Sanguine on a phone over USB and gives it its permission, from a browser that has WebUSB.
// Android's side of the conversation is ya-webadb's: see adb/adb.js.

export const APP = "me.vinspee.sanguine";
export const PERMISSION = "android.permission.WRITE_SECURE_SETTINGS";

const ANY = /(?:)/;

/** What to do when a step stops: the first line whose pattern fits the words of Android or the browser. */
const ADVICE = {
  choose: [
    [/^$/, "You chose no phone. If the list was empty, check that USB debugging is on and that the cable carries data. Then try again."],
    [ANY, "The browser cannot open the phone. Quit Android Studio, or run adb kill-server in a terminal, because only one program can use the phone at a time. Then try again."]
  ],
  download: [[ANY, "Sanguine did not download. Check your connection, then try again."]],
  allow: [[ANY, "The phone ended the connection. Unplug it, plug it in again, then try again."]],
  install: [
    [/NO_MATCHING_ABIS/, "Sanguine needs a 64-bit ARM phone, and this phone has another kind of processor."],
    [/OLDER_SDK/, "Sanguine needs Android 10 or later, and this phone has an earlier one."],
    [/UPDATE_INCOMPATIBLE/, "This phone has a copy of Sanguine from somewhere else. Pick True color in it, uninstall it, then try again."],
    [/USER_RESTRICTED/, "The phone does not allow apps to be installed over USB. On a Xiaomi phone, turn on Install via USB in Developer options. Then try again."],
    [ANY, "Android did not install Sanguine."]
  ],
  permit: [[ANY, "Android refused the permission. Look for your phone under Phone makers on this page. Then try again."]],
  open: [[ANY, "Sanguine is installed and has its permission, but it did not open. Open it on the phone."]]
};

export const STEPS = Object.keys(ADVICE);

export const advise = (step, said) => ADVICE[step].find(([pattern]) => pattern.test(said))[1];

/**
 * Sets up the phone that the person picks. It yields each step as it begins, and throws where it stops.
 * The browser shows its list of phones only right after a press, so nothing comes before `choose`.
 */
export async function* setUp(usb, { Adb, AdbDaemonTransport, AdbWebCredentialStore, PackageManager }, download) {
  yield "choose";
  const phone = await usb.requestDevice();
  if (!phone) throw new Error();
  const connection = await phone.connect();
  let adb;
  try {
    yield "download";
    const app = await download();

    yield "allow";
    const credentialStore = new AdbWebCredentialStore("Sanguine");
    adb = new Adb(await AdbDaemonTransport.authenticate({ serial: phone.serial, connection, credentialStore }));
    const run = (line) => adb.subprocess.noneProtocol.spawnWaitText(line);

    yield "install";
    await new PackageManager(adb).pushAndInstallStream(app.stream());

    yield "permit";
    const said = await run(`pm grant ${APP} ${PERMISSION}`);
    // Some phone makers refuse without an error, so the phone's own record decides.
    if (!(await run(`dumpsys package ${APP}`)).includes(`${PERMISSION}: granted=true`)) throw new Error(said.trim());

    yield "open";
    const opened = await run(`am start -n ${APP}/.MainActivity`);
    if (opened.includes("Error")) throw new Error(opened.trim());
  } finally {
    // After a phone is unplugged there is nothing left to close, and the first error is the one to show.
    await (adb ?? phone.raw).close().catch(() => {});
  }
}

/** What the person has to do during a step. The other steps need nothing. */
const HINT = {
  choose: "Pick the phone in the browser's list.",
  allow: "Look at the phone and press Allow. If it asks nothing, unplug it and plug it in again."
};

const DROP = { waiting: "#drop-off", now: "#drop-peek", done: "#drop-on", stopped: "#drop-stopped" };

async function start() {
  const one = (q) => document.querySelector(q);
  const button = one("[data-setup-start]");

  document.addEventListener("click", async (e) => {
    const copy = e.target.closest("[data-copy]");
    if (!copy) return;
    await navigator.clipboard.writeText(one(copy.dataset.copy).textContent.trim());
    copy.textContent = "Copied";
    setTimeout(() => { copy.textContent = "Copy"; }, 1400);
  });
  if (navigator.clipboard) document.documentElement.classList.add("can-copy");

  /** `step` is where the setup is, `STEPS.length` when it is finished, and `how` is that step's own state. */
  function show(step, how, words, said = "") {
    STEPS.forEach((name, i) => {
      const state = i < step ? "done" : i > step ? "waiting" : how;
      const row = one(`[data-step="${name}"]`);
      row.dataset.state = state;
      row.querySelector("use").setAttribute("href", DROP[state]);
      row.querySelector(".sr-only").textContent = state === "waiting" ? "" : `, ${state}`;
    });
    one("[data-setup-words]").textContent = words;
    one("[data-setup-said]").textContent = said;
    button.disabled = how === "now";
    if (how !== "now") button.textContent = how === "done" ? "Set up another phone" : "Try again";
  }

  const adb = await import("./adb.js");
  const usb = adb.AdbDaemonWebUsbDeviceManager.BROWSER;
  // A phone's own browser has WebUSB too, but it cannot reach the phone that it runs on.
  if (!usb || navigator.userAgentData?.mobile) return;
  one("[data-setup-without]").hidden = true;
  one("[data-setup]").hidden = false;

  const download = async () => {
    const answer = await fetch("../sanguine.apk");
    if (!answer.ok) throw new Error(`The site answered ${answer.status}.`);
    return answer.blob();
  };

  button.addEventListener("click", async () => {
    let step = STEPS[0];
    try {
      for await (step of setUp(usb, adb, download)) show(STEPS.indexOf(step), "now", HINT[step] ?? "");
      show(STEPS.length, "done", "Sanguine is open on the phone. The permission stays, so you can turn USB debugging off again.");
    } catch (e) {
      show(STEPS.indexOf(step), "stopped", advise(step, e.message), e.message);
    }
  });
}

if (globalThis.document) start();
