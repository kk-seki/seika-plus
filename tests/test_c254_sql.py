"""c254：圧縮保管は3年・容量が多いときは一番古い月から・管理者が月ごとに消す（SQL 110）。"""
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
SQL110 = (ROOT / 'db/110_圧縮保管は3年.sql').read_text(encoding='utf-8')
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
create table public.seika_archive_v1200c237(source text not null, month date not null, row_count integer, rows jsonb, last_archived_at timestamptz default now(), primary key(source, month));
insert into public.profiles values ('a0000000-0000-0000-0000-000000000002','青果','worker',true);
create function public.seika_archive_put_v1200c237(k text, m date, rows jsonb) returns void language sql as $$ insert into public.archived values (k, m, jsonb_array_length(rows)) $$;
"""

class C254SqlTests(unittest.TestCase):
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
                cls.port = '55560'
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
        cls.psql(SQL110)
        cls.psql(SQL110)  # 2回実行しても同じ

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

    def fill(self):
        self.psql("""delete from public.seika_archive_v1200c237;
          insert into public.seika_archive_v1200c237(source, month, row_count, rows) values
           ('ship_plan', (date_trunc('month', now()) - interval '37 months')::date, 1, '[{}]'),
           ('qr_scan_logs', (date_trunc('month', now()) - interval '37 months')::date, 1, '[{}]'),
           ('ship_plan', (date_trunc('month', now()) - interval '35 months')::date, 1, '[{}]'),
           ('qr_scan_logs', (date_trunc('month', now()) - interval '35 months')::date, 1, '[{}]'),
           ('ship_plan', (date_trunc('month', now()) - interval '20 months')::date, 1, '[{}]');
          update public.seika_housekeeping_state_v1200c237 set last_run_at=null""")

    def months(self):
        return self.psql("select string_agg(source || ':' || ((date_part('year', age(date_trunc('month', now()), month))*12 + date_part('month', age(date_trunc('month', now()), month)))::int)::text, ',' order by month, source) from public.seika_archive_v1200c237", True)

    def test_three_years(self):
        self.fill()
        r = self.j("select public.seika_housekeeping_v1200c237(true)")
        self.assertTrue(r['ok'])
        self.assertEqual(self.months(), 'qr_scan_logs:35,ship_plan:35,ship_plan:20')
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='110'", True), '110_圧縮保管は3年.sql')

    def test_oldest_month_when_over_70(self):
        self.fill()
        r = self.j("select public.seika_housekeeping_v1200c237(true, 1)")  # 上限1MB → 70%超え
        self.assertTrue(r['ok'])
        self.assertEqual(self.months(), 'ship_plan:20')

    def test_admin_delete(self):
        self.fill()
        m = "(date_trunc('month', now()) - interval '35 months')::date"
        with self.assertRaises(AssertionError):
            self.j(f"select public.seika_archive_delete_v1200c254('ship_plan', {m})", 'a0000000-0000-0000-0000-000000000002')
        r = self.j(f"select public.seika_archive_delete_v1200c254('ship_plan', {m})")
        self.assertEqual(r['deleted'], 1)
        r = self.j(f"select public.seika_archive_delete_v1200c254('', ({m} + 3)::date)")
        self.assertEqual(r['deleted'], 1)
        self.assertEqual(self.months(), 'qr_scan_logs:37,ship_plan:37,ship_plan:20')


if __name__ == '__main__':
    unittest.main()
