from __future__ import annotations

import os
import sys
import time
import unittest

from litmus.adapters.base import redact, subprocess_runner
from litmus.graders import _EVAL
from litmus.models import DETERMINISTIC_TYPES

from .helpers import TempDir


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


class TestOneGraderList(unittest.TestCase):
    def test_models_and_graders_agree_on_deterministic_types(self):
        self.assertEqual(set(_EVAL), set(DETERMINISTIC_TYPES))


if __name__ == "__main__":
    unittest.main()
