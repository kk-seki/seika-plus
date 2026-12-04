"""c116下処理の訂正・休憩・同時製造をローカル通信だけで確認します。"""
import functools
import re
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from test_excel_output import read_xlsx


ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / "tests" / "mock_hq.js").read_text(encoding="utf-8")

SETUP = r"""()=>{
  const iso=n=>new Date(Date.now()-n*60000).toISOString();
  const clone=x=>JSON.parse(JSON.stringify(x));
  const T=__T;
  const w=id=>T.hq_works_v1500.find(x=>x.id===id);
  const members=id=>T.hq_work_members_v1500.filter(x=>x.work_id===id);
  T.hq_works_v1500.forEach(x=>{x.pause_kind=x.pause_kind||'';x.updated_at=x.updated_at||iso(2)});
  Object.assign(w('W5'),{
    confirm_status:'確定',stock_applied:true,updated_at:iso(3),
    outputs:[{master_id:'PM4',name:'人参細切り',expiry_days:2,yield_kg:40}],
    history:[]
  });
  Object.assign(w('W3'),{
    status:'入力待ち',confirm_status:'未確定',updated_at:iso(3),
    outputs:[
      {master_id:'PM1',name:'キャベツ千切り',expiry_days:2,yield_kg:40},
      {master_id:'PM2',name:'キャベツざく切り',expiry_days:2,yield_kg:32}
    ]
  });
  T.hq_prep_masters_v1500.push(
    {id:'PM4',name:'人参細切り',item_name:'人参',default_pack_kg:5,expiry_days:2,active:true},
    {id:'PMC',name:'1/4芯',item_name:'キャベツ',default_pack_kg:5,expiry_days:2,active:true},
    {id:'PML',name:'1/4葉',item_name:'キャベツ',default_pack_kg:5,expiry_days:2,active:true}
  );
  T.hq_lots_v1400.find(x=>x.id==='L3').status='在庫あり';
  T.hq_work_pauses_v1199c116=[];
  window.__calls=[];window.__alerts=[];window.__confirms=[];
  window.alert=m=>__alerts.push(String(m));window.confirm=m=>(__confirms.push(String(m)),true);
  const selectBase=qrSelect;
  qrSelect=async(t,q)=>{
    if(t==='hq_work_pauses_v1199c116')return clone(T.hq_work_pauses_v1199c116.filter(p=>!q.includes('end_at=is.null')||!p.end_at));
    return selectBase(t,q);
  };
  const startWork=(a,modern,c120=false)=>{
    const id='W'+(T.hq_works_v1500.length+1),now=new Date().toISOString();
    const masterIds=modern?a.p_master_ids:[a.p_master_id];
    const ms=(masterIds||[]).map(id=>T.hq_prep_masters_v1500.find(m=>m.id===id)).filter(Boolean);
    const outputs=c120?clone(a.p_outputs):ms.length>1?ms.map(m=>({master_id:m.id,name:m.name,expiry_days:m.expiry_days,yield_kg:0})):[];
    const started=c120?a.p_started_at:now;
    const row={id,kind:c120?'下処理':a.p_kind,status:'作業中',confirm_status:'未確定',work_date:ymdKey(new Date()),
      raw_item_name:c120?T.hq_lots_v1400.find(l=>l.id===a.p_lot_ids[0])?.item_name:ms[0]?.item_name||null,product_name:outputs.map(x=>x.name).join('・')||ms.map(m=>m.name).join('・'),prep_master_id:ms[0]?.id||null,
      outputs,task_name:a.p_task_name||null,place:a.p_place,started_at:started,updated_at:now,pause_kind:'',c120_flow:c120,review_status:c120?'draft':undefined};
    T.hq_works_v1500.push(row);
    (a.p_lot_ids||[]).forEach((lotId,i)=>{const l=T.hq_lots_v1400.find(x=>x.id===lotId);T.hq_work_materials_v1500.push({id:'NM'+id+i,work_id:id,lot_id:lotId,lot_no:l.lot_no,item_name:l.item_name,unit:l.unit,pack_kg:10,qty:null})});
    (a.p_staff_ids||[]).forEach((staffId,i)=>{const s=T.hq_staff_v1500.find(x=>x.id===staffId);T.hq_work_members_v1500.push({id:'NP'+id+i,work_id:id,staff_id:staffId,staff_name:s.name,team:s.team,phase:'作業',start_at:started})});
    return {ok:true,id,updated_at:now};
  };
  const base=callRpc;
  callRpc=async(n,a)=>{
    __calls.push({n,a:clone(a)});
    if(window.__rpcFailOnce){const fail=window.__rpcFailOnce;window.__rpcFailOnce=null;throw new Error(fail)}
    if(n==='hq_work_start_v1199c116')return startWork(a,true);
    if(n==='hq_prep_start_v1199c120')return startWork(a,false,true);
    if(n==='hq_work_save_material_qty_v1199c112'){const m=T.hq_work_materials_v1500.find(x=>x.id===a.p_material_id&&x.work_id===a.p_work_id);if(!m)throw new Error('原料が見つかりません');m.qty=a.p_qty;const x=w(a.p_work_id);x.updated_at=new Date().toISOString();return {ok:true,updated_at:x.updated_at}}
    if(n==='hq_work_join_v1500'){const s=T.hq_staff_v1500.find(x=>x.id===a.p_staff_ids[0]);T.hq_work_members_v1500.push({id:'J'+Date.now(),work_id:a.p_work_id,staff_id:s.id,staff_name:s.name,team:s.team,phase:'作業',start_at:new Date().toISOString()});return {ok:true}}
    if(n==='hq_work_leave_v1500'){const m=T.hq_work_members_v1500.find(x=>x.work_id===a.p_work_id&&x.staff_id===a.p_staff_id&&!x.end_at);if(m)m.end_at=new Date().toISOString();return {ok:true}}
    if(n==='hq_work_end_v1500'){const x=w(a.p_work_id);x.status='入力待ち';x.ended_at=new Date().toISOString();return {ok:true,status:'入力待ち'}}
    if(n==='hq_prep_end_v1199c120'){const x=w(a.p_work_id);if(a.p_expected_updated_at!==x.updated_at)return {ok:false,message:'ほかの画面で更新されています'};x.status='入力待ち';x.ended_at=a.p_ended_at;x.updated_at=new Date().toISOString();T.hq_work_members_v1500.filter(m=>m.work_id===x.id&&!m.end_at).forEach(m=>m.end_at=a.p_ended_at);return {ok:true,id:x.id,updated_at:x.updated_at}}
    if(n==='hq_work_start_v1500')return startWork(a,false);
    if(n==='hq_work_save_inputs_v1199c116'){
      const x=w(a.p_work_id);x.outputs=clone(a.p_outputs);x.yield_kg=a.p_outputs.reduce((s,o)=>s+Number(o.yield_kg),0);x.waste_kg=a.p_waste_kg;x.inputs_saved_at=new Date().toISOString();return {ok:true};
    }
    if(n==='hq_work_pause_v1199c116'){
      const x=w(a.p_work_id), paused=members(x.id).filter(m=>!m.end_at&&m.phase==='作業'&&!a.p_excluded_staff_ids.includes(m.staff_id));
      paused.forEach(m=>m.end_at=new Date().toISOString());x.pause_kind=a.p_kind;
      T.hq_work_pauses_v1199c116.push({id:'P'+T.hq_work_pauses_v1199c116.length,operation_id:a.p_operation_id,work_id:x.id,kind:a.p_kind,start_at:new Date().toISOString(),end_at:null,staff_ids:paused.map(m=>m.staff_id),resumed_staff_ids:[],excluded_staff_ids:clone(a.p_excluded_staff_ids)});return {ok:true};
    }
    if(n==='hq_work_resume_v1199c116'||n==='hq_work_resume_v1199c124'){
      const x=w(a.p_work_id), conflict=T.hq_work_members_v1500.some(m=>a.p_staff_ids.includes(m.staff_id)&&!m.end_at&&m.work_id!==x.id);
      if(conflict)throw new Error('別の作業中の人は再開できません');
      a.p_staff_ids.forEach((sid,i)=>{const s=T.hq_staff_v1500.find(q=>q.id===sid);T.hq_work_members_v1500.push({id:'R'+Date.now()+i,work_id:x.id,staff_id:sid,staff_name:s.name,team:s.team,phase:'作業',start_at:new Date().toISOString()})});
      const p=T.hq_work_pauses_v1199c116.filter(q=>q.work_id===x.id&&!q.end_at).at(-1);if(p){p.resumed_staff_ids=[...new Set([...p.resumed_staff_ids,...a.p_staff_ids])];if(p.staff_ids.every(sid=>p.resumed_staff_ids.includes(sid))){p.end_at=new Date().toISOString();x.pause_kind=''}}return {ok:true};
    }
    if(n==='hq_work_break_add_v1199c116'){
      T.hq_work_pauses_v1199c116.push({id:'B'+T.hq_work_pauses_v1199c116.length,operation_id:a.p_operation_id,work_id:a.p_work_id,kind:'休憩',start_at:a.p_start,end_at:a.p_end,staff_ids:members(a.p_work_id).filter(m=>m.phase==='作業'&&!a.p_excluded_staff_ids.includes(m.staff_id)).map(m=>m.staff_id),resumed_staff_ids:[],excluded_staff_ids:clone(a.p_excluded_staff_ids)});return {ok:true};
    }
    if(n==='hq_prep_correct_v1199c116'){
      const x=w(a.p_work_id);if(a.p_expected_updated_at!==x.updated_at)throw new Error('ほかの画面で更新されています');
      x.waste_kg=a.p_waste_kg;x.outputs=clone(a.p_outputs);x.yield_kg=a.p_outputs.reduce((s,o)=>s+Number(o.yield_kg),0);x.updated_at=new Date().toISOString();x.history.push({at:x.updated_at,by:'本社 一郎',action:'訂正',reason:a.p_reason,before:{},after:{}});return {ok:true};
    }
    return base(n,a);
  };
  window.__reader=null;
  window.Html5Qrcode=class{constructor(){}async start(_c,_cfg,fn){window.__reader=fn}async stop(){}clear(){}};
}"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class PrepWorkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/index.html"
        cls.local = urlparse(cls.url).netloc
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def app(self, role="admin"):
        context = self.browser.new_context(service_workers="block", timezone_id="Asia/Tokyo", viewport={"width": 820, "height": 1180})
        self.addCleanup(context.close)
        context.route("**/*", lambda route: route.continue_() if urlparse(route.request.url).netloc == self.local else route.abort())
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, [], "browser errors"))
        page.goto(self.url, wait_until="load")
        page.wait_for_function("()=>typeof hqWorkPage==='function' && typeof h2CorrectPrepPage==='function'")
        page.wait_for_timeout(700)
        page.evaluate(MOCK, role)
        page.evaluate(SETUP)
        return page

    @staticmethod
    def calls(page, name):
        return page.evaluate("name=>__calls.filter(c=>c.n===name)", name)

    def work_page(self, page, work_id):
        page.evaluate("id=>hqWorkPage(id)", work_id)
        page.wait_for_timeout(80)

    def test_correction_allowed_only_for_admin_and_hqworker_after_completion(self):
        for role in ("admin", "hq_worker"):
            page = self.app(role)
            self.work_page(page, "W5")
            page.get_by_role("button", name="使用原料・廃棄・出来高を訂正する", exact=True).click()
            page.locator("#c116CorrectWaste").wait_for()
            self.assertEqual(page.locator(".c116CorrectMaterial").count(), 1)
            self.assertEqual(page.locator(".c116CorrectOutput").count(), 1)
        page = self.app("hq_prep")
        self.work_page(page, "W5")
        self.assertEqual(page.get_by_role("button", name="使用原料・廃棄・出来高を訂正する", exact=True).count(), 0)
        page.evaluate("()=>h2CorrectPrepPage('W5')")
        self.assertEqual(page.locator("#c116CorrectWaste").count(), 0)

    def test_correction_validates_and_retries_same_operation_after_concurrency_error(self):
        page = self.app()
        self.work_page(page, "W5")
        page.get_by_role("button", name="使用原料・廃棄・出来高を訂正する", exact=True).click()
        page.locator("#c116CorrectReason").wait_for()
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        self.assertIn("理由", page.evaluate("()=>__alerts.at(-1)"))
        page.locator("#c116CorrectReason").fill("棚卸しで判明")
        page.get_by_role("button", name="使用原料の行を追加", exact=True).click()
        page.locator(".c116CorrectMaterial").nth(1).locator("select").select_option("L3")
        page.locator(".c116CorrectMaterial").nth(1).locator("input").fill("1")
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        self.assertIn("同じロット", page.evaluate("()=>__alerts.at(-1)"))
        page.locator(".c116CorrectMaterial").nth(1).get_by_role("button", name="この行を外す").click()
        page.locator(".c116CorrectOutput").fill("-1")
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        self.assertIn("0以上", page.evaluate("()=>__alerts.at(-1)"))
        page.locator(".c116CorrectOutput").fill("41.5")
        page.evaluate("()=>window.__rpcFailOnce='ほかの画面で更新されています'")
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_prep_correct_v1199c116').length===1")
        first = self.calls(page, "hq_prep_correct_v1199c116")[0]["a"]
        self.assertEqual(first["p_expected_updated_at"], page.evaluate("()=>__T.hq_works_v1500.find(w=>w.id==='W5').updated_at"))
        self.assertEqual(first["p_materials"], [{"lot_id": "L3", "qty": 5}])
        self.assertEqual(first["p_outputs"], [{"master_id": "PM4", "yield_kg": 41.5}])
        self.assertEqual(first["p_reason"], "棚卸しで判明")
        self.assertEqual(page.locator("#c116CorrectReason").input_value(), "棚卸しで判明")
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_prep_correct_v1199c116').length===2")
        second = self.calls(page, "hq_prep_correct_v1199c116")[1]["a"]
        self.assertEqual(second["p_operation_id"], first["p_operation_id"])
        self.assertIn("入力を訂正しました", page.locator("body").inner_text())

    def test_pause_excludes_only_checked_person_then_conflict_resume_keeps_form_for_retry(self):
        page = self.app("hq_prep")
        self.work_page(page, "W1")
        page.get_by_role("button", name="休憩", exact=True).click()
        page.locator(".c116PausePerson").first.wait_for()
        page.locator(".c116PausePerson[value='S1']").check()
        page.get_by_role("button", name="選んだ人を除いて休憩", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_pause_v1199c116')")
        pause = self.calls(page, "hq_work_pause_v1199c116")[0]["a"]
        self.assertEqual((pause["p_kind"], pause["p_excluded_staff_ids"]), ("休憩", ["S1"]))
        self.assertEqual(page.evaluate("()=>__T.hq_work_members_v1500.find(m=>m.work_id==='W1'&&m.staff_id==='S1').end_at"), None)
        self.assertIsNotNone(page.evaluate("()=>__T.hq_work_members_v1500.find(m=>m.work_id==='W1'&&m.staff_id==='S2').end_at"))
        page.evaluate("()=>{const m=__T.hq_work_members_v1500.find(x=>x.work_id==='W4');m.staff_id='S2';m.staff_name='鈴木 美咲'}")
        page.get_by_role("button", name="休憩から再開する", exact=True).click()
        page.locator(".c116PausePerson[value='S2']").wait_for()
        page.get_by_role("button", name="選んだ人で再開", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_work_resume_v1199c124').length===1")
        self.assertEqual(page.locator(".c116PausePerson[value='S2']").is_checked(), True)
        self.assertIn("別の作業中", page.evaluate("()=>__alerts.at(-1)"))
        first = self.calls(page, "hq_work_resume_v1199c124")[0]["a"]
        page.evaluate("()=>__T.hq_work_members_v1500.find(x=>x.work_id==='W4').end_at=new Date().toISOString()")
        page.get_by_role("button", name="選んだ人で再開", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_work_resume_v1199c124').length===2")
        self.assertEqual(self.calls(page, "hq_work_resume_v1199c124")[1]["a"]["p_operation_id"], first["p_operation_id"])

    def test_interruption_is_all_people_and_backdated_pause_sends_start_end_and_exclusions(self):
        page = self.app("hq_prep")
        self.work_page(page, "W1")
        page.get_by_role("button", name="中断（別の作業へ）", exact=True).click()
        self.assertEqual(page.locator(".c116PausePerson").count(), 0)
        page.get_by_role("button", name="全員の作業を中断", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_pause_v1199c116')")
        args = self.calls(page, "hq_work_pause_v1199c116")[0]["a"]
        self.assertEqual((args["p_kind"], args["p_excluded_staff_ids"]), ("中断", []))
        page.get_by_role("button", name="押し忘れた休憩を入力する", exact=True).click()
        page.locator("#c116BreakStart").fill("2026-11-10T10:00")
        page.locator("#c116BreakEnd").fill("2026-11-10T10:15")
        page.locator(".c116PausePerson[value='S1']").check()
        page.get_by_role("button", name="休憩時間を保存", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_break_add_v1199c116')")
        added = self.calls(page, "hq_work_break_add_v1199c116")[0]["a"]
        self.assertEqual(added["p_excluded_staff_ids"], ["S1"])
        self.assertLess(added["p_start"], added["p_end"])

    def test_prep_start_uses_c120_rpc_for_multiple_outputs_and_custom_output(self):
        page = self.app("hq_prep")
        page.evaluate("()=>hqPrepNew('下処理')")
        page.locator("#h2NwBody select").first.wait_for()
        page.locator("#h2NwBody select").first.select_option("L1")
        page.get_by_role("button", name="1/4芯", exact=True).click()
        page.get_by_role("button", name="1/4葉", exact=True).click()
        custom = page.locator("#h2NwCustomOutput")
        custom.fill("手入力仕掛品")
        self.assertEqual(custom.input_value(), "手入力仕掛品")
        page.get_by_role("button", name="作業台A", exact=True).click()
        page.evaluate("()=>h2NwAddStaff('S1')")
        page.get_by_role("button", name="作業開始", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_prep_start_v1199c120')")
        started = self.calls(page, "hq_prep_start_v1199c120")[0]["a"]
        self.assertEqual(started["p_lot_ids"], ["L1"])
        self.assertEqual(started["p_staff_ids"], ["S1"])
        self.assertEqual([x["master_id"] for x in started["p_outputs"][:2]], ["PMC", "PML"])
        self.assertEqual(started["p_outputs"][2]["name"], "手入力仕掛品")
        self.assertTrue(started["p_outputs"][2]["custom"])
        self.assertEqual(started["p_outputs"][2]["expiry_days"], 2)

    def test_c120_active_work_keeps_materials_people_and_break_controls(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.updated_at='2026-11-12T01:00:00Z';__T.hq_work_pauses_v1199c116.push({id:'B1',work_id:'W1',kind:'休憩',start_at:'2026-11-12T00:10:00Z',end_at:'2026-11-12T00:20:00Z',staff_ids:['S1','S2'],excluded_staff_ids:[]})}""")
        self.work_page(page, "W1")
        text = page.locator("body").inner_text()
        for label in ("作業中の原料・使用数", "原料のQRを読む", "数を手で直す", "休憩", "中断", "途中から入る人を追加", "抜ける"):
            self.assertIn(label, text)
        self.assertNotIn("清掃へ", text)
        page.locator("details.c122Manual summary").click()
        page.locator("#c112Qty_M1").fill("3")
        page.get_by_role("button", name="使用数を保存", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_save_material_qty_v1199c112')")
        self.assertEqual(self.calls(page, "hq_work_save_material_qty_v1199c112")[0]["a"]["p_qty"], 3)
        page.get_by_role("button", name="途中から入る人を追加", exact=True).click()
        page.locator("summary", has_text="その他").click()
        page.locator('.h2PickChk[data-id="S3"]').check()
        page.get_by_role("button", name="選んだ人を追加する（1名）", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_join_v1500')")
        page.get_by_role("button", name="中断（別の作業へ）", exact=True).click()
        page.get_by_role("button", name="全員の作業を中断", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_pause_v1199c116')")

    def test_c169_undo_resume_from_break(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.updated_at='2026-11-12T01:00:00Z';
          const p1=__T.hq_work_members_v1500.find(x=>x.id==='P1');p1.start_at='2026-11-12T00:00:00Z';p1.end_at='2026-11-12T00:10:00Z';p1.end_reason='休憩';
          __T.hq_work_members_v1500.push({id:'R1',work_id:'W1',staff_id:'S1',staff_name:'佐藤 花子',team:'1班',phase:'作業',start_at:'2026-11-12T00:20:00Z'});
          __T.hq_work_pauses_v1199c116.push({id:'B1',work_id:'W1',kind:'休憩',start_at:'2026-11-12T00:10:00Z',end_at:'2026-11-12T00:20:00Z',staff_ids:['S1'],resumed_staff_ids:['S1'],excluded_staff_ids:[]});
          const rpc=callRpc;callRpc=async(n,a)=>{if(n==='hq_work_resume_undo_v1199c169'){__calls.push({n,a});const x=__T.hq_works_v1500.find(q=>q.id===a.p_work_id);
            __T.hq_work_members_v1500=__T.hq_work_members_v1500.filter(m=>m.id!==a.p_member_id);x.pause_kind='休憩';x.updated_at=new Date().toISOString();
            const p=__T.hq_work_pauses_v1199c116.find(q=>q.id==='B1');p.end_at=null;p.resumed_staff_ids=[];return {ok:true,pause_kind:'休憩',reopened:true}}return rpc(n,a)};
          }""")
        self.work_page(page, "W1")
        buttons = page.locator("button.c169Undo")
        self.assertEqual(buttons.count(), 1)  # 休憩から戻った佐藤さんだけ（最初から作業の鈴木さんには出ない）
        buttons.click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_resume_undo_v1199c169')")
        a = self.calls(page, "hq_work_resume_undo_v1199c169")[0]["a"]
        self.assertEqual(a, {"p_work_id": "W1", "p_member_id": "R1", "p_expected_updated_at": "2026-11-12T01:00:00Z"})
        self.assertIn("休憩に戻しますか", page.evaluate("()=>__confirms.at(-1)"))
        page.get_by_text("佐藤 花子さんの再開を取り消しました").wait_for()
        self.assertEqual(page.locator("button.c169Undo").count(), 0)

    def test_c171_resume_from_suspend_with_new_members(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.pause_kind='中断';
          const at=new Date(Date.now()-20*60000).toISOString();
          __T.hq_work_members_v1500.filter(m=>m.work_id==='W1').forEach(m=>{m.end_at=at;m.end_reason='中断'});
          __T.hq_work_pauses_v1199c116.push({id:'B9',work_id:'W1',kind:'中断',start_at:at,end_at:null,staff_ids:['S1','S2'],resumed_staff_ids:[],excluded_staff_ids:[]});
          const rpc=callRpc;callRpc=async(n,a)=>{if(n==='hq_work_resume_swap_v1199c171'){__calls.push({n,a});const x=__T.hq_works_v1500.find(q=>q.id==='W1');x.pause_kind='';return {ok:true}}return rpc(n,a)};
          window.confirm=m=>{(window.__confirms=window.__confirms||[]).push(m);return true}}""")
        self.work_page(page, "W1")
        page.evaluate("()=>h2PauseOpen('W1','再開')")
        page.get_by_text("中断前のメンバー（戻る人にチェック）").wait_for()
        self.assertEqual(page.locator(".c171Back").count(), 2)
        self.assertEqual(page.locator("#c171Pick .h2PickAdd").count(), 0)  # 追加ボタンは出さない（再開で一緒に入る）
        self.assertEqual(page.locator("#c171Pick input.h2PickChk[data-id='S1']").count(), 0)  # 中断前の人は「新しく入る人」に出ない
        page.locator(".c171Back[value='S2']").uncheck()
        page.locator("#c171Pick details", has_text="2班").locator("summary").click()
        page.locator("#c171Pick input.h2PickChk[data-id='S3']").check()
        page.locator("button", has_text="この人たちで再開する").click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_resume_swap_v1199c171')")
        a = [c for c in self.calls(page, "hq_work_resume_swap_v1199c171")][0]["a"]
        self.assertEqual((a["p_work_id"], a["p_back_staff_ids"], a["p_new_staff_ids"]), ("W1", ["S1"], ["S3"]))
        msg = page.evaluate("()=>window.__confirms.at(-1)")
        self.assertIn("戻る人：佐藤 花子", msg); self.assertIn("新しく入る人：高橋 由美", msg); self.assertIn("戻らない人（中断した時刻で抜けた扱い）：鈴木 美咲", msg)
        page.get_by_text("再開しました（2名）").wait_for()

    def test_c120_end_requires_saved_materials_and_active_people(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.updated_at='2026-11-12T01:00:00Z'}""")
        self.work_page(page, "W1")
        page.locator("details.c122Manual summary").click()
        page.locator("#c112Qty_M1").fill("3")
        page.get_by_role("button", name="作業終了して日報へ", exact=True).click()
        self.assertIn("先に", page.evaluate("()=>__alerts.at(-1)"))
        self.assertEqual(self.calls(page, "hq_prep_end_v1199c120"), [])
        page.get_by_role("button", name="使用数を保存", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_save_material_qty_v1199c112')")
        saved = self.calls(page, "hq_work_save_material_qty_v1199c112")[0]["a"]
        page.get_by_role("button", name="作業終了して日報へ", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_prep_end_v1199c120')")
        ended = self.calls(page, "hq_prep_end_v1199c120")[0]["a"]
        self.assertNotEqual(ended["p_expected_updated_at"], "2026-11-12T01:00:00Z")
        self.assertEqual(ended["p_work_id"], saved["p_work_id"])

        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.pause_kind='中断'}""")
        # c137: 休憩中でも終了できる（休憩中の人は休憩に入った時刻で抜ける）。止めるのは「中断」中だけ
        self.work_page(page, "W1")
        self.assertTrue(page.locator("#c120EndButton").is_disabled())
        page.evaluate("()=>h2C120End('W1','x')")
        page.wait_for_function("()=>__alerts.length>0")
        self.assertIn("再開", page.evaluate("()=>__alerts.at(-1)"))
        self.assertEqual(self.calls(page, "hq_prep_end_v1199c120"), [])

    def test_c203_end_precheck_names_member_and_time(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';const m=__T.hq_work_members_v1500.find(x=>x.work_id==='W1'&&x.staff_id==='S2');m.start_at=new Date(Date.now()+30*60000).toISOString()}""")
        self.work_page(page, "W1")
        page.get_by_role("button", name="作業終了して日報へ", exact=True).click()
        page.wait_for_function("()=>__alerts.length>0")
        msg = page.evaluate("()=>__alerts.at(-1)")
        self.assertIn("鈴木 美咲さんの入った時刻", msg)
        self.assertIn("時間を直す", msg)
        self.assertEqual(self.calls(page, "hq_prep_end_v1199c120"), [])

    def test_c120_end_retry_and_start_custom_field_are_stable(self):
        page = self.app("hq_prep")
        page.evaluate("""()=>{const w=__T.hq_works_v1500.find(x=>x.id==='W1');w.c120_flow=true;w.review_status='draft';w.updated_at='2026-11-12T01:00:00Z'}""")
        self.work_page(page, "W1")
        page.evaluate("""()=>{let n=0;const base=callRpc;callRpc=async(name,args)=>{if(name==='hq_prep_end_v1199c120'&&n++===0){window.__firstEnd=JSON.parse(JSON.stringify(args));throw new Error(JSON.stringify({code:'P0001',message:'時刻を直してください'}))}return base(name,args)}}""")
        page.get_by_role("button", name="作業終了して日報へ", exact=True).click()
        page.wait_for_function("()=>__alerts.length>0")
        # c203：終了時刻が作業の開始より前だと画面で止まるので、開始（45分前）より後で、最初とは違う時刻にする
        first_local = page.locator("#c120EndedAt").input_value()
        import datetime as _dt
        jst_now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9)))
        retry_local = (jst_now - _dt.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")
        if retry_local == first_local:
            retry_local = (jst_now - _dt.timedelta(minutes=11)).strftime("%Y-%m-%dT%H:%M")
        page.locator("#c120EndedAt").fill(retry_local)
        page.get_by_role("button", name="作業終了して日報へ", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_prep_end_v1199c120').length===1")
        second = self.calls(page, "hq_prep_end_v1199c120")[0]["a"]
        first = page.evaluate("()=>__firstEnd")
        self.assertNotEqual(first["p_operation_id"], second["p_operation_id"])
        self.assertNotEqual(first["p_ended_at"], second["p_ended_at"])

        page = self.app("hq_prep")
        page.evaluate("()=>hqPrepNew('下処理')")
        page.locator("#h2NwBody select").first.select_option("L1")
        page.get_by_role("button", name="作業台A", exact=True).click()
        page.evaluate("()=>h2NwAddStaff('S1')")
        custom = page.locator("#h2NwCustomOutput")
        custom.fill("手入力だけ")
        self.assertFalse(page.locator("#h2NwStart").is_disabled())
        page.evaluate("""()=>{let n=0;const base=callRpc;callRpc=async(name,args)=>{if(name==='hq_prep_start_v1199c120'&&n++===0)throw new Error('network');return base(name,args)}}""")
        page.get_by_role("button", name="作業開始", exact=True).click()
        page.wait_for_function("()=>__alerts.some(a=>a.includes('通信できませんでした'))")  # c203：英語の network は分かる言葉で出す
        page.get_by_role("button", name="作業開始", exact=True).click()
        page.wait_for_function("()=>__calls.filter(c=>c.n==='hq_prep_start_v1199c120').length===1")
        started = self.calls(page, "hq_prep_start_v1199c120")[0]["a"]
        self.assertEqual(started["p_outputs"][0]["name"], "手入力だけ")
        self.assertTrue(started["p_outputs"][0]["custom"])

    def test_multiple_output_input_uses_new_save_rpc_and_total_yield(self):
        page = self.app("hq_prep")
        self.work_page(page, "W3")
        fields = page.locator(".h2OutputQty")
        self.assertEqual(fields.count(), 2)
        fields.nth(0).fill("12.5")
        fields.nth(1).fill("7.5")
        page.locator(".h2MatQty").fill("8")
        self.assertEqual(page.locator("#h2Waste").input_value(), "60")
        page.get_by_role("button", name="保存して ⑨ 清掃へ", exact=True).click()
        page.wait_for_function("()=>__calls.some(c=>c.n==='hq_work_save_inputs_v1199c116')")
        args = self.calls(page, "hq_work_save_inputs_v1199c116")[0]["a"]
        self.assertEqual(args["p_outputs"], [{"master_id": "PM1", "yield_kg": 12.5}, {"master_id": "PM2", "yield_kg": 7.5}])
        self.assertEqual(page.evaluate("()=>__T.hq_works_v1500.find(w=>w.id==='W3').yield_kg"), 20)

    def test_time_reports_allocate_shared_work_by_output_yield(self):
        page = self.app()
        result = page.evaluate("""()=>{
          const works=[{id:'P',kind:'下処理',work_date:'2026-11-01',confirm_status:'確定',yield_kg:100,
            outputs:[{name:'芯',yield_kg:25},{name:'葉',yield_kg:75}]}];
          const mem=[{work_id:'P',staff_id:'S1',staff_name:'A',team:'1班',phase:'作業',start_at:'2026-11-01T00:00:00Z',end_at:'2026-11-01T01:00:00Z'}];
          const time=__h2.workTimeSummary(works,mem).perTask;
          const compare=__h2.workCompare(works,mem).prod;
          return {core:time.get('下処理（芯）').min,leaf:time.get('下処理（葉）').min,
            ccore:compare.get('芯').get('S1').min,cleaf:compare.get('葉').get('S1').min,
            kg:compare.get('葉').get('S1').kg};
        }""")
        self.assertEqual(result, {"core": 15, "leaf": 45, "ccore": 15, "cleaf": 45, "kg": 75})


    def test_partial_resume_keeps_remaining_people_available(self):
        page = self.app("hq_prep")
        self.work_page(page, "W1")
        page.get_by_role("button", name="休憩", exact=True).click()
        page.locator(".c116PausePerson").first.wait_for()
        page.get_by_role("button", name="選んだ人を除いて休憩", exact=True).click()
        page.get_by_role("button", name="休憩から再開する", exact=True).click()
        page.locator(".c116PausePerson[value='S2']").uncheck()
        page.get_by_role("button", name="選んだ人で再開", exact=True).click()
        page.get_by_role("button", name="休憩から再開する", exact=True).wait_for()
        self.assertEqual(page.get_by_role("button", name="作業終了", exact=True).count(), 0)
        page.get_by_role("button", name="休憩から再開する", exact=True).click()
        page.locator(".c116PausePerson[value='S2']").wait_for()
        self.assertEqual(page.locator(".c116PausePerson[value='S1']").count(), 0)
        page.get_by_role("button", name="選んだ人で再開", exact=True).click()
        page.get_by_role("button", name="作業終了", exact=True).wait_for()
        calls = self.calls(page, "hq_work_resume_v1199c124")
        self.assertEqual([c["a"]["p_staff_ids"] for c in calls], [["S1"], ["S2"]])
        self.assertNotEqual(calls[0]["a"]["p_operation_id"], calls[1]["a"]["p_operation_id"])

    def test_confirmed_work_still_has_cancel_and_guides_match_permissions(self):
        page = self.app("hq_worker")
        page.evaluate("()=>hqPrepConfirmPage('W5')")
        page.get_by_role("button", name="訂正を保存する", exact=True).wait_for()
        page.get_by_text("この下処理を取り消す", exact=True).click()
        self.assertEqual(page.get_by_role("button", name="取り消す", exact=True).count(), 1)
        guides = page.evaluate("""()=>Object.fromEntries(['admin','hq_worker','hq_prep'].map(r=>[
          r,V195_ROLE_GUIDES[r].sections.map(s=>s.title)]))""")
        for role, titles in guides.items():
            self.assertIn("下処理で休憩・中断・再開する", titles)
            self.assertIn("同じ原料から複数の仕掛品を作る", titles)
            self.assertEqual("下処理の使用原料・廃棄・出来高を訂正する" in titles, role != "hq_prep")

    def test_pause_preserves_unsaved_materials_and_correction_rejects_unsuccessful_result(self):
        page = self.app("hq_prep")
        self.work_page(page, "W1")
        page.locator("#c112Materials input").first.fill("9")
        page.get_by_role("button", name="休憩", exact=True).click()
        page.wait_for_function("()=>__alerts.length>0")
        self.assertIn("先に", page.evaluate("()=>__alerts.at(-1)"))
        self.assertEqual(page.locator(".c116PausePerson").count(), 0)
        page = self.app("hq_worker")
        page.evaluate("()=>h2CorrectPrepPage('W5')")
        page.locator("#c116CorrectReason").fill("訂正")
        page.evaluate("""()=>{const base=callRpc;callRpc=async(n,a)=>n==='hq_prep_correct_v1199c116'?
          {ok:false,conflict:true,message:'内容が変わりました'}:base(n,a)}""")
        page.get_by_role("button", name="訂正を保存する", exact=True).click()
        page.wait_for_function("()=>__alerts.includes('内容が変わりました')")
        self.assertEqual(page.locator("#c116CorrectReason").input_value(), "訂正")
        self.assertNotIn("入力を訂正しました", page.locator("body").inner_text())

    def report_fixture(self, page):
        page.evaluate("""()=>{
          __T.hq_works_v1500=[{id:'PAIR',kind:'下処理',task_name:'下処理',work_date:'2026-11-01',
            status:'完了',confirm_status:'確定',raw_item_name:'キャベツ',product_name:'1/4芯・1/4葉',
            prep_master_id:'PMC',expiry_days:3,started_at:'2026-11-01T00:00:00Z',inputs_saved_at:'2026-11-01T01:00:00Z',
            waste_kg:10,yield_kg:100,outputs:[{master_id:'PMC',name:'1/4芯',expiry_days:1,yield_kg:25},
              {master_id:'PML',name:'1/4葉',expiry_days:3,yield_kg:75}]}];
          __T.hq_work_members_v1500=[{id:'PAIR1',work_id:'PAIR',staff_id:'S1',staff_name:'仮の作業者',
            phase:'作業',start_at:'2026-11-01T00:00:00Z',end_at:'2026-11-01T00:20:00Z'},
            {id:'PAIR2',work_id:'PAIR',staff_id:'S1',staff_name:'仮の作業者',phase:'作業',
              start_at:'2026-11-01T00:30:00Z',end_at:'2026-11-01T01:00:00Z'}];
          __T.hq_work_materials_v1500=[{id:'PAIR_M',work_id:'PAIR',lot_id:'L1',lot_no:'仮ロット',
            item_name:'キャベツ',unit:'kg',qty:110}];
          __T.hq_work_pauses_v1199c116=[];
        }""")

    def test_actual_excel_downloads_have_individual_products_and_no_double_count(self):
        page = self.app("hq_worker")
        self.report_fixture(page)
        with page.expect_download() as event:
            page.evaluate("()=>h2ExcelOut('yield','2026-11')")
        self.assertIsNone(event.value.failure())
        sheets = read_xlsx(Path(event.value.path()).read_bytes())
        self.assertEqual(event.value.suggested_filename, "本社_歩留まり_2026年11月.xlsx")
        report = sheets["製造日報"]
        self.assertEqual([row[2] for row in report[1:]], ["1/4芯", "1/4葉"])
        # c136: 「使用原料kgの区分」の列が増えたので、出来高・廃棄は1つ右
        self.assertEqual(report[0][5], "使用原料kgの区分")
        self.assertEqual([row[6] for row in report[1:]], [25, 75])
        self.assertEqual([row[7] for row in report[1:]], [2.5, 7.5])
        self.assertEqual([row[-1] for row in report[1:]], [12.5, 37.5])
        self.assertEqual(sum(row[4] for row in report[1:]), 110)
        self.assertEqual(sum(row[-1] for row in report[1:]), 50)
        self.assertIn("9月", next(v for k, v in sheets.items() if "年度の推移" in k)[0])
        with page.expect_download() as event:
            page.evaluate("()=>h2ExcelOut('worktime','2026-11')")
        self.assertIsNone(event.value.failure())
        sheets = read_xlsx(Path(event.value.path()).read_bytes())
        tasks = sheets["作業ごと"]
        self.assertEqual([row[-1] for row in tasks[1:]], [12.5, 37.5])
        comparison = sheets["個人の比較（下処理）"]
        self.assertEqual([row[0] for row in comparison[1:]], ["1/4芯", "1/4葉"])
        self.assertEqual([row[4] for row in comparison[1:]], [12.5, 37.5])
        self.assertEqual([row[5] for row in comparison[1:]], [25, 75])
        self.assertEqual(sheets["人ごと"][1][3], 50)
        self.assertEqual(page.evaluate("()=>__alerts"), [])

    def test_real_label_pdf_has_separate_product_names_and_expiries(self):
        page = self.app("hq_worker")
        self.report_fixture(page)
        self.work_page(page, "PAIR")
        page.evaluate("""()=>{const input=document.createElement('input');input.id='h2LabelN';input.value='2';
          document.body.appendChild(input);window.__labelPages=[];
          const original=html2canvas;window.html2canvas=async(el,opts)=>{
            __labelPages.push({names:[...el.querySelectorAll('.nm')].map(n=>n.textContent),
              dates:[...el.querySelectorAll('td.ex')].map(n=>n.textContent),
              fits:[...el.querySelectorAll('.lab')].every(n=>n.scrollHeight<=n.clientHeight)});
            return original(el,opts)};
        }""")
        page.evaluate("()=>h2PrintLabel('PAIR',false)")
        link = page.locator("#h2PdfStatus a[download]")
        link.wait_for(timeout=30000)
        with page.expect_download() as event:
            link.click()
        data = Path(event.value.path()).read_bytes()
        self.assertIsNone(event.value.failure())
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", data)), 2)
        pages = page.evaluate("()=>__labelPages")
        self.assertEqual([p["names"] for p in pages], [["1/4芯"] * 2, ["1/4葉"] * 2])
        self.assertTrue(all("11月2日" in d for d in pages[0]["dates"]))
        self.assertTrue(all("11月4日" in d for d in pages[1]["dates"]))
        self.assertTrue(all(p["fits"] for p in pages))
        self.assertEqual(page.evaluate("()=>__alerts"), [])


if __name__ == "__main__":
    unittest.main()
