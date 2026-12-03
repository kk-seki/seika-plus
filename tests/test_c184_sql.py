import json
import os
import pwd
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL84 = (ROOT / 'db/084_長茄子を茄子と別の品目にする.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c184')
TIMEOUT = 60


def find_pg_bin():
    for executable in ('initdb',):
        path = shutil.which(executable)
        if path:
            return Path(path).parent
    candidates = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'))
    return candidates[-1].parent if candidates else None


BIN = find_pg_bin()

SCHEMA = r"""
create table public.app_state(id text primary key, data jsonb, version bigint, updated_at timestamptz);
insert into public.app_state values ('ishioka_inventory_production_v2',
 '{"qrManagedItems":[{"name":"ゴーヤ","match":"exact","aliases":[]},{"name":"茄子","match":"exact","aliases":["なす","長茄子","ナス"],"storage":"第2冷蔵庫","storageGuess":true},{"name":"しめじ","match":"exact","aliases":["シメジ"]}],"records":[1]}', 10, now());
"""


class C184SqlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not BIN or not (BIN / 'initdb').exists() or not (BIN / 'pg_ctl').exists():
            raise unittest.SkipTest('PostgreSQL binaries unavailable')
        cls.runner = []
        if os.geteuid() == 0:
            if not shutil.which('runuser'):
                raise unittest.SkipTest('root requires runuser for disposable PostgreSQL')
            try:
                pwd.getpwnam('postgres')
            except KeyError:
                raise unittest.SkipTest('root requires a postgres OS user for disposable PostgreSQL')
            cls.runner = ['runuser', '-u', 'postgres', '--']
        SCRATCH.mkdir(parents=True, exist_ok=True)
        if cls.runner:
            os.chmod(SCRATCH, 0o777)
        cls.tmp = tempfile.TemporaryDirectory(prefix='pg-', dir=SCRATCH)
        cls.data = Path(cls.tmp.name) / 'data'
        cls.log = Path(cls.tmp.name) / 'postgres.log'
        if cls.runner:
            os.chmod(cls.tmp.name, 0o777)
        cls.addClassCleanup(cls.cleanup_postgres)
        cls.command(cls.runner + [str(BIN / 'initdb'), '-D', str(cls.data), '-A', 'trust', '-U', 'postgres'])
        # 決まった番号が使用中のときは、空いている番号で最大5回やり直す（CIで別のものが番号を使っていることがある）
        import socket
        for attempt in range(5):
            if attempt == 0:
                cls.port = '55484'
            else:
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    cls.port = str(sock.getsockname()[1])
            try:
                cls.command(cls.runner + [str(BIN / 'pg_ctl'), '-D', str(cls.data), '-l', str(cls.log), '-o', f'-p {cls.port} -h 127.0.0.1 -k {cls.tmp.name}', '-w', 'start'])
                break
            except AssertionError:
                if attempt == 4:
                    raise
        cls.base = [str(BIN / 'psql'), '-h', '127.0.0.1', '-p', cls.port, '-U', 'postgres', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-X']
        cls.psql(SCHEMA)
        cls.psql(SQL84)
        cls.psql(SQL84)  # 2回実行しても同じ

    @classmethod
    def command(cls, command):
        result = subprocess.run(command, text=True, capture_output=True, timeout=TIMEOUT)
        if result.returncode:
            log = cls.log.read_text(encoding='utf-8') if cls.log.exists() else ''
            raise AssertionError(f'PostgreSQL準備失敗: {command}\n{result.stdout}\n{result.stderr}\n{log}')
        return result

    @classmethod
    def cleanup_postgres(cls):
        try:
            if hasattr(cls, 'data'):
                subprocess.run(cls.runner + [str(BIN / 'pg_ctl'), '-D', str(cls.data), '-m', 'immediate', '-w', 'stop'], text=True, capture_output=True, timeout=TIMEOUT)
        finally:
            if hasattr(cls, 'tmp'):
                cls.tmp.cleanup()

    @classmethod
    def psql(cls, sql, tuples=False):
        result = subprocess.run(cls.base + (['-At'] if tuples else []) + ['-c', sql], text=True, capture_output=True, timeout=TIMEOUT)
        if result.returncode:
            raise AssertionError(result.stderr + '\nSQL:\n' + sql)
        return result.stdout.strip()

    def test_split_naganasu(self):
        d = json.loads(self.psql("select data from public.app_state", True).splitlines()[-1])
        items = {e['name']: e for e in d['qrManagedItems']}
        self.assertEqual(items['茄子']['aliases'], ['なす', 'ナス'])
        self.assertEqual(items['長茄子'], {'name': '長茄子', 'match': 'exact', 'aliases': [], 'storage': '第2冷蔵庫', 'storageGuess': False})
        self.assertEqual([e['name'] for e in d['qrManagedItems']], ['ゴーヤ', '茄子', 'しめじ', '長茄子'])
        self.assertEqual(items['しめじ']['aliases'], ['シメジ'])
        self.assertEqual(d['records'], [1])
        # 2回実行しても版は1回だけ上がる
        self.assertEqual(self.psql("select version from public.app_state", True).splitlines()[-1], '11')
        self.assertIn('OK', self.psql(SQL84, True))


if __name__ == '__main__':
    unittest.main()
