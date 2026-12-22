"""c244：トリミング廃棄の単価を手で入れる・青果社員も単価を直せる（SQL 106）。"""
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
SQL106 = (ROOT / 'db/106_トリミング廃棄の単価を手で入れる.sql').read_text(encoding='utf-8')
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
insert into public.profiles values ('a0000000-0000-0000-0000-000000000001','平田 祐希','admin',true),('c0000000-0000-0000-0000-000000000001','人見 和之','worker',true),('b0000000-0000-0000-0000-000000000001','吉田 智彦','buyer',true);
create function public.seika_v1144_require_active_profile() returns public.profiles language sql as $$ select * from public.profiles where id = current_setting('test.me')::uuid $$;
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
create table public.qr_lots(id uuid primary key default gen_random_uuid(), qr_key text, received_date date, pack_weight text);
create table public.qr_lot_movements(id uuid primary key default gen_random_uuid());
create table public.purchase_prices(item_name text, week_start date, price_type text, origin text, supplier text, price_yen_per_kg numeric, updated_at timestamptz);
create table public.trimming_jobs(id uuid primary key, work_date date, input_weight_kg numeric, purchase_price_yen_per_kg numeric, input_cost_yen numeric, price_match_summary text, updated_at timestamptz, waste_weight_kg numeric);
create table public.trimming_job_lots(id uuid primary key, trimming_job_id uuid, qr_key text, item_name text, origin text, supplier text, used_weight_kg numeric,
  purchase_price_yen_per_kg numeric, purchase_price_week_start date, price_match_type text, price_match_reason text, price_source_supplier text, price_average_count integer, created_at timestamptz default now());
create function public.trimming_week_start(d date) returns date language sql as $$ select date_trunc('week', d)::date $$;
create function public.trimming_normalize_supplier_v1117(s text) returns text language sql as $$ select coalesce(s,'') $$;
create function public.seika_item_name_group_v1200(s text) returns text[] language sql as $$ select array[s] $$;
create table public.test_price(item text, price numeric);
create function public.resolve_trimming_purchase_price_v1117(p_item_name text, p_origin text, p_supplier text, p_received_date date) returns jsonb language sql as $$
  select case when p.price is null then jsonb_build_object('found',false,'match_type','未計算','match_reason','その週の価格が未入力')
              else jsonb_build_object('found',true,'price_yen_per_kg',p.price,'match_type','市場価格','match_reason','その週','source_supplier','大同','source_week_start','2026-12-14') end
    from (select (select price from public.test_price where item = p_item_name) price) p $$;
insert into public.trimming_jobs values ('20000000-0000-0000-0000-000000000001','2026-12-16',100,null,null,'未計算',now(),10);
insert into public.trimming_job_lots(id,trimming_job_id,qr_key,item_name,used_weight_kg,price_match_type) values
 ('30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','T1','トヨシロ',60,'未計算'),
 ('30000000-0000-0000-0000-000000000002','20000000-0000-0000-0000-000000000001','T2','トヨシロ',40,'未計算');
"""

class C244SqlTests(unittest.TestCase):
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
                cls.port = '55544'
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
        cls.psql(SQL106)
        cls.psql(SQL106)  # 2回実行しても同じ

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

    def lot(self, n):
        return json.loads(self.psql(f"select to_jsonb(l) from public.trimming_job_lots l where id='30000000-0000-0000-0000-00000000000{n}'", True))

    def job(self):
        return json.loads(self.psql("select to_jsonb(j) from public.trimming_jobs j", True))

    def test_manual_price(self):
        W = 'c0000000-0000-0000-0000-000000000001'
        # バイヤーは直せない
        with self.assertRaises(AssertionError):
            self.j("select public.set_trimming_lot_price_v1200c244('30000000-0000-0000-0000-000000000001', 300, '市場に確認')", 'b0000000-0000-0000-0000-000000000001')
        # 青果社員が1つ目を入れる：まだ2つ目が未計算なので、日報の原料コストは出ない
        r = self.j("select public.set_trimming_lot_price_v1200c244('30000000-0000-0000-0000-000000000001', 300, '市場に確認')", W)
        self.assertTrue(r['ok'])
        l1 = self.lot(1)
        self.assertEqual((l1['purchase_price_yen_per_kg'], l1['price_match_type']), (300, '手入力'))
        self.assertTrue(l1['price_match_reason'].startswith('手入力：市場に確認（人見 和之 '))
        self.assertIsNone(self.job()['input_cost_yen'])
        # 2つ目も入れると、原料コストが出る（60×300 + 40×250 = 28000）
        self.j("select public.set_trimming_lot_price_v1200c244('30000000-0000-0000-0000-000000000002', 250, '市場に確認')", W)
        j = self.job()
        self.assertEqual((j['input_cost_yen'], j['purchase_price_yen_per_kg']), (28000, 280))
        # 価格表に価格がないまま計算し直しても、手入力の単価は残る
        self.psql("select public.seika_reprice_trimming_job_v1620('20000000-0000-0000-0000-000000000001')")
        self.assertEqual((self.lot(1)['purchase_price_yen_per_kg'], self.lot(1)['price_match_type']), (300, '手入力'))
        self.assertEqual(self.job()['input_cost_yen'], 28000)
        # 価格表に価格が入ったら、価格表の単価になる（QR廃棄と同じ）
        self.psql("insert into public.test_price values ('トヨシロ', 200)")
        self.psql("select public.seika_reprice_trimming_job_v1620('20000000-0000-0000-0000-000000000001')")
        self.assertEqual((self.lot(2)['purchase_price_yen_per_kg'], self.lot(2)['price_match_type']), (200, '市場価格'))
        self.assertEqual(self.job()['input_cost_yen'], 20000)
        # 0円・理由なしはだめ
        for sql in ["select public.set_trimming_lot_price_v1200c244('30000000-0000-0000-0000-000000000001', 0, 'x')",
                    "select public.set_trimming_lot_price_v1200c244('30000000-0000-0000-0000-000000000001', 100, ' ')"]:
            with self.assertRaises(AssertionError):
                self.j(sql, W)

    def test_qr_waste_price_allows_worker(self):
        d = self.psql("select pg_get_functiondef('public.recalculate_qr_waste_price_v1162(uuid,numeric,text)'::regprocedure)", True)
        self.assertIn("array['admin','sales','clerk','worker']", d)
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='106'", True), '106_トリミング廃棄の単価を手で入れる.sql')


if __name__ == '__main__':
    unittest.main()
