"""c234：本社の貼り紙に石岡の規格（SQL 100）。"""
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
SQL100 = (ROOT / 'db/100_本社の貼り紙に規格.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c222')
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
do $$ begin create role anon; exception when duplicate_object then null; end $$;
do $$ begin create role authenticated; exception when duplicate_object then null; end $$;
do $$ begin create role service_role; exception when duplicate_object then null; end $$;
create table public.qr_lots(id uuid primary key, item_name text, memo text);
create table public.hq_lots_v1400(id serial primary key, item_name text, source_lot_id uuid, memo text, status text, created_at timestamptz default now());
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
insert into public.qr_lots values
 ('10000000-0000-0000-0000-000000000001','南瓜',E'5玉\n[QR_PALLET_PRINT:%7B%22palletQtys%22%3A%5B5%5D%7D]'),
 ('10000000-0000-0000-0000-000000000002','南瓜',E'6玉\n[QR_PALLET_PRINT:%7B%7D]'),
 ('10000000-0000-0000-0000-000000000003','キャベツ',null),
 ('10000000-0000-0000-0000-000000000004','メークイン','LM'),
 ('10000000-0000-0000-0000-000000000005','人参',E'\n[QR_PALLET_PRINT:%7B%7D]');
insert into public.hq_lots_v1400(item_name,source_lot_id,memo) values
 ('南瓜','10000000-0000-0000-0000-000000000001',null),
 ('南瓜','10000000-0000-0000-0000-000000000002','到着後すぐ使う'),
 ('キャベツ','10000000-0000-0000-0000-000000000003',null),
 ('人参','10000000-0000-0000-0000-000000000005',null),
 ('長葱',null,'規格：2L');
"""



class C234SqlTests(unittest.TestCase):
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
                cls.port = '55534'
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
        cls.psql(SQL100)
        cls.psql(SQL100)  # 2回実行しても同じ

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

    def test_spec(self):
        rows = self.psql("select item_name||':'||coalesce(memo,'') from public.hq_lots_v1400 order by id", True).splitlines()
        # 石岡の規格が入る（印は除く）。メモがあれば後ろに足す。規格がないロット・直接入荷はそのまま。2回実行しても重ならない
        self.assertEqual(rows, ["南瓜:規格：5玉", "南瓜:到着後すぐ使う / 規格：6玉", "キャベツ:", "人参:", "長葱:規格：2L"])
        self.psql("insert into public.hq_lots_v1400(item_name,source_lot_id) values ('メークイン','10000000-0000-0000-0000-000000000004')")
        self.assertEqual(self.psql("select memo from public.hq_lots_v1400 order by id desc limit 1", True), "規格：LM")
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='100'", True), "100_本社の貼り紙に規格.sql")


if __name__ == '__main__':
    unittest.main()
