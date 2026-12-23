"""c245：本社で、まだ確定していない下処理で使う分は出庫できない（SQL 107）。"""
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
SQL107 = (ROOT / 'db/107_本社_下処理分を残して出庫.sql').read_text(encoding='utf-8')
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
create table public.profiles(id uuid primary key, display_name text, role text, active boolean default true, legacy_user_id text);
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','磯崎 貴広','hq_worker',true);
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create function public.hq_actor_v1400(r text[]) returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create function public.hq_setting_on_v1500(k text) returns boolean language sql as $$ select true $$;
create table public.hq_destinations_v1400(name text, active boolean);
insert into public.hq_destinations_v1400 values ('原料出し', true), ('下処理', true);
create table public.hq_lots_v1400(id uuid primary key, lot_no text, item_name text, unit text, current_qty numeric, status text, updated_at timestamptz);
create table public.hq_lot_movements_v1400(id uuid primary key default gen_random_uuid(), operation_id uuid, lot_id uuid, movement_type text, qty numeric, unit text, before_qty numeric, after_qty numeric,
  destination text, memo text, item_name text, lot_no text, user_id uuid, user_name text, occurred_at timestamptz default now());
create table public.hq_works_v1500(id uuid primary key, kind text, work_date date, started_at timestamptz, product_name text, raw_item_name text, confirm_status text, status text);
create table public.hq_work_materials_v1500(work_id uuid, lot_id uuid, qty numeric);
create function public.hq_c117_available_qty(p_lot_id uuid, p_work_id uuid default null) returns numeric language sql stable as $f$
  select l.current_qty - coalesce((select sum(coalesce(m.qty,0)) from public.hq_work_materials_v1500 m join public.hq_works_v1500 w on w.id=m.work_id
    where m.lot_id=l.id and (p_work_id is null or w.id<>p_work_id) and w.kind='下処理' and w.confirm_status='未確定' and w.status<>'取消'),0)
  from public.hq_lots_v1400 l where l.id=p_lot_id $f$;
insert into public.hq_lots_v1400 values ('10000000-0000-0000-0000-000000000001','H20261221-0450','白菜','kg',2279,'在庫あり',now());
insert into public.hq_works_v1500 values ('20000000-0000-0000-0000-000000000001','下処理','2026-12-22',now(),'半割芯取り','白菜','未確定','完了'),
                                         ('20000000-0000-0000-0000-000000000002','下処理','2026-12-23',now(),null,'白菜','未確定','完了');
insert into public.hq_work_materials_v1500 values ('20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001',1192),
                                                  ('20000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000001',1000);
"""

class C245SqlTests(unittest.TestCase):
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
                cls.port = '55545'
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
        cls.psql(SQL107)
        cls.psql(SQL107)  # 2回実行しても同じ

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

    def out(self, qty):
        return self.j(f"select public.hq_outbound_v1500(gen_random_uuid(), '10000000-0000-0000-0000-000000000001', {qty}, '原料出し')")

    def test_keeps_prep_reserved(self):
        r = self.j("select public.hq_lot_prep_reserved_v1200c245('10000000-0000-0000-0000-000000000001')")
        self.assertEqual((r['free_qty'], len(r['works'])), (87, 2))
        # 下処理の分（1192＋1000）を超えて出庫しようとすると止まる
        with self.assertRaises(AssertionError) as e:
            self.out(2279)
        self.assertIn('下処理で 2192kg（まだ確定していない日報）使う予定です。出庫できるのは 87kg までです。', str(e.exception))
        # 残りの分までなら出庫できる
        self.assertEqual(self.out(87)['after_qty'], 2192)
        # 下処理が確定（在庫から引かれた）したら、その分は予定から外れる
        self.psql("update public.hq_works_v1500 set confirm_status='確定' where id='20000000-0000-0000-0000-000000000001'; update public.hq_lots_v1400 set current_qty=1000")
        with self.assertRaises(AssertionError):
            self.out(1)
        self.psql("update public.hq_works_v1500 set status='取消' where id='20000000-0000-0000-0000-000000000002'")
        self.assertEqual(self.out(1000)['after_qty'], 0)
        # 旧版（hq_outbound_v1400）も同じ
        with self.assertRaises(AssertionError):
            self.j("select public.hq_outbound_v1400(gen_random_uuid(), '10000000-0000-0000-0000-000000000001', 1, '原料出し')")
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='107'", True), '107_本社_下処理分を残して出庫.sql')


if __name__ == '__main__':
    unittest.main()
