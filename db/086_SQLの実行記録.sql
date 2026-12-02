/*
086_SQLの実行記録.sql（v1.199-c191）

目的：どの番号のSQLを本番で実行したかを、データベースの表に残す（今までは人の記録だけだった）。
  これからのSQLは、最後に「この番号を実行した」と記録する1行を入れる。アプリは管理者のホームで、
  このアプリの版が必要とするSQLのうち、まだ記録がない番号を「まだ実行していないSQLがあります」と知らせる。
作るもの：
  表 seika_sql_applied（番号・ファイル名・最初に実行した日時・最後に実行した日時・実行した人・メモ）
  seika_mark_sql_applied(番号, ファイル名)：SQLの最後で呼ぶ（SQLエディタ・管理用の接続からだけ。アプリからは呼べない）
  seika_sql_applied_list()：管理者だけ。実行済みの番号の一覧
最初の記録：001〜085 は、2026-12-02 に本番のデータベースで、各SQLが作る関数・表があること（または後のSQLで整理済み）を確かめたので、まとめて実行済みにする。
前提：今までのデータは変わりません。何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.seika_sql_applied(
  no text primary key,
  file_name text not null,
  applied_at timestamptz not null default now(),
  last_run_at timestamptz not null default now(),
  applied_by text not null default current_user,
  note text not null default ''
);
alter table public.seika_sql_applied enable row level security;
revoke all on public.seika_sql_applied from public, anon, authenticated;

create or replace function public.seika_mark_sql_applied(p_no text, p_file text, p_note text default '')
returns void language plpgsql security definer set search_path = public as $$
begin
  if p_no !~ '^[0-9]{3}$' then raise exception 'SQLの番号は3けたで指定してください：%', p_no; end if;
  insert into public.seika_sql_applied(no, file_name, note) values (p_no, coalesce(p_file,''), coalesce(p_note,''))
  on conflict (no) do update set file_name = excluded.file_name, last_run_at = now();
end $$;
revoke all on function public.seika_mark_sql_applied(text, text, text) from public, anon, authenticated;

create or replace function public.seika_sql_applied_list()
returns jsonb language plpgsql stable security definer set search_path = public as $$
begin
  perform public.seika_require_role_v1240('{admin}'::text[]);
  return coalesce((select jsonb_agg(jsonb_build_object('no', no, 'file_name', file_name, 'applied_at', applied_at, 'last_run_at', last_run_at) order by no) from public.seika_sql_applied), '[]'::jsonb);
end $$;
revoke all on function public.seika_sql_applied_list() from public, anon;
grant execute on function public.seika_sql_applied_list() to authenticated;

/* 001〜085：本番に入っていることを確かめた分（2026-12-02） */
insert into public.seika_sql_applied(no, file_name, note)
select v.no, v.f, '2026-12-02 にまとめて登録（本番で関数・表があることを確認）'
  from (values
  ('001', '001_操作者名をログイン本人に固定.sql'),
  ('002', '002_QR操作の取消を使えるようにする.sql'),
  ('003', '003_廃棄記録だけを取り消す.sql'),
  ('004', '004_事務員の廃棄保存・削除の型修正.sql'),
  ('005', '005_認証の仕上げ_第3〜5段階_rev2.sql'),
  ('006', '006_ログイン画面の名前一覧.sql'),
  ('007', '007_保管期間アラートの品質確認.sql'),
  ('008', '008_保管目安の変更画面.sql'),
  ('009', '009_場所移動・品質確認・品質分析.sql'),
  ('010', '010_仕入先・単協名の候補を共有.sql'),
  ('011', '011_歩留まり履歴の作成記録を許可.sql'),
  ('012', '012_保管目安の特別期間.sql'),
  ('013', '013_規格別ロット.sql'),
  ('014', '014_通信量を減らす_履歴の更新時刻.sql'),
  ('015', '015_通信量を減らす_QRの更新時刻.sql'),
  ('016', '016_本社_第1段階.sql'),
  ('017', '017_本社_通常在庫と在庫表.sql'),
  ('018', '018_本社_便と実測重量.sql'),
  ('019', '019_本社_第2段階.sql'),
  ('020', '020_本社_スタッフ初期登録.sql'),
  ('021', '021_本社_下処理班①②の入れ替え.sql'),
  ('022', '022_本社_作業の削除と仕入れ価格表.sql'),
  ('023', '023_本社_使用期限とトレース表.sql'),
  ('024', '024_仕入れ価格を廃棄とトリミングに反映.sql'),
  ('025', '025_日報の廃棄を廃棄一覧へ自動反映.sql'),
  ('026', '026_入替品の候補.sql'),
  ('027', '027_スタッフQR作り直し_本社の月次管理_容量.sql'),
  ('028', '028_作業名と作業場所の削除.sql'),
  ('029', '029_棚卸し_規格別ロットの確定エラー修正.sql'),
  ('030', '030_自動バックアップの保存期間.sql'),
  ('031', '031_自動バックアップの容量を詰め直す.sql'),
  ('032', '032_本社入荷日を石岡の出庫時の日付にする.sql'),
  ('033', '033_本社直接入荷の入荷日を登録時の日付にする.sql'),
  ('034', '034_本社の品質写真を追加できるようにする.sql'),
  ('035', '035_本社直接入荷_石岡経由.sql'),
  ('036', '036_伝票_総重量と入数.sql'),
  ('037', '037_適正在庫の見直し記録を保存.sql'),
  ('038', '038_適正在庫の変更履歴を保存.sql'),
  ('039', '039_本社で石岡を見る_荷受けの下処理出庫.sql'),
  ('040', '040_本社下処理班と荷受け担当のトレース閲覧制限.sql'),
  ('041', '041_仕入れ担当者の変更を青果社員も保存できるようにする.sql'),
  ('042', '042_本社下処理_作業中の原料追加と使用量保存.sql'),
  ('043', '043_QR出庫数の当日訂正.sql'),
  ('044', '044_QR出庫数の訂正_実数調整後も可能.sql'),
  ('045', '045_本社下処理_訂正と休憩と同時製造.sql'),
  ('046', '046_本社下処理_日報後入力と歩留まり.sql'),
  ('047', '047_本社下処理_確認と差し戻しと作業時刻.sql'),
  ('048', '048_本社下処理_入力者サイン.sql'),
  ('049', '049_本社下処理_パレットと基ごとの使用記録.sql'),
  ('050', '050_本社下処理_箱の半端と廃棄の手入力.sql'),
  ('051', '051_本社下処理_削除と休憩の追加と作業時刻の修正.sql'),
  ('052', '052_単協・仕入先マスタとGAP一覧.sql'),
  ('053', '053_GAP一覧の取り込み修正と仕入先への当てはめ.sql'),
  ('054', '054_データベースの点検で見つかった点の整理.sql'),
  ('055', '055_表記をまとめても最後に動いた日を変えない.sql'),
  ('056', '056_使われていない古い世代の関数を保管して削除.sql'),
  ('057', '057_本社下処理_使った原料の重さと廃棄を量る設定.sql'),
  ('058', '058_本社下処理_休憩中の人がいても作業終了.sql'),
  ('059', '059_本社下処理_作業終了で開始時刻を作業者に合わせる.sql'),
  ('060', '060_本社下処理_サインだけで提出.sql'),
  ('061', '061_出荷予定の取り込み.sql'),
  ('062', '062_確定数量の取り込み.sql'),
  ('063', '063_動作の重さの記録.sql'),
  ('064', '064_営業担当の客先.sql'),
  ('065', '065_標準ケース_トマト類.sql'),
  ('066', '066_納品先マスタをクラウドに.sql'),
  ('067', '067_返品_仕入先へと石岡への戻し.sql'),
  ('068', '068_AI導入.sql'),
  ('069', '069_AIの廃棄にトリミング廃棄.sql'),
  ('070', '070_AIの予定と確定の差.sql'),
  ('071', '071_アカウント別の利用状況.sql'),
  ('072', '072_本社下処理_休憩からの再開を取り消す.sql'),
  ('073', '073_キャベツの仕入先_冨田農園.sql'),
  ('074', '074_本社下処理_中断からメンバーを入れ替えて再開.sql'),
  ('075', '075_GAP一覧をJGAPサイトで自動更新.sql'),
  ('076', '076_GAP一覧をGLOBALGAPサイトで自動更新.sql'),
  ('077', '077_GLOBALGAPの品目の確認.sql'),
  ('078', '078_フレコンを大型容器に追加.sql'),
  ('079', '079_フレコンを大型容器から外す.sql'),
  ('080', '080_動作の記録_通信は7日で消す.sql'),
  ('081', '081_起動を軽くする_重複した記録を渡さない.sql'),
  ('082', '082_週間データを速くする.sql'),
  ('083', '083_下処理の原料一覧を軽くする.sql'),
  ('084', '084_長茄子を茄子と別の品目にする.sql'),
  ('085', '085_原料共有MTGの資料を取り込む.sql')
  ) v(no, f)
on conflict (no) do nothing;

select public.seika_mark_sql_applied('086', '086_SQLの実行記録.sql');

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when count(*) filter (where no between '001' and '086') = 86 then 'OK' else 'NG' end as "SQLの実行記録（001〜086）",
       max(no) as "いちばん新しい番号"
  from public.seika_sql_applied;
