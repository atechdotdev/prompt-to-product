# Download page (reference)

This folder is a reference download page for Prompt2Product. It is not live
anywhere yet. atech.dev has no download page this round. Until the website
team ports this page, people download from the GitHub release page:
https://github.com/atechdotdev/prompt-to-product/releases/latest

Nothing here ships in the app.

## What it does

The page reads one file, `latest.json`, which each release uploads next to
its binaries (see `branding/latest_json.py`). It finds the visitor's computer
and offers the matching file:

- A Mac where the browser tells the chip (Chrome, Edge): that disk image.
- A Mac where it does not (Safari, Firefox): the Apple silicon disk image,
  with a quiet link to the Intel one and a hint on how to check.
- Linux on x86_64: the AppImage.
- Linux on ARM, Windows, a phone: a plain sentence, and the list of all files.
- `latest.json` cannot be loaded: a link to the GitHub release page.

It makes no other request: no web fonts, no analytics, no CDN. It also works
without JavaScript (it then shows the GitHub link).

## Files

| File | What it is |
|---|---|
| `index.html` | The page. No build step, no framework. |
| `download.css` | Layout and components. Colours only as `var(--p2p-*)`. |
| `tokens.css` | Generated from `brand/tokens.py` by `build_tokens.py`. Never edit it. |
| `build_tokens.py` | Writes `tokens.css`. `--check` exits 1 when it is stale. |
| `download.js` | Pure functions (`detect`, `pick`, `formatSize`, `validLatest`) and the page glue. |
| `latest.sample.json` | A `latest.json` with stand-in hashes, for the tests and a preview. |
| `tests/download.test.js` | Unit tests of the pure functions (`node --test`). |
| `tests/test_page.py` | Tokens, contrast, the node tests, and a headless Chromium render. |

## Preview it

```bash
cd site/download
cp latest.sample.json latest.json      # stand-in data; do not commit latest.json
python3 -m http.server 8000 --bind 127.0.0.1
# open http://127.0.0.1:8000/
rm latest.json
```

Without `latest.json` you see the "could not load" state.

## Test it

```bash
python3 site/download/build_tokens.py --check
node --test site/download/tests/download.test.js
python3 site/download/tests/test_page.py         # prints DOWNLOAD_PAGE_TESTS_OK
```

Always name the test file for node. Node 21 and later read a folder argument
as a module path and fail.

`test_page.py` needs node and Chromium. Without them it reports CANNOT
DETERMINE, not a pass. Set `P2P_SHOTS=<folder>` to also save light, dark and
390 px wide screenshots for a human look.

If the brand colours change (`brand/tokens.py`), run
`python3 site/download/build_tokens.py` and commit the new `tokens.css`.
The test fails until you do.

## Contrast

Every text colour the CSS uses is checked against the surface behind it, in
light and dark, and must reach 4.5:1. The light muted grey reaches only
4.43:1 on the page background, so muted text is used inside cards only. The
header, hero and footer use the main text colour. Never use `--p2p-dim` for
text.

## Porting it to atech.dev (website team)

- The site's content security policy allows `connect-src 'self'` plus a few
  services, and `script-src 'self'`. A browser fetch of github.com,
  api.github.com or release-assets.githubusercontent.com is blocked, and so
  is a script from another origin. So fetch `latest.json` on the server (a
  Next.js server component, or a route handler such as `/api/p2p/latest`)
  with `next: { revalidate: 600 }`, and give the client a same-origin object.
  No policy change is needed.
- The stable URL is
  https://github.com/atechdotdev/prompt-to-product/releases/latest/download/latest.json
  It always serves the newest published release that is not a prerelease.
  Treat `schema` other than 1 as "no information" and ignore unknown keys.
- Download buttons are plain `<a href>` links to the GitHub file URLs. A
  navigation is not a `connect-src` request, so the policy allows it.
  Optional: same-origin redirect routes such as `/download/mac-arm64` that
  answer 302 with the file named in `latest.json`.
- Copy `detect`, `pick`, `formatSize` and `validLatest` into a TypeScript
  module (for example `src/lib/p2p-download.ts`) and port
  `tests/download.test.js` to the site's test runner.
  `navigator.userAgentData.getHighEntropyValues(["architecture", "bitness"])`
  runs only in the browser, after hydration.
- Use the site's own Inter font and its global colours. `tokens.css` is
  generated from the same values.
- Rename the card on the `/more` page to Prompt2Product and point its button
  at the download page.
- Keep the page's words. They follow the product's writing rules: short
  sentences, plain words.
- When the page is live, switch the README's Download link to it in the same
  release (see `docs/RELEASE_CHECKLIST.md`, item 6).
