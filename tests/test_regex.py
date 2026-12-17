from __future__ import annotations

import threading
import time
import unittest

from litmus import regex
from litmus.regex import RegexTimeout, count_matches, search_any

EVIL = r"^(a+)+$"
EVIL_TEXT = "a" * 40 + "b"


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


if __name__ == "__main__":
    unittest.main()
