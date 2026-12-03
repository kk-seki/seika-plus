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
SQL81 = (ROOT / 'db/081_起動を軽くする_重複した記録を渡さない.sql').read_text(encoding='utf-8')
SQL82 = (ROOT / 'db/082_週間データを速くする.sql').read_text(encoding='utf-8')
BASE = (ROOT / 'db/000_基準_2026-10.sql').read_text(encoding='utf-8')
_i = BASE.index('FUNCTION public.qr_lot_daily_state_v1211')
_s = BASE.rindex('CREATE', 0, _i)
_e = BASE.index('$function$', BASE.index('$function$', _i) + 10) + len('$function$')
ORIG = BASE[_s:_e] + ';'
SCRATCH = Path('/tmp/jai-scratch/c182')
TIMEOUT = 60
HQ = '00000000-0000-0000-0000-0000000000a1'
WK = '00000000-0000-0000-0000-0000000000a2'
CL = '00000000-0000-0000-0000-0000000000a3'


def find_pg_bin():
    for executable in ('initdb',):
        path = shutil.which(executable)
        if path:
            return Path(path).parent
    candidates = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'))
    return candidates[-1].parent if candidates else None


BIN = find_pg_bin()

SCHEMA = r"""
create schema if not exists auth;
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('app.uid', true), '')::uuid $$;
create table public.profiles(id uuid primary key, role text, active boolean default true);
insert into public.profiles values ('00000000-0000-0000-0000-0000000000a1','hq_prep',true),('00000000-0000-0000-0000-0000000000a2','worker',true),('00000000-0000-0000-0000-0000000000a3','clerk',true);
create function public.is_active_user() returns boolean language sql stable as $$ select exists(select 1 from public.profiles where id=auth.uid() and active) $$;
create table public.app_state(id text primary key, data jsonb, version bigint default 1, updated_at timestamptz default now());
insert into public.app_state values ('s', '{"users":[{"id":"u","password":"x","name":"a"}],"records":[{"id":"r1"},{"id":"r2"},{"id":"r3"}],"specialRecords":[2],"wasteRecords":[{"id":"w1"},{"id":"w2"}],"inventoryCounts":{"sessions":[]},"operationLogs":[4],"movements":[{"id":"m1"}],"items":[6],"qrManagedItems":[7],"settings":{"a":1}}');
create table public.inventory_records(id text primary key); insert into public.inventory_records values ('r1'),('r3');
create table public.waste_records(id uuid primary key); 
create table public.inventory_movements(id text primary key); insert into public.inventory_movements values ('m1');
create table public.qr_lots(id text primary key, qr_key text, lot_no text, received_date text, created_at timestamptz, updated_at timestamptz, received_qty numeric, initial_quantity numeric, storage_location text);
create table public.qr_lot_movements(id text primary key, lot_id text, qr_key text, lot_no text, occurred_at timestamptz, created_at timestamptz, updated_at timestamptz, movement_type text, storage_location text, after_quantity numeric, before_quantity numeric, qty numeric, quantity numeric);
create table public.qr_lot_monthly_snapshots(lot_id text, target_month text, quantity numeric, storage_location text, deleted boolean);
"""

DATA = r"""
truncate public.qr_lots, public.qr_lot_movements, public.qr_lot_monthly_snapshots;
select setseed(0.42);
insert into public.qr_lots
select 'L'||g, 'Q'||g, 'N'||g, to_char(current_date - (random()*150)::int, 'YYYY-MM-DD'), now()-interval '150 days', now(), 10+(random()*90)::int, null, (array['A','B',''])[1+(random()*2)::int]
  from generate_series(1,120) g;
insert into public.qr_lot_movements
select 'M'||g||'-'||k, case when k%3=0 then null else 'L'||g end, case when k%3=0 then 'Q'||g end, null,
       ((l.received_date::date + (random()*140)::int)::timestamp + (random()*interval '23 hours')) at time zone 'Asia/Tokyo', null, null,
       (array['出庫','廃棄','入庫','調整増','調整減','取消','移動','出庫','出庫','削除'])[1+(random()*9)::int],
       (array['','','A','C'])[1+(random()*3)::int],
       case when random()<0.2 then (random()*50)::int end, case when random()<0.3 then (random()*50)::int end, 1+(random()*8)::int, null
  from generate_series(1,120) g join public.qr_lots l on l.id='L'||g, generate_series(1,(random()*12)::int) k;
insert into public.qr_lot_monthly_snapshots
select 'L'||g, to_char(date_trunc('month', current_date) - interval '1 month' * m, 'YYYY-MM'), (random()*40)::int, 'S', random()<0.1
  from generate_series(1,120,3) g, generate_series(1,3) m;
"""


class C182SqlTests(unittest.TestCase):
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
                cls.port = '55481'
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
        cls.psql(ORIG)
        cls.psql(ORIG.replace('qr_lot_daily_state_v1211', 'qr_lot_daily_state_old'))
        for s in (SQL81, SQL82, SQL81, SQL82):  # 2回実行しても同じ
            cls.psql(s)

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

    def q(self, sql):
        return self.psql(sql, True).splitlines()[-1]

    def q(self, sql, uid=WK):
        return self.psql(f"set app.uid='{uid}'; " + sql, True).splitlines()[-1]

    def test_081_hq_gets_slim_state_others_full(self):
        hq = json.loads(self.q("select public.get_app_state_v187('s')", HQ))
        wk = json.loads(self.q("select public.get_app_state_v187('s')", WK))
        cl = json.loads(self.q("select public.get_app_state_v187('s')", CL))
        for k in ('records', 'specialRecords', 'wasteRecords', 'inventoryCounts', 'operationLogs', 'movements'):
            self.assertNotIn(k, hq['data'])
            self.assertIn(k, cl['data'])
        # 履歴の表にあるものは渡さない・まだ無いものだけ渡す
        self.assertEqual(wk['data']['records'], [{'id': 'r2'}])
        self.assertEqual(wk['data']['wasteRecords'], [{'id': 'w1'}, {'id': 'w2'}])
        self.assertEqual(wk['data']['movements'], [])
        self.assertEqual(len(cl['data']['records']), 3)
        for k in ('specialRecords', 'inventoryCounts', 'operationLogs'):
            self.assertIn(k, wk['data'])
        for d in (hq['data'], wk['data'], cl['data']):
            self.assertEqual(d['items'], [6]); self.assertEqual(d['qrManagedItems'], [7])
            self.assertEqual(d['users'], [{'id': 'u', 'name': 'a'}])
        self.assertTrue(hq['ok']); self.assertEqual(hq['version'], 1)
        self.assertIn('OK', self.psql(SQL81, True))

    def test_082_same_result_as_before_and_marked(self):
        self.psql(DATA)
        for rng in ("null, null", "current_date-30, current_date", "current_date-200, current_date-10", "date_trunc('month', current_date)::date, current_date"):
            old = self.q(f"select public.qr_lot_daily_state_old({rng})")
            new = self.q(f"select public.qr_lot_daily_state_v1211({rng})")
            self.assertEqual(json.loads(new), json.loads(old), rng)
            self.assertGreater(len(json.loads(new)['lots']), 10)
        self.assertIn('OK', self.psql(SQL82, True))


if __name__ == '__main__':
    unittest.main()
