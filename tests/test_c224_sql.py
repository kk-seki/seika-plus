"""c224：伝票の手入力の行（SQL 096）。"""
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
SQL96 = (ROOT / 'db/096_伝票の手入力の行.sql').read_text(encoding='utf-8')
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
create schema if not exists auth;
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('app.uid', true), '')::uuid $$;
create table public.profiles(id uuid primary key, role text, display_name text, active boolean default true);
insert into public.profiles values ('00000000-0000-0000-0000-0000000000a1','admin','平田',true),('00000000-0000-0000-0000-0000000000a2','worker','青果',true),('00000000-0000-0000-0000-0000000000a3','buyer','仕入',true);
create function public.has_any_role(r text[]) returns boolean language sql stable as $$ select exists(select 1 from public.profiles where id=auth.uid() and active and role=any(r)) $$;
create table public.qr_lots(id uuid primary key, qr_key text, lot_no text, item_name text, received_date date, current_qty numeric, unit text, active boolean default true);
insert into public.qr_lots values ('10000000-0000-0000-0000-000000000001','QA','L-A','牛蒡','2026-08-01',3,'ケース',true),('10000000-0000-0000-0000-000000000002','QB','L-B','キャベツ','2026-11-01',1,'基',true);
create function public.seika_require_role_v1240(r text[]) returns void language plpgsql as $$ begin
  if not exists(select 1 from public.profiles where id=auth.uid() and active and role=any(r)) then raise exception 'この権限では使えません'; end if; end $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
"""

A, W, B = ('00000000-0000-0000-0000-0000000000a%d' % i for i in (1, 2, 3))
LA, LB = '10000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000002'


class C224SqlTests(unittest.TestCase):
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
                cls.port = '55524'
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
        cls.psql(SQL96)
        cls.psql(SQL96)  # 2回実行しても同じ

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

    def q(self, sql, uid):
        return self.psql(f"set app.uid='{uid}'; " + sql, True).splitlines()[-1]

    def save(self, uid, id_='null', dest='深谷', run='', fwd='false', item='生姜', qty='1'):
        return json.loads(self.q(f"select public.qr_slip_manual_save_v1199c224({id_}, '2026-12-09', '{dest}', '{run}', {fwd}, '{item}', '4kg', {qty}, 'cs', '高知', '2026-12-08', '')", uid))

    def test_rules(self):
        with self.assertRaises(AssertionError):
            self.save(B)                                   # 仕入担当は使えない
        got = self.save(W, fwd='true')
        self.assertTrue(got['ok']); self.assertTrue(got['line']['fwd']); self.assertEqual(got['line']['created_by_name'], '青果')
        lid = got['line']['id']
        self.assertFalse(self.save(W, item='')['ok'])
        self.assertFalse(self.save(W, qty='0')['ok'])
        self.assertFalse(self.save(W, dest='本社')['ok'])    # 本社・荻沼は便が必要
        hq = self.save(A, dest='本社', run='原料便', fwd='true')['line']
        self.assertFalse(hq['fwd'])                         # 本社には先送りの欄がない
        ed = self.save(W, id_=f"'{lid}'", item='トレビス', qty='5')['line']
        self.assertEqual((ed['item'], ed['qty']), ('トレビス', 5))
        self.assertTrue(json.loads(self.q(f"select public.qr_slip_manual_delete_v1199c224('{lid}')", W))['ok'])
        self.assertFalse(self.save(W, id_=f"'{lid}'")['ok'])   # 消した行は直せない
        self.assertEqual(self.psql("select count(*) from public.qr_slip_manual_lines_v1199c224 where deleted_at is null", True), '1')
        self.assertIn('OK', self.psql(SQL96, True))
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='096'", True), '096_伝票の手入力の行.sql')


if __name__ == '__main__':
    unittest.main()
