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
SQL = (ROOT / 'db/078_フレコンを大型容器に追加.sql').read_text(encoding='utf-8')
SQL79 = (ROOT / 'db/079_フレコンを大型容器から外す.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c178')
TIMEOUT = 30


def find_pg_bin():
    for executable in ('initdb',):
        path = shutil.which(executable)
        if path:
            return Path(path).parent
    candidates = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'))
    return candidates[-1].parent if candidates else None


BIN = find_pg_bin()

SCHEMA = r'''
create function public.hq_unit_for_v1400(p_container text) returns text language sql immutable as $$ select case when coalesce(p_container,'') in ('網コンテナ','鉄コンテナ','パレテーナ') then 'kg' else 'ケース' end $$;
create function public.seika_inventory_count_line_kg_v1119(p_line jsonb, p_is_qr boolean) returns boolean language plpgsql as $$begin return p_is_qr and (p_line->>'c') in ('網コンテナ','鉄コンテナ','パレテーナ'); end$$;
create function public.soft_delete_mistaken_qr_lot_v1119(a text, b text) returns boolean language plpgsql as $$begin return coalesce(a,'') in ('網コンテナ','鉄コンテナ','パレテーナ'); end$$;
create function public.correct_qr_outbound_v1199c113(a uuid, b uuid, c numeric, d numeric, e jsonb, f numeric, g jsonb) returns boolean language plpgsql as $$begin return (e->>'c') in ('網コンテナ','鉄コンテナ','パレテーナ'); end$$;
create function public.confirm_qr_inventory_session(a uuid, b uuid, c text, d jsonb, e text, f text, g jsonb, h jsonb) returns boolean language plpgsql as $$begin return c in ('網コンテナ', '鉄コンテナ', 'パレテーナ'); end$$;
create function public.v188_apply_month_end_qr_adjustment(a text, b text, c text, d text, e numeric, f numeric, g text, h text, i text, j text) returns boolean language plpgsql as $$begin return a in ('網コンテナ', '鉄コンテナ', 'パレテーナ'); end$$;
create function public.list_qr_outbound_history_v1144(a text, b date, c boolean, d integer, e integer) returns boolean language plpgsql as $$begin return a in ('網コンテナ', '鉄コンテナ', 'パレテーナ'); end$$;
'''


class FleconSqlTests(unittest.TestCase):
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
                cls.port = '55478'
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
        cls.psql(SQL)
        cls.psql(SQL)  # 2回実行しても同じ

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

    def test_flecon_is_large_container(self):
        self.assertEqual(self.q("select public.hq_unit_for_v1400('フレコン')"), 'kg')
        self.assertEqual(self.q("select public.hq_unit_for_v1400('ダンボール')"), 'ケース')
        self.assertEqual(self.q("select public.seika_inventory_count_line_kg_v1119('{\"c\":\"フレコン\"}', true)"), 't')
        self.assertEqual(self.q("select public.soft_delete_mistaken_qr_lot_v1119('フレコン', '')"), 't')
        self.assertEqual(self.q("select public.correct_qr_outbound_v1199c113(null, null, 0, 0, '{\"c\":\"フレコン\"}', 0, null)"), 't')
        self.assertEqual(self.q("select public.confirm_qr_inventory_session(null, null, 'フレコン', null, '', '', null, null)"), 't')
        self.assertEqual(self.q("select public.v188_apply_month_end_qr_adjustment('フレコン','','','',0,0,'','','','')"), 't')
        self.assertEqual(self.q("select public.list_qr_outbound_history_v1144('パレテーナ', null, true, 0, 0)"), 't')
        self.assertEqual(self.q("select public.list_qr_outbound_history_v1144('フレコン', null, true, 0, 0)"), 't')

    def test_079_reverts_to_normal(self):
        self.psql(SQL79); self.psql(SQL79)
        try:
            self.assertEqual(self.q("select public.hq_unit_for_v1400('フレコン')"), 'ケース')
            self.assertEqual(self.q("select public.hq_unit_for_v1400('パレテーナ')"), 'kg')
            self.assertEqual(self.q("select public.list_qr_outbound_history_v1144('フレコン', null, true, 0, 0)"), 'f')
            self.assertEqual(self.q("select public.list_qr_outbound_history_v1144('パレテーナ', null, true, 0, 0)"), 't')
            self.assertEqual(self.q("select count(*) from pg_proc where prosrc like '%フレコン%'"), '0')
            self.assertIn('OK', self.psql(SQL79, True))
        finally:
            self.psql(SQL)

    def test_idempotent_and_check(self):
        self.psql(SQL)  # 3回目
        self.assertEqual(self.q("select count(*) from pg_proc where prosrc like '%フレコン%フレコン%'"), '0')
        self.assertIn("OK", self.psql("select case when position('フレコン' in pg_get_functiondef('public.hq_unit_for_v1400(text)'::regprocedure))>0 then 'OK' end", True))


if __name__ == '__main__':
    unittest.main()
