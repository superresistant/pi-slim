import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

WATCHER = Path(__file__).resolve().parents[1] / 'bin/kitty_session_watcher.py'
KITTY = shutil.which('kitty') or str(Path.home() / '.local/kitty.app/bin/kitty')


@unittest.skipUnless(shutil.which('Xvfb') and os.path.exists(KITTY), 'needs Xvfb and kitty')
class WatcherTest(unittest.TestCase):
    """Real Kitty on an isolated X display; aa and the saver are stubs that log their calls."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        self.aa_log = self.root / 'aa.log'
        self.save_log = self.root / 'save.log'
        for name in ('aa', 'ssh'):
            stub = bin_dir / name
            stub.write_text(f'#!/bin/sh\necho "{name} $*" >> {self.aa_log}\n'
                            "printf '\\033]1337;SetUserVar=aa=MQ==\\007'\n"
                            '[ "$1" = quit ] && { sleep 1; exit 0; }\nexec sleep 1000\n')
            stub.chmod(0o755)
        self.aa = str(bin_dir / 'aa')
        self.journal = self.root / 'journal.log'
        (bin_dir / 'logger').write_text(f'#!/bin/sh\nshift 2\necho "$*" >> {self.journal}\n')
        (bin_dir / 'logger').chmod(0o755)
        read, write = os.pipe()
        self.xvfb = subprocess.Popen(['Xvfb', '-displayfd', str(write), '-nolisten', 'tcp'], pass_fds=[write], stderr=subprocess.DEVNULL)
        os.close(write)
        self.addCleanup(self.xvfb.wait)
        self.addCleanup(self.xvfb.kill)
        with os.fdopen(read) as pipe:
            display = pipe.readline().strip()
        watcher = self.root / 'watcher.py'
        watcher.write_text(WATCHER.read_text().replace(
            'SAVER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "kitty-save-session")',
            f'SAVER = {str(bin_dir / "save")!r}'))
        (bin_dir / 'save').write_text(f'#!/bin/sh\necho save >> {self.save_log}\n')
        (bin_dir / 'save').chmod(0o755)
        conf = self.root / 'kitty.conf'
        conf.write_text(f'allow_remote_control socket-only\nlisten_on unix:{self.root}/sock\nwatcher {watcher}\n'
                        'confirm_os_window_close -1\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('KITTY_', 'DBUS_'))}
        env.update(DISPLAY=f':{display}', PATH=f'{bin_dir}:{os.environ["PATH"]}', HOME=str(self.root),
                   KITTY_SESSION_SAVE_DELAY='0.3', KITTY_SESSION_SAVE_RETRY='1.5')
        self.kitty = subprocess.Popen([KITTY, '--config', str(conf), '-o', 'linux_display_server=x11', 'sh', '-c', 'sleep 1000'],
                                      env=env, cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.kitty.wait)
        self.addCleanup(self.kitty.kill)
        for _ in range(50):
            sockets = list(self.root.glob('sock*'))
            if sockets:
                break
            time.sleep(0.2)
        self.socket = f'unix:{sockets[0]}'
        time.sleep(0.5)

    def kitten(self, *args):
        return subprocess.run([KITTY, '@', '--to', self.socket, *args], capture_output=True, text=True, check=True).stdout

    def tabs(self):
        return [(tab['title'], [(window['cmdline'], window['cwd']) for window in tab['windows']])
                for tab in json.loads(self.kitten('ls'))[0]['tabs']]

    def aa_windows(self):
        return [(tab['title'], window['pid'], window['cwd']) for tab in json.loads(self.kitten('ls'))[0]['tabs']
                for window in tab['windows'] if window['user_vars'].get('aa') == '1']

    def aa_pids(self):
        return [pid for _, pid, _ in self.aa_windows()]

    def launches(self):
        return self.aa_log.read_text().splitlines() if self.aa_log.exists() else []

    def test_killed_aa_client_reopens_where_it_was(self):
        work = self.root / 'work'
        work.mkdir()
        self.kitten('launch', '--type=tab', '--tab-title', 'aa', '--cwd', str(work), self.aa, 'attach', '--sid', 'X')
        self.kitten('launch', '--type=tab', '--tab-title', 'last', 'sh', '-c', 'sleep 1000')
        time.sleep(1.5)
        os.kill(self.aa_pids()[0], signal.SIGKILL)
        time.sleep(2.5)
        self.assertEqual([title for title, _ in self.tabs()][1:], ['aa', 'last'])
        self.assertEqual([(title, cwd) for title, _, cwd in self.aa_windows()], [('aa', str(work))])
        self.assertEqual(self.launches(), ['aa attach --sid X'] * 2)

        self.kitten('launch', '--type=tab', '--tab-title', 'split', 'sh', '-c', 'sleep 1000')
        self.kitten('launch', '--type=window', '--match', 'title:split', self.aa, 'attach')
        time.sleep(1.5)
        os.kill(max(self.aa_pids()), signal.SIGKILL)
        time.sleep(2.5)
        split = [windows for title, windows in self.tabs() if title == 'split'][0]
        self.assertEqual(len(split), 2)
        self.assertEqual([title for title, _, _ in self.aa_windows()], ['aa', 'split'])
        self.assertEqual(self.launches()[-1], 'aa attach')

    def test_quit_hangup_and_other_programs_stay_closed(self):
        self.kitten('launch', '--type=tab', '--tab-title', 'quit', self.aa, 'quit')
        self.kitten('launch', '--type=tab', '--tab-title', 'hup', self.aa, 'attach')
        self.kitten('launch', '--type=tab', '--tab-title', 'ssh', str(self.root / 'bin/ssh'), 'aamu@localhost')
        time.sleep(0.8)
        pids = {title: pid for title, pid, _ in self.aa_windows()}
        os.kill(pids['hup'], signal.SIGHUP)
        os.kill(pids['ssh'], signal.SIGKILL)
        time.sleep(3)
        self.assertEqual(self.aa_pids(), [])
        self.assertEqual(len(self.launches()), 3)

    def test_crash_loop_stops_after_three_reopens(self):
        self.kitten('launch', '--type=tab', self.aa, 'attach')
        time.sleep(1.5)
        for _ in range(5):
            pids = self.aa_pids()
            if pids:
                os.kill(pids[0], signal.SIGKILL)
            time.sleep(1.5)
        self.assertEqual(len(self.launches()), 4)
        self.assertEqual(self.aa_pids(), [])

    def test_saves_after_changes_only(self):
        time.sleep(2)
        start = self.save_log.read_text().count('save') if self.save_log.exists() else 0
        self.kitten('launch', '--type=tab', 'sh', '-c', 'sleep 1000')
        time.sleep(1)
        after_change = self.save_log.read_text().count('save')
        time.sleep(4)
        self.assertEqual(after_change, start + 1)
        self.assertEqual(self.save_log.read_text().count('save'), after_change)

    def test_last_window_killed_aa_client_reopens_and_kitty_stays(self):
        self.kitten('launch', '--type=tab', '--tab-title', 'aa', self.aa, 'attach', '--sid', 'X')
        self.kitten('close-window', '--match', 'id:1')
        time.sleep(1.5)
        os.kill(self.aa_pids()[0], signal.SIGKILL)
        time.sleep(3)
        self.assertIsNone(self.kitty.poll())
        self.assertEqual(len(self.aa_pids()), 1)
        self.assertEqual([title for title, windows in self.tabs()], ['aa'])
        self.assertEqual(len(self.tabs()[0][1]), 1)
        self.assertIn('signal=SIGKILL close=window/program_exit kitty_quitting=no last_window=yes reopen=yes', self.journal.read_text())

    def test_last_window_aa_quit_still_closes_kitty(self):
        self.kitten('launch', '--type=tab', self.aa, 'quit')
        self.kitten('close-window', '--match', 'id:1')
        self.kitty.wait(timeout=10)
        self.assertIn('exit=0 close=window/program_exit kitty_quitting=no last_window=yes reopen=no', self.journal.read_text())


if __name__ == '__main__':
    unittest.main()
