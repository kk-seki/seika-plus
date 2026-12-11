"""c229：本社直接入荷の仕入れ担当者（SQL 097）。"""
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
SQL97 = (ROOT / 'db/097_本社直接入荷の仕入れ担当者.sql').read_text(encoding='utf-8')
SQL98 = (ROOT / 'db/098_本社の品目の仕入れ担当者_固定.sql').read_text(encoding='utf-8')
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
create table public.profiles(id uuid primary key, legacy_user_id text, display_name text, active boolean default true);
insert into public.profiles values ('00000000-0000-0000-0000-0000000000d3','sakamoto','坂本 美穂',true);
create table public.qr_lots(id uuid primary key, item_name text, purchase_staff text, purchase_staff_profile_id uuid, received_date date);
create table public.hq_lots_v1400(id serial primary key, item_name text, source_lot_id uuid, purchase_staff text, purchase_staff_profile_id uuid);
create function public.hq_fill_purchase_staff_v1500() returns trigger language plpgsql as $$ begin return new; end $$;
create trigger hq_fill_purchase_staff_v1500_trg before insert on public.hq_lots_v1400 for each row execute function public.hq_fill_purchase_staff_v1500();
create table public.seika_sql_applied(no text primary key, file_name text);
create function public.seika_mark_sql_applied(p_no text, p_file text) returns void language sql as $$ insert into public.seika_sql_applied values (p_no, p_file) on conflict (no) do nothing $$;
insert into public.qr_lots values
 ('10000000-0000-0000-0000-000000000001','長葱','斎藤 大明','00000000-0000-0000-0000-0000000000d1',current_date-3),
 ('10000000-0000-0000-0000-000000000002','長葱','斎藤 大明','00000000-0000-0000-0000-0000000000d1',current_date-20),
 ('10000000-0000-0000-0000-000000000003','長葱','関 宏世','00000000-0000-0000-0000-0000000000d2',current_date-1),
 ('10000000-0000-0000-0000-000000000004','ニラ','斎藤（大）',null,current_date-1),
 ('10000000-0000-0000-0000-000000000005','さつま芋','関 宏世','00000000-0000-0000-0000-0000000000d2',current_date-400);
insert into public.hq_lots_v1400(item_name,source_lot_id,purchase_staff) values ('長葱',null,null),('ニラ',null,null),('長葱','10000000-0000-0000-0000-000000000003','関 宏世'),('さつま芋',null,''),('里芋',null,null),('青葱',null,null);
"""


class C229SqlTests(unittest.TestCase):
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
                cls.port = '55529'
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
        cls.psql(SQL97)
        cls.psql(SQL97)  # 2回実行しても同じ
        cls.psql(SQL98)
        cls.psql(SQL98)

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

    def test_fill(self):
        rows = self.psql("select item_name||':'||coalesce(purchase_staff,'') from public.hq_lots_v1400 order by id", True).splitlines()
        # 長葱は石岡でいちばん多い斎藤さん。ニラは担当者のIDがない記録しかないので空のまま。石岡を通ったロットはそのまま。1年より前の記録は使わない
        self.assertEqual(rows, ["長葱:斎藤 大明", "ニラ:", "長葱:関 宏世", "さつま芋:", "里芋:坂本 美穂", "青葱:"])  # 里芋は決めた担当（098）、青葱は担当なし
        # これから登録するロットにも入る
        self.psql("insert into public.hq_lots_v1400(item_name) values ('長葱')")
        self.assertEqual(self.psql("select purchase_staff from public.hq_lots_v1400 order by id desc limit 1", True), "斎藤 大明")
        self.psql("insert into public.hq_lots_v1400(item_name) values ('セロリ')")
        self.assertEqual(self.psql("select purchase_staff from public.hq_lots_v1400 order by id desc limit 1", True), "坂本 美穂")
        self.assertEqual(self.psql("select file_name from public.seika_sql_applied where no in ('097','098') order by no", True).splitlines(), ["097_本社直接入荷の仕入れ担当者.sql", "098_本社の品目の仕入れ担当者_固定.sql"])


if __name__ == '__main__':
    unittest.main()
