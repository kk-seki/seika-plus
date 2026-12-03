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
SQL85 = (ROOT / 'db/085_原料共有MTGの資料を取り込む.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c188')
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
create schema if not exists auth;
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('app.uid', true), '')::uuid $$;
create table public.profiles(id uuid primary key, role text, display_name text, active boolean default true);
insert into public.profiles values ('00000000-0000-0000-0000-0000000000b1','buyer','吉田',true),('00000000-0000-0000-0000-0000000000b2','worker','青果',true),('00000000-0000-0000-0000-0000000000b3','hq_worker','本社',true);
create function public.seika_require_role_v1240(r text[]) returns void language plpgsql as $$ begin
  if not exists(select 1 from public.profiles where id=auth.uid() and active and role=any(r)) then raise exception 'この権限では使えません'; end if; end $$;
"""


class C188SqlTests(unittest.TestCase):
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
                cls.port = '55488'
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
        cls.psql(SQL85)
        cls.psql(SQL85)  # 2回実行しても同じ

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

    def q(self, sql, uid):
        return self.psql(f"set app.uid='{uid}'; " + sql, True).splitlines()[-1]

    def test_replace_and_list(self):
        B, W, H = ('00000000-0000-0000-0000-0000000000b%d' % i for i in (1, 2, 3))
        rows = json.dumps([{"buyer": "坂本", "name": "小葱", "spec": "契約", "price": "890", "topic": "使用量増"}, {"buyer": "吉田", "name": "レタス", "price": "1580", "topic": ""}, {"name": " "}], ensure_ascii=False)
        r = json.loads(self.q(f"select public.replace_market_mtg_v1199c188('2026-12-02','11/30～12/6','a.xlsx',$j${rows}$j$::jsonb)", B))
        self.assertEqual(r['count'], 2)
        # 同じ日はやり直すと入れ替わる
        rows2 = json.dumps([{"buyer": "坂本", "name": "小葱", "price": "900", "topic": "訂正"}], ensure_ascii=False)
        self.q(f"select public.replace_market_mtg_v1199c188('2026-12-02','11/30～12/6','b.xlsx',$j${rows2}$j$::jsonb)", B)
        self.q(f"select public.replace_market_mtg_v1199c188('2026-11-25','11/23～11/29','c.xlsx',$j${rows}$j$::jsonb)", B)
        got = json.loads(self.q("select public.list_market_mtg_v1199c188(8)", W))
        self.assertEqual([(g['mtg_date'], g['src_name'], g['price']) for g in got], [('2026-12-02', '小葱', '900'), ('2026-11-25', '小葱', '890'), ('2026-11-25', 'レタス', '1580')])
        self.assertEqual(got[0]['imported_by_name'], '吉田')
        self.assertEqual(len(json.loads(self.q("select public.list_market_mtg_v1199c188(1)", W))), 1)
        # 青果社員は取り込めない・本社は見られない
        with self.assertRaises(Exception):
            self.q(f"select public.replace_market_mtg_v1199c188('2026-12-09','x','d',$j${rows}$j$::jsonb)", W)
        with self.assertRaises(Exception):
            self.q("select public.list_market_mtg_v1199c188(8)", H)
        self.assertIn('OK', self.psql(SQL85, True))


if __name__ == '__main__':
    unittest.main()
