import time
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from watch import Gate, NAME, latest_file, events

def attempt(step, sec, error="stream", turn="abc"):
    return (step, sec, f'retrying response stream turn_id={turn} request=Sampling retries={step} max_retries=5 delay=22ms error_kind="{error}"')

class Tests(unittest.TestCase):
    def test_windows_launchers(self):
        for name in ("启动.cmd", "停止.cmd", "状态.cmd"):
            data = Path(__file__).with_name(name).read_bytes()
            self.assertTrue(data.startswith(b"@echo off\r\n"))
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
            self.assertIn(b"pause", data)

    def test_scope(self):
        self.assertTrue(NAME.fullmatch("🇯🇵AWS日本4号"))
        for wrong in ("AWS日本5号","备用AWS日本2号","AWS日本1号2", "日本4号"):
            self.assertIsNone(NAME.fullmatch(wrong))

    def test_multiple(self):
        gate = Gate()
        self.assertFalse(gate.check(attempt(1,100),100))
        self.assertTrue(gate.check(attempt(2,115,"request_timeout"),115))
        self.assertFalse(gate.check(attempt(3,136),136))

    def test_unrelated_and_stale(self):
        gate = Gate()
        self.assertFalse(gate.check(attempt(1,100),100))
        self.assertFalse(gate.check(attempt(2,115,"quota"),115))
        self.assertFalse(gate.check(attempt(2,115,turn="def"),115))
        self.assertFalse(gate.check(attempt(2,115),260))

    def test_limits(self):
        gate=Gate()
        for i in range(5):
            sec=100*i
            self.assertFalse(gate.check(attempt(1,sec),sec))
            self.assertEqual(gate.check(attempt(2,sec+2),sec+2),i<4)
            if i<4:gate.recent.append(sec+2)

    def test_historic_detection_no_action(self):
        with tempfile.TemporaryDirectory() as tmp, patch("watch.LOGDIR", Path(tmp)):
            path = Path(tmp) / "logs_2.sqlite"
            db = sqlite3.connect(path)
            try:
                db.execute("create table logs(id integer primary key)")
                db.execute("insert into logs values(1)")
                db.commit()
            finally:
                db.close()
            self.assertEqual(latest_file(), path)
            self.assertEqual(events(path, None, time.time()), (1, []))

if __name__ == "__main__":
    unittest.main()
