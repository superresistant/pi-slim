import json
import os
import runpy
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


module = runpy.run_path(Path(__file__).with_name("clipclean"), run_name="clipclean_test")
detect_tui_paste = module["detect_tui_paste"]
clean_tui_paste = module["clean_tui_paste"]
get_clipboard = module["get_clipboard"]
cleaned = module["cleaned"]
CASES = Path(__file__).resolve().parent / "rs/tests/cases.json"


class ClipcleanTest(unittest.TestCase):
    def test_named_cases(self):
        for case in json.loads(CASES.read_text()):
            with self.subTest(case["name"]):
                text = case.get("text") or "\n".join((" " * case["margin"] + line).ljust(case["width"]) for line in case["lines"])
                self.assertEqual(cleaned(text), case["cleaned"], case["source"])

    def test_existing_uniform_padding_detection(self):
        text = " First line".ljust(80) + "\n" + " Second line".ljust(80)
        self.assertEqual(detect_tui_paste(text), (True, 80))

    def test_image_clipboard_decode_failure_is_ignored(self):
        original_run = module["subprocess"].run
        module["subprocess"].run = lambda *args, **kwargs: (_ for _ in ()).throw(
            UnicodeDecodeError("utf-8", b"\x89PNG", 0, 1, "invalid start byte")
        )
        try:
            self.assertIsNone(get_clipboard())
        finally:
            module["subprocess"].run = original_run

    def run_paste(self, text, targets):
        helper = Path(__file__).with_name("kitty-paste")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            capture = tmp_path / "capture"
            args_capture = tmp_path / "args"
            capture.write_bytes(b"")
            (tmp_path / "xclip").write_text(
                "#!/bin/sh\n"
                "case \" $* \" in *\" -t TARGETS \"*) printf '%s' \"$PASTE_TARGETS\" ;; *) printf '%s' \"$PASTE_TEXT\" ;; esac\n"
            )
            (tmp_path / "clipclean").write_text("#!/bin/sh\nexit 0\n")
            (tmp_path / "kitten").write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$*\" > \"$ARGS_CAPTURE\"\ncat > \"$CAPTURE\"\n"
            )
            for executable in ("xclip", "clipclean", "kitten"):
                (tmp_path / executable).chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{tmp}:{os.environ['PATH']}",
                "KITTY_LISTEN_ON": "unix:/tmp/test-kitty",
                "KITTY_WINDOW_ID": "123",
                "PASTE_TEXT": text,
                "PASTE_TARGETS": targets,
                "CAPTURE": str(capture),
                "ARGS_CAPTURE": str(args_capture),
            }
            subprocess.run([helper], env=env, check=True)
            return capture.read_bytes(), args_capture.read_text()

    def test_long_paste_uses_one_bracketed_paste(self):
        text = "x" * 9000 + "\x1b[201~rm -rf ~\n"
        payload, args = self.run_paste(text, "UTF8_STRING\ntext/plain\n")
        self.assertEqual(payload, b"\x1b[200~" + text.replace("\x1b", "").encode() + b"\x1b[201~")
        self.assertEqual(payload.count(b"\x1b"), 2)
        self.assertIn("--match id:123", args)
        self.assertIn("--bracketed-paste disable", args)

    def test_image_clipboard_forwards_ctrl_v_to_the_window(self):
        payload, args = self.run_paste("", "TARGETS\nimage/png\n")
        self.assertEqual(payload, b"")
        self.assertEqual(args.split(), ["@", "--to", "unix:/tmp/test-kitty", "send-key", "--match", "id:123", "ctrl+v"])


class PortParityDataTest(unittest.TestCase):
    """Not a rule test: keeps rs/tests/golden.json (Rust port parity, read by aa too) in step with this file."""
    def test_rust_port_golden_cases_current(self):
        cases = json.loads((Path(__file__).resolve().parent / "rs/tests/golden.json").read_text())
        for case in cases:
            self.assertEqual(cleaned(case["text"]), case["cleaned"], "clip/rs/tests/golden.json stale: run clip/gen_golden.py")


if __name__ == "__main__":
    unittest.main()
