/*
082_週間データを速くする.sql（v1.199-c182）

目的：週間データの画面で使う「QRロットの日ごとの在庫」（qr_lot_daily_state_v1211）が1回約4秒かかっているのを速くする。
  今までは、ロットごとに期間の毎日（最大約100日）を1日ずつ数えていた。動きのない日は在庫が変わらないので、
  次に動きがある日（またはその月の終わり）まで飛ばすようにする。結果（どの日に在庫がいくつか）は今までとまったく同じです。
直したこと：関数の中の「次の日へ進む」1行だけ（文字の置き換え）。引数・戻り値・権限は同じ。
前提：在庫・QRロットなどのデータは変わりません。何度実行しても同じ結果になります。
元に戻すとき：db/000_基準_2026-10.sql の qr_lot_daily_state_v1211 をもう一度実行する。
*/
begin;

do $$
declare src text; out text;
begin
  src := replace(pg_get_functiondef('public.qr_lot_daily_state_v1211(date,date)'::regprocedure), E'\r\n', E'\n');
  if position('c182：動きのない日を飛ばす' in src) > 0 then return; end if;
  out := replace(src,
E'        v_day := v_day + 1;\n      end loop;',
E'        /* c182：動きのない日を飛ばす（在庫は変わらないので結果は同じ） */\n        if v_has_prev and v_idx <= v_n then\n          v_day := greatest(v_day + 1, (v_ats[v_idx] at time zone ''Asia/Tokyo'')::date);\n        elsif v_has_prev then\n          v_day := least(v_month_end, v_day_to) + 1;\n        else\n          v_day := v_day + 1;\n        end if;\n      end loop;');
  if out = src then raise exception '直す場所が見つかりません'; end if;
  execute out;
end
$$;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when position('c182：動きのない日を飛ばす' in prosrc) > 0 then 'OK' else 'NG' end as "週間データを速くする"
  from pg_proc where oid = 'public.qr_lot_daily_state_v1211(date,date)'::regprocedure;
