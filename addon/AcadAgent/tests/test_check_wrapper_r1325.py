"""R1325: ./check never evaluates what the sandboxed child wrote.

The child runs with HOME=$h, a folder it may write. Before R1325 the
wrapper kept its own status files there ($h/rc, $h/rc.t) and read them back
into shell arithmetic, outside the sandbox: a model.py that wrote
"a[$(cmd)]" into $HOME/rc.t had cmd run by the wrapper (MEASURED: bash as
/bin/sh evaluates the subscript). The files now live in a folder of the
wrapper's own, and only digits are taken from them.

Plain Python with a fake freecadcmd (a shell script), no FreeCAD.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import sandbox  # noqa: E402


class PlantedFiles(unittest.TestCase):
    def run_wrapper(self, body):
        d = tempfile.mkdtemp(prefix="atech-r1325-")
        self.addCleanup(shutil.rmtree, d, True)
        fake = os.path.join(d, "freecadcmd")
        with open(fake, "w") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(fake, 0o755)
        ws = os.path.join(d, "ws")
        os.makedirs(ws)
        path = os.path.join(ws, "check")
        with open(path, "w") as fh:
            fh.write(sandbox.wrapper_script(ws, freecadcmd=fake, mode="none", timeout=20))
        os.chmod(path, 0o755)
        p = subprocess.run([path], capture_output=True, text=True, timeout=120)
        return d, p.returncode, p.stdout + p.stderr

    def test_a_planted_status_file_is_not_run(self):
        mark = os.path.join(tempfile.gettempdir(), "atech-r1325-%d" % os.getpid())
        self.addCleanup(lambda: os.path.exists(mark) and os.unlink(mark))
        body = ("for f in rc rc.t; do printf 'a[$(touch %s.'$f')]' > \"$HOME/$f\"; done\n"
                "echo 'CHECK PASS'" % mark)
        _d, rc, out = self.run_wrapper(body)
        self.assertFalse(os.path.exists(mark + ".rc"), out)
        self.assertFalse(os.path.exists(mark + ".rc.t"), out)
        self.assertIn("ATECH_CHECK_TIMING lock_wait_s=", out)
        self.assertEqual(rc, 0, out)

    def test_status_files_are_not_in_the_childs_home(self):
        text = sandbox.wrapper_script("/tmp", freecadcmd="/bin/true", mode="none")
        self.assertNotIn('"$h/rc', text)
        self.assertIn('"$m/rc"', text)


if __name__ == "__main__":
    unittest.main()
