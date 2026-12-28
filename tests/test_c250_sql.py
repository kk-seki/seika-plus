"""c250：データ容量の対策（動作記録・アプリ全体の控え・出荷予定の保管期間、容量が多いときの段階的な節約）（SQL 109）。"""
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
SQL109 = (ROOT / 'db/109_容量の対策_休みの間も.sql').read_text(encoding='utf-8')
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
create function auth.uid() returns uuid language sql as $$ select nullif(current_setting('test.me', true),'')::uuid $$;
create table public.profiles(id uuid primary key, display_name text, role text, active boolean default true, legacy_user_id text);
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true);
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create table public.app_perf_logs_v1199c152(id bigserial primary key, at timestamptz, received_at timestamptz default now(), user_id uuid, role text, device text, app_version text, kind text, name text, ms numeric, bytes bigint, screen text, extra jsonb);
create table public.app_state_backup_blobs_v1167(content_hash text primary key, snapshot_data jsonb, data_bytes bigint, first_seen_at timestamptz, first_state_id text, first_state_version text);
create table public.app_state_backup_slots_v1167(slot_id bigserial, state_id text, slot_kind text, slot_key text, content_hash text, state_version text, snapshot_updated_at timestamptz, captured_at timestamptz, captured_by uuid, operation_id uuid, note text);
create table public.seika_housekeeping_state_v1200c237(id integer primary key, last_run_at timestamptz, last_result jsonb);
insert into public.seika_housekeeping_state_v1200c237 values (1, null, null);
create table public.seika_qr_operation_requests_v1156(operation_id uuid, requested_at timestamptz);
create table public.qr_lots(id uuid primary key, current_qty numeric);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid(), lot_id uuid, occurred_at timestamptz);
create table public.qr_returns_v1199c163(source_movement_id uuid, return_movement_id uuid);
create table public.qr_scan_logs(id uuid primary key default gen_random_uuid(), scanned_at timestamptz);
create table public.trimming_jobs(id uuid primary key default gen_random_uuid(), work_date date);
create table public.trimming_job_lots(trimming_job_id uuid);
create table public.trimming_job_outputs(trimming_job_id uuid);
create table public.hq_lots_v1400(id uuid primary key, current_qty numeric);
create table public.hq_lot_movements_v1400(id uuid primary key default gen_random_uuid(), lot_id uuid, occurred_at timestamptz);
create table public.ship_plan_imports_v1199c140(id uuid primary key default gen_random_uuid(), delivery_date date);
create table public.ship_plan_lines_v1199c140(id bigserial, import_id uuid references public.ship_plan_imports_v1199c140(id) on delete cascade);
create table public.ship_actual_imports_v1199c142(id uuid primary key default gen_random_uuid(), delivery_date date);
create table public.ship_actual_lines_v1199c142(id bigserial, import_id uuid references public.ship_actual_imports_v1199c142(id) on delete cascade);
create table public.archived(kind text, month date, n int);
create function public.seika_archive_put_v1200c237(k text, m date, rows jsonb) returns void language sql as $$ insert into public.archived values (k, m, jsonb_array_length(rows)) $$;
"""

class C250SqlTests(unittest.TestCase):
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
                cls.port = '55550'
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
        cls.psql(SQL109)
        cls.psql(SQL109)  # 2回実行しても同じ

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

    def test_retention(self):
        self.psql("""delete from public.app_perf_logs_v1199c152;
          insert into public.app_perf_logs_v1199c152(at,kind,name) values (now()-interval '4 days','net','a'),(now()-interval '2 days','net','b'),
            (now()-interval '15 days','long','c'),(now()-interval '10 days','long','d'),(now()-interval '20 days','screen','e'),(now()-interval '31 days','screen','f')""")
        self.assertEqual(self.j("select public.log_app_perf_v1199c152('[{\"kind\":\"screen\",\"name\":\"home\"}]'::jsonb)", 'a0000000-0000-0000-0000-000000000001'), 1)
        self.assertEqual(self.psql("select string_agg(name, ',' order by name) from public.app_perf_logs_v1199c152", True), 'b,d,e,home')

    def test_backup_slots(self):
        self.psql("""delete from public.app_state_backup_slots_v1167; delete from public.app_state_backup_blobs_v1167;
          insert into public.app_state_backup_blobs_v1167(content_hash) values ('d8'),('d6'),('w30'),('w20'),('m');
          insert into public.app_state_backup_slots_v1167(slot_kind,content_hash,captured_at) values ('daily','d8',now()-interval '8 days'),('daily','d6',now()-interval '6 days'),
            ('weekly','w30',now()-interval '30 days'),('weekly','w20',now()-interval '20 days'),('monthly','m',now()-interval '300 days')""")
        self.psql("select public.seika_prune_app_state_backups_v1199c76()")
        self.assertEqual(self.psql("select string_agg(content_hash, ',' order by content_hash) from public.app_state_backup_blobs_v1167", True), 'd6,m,w20')

    def test_ship_plan_six_months(self):
        self.psql("""delete from public.archived; insert into public.ship_plan_imports_v1199c140(delivery_date) values
          ((date_trunc('month', now()) - interval '7 months')::date), ((date_trunc('month', now()) - interval '4 months')::date);
          update public.seika_housekeeping_state_v1200c237 set last_run_at=null""")
        r = self.j("select public.seika_housekeeping_v1200c237(true)", 'a0000000-0000-0000-0000-000000000001')
        self.assertTrue(r['ok'])
        self.assertEqual(self.psql("select count(*) from public.ship_plan_imports_v1199c140", True), '1')
        self.assertEqual(self.psql("select kind from public.archived", True), 'ship_plan')
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='109'", True), '109_容量の対策_休みの間も.sql')


if __name__ == '__main__':
    unittest.main()
