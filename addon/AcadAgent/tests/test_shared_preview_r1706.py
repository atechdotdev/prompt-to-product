"""R1706: a live preview shows what the agent's own ./check built of the
same version of model.py instead of building it a second time.

Pure: sandbox.shared_state / shared_result / SharedPreview on a chat folder
laid out the way check.py leaves it, with stand-in jobs. The real thing
(check.py writing the folder) is run by fc_shared_r1706.py and by
tools/bench_check.py.
"""
import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from acadagent import sandbox as S   # noqa: E402


class _Job(object):
    """A stand-in sandbox.Job."""
    made = 0

    def __init__(self, result=None, proc=True):
        _Job.made += 1
        self.proc = object() if proc else None
        self.result = None if proc else S.Result(False, "no process")
        self._final = result or S.Result(True, "", [{"label": "Own"}])
        self.cancelled = False
        self.done = False

    def poll(self):
        if self.cancelled:
            return self.result
        if self.done:
            self.result = self._final
        return self.result

    def cancel(self):
        self.cancelled = True
        self.result = S.Result(False, "cancelled")

    def heartbeat(self):
        return {"stage": "model.py"}


class Base(unittest.TestCase):
    def setUp(self):
        self.ws = os.path.realpath(tempfile.mkdtemp(prefix="atech-r1706-"))
        self.addCleanup(__import__("shutil").rmtree, self.ws, True)
        with open(os.path.join(self.ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write("box = 1\n")
        self.sha = S.script_sha1(self.ws)
        _Job.made = 0
        self.jobs = []

    def make(self):
        j = _Job()
        self.jobs.append(j)
        return j

    def share(self, sha=None, done=False, beat=None, ok=True, parts=("Case",),
              result_sha=None, write_result=True):
        sha = sha or self.sha
        d = os.path.join(self.ws, S.SHARE_SUBDIR, sha)
        os.makedirs(d, exist_ok=True)
        objects = []
        for name in parts:
            bp = os.path.join(d, name + ".brep")
            with open(bp, "w", encoding="utf-8") as fh:
                fh.write("brep of %s\n" % name)
            # as the sandboxed check names it: possibly by another path
            objects.append({"name": name, "label": name,
                            "brep": "/sandbox/view/of/it/%s.brep" % name})
        if done and write_result:
            with open(os.path.join(d, "result.json"), "w", encoding="utf-8") as fh:
                json.dump({"ok": ok, "error": None, "objects": objects,
                           "seconds": 61.5, "script_sha1": result_sha or sha,
                           "atech": {"modules": []}}, fh)
        with open(os.path.join(d, S.SHARE_STATE), "w", encoding="utf-8") as fh:
            json.dump({"sha1": sha, "started": 1.0, "done": done,
                       "beat": time.time() if beat is None else beat}, fh)
        return d


class State(Base):
    def test_nothing_shared(self):
        self.assertIsNone(S.shared_state(self.ws, self.sha))
        self.assertIsNone(S.shared_result(self.ws, self.sha))

    def test_running_while_the_heartbeat_is_fresh(self):
        self.share()
        self.assertEqual(S.shared_state(self.ws, self.sha), "running")
        self.share(beat=time.time() - S.SHARE_ALIVE_S - 5)
        self.assertIsNone(S.shared_state(self.ws, self.sha),
                         "a check that stopped beating is not running")

    def test_done_gives_the_result_with_the_parts_in_our_folder(self):
        d = self.share(done=True, parts=("Case", "Lid"))
        self.assertEqual(S.shared_state(self.ws, self.sha), "done")
        r = S.shared_result(self.ws, self.sha)
        self.assertTrue(r.ok)
        self.assertEqual([o["brep"] for o in r.objects],
                         [os.path.join(d, "Case.brep"), os.path.join(d, "Lid.brep")])
        self.assertEqual(r.out_dir, d)
        self.assertEqual(r.report["script_sha1"], self.sha)

    def test_another_version_is_not_this_one(self):
        other = "0" * 40
        self.share(sha=other, done=True)
        self.assertIsNone(S.shared_state(self.ws, self.sha))
        self.share(done=True, result_sha=other)
        self.assertIsNone(S.shared_result(self.ws, self.sha),
                         "a result that names another script was used")

    def test_a_missing_part_file_is_no_result(self):
        d = self.share(done=True, parts=("Case", "Lid"))
        os.unlink(os.path.join(d, "Lid.brep"))
        self.assertIsNone(S.shared_result(self.ws, self.sha))

    @unittest.skipUnless(hasattr(os, "symlink"), "needs symbolic links")
    def test_links_are_never_followed(self):
        outside = os.path.join(self.ws, "outside.brep")
        with open(outside, "w", encoding="utf-8") as fh:
            fh.write("something else")
        d = self.share(done=True, parts=("Case",))
        os.unlink(os.path.join(d, "Case.brep"))
        os.symlink(outside, os.path.join(d, "Case.brep"))
        self.assertIsNone(S.shared_result(self.ws, self.sha), "a linked part was read")
        # the version's folder itself a link
        import shutil
        real = os.path.join(self.ws, "elsewhere")
        shutil.move(d, real)
        with open(os.path.join(real, "Case.brep"), "w", encoding="utf-8") as fh:
            fh.write("x")
        os.unlink(os.path.join(real, "Case.brep"))
        with open(os.path.join(real, "Case.brep"), "w", encoding="utf-8") as fh:
            fh.write("x")
        os.symlink(real, d)
        self.assertIsNone(S.shared_state(self.ws, self.sha), "a linked folder was read")
        self.assertIsNone(S.shared_result(self.ws, self.sha))

    def test_a_name_that_is_not_a_sha_is_refused(self):
        self.assertIsNone(S._share_folder(self.ws, "../../etc"))
        self.assertIsNone(S._share_folder(self.ws, None))

    def test_a_failed_check_is_a_failed_preview_not_a_missing_one(self):
        self.share(done=True, ok=False, parts=())
        r = S.shared_result(self.ws, self.sha)
        self.assertIsNotNone(r)
        self.assertFalse(r.ok)


class Preview(Base):
    def test_no_check_builds_itself(self):
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNotNone(p.proc)
        self.assertEqual(_Job.made, 1)
        self.assertIsNone(p.poll())
        self.jobs[0].done = True
        r = p.poll()
        self.assertTrue(r.ok)
        self.assertEqual(r.objects[0]["label"], "Own")
        self.assertFalse(p.shared)

    def test_a_finished_check_is_shown_and_nothing_is_built(self):
        self.share(done=True)
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNotNone(p.proc)
        r = p.poll()
        self.assertTrue(r.ok)
        self.assertTrue(p.shared)
        self.assertEqual(r.objects[0]["label"], "Case")
        self.assertEqual(_Job.made, 0, "the script was built a second time")

    def test_a_running_check_is_waited_for(self):
        self.share()
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNone(p.poll())
        self.assertIsNone(p.poll())
        self.assertEqual(_Job.made, 0)
        self.share(done=True)
        self.assertTrue(p.poll().ok)
        self.assertTrue(p.shared)
        self.assertEqual(_Job.made, 0)

    def test_a_check_that_starts_later_stops_our_own_build(self):
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNone(p.poll())
        self.share()                                  # the agent runs ./check now
        self.assertIsNone(p.poll())
        self.assertTrue(self.jobs[0].cancelled, "two builds of one script ran on")
        self.share(done=True)
        self.assertTrue(p.poll().ok)
        self.assertTrue(p.shared)
        self.assertEqual(_Job.made, 1)

    def test_a_check_that_dies_hands_over_to_our_own_build(self):
        self.share()
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNone(p.poll())
        self.share(beat=time.time() - S.SHARE_ALIVE_S - 5)     # it stopped beating
        self.assertIsNone(p.poll())
        self.assertEqual(_Job.made, 1)
        self.jobs[0].done = True
        r = p.poll()
        self.assertTrue(r.ok)
        self.assertFalse(p.shared)

    def test_an_unusable_result_hands_over_too(self):
        d = self.share(done=True, parts=("Case",))
        os.unlink(os.path.join(d, "Case.brep"))
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertIsNone(p.poll())
        self.assertEqual(_Job.made, 1)

    def test_waiting_has_an_end(self):
        self.share()
        old = S.SHARE_WAIT_S
        S.SHARE_WAIT_S = 0.0
        self.addCleanup(setattr, S, "SHARE_WAIT_S", old)
        p = S.SharedPreview(self.ws, self.make).start()
        p.poll()
        time.sleep(0.01)
        p.poll()
        self.assertEqual(_Job.made, 1, "a check that never ends blocked the preview")

    def test_cancel(self):
        p = S.SharedPreview(self.ws, self.make).start()
        p.cancel()
        self.assertTrue(self.jobs[0].cancelled)
        self.assertEqual(p.poll().error, "cancelled")
        self.share()
        q = S.SharedPreview(self.ws, self.make).start()
        q.cancel()
        self.assertEqual(q.poll().error, "cancelled")

    def test_a_build_that_cannot_start_says_so(self):
        def make():
            return _Job(proc=False)
        p = S.SharedPreview(self.ws, make).start()
        self.assertIsNone(p.proc)
        self.assertEqual(p.result.error, "no process")

    def test_the_switch(self):
        self.share(done=True)
        os.environ[S.SHARE_OFF_ENV] = "1"
        self.addCleanup(os.environ.pop, S.SHARE_OFF_ENV, None)
        p = S.SharedPreview(self.ws, self.make).start()
        self.assertEqual(_Job.made, 1)
        self.jobs[0].done = True
        self.assertFalse(p.poll() is None)
        self.assertFalse(p.shared)


if __name__ == "__main__":
    unittest.main()
