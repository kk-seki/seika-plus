"""c242：容器の種類の内訳（SQL 105）。"""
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
SQL104 = (ROOT / 'db/104_容器の訂正.sql').read_text(encoding='utf-8')
SQL105 = (ROOT / 'db/105_容器の種類の内訳.sql').read_text(encoding='utf-8')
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






class C242SqlTests(unittest.TestCase):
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
                cls.port = '55542'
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
        cls.psql(SQL104)
        cls.psql(SQL105)
        cls.psql(SQL105)  # 2回実行しても同じ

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

    def lot(self, key):
        return json.loads(self.psql(f"select to_jsonb(l) from public.qr_lots l where qr_key='{key}'", True))

    def out(self, key, qty, dest, kinds=None, cancel=False):
        self.psql(f"update public.qr_lots set current_qty=current_qty-{qty} where qr_key='{key}'")
        self.psql(f"insert into public.qr_lot_movements(occurred_at,movement_type,lot_id,qr_key,qty,destination{',cancelled_at' if cancel else ''}) "
                  f"select now(),'出庫',id,qr_key,{qty},'{dest}'{',now()' if cancel else ''} from public.qr_lots where qr_key='{key}'")
        if kinds:
            return self.j(f"select public.record_container_out_v1200c242('{key}', '{json.dumps(kinds, ensure_ascii=False)}'::jsonb)")

    def test_mixed_kinds(self):
        lot = '{"qr_key":"MIX","lot_no":"L-MIX","item_name":"キャベツ","received_qty":"10","unit":"基","container_type":"網コンテナ","container_kinds":[{"kind":"青紫せき","qty":6},{"kind":"オレンジせき","qty":4}],"user_id":"u","user_name":"人見 和之"}'
        r = self.j(f"select public.create_qr_lot_v185('{lot}'::jsonb, gen_random_uuid())")
        self.assertEqual(r['lot']['container_kind'], '青紫せき6・オレンジせき4')
        self.assertEqual(len(r['lot']['container_kinds']), 2)
        # 合計が合わない内訳は入れない（種類なしで入る）
        bad = '{"qr_key":"BAD","lot_no":"L-BAD","item_name":"キャベツ","received_qty":"10","unit":"基","container_type":"網コンテナ","container_kinds":[{"kind":"青紫せき","qty":6},{"kind":"WAKO","qty":3}],"user_id":"u","user_name":"人見 和之"}'
        self.assertIsNone(self.j(f"select public.create_qr_lot_v185('{bad}'::jsonb, gen_random_uuid())")['lot']['container_kinds'])
        # 出庫3（青紫せき3の内訳）・出庫2（内訳なし）・取り消した出庫
        self.assertTrue(self.out('MIX', 3, '本社', [{"kind": "青紫せき", "qty": 3}])['found'])
        self.out('MIX', 2, '藤田農園')
        self.out('MIX', 0, '本社', None, cancel=True)
        rem = {e['kind']: e['qty'] for e in json.loads(self.psql("select public.seika_lot_kinds_v1200c242(id) from public.qr_lots where qr_key='MIX'", True))}
        self.assertEqual(rem, {'青紫せき': 3, 'オレンジせき': 2})   # 内訳なしの2基は多い方（オレンジ4）から引く
        d = self.j("select public.list_container_stock_v1200c238(null,null)")
        stock = {(s['container_type'], s['kind']): s['qty'] for s in d['stock']}
        self.assertEqual((stock[('網コンテナ', '青紫せき')], stock[('網コンテナ', 'オレンジせき')]), (3, 2))
        outs = {(o['kind'], o['destination']): o['qty'] for o in d['out'] if o['qty']}
        self.assertEqual(outs, {('青紫せき', '本社'): 3, ('（混在・内訳なし）', '藤田農園'): 2})
        mix = [l for l in d['lots'] if l['qr_key'] == 'MIX'][0]
        self.assertEqual([e['qty'] for e in mix['remaining']], [3, 2])
        # 直す：内訳の合計は入庫数と同じでないとだめ
        with self.assertRaises(AssertionError):
            self.psql("set test.me='a0000000-0000-0000-0000-000000000001'; select public.set_qr_container_v1200c242('MIX','網コンテナ','[{\"kind\":\"WAKO\",\"qty\":5},{\"kind\":\"日建せき\",\"qty\":4}]')")
        r = self.j("""select public.set_qr_container_v1200c242('MIX','パレテーナ','[{"kind":"せき","qty":7},{"kind":"ニチノウ","qty":3}]')""")
        self.assertEqual(r['memo'], '荷姿: 網コンテナ → パレテーナ / 容器の種類: 青紫せき6・オレンジせき4 → せき7・ニチノウ3')
        # 1種類に直すと内訳は消える
        r = self.j("""select public.set_qr_container_v1200c242('MIX','パレテーナ','[{"kind":"せき","qty":1}]')""")
        self.assertEqual(r['container_kind'], 'せき'); self.assertIsNone(self.lot('MIX')['container_kinds'])
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no='105'", True), "105_容器の種類の内訳.sql")


if __name__ == '__main__':
    unittest.main()
