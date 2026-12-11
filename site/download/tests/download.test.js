// Unit tests of the download page's pure functions (R1458). node:test, no npm packages.
//
//   node --test site/download/tests/download.test.js
//
// Always name this file: node 21 and later read a folder argument as a module
// path and fail. P2P_DOWNLOAD_JS points the tests at another copy of
// download.js (test_page.py's sabotage run uses that).
"use strict";

const {describe, it} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const modPath = process.env.P2P_DOWNLOAD_JS
  ? path.resolve(process.env.P2P_DOWNLOAD_JS)
  : path.join(__dirname, "..", "download.js");
const {detect, pick, formatSize, validLatest} = require(modPath);

const SAMPLE = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "latest.sample.json"), "utf8"));
const sample = () => JSON.parse(JSON.stringify(SAMPLE));

const UA = {
  safariMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 " +
             "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
  chromeMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
             "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
  firefoxUbuntu: "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
  chromeLinuxArm: "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) " +
                  "Chrome/131.0.0.0 Safari/537.36",
  edgeWindows: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) " +
               "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
  iphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 " +
          "(KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
  android: "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) " +
           "Chrome/131.0.0.0 Mobile Safari/537.36",
  chromeos: "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 (KHTML, like Gecko) " +
            "Chrome/131.0.0.0 Safari/537.36",
};

function nav(userAgent, extra) {
  return Object.assign({userAgent, platform: "", maxTouchPoints: 0, uaData: null, highEntropy: null},
                       extra || {});
}

function plat(os, arch, archSure, mobile) {
  return {os, arch, archSure: !!archSure, mobile: !!mobile};
}

describe("detect", () => {
  it("Safari on a Mac: macOS, chip unknown", () => {
    assert.deepEqual(detect(nav(UA.safariMac)), plat("macos", null, false));
  });
  it("Chrome on Apple silicon: arm64, sure", () => {
    assert.deepEqual(detect(nav(UA.chromeMac, {uaData: {platform: "macOS", mobile: false},
                                               highEntropy: {architecture: "arm", bitness: "64"}})),
                     plat("macos", "arm64", true));
  });
  it("Chrome on an Intel Mac: x86_64, sure", () => {
    assert.deepEqual(detect(nav(UA.chromeMac, {uaData: {platform: "macOS", mobile: false},
                                               highEntropy: {architecture: "x86", bitness: "64"}})),
                     plat("macos", "x86_64", true));
  });
  it("an empty architecture hint is no hint", () => {
    assert.deepEqual(detect(nav(UA.safariMac, {highEntropy: {architecture: "", bitness: ""}})),
                     plat("macos", null, false));
  });
  it("Firefox on Ubuntu: linux x86_64", () => {
    assert.deepEqual(detect(nav(UA.firefoxUbuntu)), plat("linux", "x86_64", true));
  });
  it("Chrome on Linux aarch64: linux arm64", () => {
    assert.deepEqual(detect(nav(UA.chromeLinuxArm)), plat("linux", "arm64", true));
  });
  it("on Linux the architecture hint wins over the UA", () => {
    assert.equal(detect(nav(UA.firefoxUbuntu, {highEntropy: {architecture: "arm"}})).arch, "arm64");
  });
  it("Edge on Windows 11: windows", () => {
    const d = detect(nav(UA.edgeWindows, {uaData: {platform: "Windows", mobile: false}}));
    assert.equal(d.os, "windows");
    assert.equal(d.mobile, false);
  });
  it("iPhone Safari: mobile", () => {
    const d = detect(nav(UA.iphone, {maxTouchPoints: 5}));
    assert.equal(d.mobile, true);
    assert.equal(d.os, "other");
  });
  it("iPad asking for the desktop site: mobile", () => {
    assert.equal(detect(nav(UA.safariMac, {maxTouchPoints: 5})).mobile, true);
  });
  it("Android Chrome: mobile, not linux", () => {
    const d = detect(nav(UA.android, {uaData: {platform: "Android", mobile: true}}));
    assert.equal(d.mobile, true);
    assert.notEqual(d.os, "linux");
  });
  it("uaData.mobile alone means mobile", () => {
    assert.equal(detect(nav(UA.firefoxUbuntu, {uaData: {platform: "Linux", mobile: true}})).mobile, true);
  });
  it("ChromeOS: other", () => {
    assert.deepEqual(detect(nav(UA.chromeos)), plat("other", null, false));
  });
  it("nothing known: other", () => {
    assert.deepEqual(detect({}), plat("other", null, false));
    assert.deepEqual(detect(undefined), plat("other", null, false));
  });
});

const ARM = "Prompt2Product-0.1.4-macOS-arm64.dmg";
const INTEL = "Prompt2Product-0.1.4-macOS-x86_64.dmg";
const LINUX = "Prompt2Product-0.1.4-x86_64.AppImage";
const names = (list) => list.map((a) => a.name);

describe("pick", () => {
  it("Mac, chip known arm64: the Apple silicon dmg", () => {
    const p = pick(sample(), plat("macos", "arm64", true));
    assert.equal(p.note, "ok");
    assert.equal(p.primary.name, ARM);
    assert.equal(p.alt, null);
    assert.deepEqual(names(p.others), [INTEL, LINUX]);
  });
  it("Mac, chip known x86_64: the Intel dmg", () => {
    const p = pick(sample(), plat("macos", "x86_64", true));
    assert.equal(p.note, "ok");
    assert.equal(p.primary.name, INTEL);
    assert.deepEqual(names(p.others), [ARM, LINUX]);
  });
  it("Mac, chip known but its dmg missing: the other dmg", () => {
    const s = sample();
    s.assets = s.assets.filter((a) => a.name !== INTEL);
    const p = pick(s, plat("macos", "x86_64", true));
    assert.equal(p.note, "ok");
    assert.equal(p.primary.name, ARM);
  });
  it("Safari Mac (chip unknown): mac-guess, Apple silicon first, Intel as the alternative", () => {
    const p = pick(sample(), detect(nav(UA.safariMac)));
    assert.equal(p.note, "mac-guess");
    assert.equal(p.primary.name, ARM);
    assert.equal(p.alt.name, INTEL);
    assert.deepEqual(names(p.others), [LINUX]);
  });
  it("mac-guess without the x86_64 dmg: alt is null", () => {
    const s = sample();
    s.assets = s.assets.filter((a) => a.name !== INTEL);
    const p = pick(s, plat("macos", null, false));
    assert.equal(p.primary.name, ARM);
    assert.equal(p.alt, null);
  });
  it("mac-guess with only the x86_64 dmg: it is primary", () => {
    const s = sample();
    s.assets = s.assets.filter((a) => a.name !== ARM);
    const p = pick(s, plat("macos", null, false));
    assert.equal(p.primary.name, INTEL);
    assert.equal(p.alt, null);
  });
  it("Linux x86_64: the AppImage", () => {
    const p = pick(sample(), detect(nav(UA.firefoxUbuntu)));
    assert.equal(p.note, "ok");
    assert.equal(p.primary.name, LINUX);
    assert.deepEqual(names(p.others), [ARM, INTEL]);
  });
  it("Linux arm64: linux-arm, no primary", () => {
    const p = pick(sample(), detect(nav(UA.chromeLinuxArm)));
    assert.equal(p.note, "linux-arm");
    assert.equal(p.primary, null);
    assert.equal(p.others.length, 3);
  });
  it("Windows: windows, no primary", () => {
    const p = pick(sample(), detect(nav(UA.edgeWindows)));
    assert.equal(p.note, "windows");
    assert.equal(p.primary, null);
    assert.equal(p.others.length, 3);
  });
  it("a phone: mobile", () => {
    const p = pick(sample(), detect(nav(UA.iphone)));
    assert.equal(p.note, "mobile");
    assert.equal(p.primary, null);
  });
  it("ChromeOS: other", () => {
    const p = pick(sample(), detect(nav(UA.chromeos)));
    assert.equal(p.note, "other");
    assert.equal(p.primary, null);
    assert.equal(p.others.length, 3);
  });
  it("no usable latest.json: offline", () => {
    for (const bad of [null, undefined, {}, "text", Object.assign(sample(), {schema: 2}),
                       Object.assign(sample(), {product: "Other"}),
                       Object.assign(sample(), {assets: "none"})]) {
      const p = pick(bad, plat("macos", "arm64", true));
      assert.deepEqual(p, {primary: null, alt: null, others: [], note: "offline"}, JSON.stringify(bad));
    }
  });
  it("unknown keys in an asset are ignored", () => {
    const s = sample();
    s.assets.forEach((a) => { a.future = {x: 1}; a.mirror = "https://example.org/"; });
    s.future_top = true;
    const p = pick(s, plat("linux", "x86_64", true));
    assert.equal(p.note, "ok");
    assert.equal(p.primary.name, LINUX);
  });
  it("an asset without an https link is never offered", () => {
    const s = sample();
    s.assets[2].url = "javascript:alert(1)";
    const p = pick(s, plat("linux", "x86_64", true));
    assert.equal(p.primary, null);
    assert.equal(p.others.length, 2);
  });
});

describe("validLatest", () => {
  it("the sample is valid", () => assert.equal(validLatest(sample()), true));
  it("schema 2, another product, no assets array: not valid", () => {
    assert.equal(validLatest(Object.assign(sample(), {schema: 2})), false);
    assert.equal(validLatest(Object.assign(sample(), {schema: "1"})), false);
    assert.equal(validLatest(Object.assign(sample(), {product: "X"})), false);
    assert.equal(validLatest(Object.assign(sample(), {assets: null})), false);
    assert.equal(validLatest(null), false);
  });
});

describe("formatSize", () => {
  const cases = [[816300000, "816 MB"], [1200000000, "1.2 GB"], [924400000, "924 MB"],
                 [2000000000, "2 GB"], [999600000, "1 GB"], [1500, "2 kB"], [512, "512 bytes"],
                 [0, ""], [-1, ""], [NaN, ""], [undefined, ""], [null, ""], ["816300000", ""],
                 [Infinity, ""]];
  for (const [input, want] of cases) {
    it(String(input) + " -> " + JSON.stringify(want), () => assert.equal(formatSize(input), want));
  }
});
