#!/usr/bin/env python3
"""R1450: every file names one public repository for this product.

The public repository is atechdotdev/prompt-to-product. A tracked file that
names another atechdotdev repository for this product (the old
"prompt2product" or "atech-atelier") sends people to a page that does not
exist. Other atechdotdev repositories are different products and are allowed.

The scan reads every file `git ls-files` lists (except CHANGELOG.md, which is
history). Its sabotage cases show it finds the forms the old files used,
including the two lines this round fixed (install.sh:48 and
branding/README.md:87 at af4d5f0).

    python3 branding/tests/test_repo_urls.py   -> REPO_URL_TESTS_OK
    ATECH_NET_TESTS=1 ...                       also asks github.com (HEAD)

Standard library only, python 3.9+.
"""
import os
import re
import shutil
import subprocess
import sys
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

PUBLIC_REPO = "prompt-to-product"
OWNER = "atechdotdev"
OTHER_REPOS = {"python-sdk", "atech-module-renders", "frontend"}
URL_RE = re.compile(r"(?:github\.com|raw\.githubusercontent\.com|api\.github\.com/repos)"
                    r"/atechdotdev/([A-Za-z0-9._-]+)")
# Code and config files only. The lookbehind allows "-": install.sh:48 was
# "${ATECH_REPO:-atechdotdev/...}". A "/" before it is URL_RE's job.
BARE_RE = re.compile(r"(?<![\w/.])atechdotdev/([A-Za-z0-9._-]+)")
# Also the Markdown-escaped form (a backslash before each "|") of
# branding/README.md:87.
ZSYNC_RE = re.compile(r"\\?\|atechdotdev\\?\|([A-Za-z0-9._-]+)\\?\|")
SHELL_RE = re.compile(r'^\s*GH_REPO="(?:atechdotdev/)?([^"]+)"', re.M)   # *.sh only
CODE_EXT = (".sh", ".py", ".yml", ".yaml", ".xml", ".json", ".js", ".html", ".desktop", ".toml")
EXCLUDE = {"CHANGELOG.md"}                                               # history

#: The commit before this round's fix: its install.sh and branding/README.md
#: still had the old name, so the scan must find it there.
BEFORE_FIX = "af4d5f0"
PUBLIC_URL = "https://github.com/%s/%s" % (OWNER, PUBLIC_REPO)
#: The old names, built at run time so this file does not name them itself
#: (the scan reads this file too).
OLD = "prompt2" + "product"
ATELIER = "atech-" + "atelier"


def _name(raw):
    """The repository name in a match: no trailing ".git", no sentence dot."""
    n = raw
    if n.lower().endswith(".git"):
        n = n[:-4]
    return n.rstrip(".")


def _allowed(name):
    n = name.lower()
    return n == PUBLIC_REPO or n in OTHER_REPOS


def scan(files):
    """(path, line, repo) for every reference to a repo that is neither
    PUBLIC_REPO nor in OTHER_REPOS. `files` maps a path to its text.
    URL_RE and ZSYNC_RE apply to every file; BARE_RE to CODE_EXT files;
    SHELL_RE to *.sh files. A trailing ".git" or "/..." is not part of the
    name."""
    hits = []
    for path in sorted(files):
        text = files[path]
        res = [URL_RE, ZSYNC_RE]
        if path.endswith(CODE_EXT):
            res.append(BARE_RE)
        if path.endswith(".sh"):
            res.append(SHELL_RE)
        seen = set()
        for rx in res:
            for m in rx.finditer(text):
                name = _name(m.group(1))
                if not name or _allowed(name):   # "atechdotdev/..." is a placeholder
                    continue
                line = text.count("\n", 0, m.start(1)) + 1
                if (line, name) not in seen:
                    seen.add((line, name))
                    hits.append((path, line, name))
    return sorted(hits)


def _git(*args):
    return subprocess.run(["git", "-C", REPO] + list(args),
                          capture_output=True, text=True)


def _read(rel):
    try:
        with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


class ScanSabotage(unittest.TestCase):
    """The scan finds the forms the old files used; allowed repos pass."""

    def test_install_sh_default_form(self):
        self.assertEqual(len(scan({"x.sh": 'REPO="${ATECH_REPO:-atechdotdev/%s}"' % OLD})), 1)

    def test_old_github_url(self):
        self.assertEqual(scan({"README.md": "https://github.com/atechdotdev/%s/releases" % ATELIER}),
                         [("README.md", 1, ATELIER)])

    def test_escaped_zsync_form(self):
        hits = scan({"README.md": r"`gh-releases-zsync\|atechdotdev\|" + OLD + r"\|latest\|x`"})
        self.assertEqual(len(hits), 1, hits)

    def test_plain_zsync_form(self):
        self.assertEqual(len(scan({"t.sh": 'D="gh-releases-zsync|atechdotdev|%s|latest|x"' % OLD})), 1)

    def test_shell_constant(self):
        self.assertEqual(scan({"b.sh": 'GH_REPO="%s"\n' % OLD}), [("b.sh", 1, OLD)])
        self.assertEqual(scan({"b.sh": 'GH_REPO="atechdotdev/prompt-to-product"\n'}), [])

    def test_git_suffix_and_path_are_not_the_name(self):
        self.assertEqual(scan({"a.md": "git clone https://github.com/atechdotdev/%s.git" % ATELIER}),
                         [("a.md", 1, ATELIER)])
        self.assertEqual(scan({"a.md": "%s.git and %s/issues." % (PUBLIC_URL, PUBLIC_URL)}), [])

    def test_allowed_repositories(self):
        self.assertEqual(scan({"README.md": "github.com/atechdotdev/python-sdk"}), [])
        self.assertEqual(scan({"x.py": 'URL = "atechdotdev/frontend"\n'
                                       '"https://github.com/atechdotdev/atech-module-renders"'}), [])
        self.assertEqual(scan({"README.md": PUBLIC_URL + "/releases/latest"}), [])

    def test_bare_form_only_in_code(self):
        # Prose that names a repository without a URL is not scanned bare.
        self.assertEqual(scan({"notes.md": "see atechdotdev/" + OLD}), [])
        self.assertEqual(len(scan({"notes.py": "see atechdotdev/" + OLD})), 1)

    def test_finds_the_lines_before_the_fix(self):
        """Positive cases on the real files as they were at af4d5f0."""
        if not shutil.which("git"):
            self.skipTest("CANNOT DETERMINE: git is not installed")
        if _git("cat-file", "-e", BEFORE_FIX + "^{commit}").returncode != 0:
            self.skipTest("CANNOT DETERMINE: commit %s is not in this clone" % BEFORE_FIX)
        for rel, line in (("install.sh", 48), ("branding/README.md", 87)):
            r = _git("show", "%s:%s" % (BEFORE_FIX, rel))
            self.assertEqual(r.returncode, 0, r.stderr)
            hits = scan({rel: r.stdout})
            self.assertIn(line, [h[1] for h in hits], (rel, hits))
            print("  before the fix, %s:%d is found: %s" % (rel, line, hits), file=sys.stderr)


class TrackedFiles(unittest.TestCase):

    def test_tracked_files_name_one_repo(self):
        if not shutil.which("git"):
            self.skipTest("CANNOT DETERMINE: git is not installed")
        r = _git("ls-files", "-z")
        if r.returncode != 0:
            self.skipTest("CANNOT DETERMINE: not a git checkout (%s)" % r.stderr.strip())
        files = {}
        for rel in r.stdout.split("\0"):
            if not rel or rel in EXCLUDE:
                continue
            try:
                with open(os.path.join(REPO, rel), "rb") as fh:
                    raw = fh.read()
            except OSError:          # listed but deleted in the work tree
                continue
            if b"\0" in raw:         # binary
                continue
            try:
                files[rel] = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
        self.assertGreater(len(files), 100, "the scan read almost nothing")
        hits = scan(files)
        self.assertEqual(hits, [], "\n".join("%s:%d names atechdotdev/%s" % h for h in hits))

    def test_constants_agree(self):
        """Every script that holds the repository names the public one."""
        want = "%s/%s" % (OWNER, PUBLIC_REPO)
        checks = (
            ("install.sh", r'REPO="\$\{ATECH_REPO:-([^}"]+)\}"', None),
            ("branding/build_appimage.sh", r'^GH_OWNER="([^"]+)"', r'^GH_REPO="([^"]+)"'),
            ("branding/build_macos.sh", r'^GH_REPO_URL="https://github\.com/([^"]+)"', None),
            ("branding/publish_release.sh", r'^GH_REPO="([^"]+)"', None),
            ("branding/dev.atech.Prompt2Product.metainfo.xml",
             r'<url type="homepage">https://github\.com/([^<]+)</url>', None),
            ("addon/AcadAgent/acadagent/updates.py", r'^PUBLIC_REPO\s*=\s*"([^"]+)"', None),
        )
        found = 0
        for rel, rx, rx2 in checks:
            text = _read(rel)
            if text is None:
                print("  note: %s does not exist yet; skipped" % rel, file=sys.stderr)
                continue
            m = re.search(rx, text, re.M)
            self.assertIsNotNone(m, "%s: no repository constant (%s)" % (rel, rx))
            got = m.group(1)
            if rx2:
                m2 = re.search(rx2, text, re.M)
                self.assertIsNotNone(m2, "%s: no %s" % (rel, rx2))
                got = "%s/%s" % (got, m2.group(1))
            self.assertEqual(got, want, rel)
            found += 1
        self.assertGreaterEqual(found, 5)


class Network(unittest.TestCase):

    @unittest.skipUnless(os.environ.get("ATECH_NET_TESTS") == "1",
                         "SKIPPED: set ATECH_NET_TESTS=1 to ask github.com")
    def test_public_repository_answers(self):
        for url in ("https://raw.githubusercontent.com/%s/%s/main/install.sh" % (OWNER, PUBLIC_REPO),
                    PUBLIC_URL):
            req = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "repo-url-test"})
            with urllib.request.urlopen(req, timeout=20) as r:
                self.assertEqual(r.status, 200, url)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("REPO_URL_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
