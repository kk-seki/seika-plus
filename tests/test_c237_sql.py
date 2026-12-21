"""c237：データ容量の自動節約（SQL 102）。"""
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
SQL102 = (ROOT / 'db/102_データ容量の自動節約.sql').read_text(encoding='utf-8')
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
create table public.profiles(id uuid primary key, display_name text, role text, active boolean default true);
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true),('c0000000-0000-0000-0000-000000000001','人見 和之','worker',true);
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create function public.current_app_role() returns text language sql as $$ select role from public.profiles where id = nullif(current_setting('test.me', true),'')::uuid $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create table public.seika_qr_operation_requests_v1156(operation_id uuid primary key default gen_random_uuid(), requested_at timestamptz);
create table public.qr_lots(id uuid primary key, current_qty numeric);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid(), lot_id uuid, item_name text, occurred_at timestamptz);
create table public.qr_returns_v1199c163(id uuid primary key default gen_random_uuid(), source_movement_id uuid references public.qr_lot_movements(id), return_movement_id uuid references public.qr_lot_movements(id));
create table public.qr_scan_logs(id uuid primary key default gen_random_uuid(), scanned_at timestamptz);
create table public.trimming_jobs(id uuid primary key default gen_random_uuid(), work_date date);
create table public.trimming_job_lots(id uuid primary key default gen_random_uuid(), trimming_job_id uuid references public.trimming_jobs(id) on delete cascade, lot_no text);
create table public.trimming_job_outputs(id uuid primary key default gen_random_uuid(), trimming_job_id uuid references public.trimming_jobs(id) on delete cascade, item_name text);
create table public.hq_lots_v1400(id uuid primary key, current_qty numeric);
create table public.hq_lot_movements_v1400(id uuid primary key default gen_random_uuid(), lot_id uuid, occurred_at timestamptz);
create table public.ship_plan_imports_v1199c140(id uuid primary key default gen_random_uuid(), delivery_date date);
create table public.ship_plan_lines_v1199c140(id bigserial primary key, import_id uuid references public.ship_plan_imports_v1199c140(id) on delete cascade, item text);
create table public.ship_actual_imports_v1199c142(id uuid primary key default gen_random_uuid(), delivery_date date);
create table public.ship_actual_lines_v1199c142(id bigserial primary key, import_id uuid references public.ship_actual_imports_v1199c142(id) on delete cascade, item text);
create table public.app_perf_logs_v1199c152(id bigserial primary key, at timestamptz);
insert into public.seika_qr_operation_requests_v1156(requested_at) values (now()-interval '120 days'),(now()-interval '100 days'),(now()-interval '10 days');
insert into public.qr_lots values ('10000000-0000-0000-0000-000000000001',0),('10000000-0000-0000-0000-000000000002',5);
insert into public.qr_lot_movements(id,lot_id,item_name,occurred_at) values
 ('20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','白菜',now()-interval '15 months'),
 ('20000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000001','白菜',now()-interval '15 months'),
 ('20000000-0000-0000-0000-000000000003','10000000-0000-0000-0000-000000000002','南瓜',now()-interval '15 months'),   -- 在庫が残っているロット
 ('20000000-0000-0000-0000-000000000004','10000000-0000-0000-0000-000000000001','白菜',now()-interval '15 months'),   -- 返品から参照
 ('20000000-0000-0000-0000-000000000005','10000000-0000-0000-0000-000000000001','白菜',now()-interval '2 months');    -- 1年以内
insert into public.qr_returns_v1199c163(source_movement_id) values ('20000000-0000-0000-0000-000000000004');
insert into public.qr_scan_logs(scanned_at) values (now()-interval '14 months'),(now()-interval '1 month');
insert into public.trimming_jobs(id,work_date) values ('30000000-0000-0000-0000-000000000001',current_date-430),('30000000-0000-0000-0000-000000000002',current_date-5);
insert into public.trimming_job_lots(trimming_job_id,lot_no) values ('30000000-0000-0000-0000-000000000001','L1');
insert into public.trimming_job_outputs(trimming_job_id,item_name) values ('30000000-0000-0000-0000-000000000001','キャベツ 10kg');
insert into public.hq_lots_v1400 values ('40000000-0000-0000-0000-000000000001',0);
insert into public.hq_lot_movements_v1400(lot_id,occurred_at) values ('40000000-0000-0000-0000-000000000001',now()-interval '13 months 10 days');
insert into public.ship_plan_imports_v1199c140(id,delivery_date) values ('50000000-0000-0000-0000-000000000001',current_date-420);
insert into public.ship_plan_lines_v1199c140(import_id,item) values ('50000000-0000-0000-0000-000000000001','人参'),('50000000-0000-0000-0000-000000000001','白菜');
insert into public.app_perf_logs_v1199c152(at) values (now()-interval '10 days'),(now());
-- QRの書き込みの見張り（本物と同じ名前。SQL 102 で入れ直される）
create function public.guard_seika_qr_write_v187() returns trigger language plpgsql as $$ begin raise exception 'AUTH_REQUIRED'; end $$;
create trigger g before insert or update or delete on public.qr_lot_movements for each row execute function public.guard_seika_qr_write_v187();
create trigger g before insert or update or delete on public.qr_scan_logs for each row execute function public.guard_seika_qr_write_v187();
"""





class C237SqlTests(unittest.TestCase):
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
                cls.port = '55537'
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
        cls.psql(SQL102)
        cls.psql(SQL102)  # 2回実行しても同じ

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

    def run_hk(self, me='c0000000-0000-0000-0000-000000000001', force='false', limit='500'):
        out = self.psql(f"set test.me='{me}'; select public.seika_housekeeping_v1200c237({force}, {limit})", True)
        return json.loads(out.splitlines()[-1])

    def count(self, sql):
        return int(self.psql(f"select count(*) from {sql}", True))

    def test_housekeeping(self):
        r = self.run_hk()
        self.assertTrue(r['ok'], r); res = r['result']
        self.assertEqual(res['操作の控えを消した'], 2)
        self.assertEqual(res['QRロットの動き'], 2)        # 在庫が残っているロット・返品から参照・1年以内は残る
        self.assertEqual(self.psql("select string_agg(id::text,',' order by id) from public.qr_lot_movements", True),
                         "20000000-0000-0000-0000-000000000003,20000000-0000-0000-0000-000000000004,20000000-0000-0000-0000-000000000005")
        self.assertEqual((res['QRの読み取りの記録'], res['日報'], res['本社ロットの動き'], res['出荷予定・確定の取り込み']), (1, 1, 1, 1))
        self.assertEqual(self.count("public.trimming_job_lots"), 0)    # 日報の明細も一緒に移る
        self.assertEqual(self.count("public.ship_plan_lines_v1199c140"), 0)
        # 圧縮保管に入っていて、明細ごと取り出せる
        self.assertEqual(self.psql("select string_agg(source||':'||row_count, ',' order by source) from public.seika_archive_v1200c237", True),
                         "hq_lot_movements:1,qr_lot_movements:2,qr_scan_logs:1,ship_plan:1,trimming_jobs:1")
        got = json.loads(self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; select public.seika_archive_get_v1200c237('trimming_jobs', current_date-430)", True).splitlines()[-1])
        self.assertEqual(got['rows'][0]['lots'][0]['lot_no'], 'L1'); self.assertEqual(got['rows'][0]['outputs'][0]['item_name'], 'キャベツ 10kg')
        plan = json.loads(self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; select public.seika_archive_get_v1200c237('ship_plan', current_date-420)", True).splitlines()[-1])
        self.assertEqual(sorted(x['item'] for x in plan['rows'][0]['lines']), ['人参', '白菜'])
        # 1日1回だけ
        self.assertEqual(self.run_hk()['skipped'], 'today')
        # 青果社員は保管した記録を見られない
        with self.assertRaises(AssertionError):
            self.psql("set test.me='c0000000-0000-0000-0000-000000000001'; select public.seika_archive_list_v1200c237()")
        # 見張りは、自動の整理の外では今までどおり削除を止める
        with self.assertRaises(AssertionError):
            self.psql("delete from public.qr_lot_movements")
        # 85%を超えたら動作記録を7日分に（上限を小さくして試す）
        r = self.run_hk(force='true', limit='1')
        self.assertEqual(r['result']['動作記録を7日分にした'], 1)
        self.assertEqual(self.count("public.app_perf_logs_v1199c152"), 1)
        cap = json.loads(self.psql("set test.me='c0000000-0000-0000-0000-000000000001'; select public.seika_capacity_v1200c237()", True).splitlines()[-1])
        self.assertTrue(cap['bytes'] > 0 and cap['archive_rows'] == 6, cap)
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='102'", True), "102_データ容量の自動節約.sql")


if __name__ == '__main__':
    unittest.main()
