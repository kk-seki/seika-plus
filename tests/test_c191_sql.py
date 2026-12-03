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
SQL86 = (ROOT / 'db/086_SQLの実行記録.sql').read_text(encoding='utf-8')
SQL87 = (ROOT / 'db/087_SQLの通知は平田だけ.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c191')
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
create table public.usage_viewers(id uuid primary key);
create function public.can_view_usage_v1199c168() returns boolean language sql stable as $$ select exists(select 1 from public.usage_viewers where id=auth.uid()) $$;
create function public.seika_require_role_v1240(r text[]) returns void language plpgsql as $$ begin
  if not exists(select 1 from public.profiles where id=auth.uid() and active and role=any(r)) then raise exception 'この権限では使えません'; end if; end $$;
"""


class C191SqlTests(unittest.TestCase):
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
                cls.port = '55491'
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
        cls.psql(SQL86)
        cls.psql(SQL86)  # 2回実行しても同じ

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

    def test_records(self):
        B, W = ('00000000-0000-0000-0000-0000000000b%d' % i for i in (1, 2))
        self.psql("update public.profiles set role='admin' where display_name='吉田'")
        got = json.loads(self.q("select public.seika_sql_applied_list()", B))
        self.assertEqual([g['no'] for g in got], [f"{i:03d}" for i in range(1, 87)])
        self.assertEqual(got[85]['file_name'], '086_SQLの実行記録.sql')
        with self.assertRaises(Exception):
            self.q("select public.seika_sql_applied_list()", W)
        self.psql("select public.seika_mark_sql_applied('087','087_テスト.sql')")
        self.psql("select public.seika_mark_sql_applied('087','087_テスト.sql')")
        self.assertEqual(self.psql("select count(*) from public.seika_sql_applied where no='087'", True), '1')
        with self.assertRaises(Exception):
            self.psql("select public.seika_mark_sql_applied('87','x')")
        self.assertIn('OK', self.psql(SQL86, True))
        # 087：平田（利用状況を見られる人）だけに一覧を返す
        self.psql(SQL87); self.psql(SQL87)
        self.psql("update public.profiles set role='admin' where display_name='青果'")
        self.assertEqual(json.loads(self.q("select public.seika_sql_applied_list()", W)), {'ok': False, 'hidden': True})
        self.psql("insert into public.usage_viewers values ('%s')" % B)
        got = json.loads(self.q("select public.seika_sql_applied_list()", B))
        self.assertEqual(got[-1]['no'], '087')
        self.assertIn('OK', self.psql(SQL87, True))

if __name__ == '__main__':
    unittest.main()
