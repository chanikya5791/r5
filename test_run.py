import socket
import subprocess
import sys
import unittest
from run import require_ports_free, stop_owned, wait_ready


class RunnerTest(unittest.TestCase):
    def test_occupied_port_is_refused(self):
        with socket.socket() as used:
            used.bind(('127.0.0.1', 0))
            with self.assertRaisesRegex(ValueError, 'already in use'):
                require_ports_free({'test': used.getsockname()[1]})

    def test_refuse_early_exit_and_leave_unrelated_process_alive(self):
        unrelated = subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'],start_new_session=True)
        owned = subprocess.Popen([sys.executable,'-c','raise SystemExit(3)'],start_new_session=True)
        try:
            owned.wait()
            with self.assertRaisesRegex(RuntimeError,'exited 3'):
                wait_ready(owned, {}, 48120, {}, 1)
            stop_owned([owned])
            self.assertIsNone(unrelated.poll())
        finally:
            stop_owned([unrelated])
