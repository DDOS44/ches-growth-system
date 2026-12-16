"""Round 12 (handover, Dec 2026): the Claude backend. Uses a fake `claude` program, so no model is called and nothing is spent."""
import json
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import config as C, gemini  # noqa: E402

POSIX = os.name == "posix"


def fake_claude(body):
    """A throw-away executable that prints `body` (a python expression for the JSON text) and records its argv."""
    d = tempfile.mkdtemp()
    log = os.path.join(d, "argv.json")
    p = os.path.join(d, "claude")
    open(p, "w").write("#!%s\nimport sys, json\nopen(%r, 'w').write(json.dumps(sys.argv[1:]))\nprint(%s)\n" % (sys.executable, log, body))
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p, log


@unittest.skipUnless(POSIX, "the fake program uses a shebang line")
class ClaudeBackend(unittest.TestCase):
    def setUp(self):
        self._old = (C.LLM_BACKEND, C.CLAUDE_BIN)
        C.LLM_BACKEND = "claude"
        self.addCleanup(lambda: (setattr(C, "LLM_BACKEND", self._old[0]), setattr(C, "CLAUDE_BIN", self._old[1])))

    def test_R12_reply_is_returned_as_the_list(self):
        C.CLAUDE_BIN, _ = fake_claude("json.dumps({'is_error': False, 'subtype': 'success', 'result': json.dumps({'cards': [1, 2]})})")
        self.assertEqual(gemini.call("p", "cards", log=lambda *a: None, attempts=1), [1, 2])

    def test_R12_fenced_json_reply_is_accepted(self):
        C.CLAUDE_BIN, _ = fake_claude("json.dumps({'is_error': False, 'subtype': 'success', 'result': '```json\\n{\"cards\": [7]}\\n```'})")
        self.assertEqual(gemini.call("p", "cards", log=lambda *a: None, attempts=1), [7])

    def test_R12_usage_limit_leaves_items_pending(self):
        C.CLAUDE_BIN, _ = fake_claude("json.dumps({'is_error': True, 'subtype': 'error', 'result': 'Claude usage limit reached'})")
        with self.assertRaises(gemini.QuotaExhausted):
            gemini.call("p", "cards", log=lambda *a: None, attempts=1)

    def test_R12_other_error_is_a_failed_attempt_not_a_crash(self):
        C.CLAUDE_BIN, _ = fake_claude("json.dumps({'is_error': True, 'subtype': 'error', 'result': 'something odd'})")
        self.assertIsNone(gemini.call("p", "cards", log=lambda *a: None, attempts=1))

    def test_R12_missing_program_is_a_failed_attempt_not_a_crash(self):
        C.CLAUDE_BIN = "/nonexistent/claude"
        self.assertIsNone(gemini.call("p", "cards", log=lambda *a: None, attempts=1))

    def test_R12_command_is_locked_down(self):
        C.CLAUDE_BIN, log = fake_claude("json.dumps({'is_error': False, 'subtype': 'success', 'result': '{\"cards\": []}'})")
        gemini.call("p", "cards", log=lambda *a: None, attempts=1, level="dedupe")
        argv = json.load(open(log))
        self.assertIn("--no-session-persistence", argv)
        self.assertIn("--disallowedTools", argv)
        self.assertIn("Bash", argv[argv.index("--disallowedTools") + 1])
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertNotIn("--allowedTools", argv)
        self.assertEqual(argv[argv.index("--model") + 1], C.CLAUDE_MODELS["low"])     # dedupe is a cheap job

    def test_R12_image_folder_is_read_only_and_confined(self):
        C.CLAUDE_BIN, log = fake_claude("json.dumps({'is_error': False, 'subtype': 'success', 'result': '{\"results\": []}'})")
        folder = tempfile.mkdtemp()
        gemini.call_with_dir("p", "results", folder, log=lambda *a: None)
        argv = json.load(open(log))
        self.assertEqual(argv[argv.index("--add-dir") + 1], folder)
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "Read")

    def test_R12_levels_map_to_models(self):
        self.assertEqual(gemini.model_name("critic"), C.CLAUDE_MODELS["medium"])
        self.assertEqual(gemini.model_name("job_confirm"), C.CLAUDE_MODELS["low"])
        with self.assertRaises(ValueError):
            gemini.model_name("typo-level")


if __name__ == "__main__":
    unittest.main()


class ParseTolerance(unittest.TestCase):
    def test_R12_text_after_the_json_is_ignored(self):
        env = json.dumps({"status": "SUCCESS", "response": '```json\n{"cards": [3]}\n```\n\nThe snippet above has {braces} too.'})
        d, why = gemini.parse(env)
        self.assertEqual(d, {"cards": [3]}, why)
