"""c238：容器の種類（SQL 103）。"""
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
SQL103 = (ROOT / 'db/103_容器の種類.sql').read_text(encoding='utf-8')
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
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true),('b0000000-0000-0000-0000-000000000001','吉田 智彦','buyer',true);
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create function public.seika_require_role_v1240(r text[]) returns void language sql as $$ select $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create table public.qr_lots(id uuid primary key default gen_random_uuid(), lot_no text, qr_key text, item_id text, item_name text, origin text, supplier text,
  received_date date, received_qty numeric, current_qty numeric, unit text, storage_location text, status text, user_id text, user_name text, memo text,
  active boolean, container_type text, lot_manage_type text, quantity_label text, pack_weight text, total_weight numeric, current_weight numeric,
  weight_status text, purchase_staff text, cooperative_name text);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid(), occurred_at timestamptz, movement_type text, lot_id uuid, lot_no text, qr_key text,
  item_id text, item_name text, origin text, supplier text, cooperative_name text, qty numeric, unit text, storage_location text, user_id text, user_name text,
  memo text, container_type text, lot_manage_type text, weight numeric, before_quantity numeric, after_quantity numeric, before_weight numeric, after_weight numeric,
  weight_status text, reason text, operation_id uuid, device_meta jsonb, operation_meta jsonb, destination text, cancelled_at timestamptz, reversed_operation_id uuid);
insert into public.qr_lots(id,qr_key,lot_no,item_name,received_date,received_qty,current_qty,unit,active,container_type,supplier) values
 ('10000000-0000-0000-0000-000000000001','OLD1','L-OLD1','トヨシロ','2026-11-20',3,2,'基',true,'鉄コンテナ','藤田農園'),
 ('10000000-0000-0000-0000-000000000002','OLD2','L-OLD2','人参','2026-12-01',10,10,'ケース',true,'ダンボール','X');
"""






class C238SqlTests(unittest.TestCase):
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
                cls.port = '55538'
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
        cls.psql(SQL103)
        cls.psql(SQL103)  # 2回実行しても同じ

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

    def j(self, sql):
        return json.loads(self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; " + sql, True).splitlines()[-1])

    def test_container_kind(self):
        lot = '{"qr_key":"NEW1","lot_no":"L-NEW1","item_name":"キャベツ","received_qty":"4","unit":"基","container_type":"網コンテナ","container_kind":"青紫せき","user_id":"u","user_name":"人見 和之","received_date":"2026-12-21"}'
        r = self.j(f"select public.create_qr_lot_v185('{lot}'::jsonb, gen_random_uuid())")
        self.assertEqual((r['lot']['container_kind'], r['lot']['container_kind_set_by']), ('青紫せき', '人見 和之'))
        # 出庫を2件（本社へ3基・藤田農園へ1基）
        self.psql("insert into public.qr_lot_movements(occurred_at,movement_type,lot_id,qty,destination) select now(),'出庫',id,3,'本社' from public.qr_lots where qr_key='NEW1'")
        self.psql("insert into public.qr_lot_movements(occurred_at,movement_type,lot_id,qty,destination) select now(),'出庫',id,1,'藤田農園' from public.qr_lots where qr_key='NEW1'")
        self.psql("insert into public.qr_lot_movements(occurred_at,movement_type,lot_id,qty,destination,cancelled_at) select now(),'出庫',id,9,'本社',now() from public.qr_lots where qr_key='NEW1'")
        d = self.j("select public.list_container_stock_v1200c238(null, null)")
        stock = {(s['container_type'], s['kind']): s['qty'] for s in d['stock']}
        self.assertEqual(stock, {('網コンテナ', '青紫せき'): 4, ('鉄コンテナ', '未設定'): 2})   # ダンボールは数えない
        out = {(o['kind'], o['destination']): o['qty'] for o in d['out']}
        self.assertEqual(out, {('青紫せき', '本社'): 3, ('青紫せき', '藤田農園'): 1})        # 取り消しは数えない
        self.assertEqual([u['qr_key'] for u in d['unset']], ['OLD1'])
        # あとから入れる
        r = self.j("select public.set_qr_container_kind_v1200c238('OLD1','ニチノウ')")
        self.assertEqual(r['container_kind'], 'ニチノウ')
        self.assertEqual(self.j("select public.list_container_stock_v1200c238(null, null)")['unset'], [])
        with self.assertRaises(AssertionError):    # ダンボールには入れられない
            self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; select public.set_qr_container_kind_v1200c238('OLD2','せき')")
        with self.assertRaises(AssertionError):    # 仕入れ担当は直せない
            self.psql("set test.me='b0000000-0000-0000-0000-000000000001'; select public.set_qr_container_kind_v1200c238('OLD1','せき')")
        # 容器の種類がない入庫（ダンボールなど）は今までどおり
        lot2 = '{"qr_key":"NEW2","lot_no":"L-NEW2","item_name":"人参","received_qty":"5","unit":"ケース","container_type":"ダンボール","user_id":"u","user_name":"人見 和之"}'
        self.assertIsNone(self.j(f"select public.create_qr_lot_v185('{lot2}'::jsonb, gen_random_uuid())")['lot']['container_kind'])
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='103'", True), "103_容器の種類.sql")


if __name__ == '__main__':
    unittest.main()
