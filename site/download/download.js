/* Prompt2Product download page (R1456). A plain script, no framework.
 *
 * Pure functions: detect, pick, formatSize, validLatest. In node they are a
 * CommonJS module (the tests); in the browser they are window.P2PDownload and
 * the DOM glue at the end fills the page from latest.json.
 *
 * The only request is latest.json, from <meta name="p2p-latest">. Every value
 * from it goes into the page with textContent or as an https link, never as HTML.
 */
(function () {
  "use strict";

  var RELEASES = "https://github.com/atechdotdev/prompt-to-product/releases/latest";
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July",
                "August", "September", "October", "November", "December"];

  function archFromHint(h) {
    var a = h && typeof h.architecture === "string" ? h.architecture.toLowerCase() : "";
    if (a === "arm") return "arm64";
    if (a === "x86") return "x86_64";
    return null;
  }

  // nav = {userAgent, platform, maxTouchPoints, uaData: {platform, mobile} | null,
  //        highEntropy: {architecture, bitness} | null}
  function detect(nav) {
    nav = nav || {};
    var ua = typeof nav.userAgent === "string" ? nav.userAgent : "";
    var uaData = nav.uaData || null;
    var hint = archFromHint(nav.highEntropy);
    var touch = Number(nav.maxTouchPoints) || 0;
    var out = {os: "other", arch: null, archSure: false, mobile: false};

    if ((uaData && uaData.mobile === true) || /Android|iPhone|iPad|Mobile/.test(ua) ||
        (/Macintosh/.test(ua) && touch > 1)) {
      out.mobile = true;
      return out;
    }
    if (/CrOS/.test(ua)) return out;
    if (/Mac OS X|Macintosh/.test(ua)) {
      // Safari and Firefox always say "Intel", also on Apple silicon: only the
      // high-entropy hint (Chrome, Edge) tells the chip.
      out.os = "macos";
      if (hint) { out.arch = hint; out.archSure = true; }
      return out;
    }
    if (/Linux/.test(ua)) {
      out.os = "linux";
      if (hint) { out.arch = hint; out.archSure = true; }
      else if (/x86_64|amd64/i.test(ua)) { out.arch = "x86_64"; out.archSure = true; }
      else if (/aarch64|arm/i.test(ua)) { out.arch = "arm64"; out.archSure = true; }
      return out;
    }
    if (/Windows/.test(ua)) {
      out.os = "windows";
      if (hint) { out.arch = hint; out.archSure = true; }
      return out;
    }
    return out;
  }

  function validLatest(doc) {
    return !!doc && typeof doc === "object" && doc.schema === 1 &&
      doc.product === "Prompt2Product" && Array.isArray(doc.assets);
  }

  function usable(a) {
    return !!a && typeof a === "object" && typeof a.name === "string" &&
      typeof a.url === "string" && /^https:\/\//.test(a.url) &&
      typeof a.os === "string" && typeof a.arch === "string";
  }

  function pick(latest, platform) {
    var out = {primary: null, alt: null, others: [], note: "offline"};
    if (!validLatest(latest)) return out;
    var assets = latest.assets.filter(usable);
    var p = platform || {};
    function find(os, arch) {
      for (var i = 0; i < assets.length; i++) {
        if (assets[i].os === os && assets[i].arch === arch) return assets[i];
      }
      return null;
    }

    if (p.mobile) {
      out.note = "mobile";
    } else if (p.os === "macos") {
      var arm = find("macos", "arm64");
      var intel = find("macos", "x86_64");
      if (!arm && !intel) {
        out.note = "other";
      } else if (p.archSure) {
        var want = p.arch === "x86_64" ? intel : arm;
        out.primary = want || arm || intel;
        out.note = "ok";
      } else {
        // Most Mac visitors have Apple silicon (0.1.3: 33 arm64 to 4 x86_64 downloads).
        out.primary = arm || intel;
        out.alt = arm && intel ? intel : null;
        out.note = "mac-guess";
      }
    } else if (p.os === "linux") {
      if (p.arch === "arm64") {
        out.note = "linux-arm";
      } else {
        out.primary = p.arch === "x86_64" ? find("linux", "x86_64") : null;
        out.note = out.primary ? "ok" : "other";
      }
    } else if (p.os === "windows") {
      out.note = "windows";
    } else {
      out.note = "other";
    }
    out.others = assets.filter(function (a) { return a !== out.primary && a !== out.alt; });
    return out;
  }

  function formatSize(bytes) {
    if (typeof bytes !== "number" || !isFinite(bytes) || bytes <= 0) return "";
    if (bytes >= 1e9 || Math.round(bytes / 1e6) >= 1000) {
      return String(Math.round(bytes / 1e8) / 10) + " GB";
    }
    if (bytes >= 1e6 || Math.round(bytes / 1e3) >= 1000) {
      return String(Math.round(bytes / 1e6)) + " MB";
    }
    if (bytes >= 1e3) return String(Math.round(bytes / 1e3)) + " kB";
    return String(Math.round(bytes)) + " bytes";
  }

  function formatDate(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof iso === "string" ? iso : "");
    if (!m) return "";
    var month = MONTHS[Number(m[2]) - 1];
    if (!month) return "";
    return String(Number(m[3])) + " " + month + " " + m[1];
  }

  var api = {detect: detect, pick: pick, formatSize: formatSize, validLatest: validLatest,
             formatDate: formatDate};

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (typeof window === "undefined" || typeof document === "undefined") return;
  window.P2PDownload = api;

  // ---------------------------------------------------------------- DOM glue

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    for (var k in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, k)) e.setAttribute(k, attrs[k]);
    }
    if (text) e.textContent = text;
    return e;
  }

  function copyButton(getText, what) {
    var b = el("button", {type: "button", "class": "copy", "aria-label": "Copy " + what}, "Copy");
    b.addEventListener("click", function () {
      var text = getText();
      function done() {
        b.textContent = "Copied";
        setTimeout(function () { b.textContent = "Copy"; }, 2000);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      }
    });
    return b;
  }

  function shaBlock(asset) {
    var d = el("div", {"class": "sha"});
    d.appendChild(el("span", {"class": "sha-label"}, "SHA-256"));
    var code = el("code", null, typeof asset.sha256 === "string" ? asset.sha256 : "");
    d.appendChild(code);
    d.appendChild(copyButton(function () { return code.textContent; }, "SHA-256"));
    return d;
  }

  function sizeSpan(asset) {
    return el("span", {"class": "size"}, formatSize(asset.size));
  }

  function para(text, attrs) {
    return el("p", attrs || null, text);
  }

  function renderGet(card, choice) {
    var note = choice.note;
    card.textContent = "";
    if (note === "offline") {
      card.appendChild(para("We could not load the newest version just now. The files are on GitHub.",
                            {id: "offline"}));
      card.appendChild(el("a", {id: "primary", "class": "btn-primary", href: RELEASES},
                          "See all downloads on GitHub"));
      return;
    }
    if (choice.primary) {
      var row = el("div", {"class": "get-row"});
      row.appendChild(el("a", {id: "primary", "class": "btn-primary", href: choice.primary.url},
                         "Download for " + (choice.primary.label || choice.primary.name)));
      row.appendChild(sizeSpan(choice.primary));
      card.appendChild(row);
      card.appendChild(shaBlock(choice.primary));
    }
    if (note === "mac-guess") {
      if (choice.alt) {
        var p = el("p", {"class": "alt-line"});
        p.appendChild(el("a", {id: "alt", href: choice.alt.url},
                         "Mac with an Intel processor? Download that version"));
        p.appendChild(document.createTextNode(" "));
        p.appendChild(sizeSpan(choice.alt));
        card.appendChild(p);
      }
      card.appendChild(para("Not sure which Mac you have? Open the Apple menu, then About This Mac. " +
                            "If it says Chip and Apple M1 or newer, you have Apple silicon.",
                            {"class": "hint"}));
    } else if (note === "linux-arm") {
      card.appendChild(para("There is no build for Linux on ARM yet."));
    } else if (note === "windows") {
      card.appendChild(para("Prompt2Product does not run on Windows yet. " +
                            "It runs on a Mac or a Linux computer."));
    } else if (note === "mobile") {
      card.appendChild(para("Prompt2Product runs on a Mac or a Linux computer. Open this page there."));
    } else if (note === "other") {
      card.appendChild(para("Choose the file for your computer below."));
    }
  }

  function renderFirstOpen(section, body, choice) {
    var a = choice.primary;
    body.textContent = "";
    if (!a) { section.hidden = true; return; }
    if (a.os === "macos") {
      body.appendChild(para("Open the disk image and drag Prompt2Product to Applications."));
      if (a.notarized === false) {
        body.appendChild(para("macOS may say it cannot check this app. Use the terminal " +
                              "installer below instead. It checks the download for you."));
      }
    } else {
      var p = para("Allow the file to run: right-click it, Properties, Permissions, " +
                   "Allow executing as a program. Or run ");
      p.appendChild(el("code", null, "chmod +x " + a.name));
      p.appendChild(document.createTextNode(". The first time it starts, the app offers to " +
                                            "add itself to your applications menu."));
      body.appendChild(p);
    }
    section.hidden = false;
  }

  function renderOthers(section, list, others) {
    list.textContent = "";
    others.forEach(function (a) {
      var li = el("li");
      var head = el("div", {"class": "row-head"});
      head.appendChild(el("span", {"class": "row-label"}, a.label || a.name));
      head.appendChild(sizeSpan(a));
      li.appendChild(head);
      li.appendChild(el("a", {href: a.url, "class": "file"}, a.name));
      li.appendChild(shaBlock(a));
      list.appendChild(li);
    });
    section.hidden = others.length === 0;
  }

  function render(latest, platform) {
    var choice = pick(latest, platform);
    var $ = function (id) { return document.getElementById(id); };
    document.documentElement.setAttribute("data-note", choice.note);
    renderGet($("get-body"), choice);
    renderFirstOpen($("first-open"), $("first-open-body"), choice);
    renderOthers($("others"), $("others-list"), choice.note === "offline" ? [] : choice.others);
    var version = $("version");
    if (choice.note === "offline") {
      version.hidden = true;
    } else {
      var date = formatDate(latest.date);
      version.textContent = "Version " + latest.version + (date ? ", " + date : "") + ".";
      version.hidden = false;
      var cmd = latest.install && latest.install.unix;
      if (typeof cmd === "string" &&
          /^curl -fsSL https:\/\/raw\.githubusercontent\.com\/[\w.-]+\/[\w.-]+\/main\/install\.sh \| bash$/.test(cmd)) {
        $("oneliner").textContent = cmd;
      }
      if (typeof latest.notes_url === "string" && /^https:\/\/github\.com\//.test(latest.notes_url)) {
        $("notes").setAttribute("href", latest.notes_url);
      }
      if (typeof latest.page_url === "string" && /^https:\/\/github\.com\//.test(latest.page_url)) {
        $("files").setAttribute("href", latest.page_url);
      }
    }
    return choice;
  }

  function platformHints() {
    var d = navigator.userAgentData;
    var nav = {
      userAgent: navigator.userAgent, platform: navigator.platform,
      maxTouchPoints: navigator.maxTouchPoints,
      uaData: d ? {platform: d.platform, mobile: d.mobile} : null, highEntropy: null
    };
    if (!d || typeof d.getHighEntropyValues !== "function") return Promise.resolve(nav);
    return d.getHighEntropyValues(["architecture", "bitness"]).then(function (h) {
      nav.highEntropy = {architecture: h.architecture, bitness: h.bitness};
      return nav;
    }, function () { return nav; });
  }

  function loadLatest() {
    var meta = document.querySelector('meta[name="p2p-latest"]');
    var url = meta ? meta.getAttribute("content") : "latest.json";
    var ctl = typeof AbortController === "function" ? new AbortController() : null;
    var timer = ctl ? setTimeout(function () { ctl.abort(); }, 10000) : null;
    return fetch(url, {cache: "no-cache", signal: ctl ? ctl.signal : undefined})
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; })
      .then(function (doc) { if (timer) clearTimeout(timer); return doc; });
  }

  function start() {
    var oneliner = document.getElementById("oneliner");
    var slot = document.getElementById("oneliner-copy");
    if (oneliner && slot) {
      slot.appendChild(copyButton(function () { return oneliner.textContent; }, "the command"));
    }
    Promise.all([loadLatest(), platformHints()]).then(function (got) {
      render(got[0], detect(got[1]));
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
