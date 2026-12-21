"""c236：廃棄報告書（SQL 101）。"""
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
SQL101 = (ROOT / 'db/101_廃棄報告書.sql').read_text(encoding='utf-8')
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
create table public.qr_lots(id uuid primary key, qr_key text, item_name text, received_date date, supplier text, origin text, cooperative_name text, purchase_staff text, purchase_staff_profile_id uuid);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid(), lot_id uuid, lot_no text, item_name text, movement_type text, qty numeric, unit text, weight numeric,
  reason text, memo text, waste_amount_yen numeric, user_name text, occurred_at timestamptz, cancelled_at timestamptz, reversed_operation_id uuid, operation_id uuid default gen_random_uuid());
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create function public.seika_qr_operation_cancelled_v1162(p text) returns boolean language sql as $$ select false $$;
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create table public.trim_rows(r jsonb);
create table public.hq_item_buyer_v1200c229(item_name text primary key, legacy_user_id text);
create function public.list_trimming_waste_v1640(p_from date, p_to date) returns jsonb language sql as $$ select jsonb_build_object('ok',true,'rows',coalesce(jsonb_agg(r),'[]'::jsonb)) from public.trim_rows where (r->>'date')::date between p_from and p_to $$;
insert into public.profiles values
 ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true,'hirata'),
 ('b0000000-0000-0000-0000-000000000001','吉田 智彦','buyer',true,'yoshida'),
 ('b0000000-0000-0000-0000-000000000002','関 宏世','buyer',true,'seki_hiroshi'),
 ('c0000000-0000-0000-0000-000000000001','人見 和之','worker',true,'hitomi');
insert into public.qr_lots values
 ('10000000-0000-0000-0000-000000000001','Q1','サニーレタス','2026-12-11','永野青果','長崎県産',null,'吉田 智彦','b0000000-0000-0000-0000-000000000001'),
 ('10000000-0000-0000-0000-000000000002','Q2','サニーレタス','2026-11-26','カルゲン会さしま','茨城県産',null,'吉田 智彦','b0000000-0000-0000-0000-000000000001'),
 ('10000000-0000-0000-0000-000000000003','Q3','トヨシロ','2026-11-20','藤田農園','北海道産',null,'関 宏世','b0000000-0000-0000-0000-000000000002'),
 ('10000000-0000-0000-0000-000000000004','Q4','白菜','2026-12-03','X','茨城県産',null,'吉田 智彦','b0000000-0000-0000-0000-000000000001');
insert into public.qr_lot_movements(lot_id,lot_no,item_name,movement_type,qty,unit,waste_amount_yen,occurred_at) values
 -- 同じ日・同じ品目の2件で 20,000＋15,000＝35,000 → 報告書が必要
 ('10000000-0000-0000-0000-000000000001','L1','サニーレタス','廃棄',40,'ケース',20000,'2026-12-18 05:00+00'),
 ('10000000-0000-0000-0000-000000000002','L2','サニーレタス','廃棄',26,'ケース',15000,'2026-12-18 06:00+00'),
 -- 別の日は別に数える（25,000 だけ → いらない）
 ('10000000-0000-0000-0000-000000000002','L2','サニーレタス','廃棄',20,'ケース',25000,'2026-12-09 05:00+00'),
 -- 取り消した廃棄は数えない
 ('10000000-0000-0000-0000-000000000001','L1','サニーレタス','廃棄',99,'ケース',99000,'2026-12-10 05:00+00'),
 -- 出庫は数えない
 ('10000000-0000-0000-0000-000000000001','L1','サニーレタス','出庫',99,'ケース',99000,'2026-12-11 05:00+00'),
 -- 金額未計算（管理者に知らせる）
 ('10000000-0000-0000-0000-000000000004','L4','白菜','廃棄',3,'ケース',null,'2026-12-17 05:00+00');
update public.qr_lot_movements set cancelled_at=now() where occurred_at='2026-12-10 05:00+00';
-- トリミング廃棄：QRの廃棄と同じ日・同じ品目なら合わせて数える（じゃがいも類は担当を決めない）
insert into public.trim_rows values
 ('{"date":"2026-12-16","item_name":"トヨシロ","lot_no":"L3","qr_key":"Q3","weight":60,"waste_amount_yen":18000,"source_id":"t1"}'),
 ('{"date":"2026-12-16","item_name":"トヨシロ","lot_no":"L3","qr_key":"Q3","weight":50,"waste_amount_yen":15000,"source_id":"t2"}');
insert into public.qr_lot_movements(lot_id,lot_no,item_name,movement_type,qty,unit,waste_amount_yen,occurred_at) values
 ('10000000-0000-0000-0000-000000000003','L3','トヨシロ','廃棄',1,'袋',1000,'2026-12-16 02:00+00');
"""




class C236SqlTests(unittest.TestCase):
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
                cls.port = '55536'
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
        cls.psql(SQL101)
        cls.psql(SQL101)  # 2回実行しても同じ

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

    def groups(self, me):
        out = self.psql(f"set test.me='{me}'; select public.list_waste_reports_v1200c236('2026-12-01','2026-12-19')", True)
        return {(g['date'], g['item']): g for g in json.loads(out.splitlines()[-1])['groups']}

    def test_groups(self):
        g = self.groups('b0000000-0000-0000-0000-000000000001')   # 吉田さん
        self.assertEqual(sorted(g), [('2026-12-16', 'トヨシロ'), ('2026-12-17', '白菜'), ('2026-12-18', 'サニーレタス')])
        s = g[('2026-12-18', 'サニーレタス')]
        self.assertEqual((s['total_yen'], s['over'], s['mine'], s['staffs'], len(s['rows'])), (35000, True, True, ['吉田 智彦'], 2))
        t = g[('2026-12-16', 'トヨシロ')]   # QR 1,000 ＋ トリミング 33,000
        self.assertEqual((t['total_yen'], t['over'], t['mine'], t['no_staff'], t['staffs']), (34000, True, False, True, []))
        self.assertEqual({r['source'] for r in t['rows']}, {'qr', 'trim'})
        h = g[('2026-12-17', '白菜')]
        self.assertEqual((h['over'], h['unpriced']), (False, 1))
        # じゃがいも類は関さんの担当にしない
        self.assertFalse(self.groups('b0000000-0000-0000-0000-000000000002')[('2026-12-16', 'トヨシロ')]['mine'])

    def test_submit(self):
        self.psql("set test.me='b0000000-0000-0000-0000-000000000001'; select public.set_waste_report_v1200c236('2026-12-18','サニーレタス',true)")
        s = self.groups('a0000000-0000-0000-0000-000000000001')[('2026-12-18', 'サニーレタス')]
        self.assertEqual(s['submitted_by'], '吉田 智彦'); self.assertTrue(s['submitted_at'])
        self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; select public.set_waste_report_v1200c236('2026-12-18','サニーレタス',false)")
        self.assertIsNone(self.groups('a0000000-0000-0000-0000-000000000001')[('2026-12-18', 'サニーレタス')]['submitted_at'])
        with self.assertRaises(Exception):   # 青果社員は記録できない
            self.psql("set test.me='c0000000-0000-0000-0000-000000000001'; select public.set_waste_report_v1200c236('2026-12-18','サニーレタス',true)")
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='101'", True), "101_廃棄報告書.sql")

    def test_hq_buyer_skips_potato(self):
        # 本社直接入荷の担当者：じゃがいも類は石岡の入荷から決めない。ほかの品目は今までどおり
        self.psql("update public.qr_lots set received_date=current_date")
        self.assertEqual(self.psql("select count(*) from public.hq_buyer_for_item_v1200c229('トヨシロ')", True), "0")
        self.assertEqual(self.psql("select purchase_staff from public.hq_buyer_for_item_v1200c229('白菜')", True), "吉田 智彦")


if __name__ == '__main__':
    unittest.main()
