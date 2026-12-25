"""c248：数量の変わらない「ロット情報訂正」をしたあとでも、誤登録ロットを削除できる（SQL 108）。"""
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
SQL108 = (ROOT / 'db/108_訂正したロットも誤登録削除できる.sql').read_text(encoding='utf-8')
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
create schema if not exists extensions;
create function extensions.gen_random_uuid() returns uuid language sql as $$ select gen_random_uuid() $$;
create table public.profiles(id uuid primary key, display_name text, role text, active boolean default true, legacy_user_id text);
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true,'hirata');
create function public.trimming_require_role(r text[]) returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create table public.qr_lots(id uuid primary key default gen_random_uuid(), qr_key text, received_qty numeric, current_qty numeric, container_type text, current_weight numeric, total_weight numeric, active boolean default true, updated_at timestamptz);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid(), qr_key text, movement_type text, qty numeric);
create table public.trimming_job_lots(id uuid primary key default gen_random_uuid(), qr_key text);
create table public.app_state(id text, data jsonb);
create table public.qr_quality_evaluations(id uuid primary key default gen_random_uuid(), qr_key text, active boolean, invalidated_at timestamptz, invalidated_by uuid, invalidated_by_name text, invalidation_reason text, invalidated_by_lot_delete boolean);
create table public.qr_quality_photos(id uuid primary key default gen_random_uuid(), evaluation_id uuid, active boolean, invalidated_at timestamptz, invalidated_by uuid, invalidated_by_name text, invalidation_reason text, invalidated_by_lot_delete boolean);
create table public.qr_lot_delete_audit_events_v1119(deletion_operation_id uuid, qr_key text, lot_id text, event_type text, entity_id text, before_data jsonb, reason text, performed_by uuid, performed_by_name text);
insert into public.qr_lots(qr_key,received_qty,current_qty,container_type) values ('A',14,14,'ダンボール'),('B',14,14,'ダンボール'),('C',14,14,'ダンボール');
insert into public.qr_lot_movements(qr_key,movement_type,qty) values ('A','入庫',14),('A','ロット情報訂正',0),('A','ロット情報訂正',0),
  ('B','入庫',14),('B','ロット情報訂正',2),('C','入庫',14),('C','ロット情報訂正',0),('C','出庫',0);
"""

class C248SqlTests(unittest.TestCase):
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
                cls.port = '55548'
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
        cls.psql(SQL108)
        cls.psql(SQL108)  # 2回実行しても同じ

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

    def j(self, sql, me='a0000000-0000-0000-0000-000000000001'):
        return json.loads(self.psql(f"set test.me='{me}'; " + sql, True).splitlines()[-1])

    def test_delete_after_correction(self):
        r = self.j("select public.soft_delete_mistaken_qr_lot_v1119('A','品名の入力間違い')")
        self.assertTrue(r['deleted'])
        self.assertEqual(self.psql("select active from public.qr_lots where qr_key='A'", True), 'f')
        # 数量が変わる訂正・出庫があるロットは、これまでどおり消せない
        for k in ('B', 'C'):
            r = self.j(f"select public.soft_delete_mistaken_qr_lot_v1119('{k}','x')")
            self.assertFalse(r['deleted'], k)
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='108'", True), '108_訂正したロットも誤登録削除できる.sql')


if __name__ == '__main__':
    unittest.main()
