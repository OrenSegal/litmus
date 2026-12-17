from __future__ import annotations

import os
import sys
import threading
import time
import unittest

from litmus import regex
from litmus.adapters.base import redact, subprocess_runner
from litmus.graders import _EVAL
from litmus.models import DETERMINISTIC_TYPES
from litmus.regex import RegexTimeout, count_matches, search_any

from .helpers import TempDir

EVIL = r"^(a+)+$"
EVIL_TEXT = "a" * 40 + "b"


class TestSubprocessRunner(unittest.TestCase):
    def test_success_and_missing_binary(self):
        with TempDir() as d:
            r = subprocess_runner([sys.executable, "-c", "print('hi')"], d, 30, "x")
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "hi"))
            self.assertEqual(subprocess_runner(["litmus-no-such-binary"], d, 5, "x").returncode, 127)

    def test_unexecutable_file_is_a_result_not_an_exception(self):
        with TempDir() as d:
            f = d / "tool"
            f.write_text("not a program")
            f.chmod(0o755)
            r = subprocess_runner([str(f)], d, 5, "x")
            self.assertEqual(r.returncode, 126)

    @unittest.skipUnless(hasattr(os, "killpg"), "process groups are POSIX only")
    def test_timeout_kills_grandchildren_too(self):
        with TempDir() as d:
            pidfile = d / "pid"
            script = f"import subprocess,sys; p=subprocess.Popen(['sleep','60']); open({str(pidfile)!r},'w').write(str(p.pid)); p.wait()"
            t0 = time.time()
            r = subprocess_runner([sys.executable, "-c", script], d, 1.5, "x")
            self.assertEqual(r.returncode, 124)
            self.assertLess(time.time() - t0, 20)
            pid = int(pidfile.read_text())
            time.sleep(0.3)
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)


class TestInterrupt(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, "killpg"), "process groups are POSIX only")
    def test_ctrl_c_kills_the_paid_child_instead_of_orphaning_it(self):
        import signal
        with TempDir() as d:
            pidfile = d / "pid"
            script = f"import os,time; open({str(pidfile)!r},'w').write(str(os.getpid())); time.sleep(60)"
            signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
            signal.setitimer(signal.ITIMER_REAL, 1.0)
            try:
                with self.assertRaises(KeyboardInterrupt):
                    subprocess_runner([sys.executable, "-c", script], d, 60, "x")
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, signal.SIG_DFL)
            time.sleep(0.3)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pidfile.read_text()), 0)


class TestRedact(unittest.TestCase):
    def test_credentials_are_masked(self):
        text = "key sk-ant-api03-abcDEF_123 and Authorization: Bearer abc.def and token=xyz"
        out = redact(text)
        for secret in ("abcDEF_123", "abc.def", "xyz"):
            self.assertNotIn(secret, out)
        self.assertIn("[redacted]", out)
        self.assertEqual(redact("plain failure"), "plain failure")


class TestRegex(unittest.TestCase):
    def test_search_and_count(self):
        self.assertTrue(search_any("b+", ["aaa", "abbb"], 2))
        self.assertFalse(search_any("z", ["abc"], 2))
        self.assertEqual(count_matches("a", "banana", 2), 3)
        self.assertEqual(search_any("a", [], 2), False)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            search_any("a", ["a"], 0)
        import re
        with self.assertRaises(re.error):
            search_any("(", ["a"], 1)

    def test_catastrophic_pattern_times_out_on_main_thread(self):
        t0 = time.time()
        with self.assertRaises(RegexTimeout):
            search_any(EVIL, [EVIL_TEXT], 0.5)
        self.assertLess(time.time() - t0, 10)

    def test_child_process_path_off_the_main_thread(self):
        box: dict = {}

        def work() -> None:
            box["ok"] = search_any("b+", ["abbb"], 5)
            try:
                search_any(EVIL, [EVIL_TEXT], 0.5)
            except RegexTimeout:
                box["timeout"] = True

        th = threading.Thread(target=work)
        th.start()
        th.join(60)
        self.assertEqual(box, {"ok": True, "timeout": True})

    def test_repeated_pair_is_searched_once_and_a_timeout_is_remembered(self):
        regex._CACHE.clear()
        search_any("q", ["aq"], 2)
        search_any("q", ["aq"], 2)
        self.assertEqual(len(regex._CACHE), 1)
        for _ in range(2):
            with self.assertRaises(RegexTimeout):
                search_any(EVIL, [EVIL_TEXT], 0.3)
        self.assertEqual(len(regex._CACHE), 2)


class TestOneGraderList(unittest.TestCase):
    def test_models_and_graders_agree_on_deterministic_types(self):
        self.assertEqual(set(_EVAL), set(DETERMINISTIC_TYPES))


if __name__ == "__main__":
    unittest.main()
