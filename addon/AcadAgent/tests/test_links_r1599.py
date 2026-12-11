"""R1599: the app never writes or reads through a link in the chat folder.

The design script runs in a sandbox, but it can write its own chat folder.
Two places in the app (which is not sandboxed) trusted names in that folder:

- the look check saved its picture to <ws>/lookgate_<n>.png by name, so a
  link left under that name made the app overwrite the link's target;
- saving a project copied style.json, intent.json and every picture of the
  chat folder into the project file, following links, so a link to a
  private file put that file's bytes into a file people share.

Each test plants the link and checks the file outside the chat folder.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PNG = b"\x89PNG\r\n\x1a\n" + b"picture-bytes" * 8
SECRET = b"-----BEGIN PRIVATE KEY----- (stand-in)\n"


def _links():
    return hasattr(os, "symlink")


@unittest.skipUnless(_links(), "no symbolic links on this system")
class PackChatRefusesLinks(unittest.TestCase):
    def setUp(self):
        from acadagent import projects_store as ps
        self.ps = ps
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = os.path.join(self.tmp.name, "ws")
        os.mkdir(self.ws)
        self.victim = os.path.join(self.tmp.name, "private.key")
        with open(self.victim, "wb") as fh:
            fh.write(SECRET)

    def tearDown(self):
        self.tmp.cleanup()

    def _packed(self):
        out = self.ps.pack_chat([], ws=self.ws, pid="p")
        return {k: v for k, v in out.items()}

    def test_a_linked_style_file_and_picture_are_left_out(self):
        os.symlink(self.victim, os.path.join(self.ws, "style.json"))
        os.symlink(self.victim, os.path.join(self.ws, "x.png"))
        with open(os.path.join(self.ws, "real.png"), "wb") as fh:
            fh.write(PNG)
        out = self._packed()
        for name, data in out.items():
            self.assertNotIn(SECRET, data, name)
        self.assertFalse([n for n in out if n.endswith("style.json")])
        self.assertFalse([n for n in out if n.endswith("x.png")])
        self.assertTrue([n for n in out if n.endswith("real.png")],
                        "a regular picture must still travel")

    def test_regular_files_still_travel(self):
        with open(os.path.join(self.ws, "style.json"), "wb") as fh:
            fh.write(b'{"v": 1, "preset": "retro"}')
        out = self._packed()
        got = [v for k, v in out.items() if k.endswith("style.json")]
        self.assertEqual(got, [b'{"v": 1, "preset": "retro"}'])

    def test_a_dangling_link_does_not_stop_the_save(self):
        os.symlink(os.path.join(self.tmp.name, "gone"),
                   os.path.join(self.ws, "old.png"))
        out = self._packed()           # must not raise
        self.assertFalse([n for n in out if n.endswith("old.png")])

    def test_a_folder_under_a_carried_name_is_left_out(self):
        os.mkdir(os.path.join(self.ws, "shot.png"))
        out = self._packed()
        self.assertFalse([n for n in out if n.endswith("shot.png")])


@unittest.skipUnless(_links(), "no symbolic links on this system")
class LookCheckPictureNeverFollowsALink(unittest.TestCase):
    def setUp(self):
        try:
            from acadagent import look_gate, capture
        except Exception as exc:                        # noqa: BLE001
            self.skipTest("look_gate needs Qt: %r" % (exc,))
        self.lg, self.capture = look_gate, capture
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = os.path.join(self.tmp.name, "ws")
        self.session = os.path.join(self.tmp.name, "session")
        os.mkdir(self.ws)
        os.mkdir(self.session)
        self.victim = os.path.join(self.tmp.name, "notes.txt")
        with open(self.victim, "wb") as fh:
            fh.write(b"my notes\n")
        self.calls = []
        self._real = capture.capture

        def fake(path=None, **kw):
            self.calls.append(path)
            if path is None:
                fd, path = tempfile.mkstemp(suffix=".png", dir=self.session)
                os.close(fd)
            with open(path, "wb") as fh:      # by name, as saveImage does
                fh.write(PNG)
            return path
        capture.capture = fake

    def tearDown(self):
        self.capture.capture = self._real
        self.tmp.cleanup()

    def test_a_planted_link_is_replaced_not_followed(self):
        dst = os.path.join(self.ws, "lookgate_1.png")
        os.symlink(self.victim, dst)
        name = self.lg.take_picture(self.ws, 1)
        self.assertEqual(name, "lookgate_1.png")
        with open(self.victim, "rb") as fh:
            self.assertEqual(fh.read(), b"my notes\n",
                             "the app wrote through the link")
        self.assertFalse(os.path.islink(dst))
        with open(dst, "rb") as fh:
            self.assertEqual(fh.read(), PNG)
        self.assertEqual(self.calls, [None],
                         "the picture must be captured outside the chat folder")
        self.assertEqual(os.listdir(self.session), [], "the temp file stays behind")

    def test_the_other_disk_path_also_refuses_a_link(self):
        dst = os.path.join(self.ws, "lookgate_2.png")
        os.symlink(self.victim, dst)
        real_replace = os.replace

        def no_rename(a, b):
            raise OSError(18, "Invalid cross-device link")
        os.replace = no_rename
        try:
            name = self.lg.take_picture(self.ws, 2)
        finally:
            os.replace = real_replace
        self.assertEqual(name, "lookgate_2.png")
        with open(self.victim, "rb") as fh:
            self.assertEqual(fh.read(), b"my notes\n")
        self.assertFalse(os.path.islink(dst))
        with open(dst, "rb") as fh:
            self.assertEqual(fh.read(), PNG)

    def test_sabotage_writing_by_name_is_caught(self):
        # What the code did before: hand the name in the chat folder to
        # the capture. The victim is overwritten, which is what the two
        # tests above would report.
        dst = os.path.join(self.ws, "lookgate_3.png")
        os.symlink(self.victim, dst)
        self.capture.capture(path=dst)
        with open(self.victim, "rb") as fh:
            self.assertEqual(fh.read(), PNG)


if __name__ == "__main__":
    unittest.main()
