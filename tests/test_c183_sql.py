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
SQL83 = (ROOT / 'db/083_下処理の原料一覧を軽くする.sql').read_text(encoding='utf-8')
SCRATCH = Path('/tmp/jai-scratch/c183')
TIMEOUT = 60


def find_pg_bin():
    for executable in ('initdb',):
        path = shutil.which(executable)
        if path:
            return Path(path).parent
    candidates = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'))
    return candidates[-1].parent if candidates else None


BIN = find_pg_bin()

# 本番と同じ形の文（直す場所）を持った、テスト用の関数
SCHEMA = r"""
create table public.profiles(id uuid primary key, role text);
create function public.hq_actor_v1400(r text[]) returns public.profiles language sql as $$ select row(gen_random_uuid(),'admin')::public.profiles $$;
create table public.hq_works_v1500(id uuid primary key, kind text, stock_applied boolean default false, c120_flow boolean default true, c120_applied_snapshot jsonb, confirm_status text default '未確定');
create table public.hq_lots_v1400(id uuid primary key, lot_no text, status text, hq_received_date date, total_weight numeric);
create table public.hq_work_materials_v1500(id uuid primary key default gen_random_uuid(), work_id uuid, lot_id uuid);
create table public.avail(lot_id uuid primary key, q numeric);
create function public.hq_c120_available_qty(l uuid, w uuid, b jsonb, a boolean) returns numeric language sql as $$ select coalesce((select q from public.avail where lot_id=l),0) $$;
create function public.hq_c117_available_qty(l uuid, w uuid) returns numeric language sql as $$ select coalesce((select q from public.avail where lot_id=l),0) $$;
create function public.hq_c120_work_snapshot(w uuid) returns jsonb language sql as $$ select '{"materials":[]}'::jsonb $$;
create function public.hq_prep_available_lots_v1199c120(p_work_id uuid) returns jsonb language plpgsql security definer as $f$
declare v public.profiles; w public.hq_works_v1500%rowtype; baseline jsonb:='{"materials":[]}'::jsonb; result jsonb;
begin
  v:=public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  if p_work_id is not null then
    select * into w from public.hq_works_v1500 where id=p_work_id;
    if not found or w.kind<>'下処理' then raise exception '下処理が見つかりません'; end if;
  end if;
  select coalesce(jsonb_agg(to_jsonb(l)||jsonb_build_object(
    'total_weight',to_jsonb(l)->'total_weight',
    'available_qty',public.hq_c120_available_qty(l.id,p_work_id,baseline,coalesce(w.stock_applied,false))
  ) order by l.hq_received_date nulls last,l.lot_no),'[]'::jsonb) into result
  from public.hq_lots_v1400 l where l.status in ('在庫あり','在庫なし');
  return result;
end $f$;
create function public.hq_prep_available_lots_v1199c117(p_work_id uuid) returns jsonb language plpgsql security definer as $f$
declare v public.profiles; w public.hq_works_v1500%rowtype; result jsonb;
begin
  v := public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  select coalesce(jsonb_agg(to_jsonb(l) || jsonb_build_object('total_weight',to_jsonb(l)->'total_weight','available_qty',public.hq_c117_available_qty(l.id,p_work_id)) order by l.hq_received_date nulls last,l.lot_no),'[]'::jsonb)
    into result
  from public.hq_lots_v1400 l
  where l.status in ('在庫あり','在庫なし');
  return result;
end $f$;
insert into public.hq_works_v1500(id,kind) values ('00000000-0000-0000-0000-00000000000a','下処理');
insert into public.hq_lots_v1400 values
 ('00000000-0000-0000-0000-000000000001','A','在庫あり','2026-11-01',null),
 ('00000000-0000-0000-0000-000000000002','B','在庫なし','2026-11-02',null),
 ('00000000-0000-0000-0000-000000000003','C','在庫なし','2026-11-03',null),
 ('00000000-0000-0000-0000-000000000004','D','在庫なし','2026-11-04',null),
 ('00000000-0000-0000-0000-000000000005','E','取消','2026-11-05',null);
insert into public.avail values ('00000000-0000-0000-0000-000000000001',5),('00000000-0000-0000-0000-000000000004',2);
insert into public.hq_work_materials_v1500(work_id,lot_id) values ('00000000-0000-0000-0000-00000000000a','00000000-0000-0000-0000-000000000003');
"""


class C183SqlTests(unittest.TestCase):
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
                cls.port = '55483'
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
        cls.psql(SQL83)
        cls.psql(SQL83)  # 2回実行しても同じ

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

    def lots(self, fn, work):
        arg = f"'{work}'" if work else 'null'
        rows = json.loads(self.psql(f"select public.{fn}({arg})", True).splitlines()[-1])
        return [(r['lot_no'], r['available_qty']) for r in rows]

    def test_empty_lots_only_when_used_or_available(self):
        W = '00000000-0000-0000-0000-00000000000a'
        for fn in ('hq_prep_available_lots_v1199c120', 'hq_prep_available_lots_v1199c117'):
            # 在庫ありは全部。在庫なしは、この下処理で使っている(C)か使える数が残っている(D)ものだけ。使える数0で使っていない(B)は出ない
            self.assertEqual(self.lots(fn, W), [('A', 5), ('C', 0), ('D', 2)], fn)
            self.assertEqual(self.lots(fn, None), [('A', 5), ('D', 2)], fn)
        self.assertIn('OK', self.psql(SQL83, True))


if __name__ == '__main__':
    unittest.main()
