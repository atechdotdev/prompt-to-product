#!/usr/bin/env python3
"""R1461: `prompt2product --doctor` - the AppRun branch and the macOS twin.

Runs branding/apprun_doctor_block.sh under real bash in a temp HERE tree
(stub python, stub freecad; never the real image) and checks:

  - `AppRun --doctor --json` runs usr/bin/python -I .../acadagent/doctor.py
    --json, passes its exit code (7) through, and never starts freecad;
  - `AppRun foo` and the desktop entry's `AppRun - --single-instance`
    start freecad as before;
  - sabotage: a copy of the block without `exec` runs both, and
    doctor_ran_alone() flags it;
  - build_appimage.sh passes "$DOCTOR_FRAG" before "$MIGRATE_FRAG", and its
    own insertion code (run here on a stand-in upstream AppRun, fresh and
    already patched) puts the branch before the migration block;
  - verify_tree.py's "apprun doctor" row passes on such a tree and fails
    without the branch (the row's code is run with a stub row());
  - build_macos.sh's prompt2product-doctor script finds python3, then
    python, and exits 2 without one (its shell logic only: NOT the real
    bundle, which is NOT VERIFIED HERE).

    python3 branding/tests/test_apprun_doctor.py -> APPRUN_DOCTOR_TESTS_OK
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BRANDING = os.path.dirname(HERE)
BLOCK = os.path.join(BRANDING, "apprun_doctor_block.sh")
MIGRATE = os.path.join(BRANDING, "apprun_migrate_block.sh")
AGENT = os.path.join(BRANDING, "apprun_agent_block.sh")
BUILD = os.path.join(BRANDING, "build_appimage.sh")
BUILD_MAC = os.path.join(BRANDING, "build_macos.sh")
VERIFY = os.path.join(BRANDING, "verify_tree.py")
LAUNCH = '"${MAIN}" "$@"'


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def write(p, text, mode=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    if mode:
        os.chmod(p, mode)


def make_tree(root, block_text):
    """A HERE tree: stub python (prints DOCTOR <args>, exits 7), an empty
    doctor.py, a stub freecad (prints FREECAD <args>), and an AppRun."""
    write(os.path.join(root, "usr", "bin", "python"),
          '#!/bin/sh\necho "DOCTOR $*"\nexit 7\n', 0o755)
    write(os.path.join(root, "usr", "Mod", "AcadAgent", "acadagent", "doctor.py"), "")
    write(os.path.join(root, "usr", "bin", "freecad-stub"),
          '#!/bin/sh\necho "FREECAD $*"\n', 0o755)
    apprun = os.path.join(root, "AppRun")
    write(apprun, '#!/bin/bash\nHERE="%s"\nMAIN="$HERE/usr/bin/freecad-stub"\n\n%s\n\n%s\n'
          % (root, block_text.rstrip("\n"), LAUNCH), 0o755)
    return apprun


def run_apprun(apprun, *args):
    r = subprocess.run(["bash", apprun] + list(args), capture_output=True,
                       text=True, timeout=30, env={"PATH": "/usr/bin:/bin"})
    return r.returncode, r.stdout


def doctor_ran_alone(out):
    """True when the doctor ran and freecad did not."""
    return "DOCTOR " in out and "FREECAD" not in out


def heredoc(text, opener, end):
    """The body of the first heredoc that starts at a line containing
    `opener` and ends at a line equal to `end`."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if opener in line:
            body = []
            for nxt in lines[i + 1:]:
                if nxt == end:
                    return "\n".join(body) + "\n"
                body.append(nxt)
    raise AssertionError("no heredoc %r" % opener)


class Branch(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.apprun = make_tree(self.root, read(BLOCK))

    def tearDown(self):
        self.tmp.cleanup()

    def test_doctor_runs_alone(self):
        code, out = run_apprun(self.apprun, "--doctor", "--json")
        self.assertEqual(code, 7)
        self.assertEqual(out.strip(), "DOCTOR -I %s/usr/Mod/AcadAgent/acadagent/doctor.py --json"
                         % self.root)
        self.assertTrue(doctor_ran_alone(out))

    def test_other_arguments_start_freecad(self):
        for args in (["foo"], ["-", "--single-instance", "a.FCStd"], []):
            code, out = run_apprun(self.apprun, *args)
            self.assertEqual(code, 0, args)
            self.assertEqual(out.strip(), ("FREECAD " + " ".join(args)).strip(), args)
        # --doctor anywhere but first is a file name for freecad.
        code, out = run_apprun(self.apprun, "x", "--doctor")
        self.assertIn("FREECAD x --doctor", out)

    def test_block_without_exec_is_flagged(self):
        src = read(BLOCK)
        self.assertEqual(src.count('    exec "$HERE/usr/bin/python" -I'), 1)
        bad = make_tree(os.path.join(self.root, "bad"),
                        src.replace('    exec "$HERE/usr/bin/python"', '    "$HERE/usr/bin/python"'))
        code, out = run_apprun(bad, "--doctor")
        self.assertIn("DOCTOR", out)
        self.assertIn("FREECAD", out)
        self.assertFalse(doctor_ran_alone(out))

    def test_block_is_valid_bash(self):
        self.assertEqual(subprocess.run(["bash", "-n", BLOCK]).returncode, 0)


class Build(unittest.TestCase):

    def test_insertion_order_in_build_script(self):
        text = read(BUILD)
        self.assertIn('DOCTOR_FRAG="$HERE/apprun_doctor_block.sh"', text)
        self.assertIn('[[ -f "$DOCTOR_FRAG" ]] || fail', text)
        self.assertRegex(text, r'python3 - "\$ROOT/AppRun" "\$DOCTOR_FRAG" "\$MIGRATE_FRAG" "\$FRAG"')
        self.assertIn("""grep -q -- '"${1:-}" = "--doctor"' "$ROOT/AppRun" || fail""", text)

    def _upstream(self, d):
        apprun = os.path.join(d, "AppRun")
        write(apprun, '#!/bin/bash\nHERE="$(dirname "$(readlink -f "${0}")")"\n'
              'export PREFIX="${HERE}/usr"\nMAIN="${HERE}/usr/bin/freecad"\n\n%s\n' % LAUNCH)
        return apprun

    def test_fresh_build_puts_the_branch_first(self):
        code = heredoc(read(BUILD), 'python3 - "$ROOT/AppRun" "$DOCTOR_FRAG" "$MIGRATE_FRAG" "$FRAG"', "PY")
        with tempfile.TemporaryDirectory() as d:
            apprun = self._upstream(d)
            r = subprocess.run(["python3", "-c", code, apprun, BLOCK, MIGRATE, AGENT],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            src = read(apprun)
            self.assertEqual(subprocess.run(["bash", "-n", apprun]).returncode, 0)
            doc = src.find('if [ "${1:-}" = "--doctor" ]')
            mig = src.find("\natech_migrate_tree()")
            agent = src.find("\natech_cleanup()")
            launch = src.find("\n" + LAUNCH)
            self.assertTrue(0 <= doc < mig < agent < launch, (doc, mig, agent, launch))

    def test_already_patched_tree_gets_the_branch(self):
        text = read(BUILD)
        code = heredoc(text, 'python3 - "$ROOT/AppRun" "$DOCTOR_FRAG" "$MIGRATE_FRAG" <<', "PY")
        with tempfile.TemporaryDirectory() as d:
            apprun = self._upstream(d)
            src = read(apprun)
            old = "\n\n".join(read(f).rstrip("\n") for f in (MIGRATE, AGENT))
            write(apprun, src.replace(LAUNCH, old + "\n\n" + LAUNCH))
            r = subprocess.run(["python3", "-c", code, apprun, BLOCK, MIGRATE],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            src = read(apprun)
            self.assertEqual(subprocess.run(["bash", "-n", apprun]).returncode, 0)
            self.assertEqual(src.count('if [ "${1:-}" = "--doctor" ]'), 1)
            self.assertLess(src.find('if [ "${1:-}" = "--doctor" ]'),
                            src.find("\natech_migrate_tree()"))


class VerifyRow(unittest.TestCase):
    """verify_tree.py's R1461 rows, run with a stub row() (verify_tree
    itself needs freecadcmd and a built image)."""

    def _rows(self, apprun_text, macos=False, doctor=True, script=None):
        src = read(VERIFY)
        m = re.search(r"\n# -+ setup check \(R1461\)\n.*?(?=\n# -+ )", src, re.S)
        self.assertIsNotNone(m, "no setup check block in verify_tree.py")
        rows = []
        with tempfile.TemporaryDirectory() as d:
            home = os.path.join(d, "usr")
            if doctor:
                write(os.path.join(home, "Mod", "AcadAgent", "acadagent", "doctor.py"), "")
            if script is not None:
                write(os.path.join(home, "bin", "prompt2product-doctor"), "#!/bin/sh\n", script)
            ns = {"os": os, "home": home, "MACOS": macos, "_apprun": apprun_text,
                  "row": lambda kind, what, ok, *a, **k: rows.append((kind, what, bool(ok)))}
            exec(compile(m.group(0), VERIFY, "exec"), ns)
        return rows

    def test_linux_row(self):
        good = read(BLOCK)
        self.assertEqual(self._rows(good), [("apprun", "doctor", True)])
        self.assertEqual(self._rows("no branch"), [("apprun", "doctor", False)])
        self.assertEqual(self._rows(good, doctor=False), [("apprun", "doctor", False)])

    def test_macos_row(self):
        self.assertEqual(self._rows("", macos=True, script=0o755),
                         [("bundle", "doctor script", True)])
        self.assertEqual(self._rows("", macos=True, script=0o644),
                         [("bundle", "doctor script", False)])
        self.assertEqual(self._rows("", macos=True), [("bundle", "doctor script", False)])


class MacScript(unittest.TestCase):

    def _bundle(self, d, pythons):
        script = heredoc(read(BUILD_MAC), "<<'DOCTOR'", "DOCTOR")
        res = os.path.join(d, "Prompt2Product.app", "Contents", "Resources")
        path = os.path.join(res, "bin", "prompt2product-doctor")
        write(path, script, 0o755)
        write(os.path.join(res, "Mod", "AcadAgent", "acadagent", "doctor.py"), "")
        for name in pythons:
            write(os.path.join(res, "bin", name),
                  '#!/bin/sh\necho "%s $*"\nexit 3\n' % name, 0o755)
        return path

    def test_python3_then_python(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._bundle(d, ["python3", "python"])
            r = subprocess.run([path, "--json"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 3)
            self.assertRegex(r.stdout.strip(),
                             r"^python3 -I .*/Contents/Resources/bin/\.\./Mod/AcadAgent/"
                             r"acadagent/doctor\.py --json$")
        with tempfile.TemporaryDirectory() as d:
            path = self._bundle(d, ["python"])
            r = subprocess.run([path], capture_output=True, text=True)
            self.assertTrue(r.stdout.startswith("python -I "), r.stdout)

    def test_no_python(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._bundle(d, [])
            r = subprocess.run([path], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("no python found", r.stderr)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    if r.wasSuccessful():
        print("APPRUN_DOCTOR_TESTS_OK")
    sys.exit(0 if r.wasSuccessful() else 1)
