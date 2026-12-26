(function () {
  var defaults = { theme: "obsidian", density: "comfortable", accent: "violet", reduceMotion: false, effects: true };
  var prefs = defaults;
  try {
    var raw = localStorage.getItem("ops-studio-prefs-v1");
    if (raw) {
      var saved = JSON.parse(raw);
      if (saved && typeof saved === "object") {
        prefs = Object.assign({}, defaults, saved);
      }
    }
  } catch (error) {
    prefs = defaults;
  }
  var themes = {
    obsidian: "dark",
    aurora: "dark",
    midnight: "dark",
    graphite: "dark",
    ember: "dark",
    daylight: "light",
  };
  var base = themes[prefs.theme] || "dark";
  var root = document.documentElement;
  root.dataset.theme = themes[prefs.theme] ? prefs.theme : "obsidian";
  root.dataset.base = base;
  root.dataset.density = prefs.density === "compact" ? "compact" : "comfortable";
  root.dataset.accent = prefs.accent || "violet";
  root.dataset.motion = prefs.reduceMotion ? "reduced" : "full";
  root.dataset.effects = prefs.effects === false ? "off" : "on";
  root.style.colorScheme = base;
})();
