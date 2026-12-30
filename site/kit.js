(function () {
  "use strict";

  // One row per shortcut, in the order of the app's menu. tools/kit.mjs builds the shortcut files from
  // these rows and the page at phone/ lists them. Names, dark modes and times come from core/look.blood
  // and core/day.blood; tests/kit_tests.mjs fails when they differ.
  //
  // `on` names the settings a mode turns on; it turns every other one off.
  // `turnOn` and `choose` are the questions iOS asks when a shortcut with a trigger is added.
  // `color` and `glyph` are the shortcut's icon: a tile color dark enough for its white title, and a
  // number from Apple's own icon set.
  const MODES = [
    { id: "true-color", name: "True color", on: [], color: "#0B0B0B", glyph: 59866,
      about: "Turns the kit's settings off. Run it again to go back to your mode." },
    { id: "newsprint", name: "Newsprint", on: ["gray"], color: "#6F695E", glyph: 62233,
      about: "Gray.",
      minute: 420, at: "7:00 AM", turnOn: "Turn this on to start Newsprint every day at 7:00 AM." },
    { id: "dusk", name: "Dusk", on: ["warm"], color: "#B25E12", glyph: 61733,
      about: "Warm, in color." },
    { id: "lamp", name: "Lamp", on: ["gray", "warm"], color: "#8E4A10", glyph: 61763,
      about: "Gray and warm.",
      minute: 1140, at: "7:00 PM", turnOn: "Turn this on to start Lamp every day at 7:00 PM." },
    { id: "candle", name: "Candle", on: ["gray", "warm", "dim", "dark"], color: "#5E3000", glyph: 59734,
      about: "Gray, warm and dim, with apps in dark mode.",
      minute: 1320, at: "10:00 PM", turnOn: "Turn this on to start Candle every day at 10:00 PM." },
    { id: "darkroom", name: "Darkroom", on: ["gray", "red", "dim", "dark"], color: "#CC0000", glyph: 59682,
      about: "Red and dim, with apps in dark mode." }
  ];

  // The apps the two helpers start with: name and bundle identifier. A person changes them in Shortcuts.
  const APPS = [["Photos", "com.apple.mobileslideshow"], ["Camera", "com.apple.camera"]];
  const HELPERS = [
    { id: "app-opened", name: "app opened", color: "#454542", glyph: 62308,
      about: "Shows true color while an app you choose is open.",
      when: "opened", apps: APPS, turnOn: "Turn this on to run it when an app you choose opens.",
      choose: "Show these apps in true color." },
    { id: "app-closed", name: "app closed", color: "#454542", glyph: 62308,
      about: "Goes back to your mode when that app closes.",
      when: "closed", apps: APPS, turnOn: "Turn this on to run it when an app you choose closes.",
      choose: "Choose the same apps as in Sanguine app opened." }
  ];

  // iOS keeps a trigger's time as one moment, read on the phone's own clock, so 7:00 AM in New York is
  // 4:00 AM in Los Angeles. Each scheduled shortcut therefore has a file for every offset from UTC, in
  // minutes, that a time zone has on DAY. The page links the file for the phone's own offset.
  const DAY = [2026, 0, 1];
  const OFFSETS = [
    -660, -600, -570, -540, -480, -420, -360, -300, -240, -210, -180, -120, -60, 0, 60, 120, 180, 210, 240,
    270, 300, 330, 345, 360, 390, 420, 480, 525, 540, 570, 600, 630, 660, 720, 780, 825, 840
  ];
  const offsetHere = () => -new Date(...DAY, 12).getTimezoneOffset();

  const SHORTCUTS = [...MODES, ...HELPERS].map((row) => ({ ...row, title: `Sanguine ${row.name}` }));

  // The file's name becomes the shortcut's name when it is added.
  const fileOf = (row, offset) => `${row.minute === undefined ? "" : `utc${offset}/`}${row.title}.shortcut`;

  if (typeof module !== "undefined") {
    module.exports = { MODES, SHORTCUTS, DAY, OFFSETS, offsetHere, fileOf };
    return;
  }

  // ---- The page at phone/ ----

  const KIT = globalThis.SANGUINE_KIT;
  const element = (tag, className, ...inside) => {
    const made = document.createElement(tag);
    made.className = className;
    made.append(...inside);
    return made;
  };
  const link = (href, className, text, label) => {
    const made = element("a", className, text);
    made.href = href;
    made.setAttribute("aria-label", label);
    return made;
  };

  function icon(row) {
    const SVG = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 16 16");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(SVG, "use");
    use.setAttribute("href", `#icon-${row.when ? "app" : row.id}`);
    svg.append(use);
    const tile = element("span", "kit-icon", svg);
    tile.style.background = row.color;
    return tile;
  }

  function kitRow(row) {
    const words = element("div", "kit-words", element("h4", "kit-name", row.name), element("p", "", row.about));
    if (row.at) words.append(element("p", "kit-time", `Every day at ${row.at}`));
    const { id } = KIT[fileOf(row, offsetHere())];
    return element("li", "kit-row", icon(row), words, link(`https://www.icloud.com/shortcuts/${id}`, "btn btn-main kit-add", "Add", `Add ${row.title}`));
  }

  function fileRow(row) {
    const path = fileOf(row, offsetHere()).split("/").map(encodeURIComponent).join("/");
    return element("li", "", link(`../kit/${path}`, "", row.name, `Download ${row.title}`));
  }

  const lists = {
    timed: [SHORTCUTS.filter((r) => r.at), kitRow],
    hand: [SHORTCUTS.filter((r) => !r.at && !r.when), kitRow],
    apps: [SHORTCUTS.filter((r) => r.when), kitRow],
    files: [SHORTCUTS, fileRow]
  };
  for (const list of document.querySelectorAll("[data-kit]")) {
    const [rows, draw] = lists[list.dataset.kit];
    list.append(...rows.map(draw));
  }
})();
