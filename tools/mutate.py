#!/usr/bin/env python3
"""Hand mutation check: break each named rule, run its suite, report CAUGHT/MISSED.

usage: tools/mutate.py [--only SUBSTRING[,SUBSTRING...]]   (run under mutants-slot --run)
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
ENV = dict(os.environ, PI_NOTES_RUNTIME=os.environ.get("PI_NOTES_RUNTIME", str(Path.home() / "dev/pi/pi-local-runtime")))
SAVE = ["python3", "-B", "notify/test/kitty-save-session.py"]
CLIP = ["python3", "-B", "clip/test_clipclean.py", "ClipcleanTest"]
OPEN = ["python3", "-B", "open/test_kitty_open_file.py"]
NOTE = ["node", "--test", "note/note.test.mjs"]
WATCH = ["python3", "-B", "notify/test/kitty-session-watcher.py"]
LIMIT = ["node", "notify/test/gnome-notification-limit.cjs"]

MUTATIONS = [
    ("save: kitty @ ls failure keeps previous session", "notify/bin/kitty-save-session",
     "if not windows:\n    sys.exit", "if False:\n    sys.exit", SAVE),
    ("save: bus failure with a pi window keeps previous session", "notify/bin/kitty-save-session",
     "agents = read_agents() if pi_windows else {}", "agents = (read_agents() or {}) if pi_windows else {}", SAVE),
    ("save: duplicate window id is ambiguous", "notify/bin/kitty-save-session",
     "windows[window_id] = None if window_id in windows else window", "windows[window_id] = window", SAVE),
    ("save: two pi candidates in one window are ambiguous", "notify/bin/kitty-save-session",
     "if len(candidates) != 1:", "if len(candidates) < 1:", SAVE),
    ("save: pi session needs matching cwd", "notify/bin/kitty-save-session",
     "and os.path.realpath(live_cwd) == os.path.realpath(cwd)", "and True", SAVE),
    ("save: pi session file must exist", "notify/bin/kitty-save-session",
     "and Path(session).is_file()", "and True", SAVE),
    ("save: unsafe shell startup command dropped", "notify/bin/kitty-save-session",
     "return bool(words) and os.path.basename(words[0]) in SAFE_STARTUP", "return bool(words)", SAVE),
    ("save: unparsable startup command dropped", "notify/bin/kitty-save-session",
     "    except (ValueError, TypeError):\n        return False", "    except (ValueError, TypeError):\n        return True", SAVE),
    ("save: aa window restores aa attach", "notify/bin/kitty-save-session",
     'if "--var=aa=1" in options(tokens):', "if False:", SAVE),
    ("save: aa over ssh restores ssh", "notify/bin/kitty-save-session",
     "ssh or [shutil.which", "None or [shutil.which", SAVE),
    ("save: launcher env vars dropped", "notify/bin/kitty-save-session",
     'split("=", 1)[0] in DROP_ENV', 'split("=", 1)[0] in set()', SAVE),
    ("save: rewrite failure keeps previous session", "notify/bin/kitty-save-session",
     'PY\nthen\n    [ "$auto" -eq 1 ] && exit 75\n    exit 1\nfi', "PY\nthen\n    :\nfi", SAVE),
    ("save: Kitty gone after save keeps previous session", "notify/bin/kitty-save-session",
     'if ! timeout 3 kitty @ --to "$listen_on" ls >/dev/null 2>&1; then', "if false; then", SAVE),
    ("save: previous session backed up", "notify/bin/kitty-save-session",
     '[ ! -f "$session" ] || cp -p "$session" "$session.bak"', "true", SAVE),
    ("save: hung Kitty save times out", "notify/bin/kitty-save-session",
     "timeout 15 kitty @", "timeout 1000 kitty @", SAVE),
    ("paste: ESC stripped so clipboard cannot end the bracketed paste", "clip/kitty-paste",
     "tr -d '\\033' < \"$paste_file\"", "cat \"$paste_file\"", CLIP),
    ("paste: image clipboard forwards Ctrl+V", "clip/kitty-paste",
     "grep -qE 'image/(png|jpeg|webp|gif)'", "grep -qE 'image/(nomatch)'", CLIP),
    ("clean: uniform padding detected", "clip/clipclean",
     "and padded_count >= 2\n", "and padded_count >= 3\n", CLIP),
    ("clean: two-line wrap first line must be mostly filled", "clip/clipclean",
     "and len(first.rstrip()) >= len(first) * 0.8", "and True", CLIP),
    ("clean: two-line wrap needs 3 spaces or shared margin", "clip/clipclean",
     "and (trailing >= 3 or shared_margin)", "and True", CLIP),
    ("clean: short line is an intentional break", "clip/clipclean",
     "return len(line) >= content_width * 0.8", "return True", CLIP),
    ("clean: bullet starts a new line", "clip/clipclean",
     'if re.match(r"^[-*•]\\s", s):        return True', 'if False:        return True', CLIP),
    ("clean: code fence kept verbatim", "clip/clipclean",
     "            in_code = not in_code\n", "            in_code = False\n", CLIP),
    ("clean: left margin stripped", "clip/clipclean",
     "    if has_margin / len(indents) > 0.5:\n        return min_pos", "    if False:\n        return min_pos", CLIP),
    ("open: path:line parsed", "open/kitty-open-file",
     "line = hash_line or line", "line = hash_line", OPEN),
    ("open: file URL #L fragment parsed", "open/kitty-open-file",
     'found = re.fullmatch(r"L?(\\d+)(?:[:C](\\d+))?", url.fragment)', "found = None", OPEN),
    ("open: missing file returns 1", "open/kitty-open-file",
     "if not os.path.exists(path):\n        return 1", "if not os.path.exists(path):\n        return 0", OPEN),
    ("open: --elsewhere uses default app", "open/kitty-open-file",
     "if args.elsewhere or command is None", "if command is None", OPEN),
    ("open: text decided by content", "open/kitty-open-file",
     "or (kind and not kind.startswith(\"image/\") and is_text(path))", "", OPEN),
    ("open: images open with icat", "open/kitty-open-file",
     '[shutil.which("kitten") or "kitten", "icat", "--hold", path]', "None", OPEN),
    ("open: editor gets the line", "open/kitty-open-file",
     'position = [f"+{line}:{col}" if col else f"+{line}"]', "position = []", OPEN),
    ("note: live lock refuses second writer", "note/store.mjs",
     "    throw new Error(`Notes already open (PID ${pid}): ${path}`);", "    return;", NOTE),
    ("note: stale lock removed", "note/store.mjs",
     "    if (error.code !== 'ESRCH') throw error;\n    unlinkSync(lock);", "    if (error.code !== 'ESRCH') throw error;", NOTE),
    ("note: legacy notes merged oldest first", "note/store.mjs",
     "a.created.localeCompare(b.created)", "b.created.localeCompare(a.created)", NOTE),
    ("note: legacy notes of other folders ignored", "note/store.mjs",
     "    if (origin.cwd !== cwd) continue;\n", "", NOTE),
    ("note: merge only when note is new", "note/store.mjs",
     "let legacy = existsSync(path) ? [] : legacyNotes(root, dir, cwd);", "let legacy = legacyNotes(root, dir, cwd);", NOTE),
    ("note: one note per real folder", "note/store.mjs",
     "  cwd = realpathSync(cwd);\n", "", NOTE),
    ("note: lock released on close", "note/store.mjs",
     "    if (existsSync(lock)) unlinkSync(lock);", "", NOTE),
    ("limit: history capped at 10", "notify/gnome-notification-limit/extension.js",
     "notifications.slice(10)", "notifications.slice(11)", LIMIT),
    ("limit: newest kept, oldest expired", "notify/gnome-notification-limit/extension.js",
     "b.datetime.compare(a.datetime)", "a.datetime.compare(b.datetime)", LIMIT),
    ("watch: SIGKILLed aa client reopened", "notify/bin/kitty_session_watcher.py",
     "RESPAWN_SIGNALS = {signal.SIGKILL,", "RESPAWN_SIGNALS = {", WATCH),
    ("watch: exit/SIGHUP not reopened", "notify/bin/kitty_session_watcher.py",
     "not os.WIFSIGNALED(status) or os.WTERMSIG(status) not in RESPAWN_SIGNALS", "False", WATCH),
    ("watch: at most 3 reopens per minute", "notify/bin/kitty_session_watcher.py",
     "if len(respawns) > 3:", "if len(respawns) > 300:", WATCH),
    ("watch: reopened in same tab", "notify/bin/kitty_session_watcher.py",
     "    if tab is not None and tab.windows:\n", "    if False:\n", WATCH),
    ("watch: only aa clients watched", "notify/bin/kitty_session_watcher.py",
     'or os.path.basename(argv[0]) != "aa"', "", WATCH),
    ("watch: unchanged session not resaved", "notify/bin/kitty_session_watcher.py",
     "    if current == state[\"last\"]:\n        return\n", "", WATCH),
]


def main():
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else [""]
    missed = caught = 0
    baseline = {}
    for name, file, old, new, command in MUTATIONS:
        if not any(part in name for part in only):
            continue
        key = tuple(command)
        if key not in baseline:
            baseline[key] = subprocess.run(command, cwd=ROOT, env=ENV, capture_output=True, timeout=600).returncode == 0
        if not baseline[key]:
            print(f"NO-SUITE {name}: {' '.join(command)} fails unmutated")
            missed += 1
            continue
        path = ROOT / file
        original = path.read_text()
        if original.count(old) != 1:
            print(f"BROKEN   {name}: pattern found {original.count(old)} times")
            continue
        path.write_text(original.replace(old, new))
        try:
            result = subprocess.run(command, cwd=ROOT, env=ENV, capture_output=True, timeout=600)
            red = result.returncode != 0
        except subprocess.TimeoutExpired:
            red = True
        finally:
            path.write_text(original)
        caught += red
        missed += not red
        print(f"{'CAUGHT' if red else 'MISSED'}   {name}", flush=True)
    print(f"caught {caught} missed {missed}")


main()
