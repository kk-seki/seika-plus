"""c193：callRpc を1回だけ定義し、前の14回の上書きは登録した層として同じ順で重なる。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C193Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h = type("Q", (SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(h, directory=str(ROOT)))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/index.html"
        cls.pw = sync_playwright().start(); cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.srv.shutdown()

    def open_app(self, role="admin"):
        ctx = self.browser.new_context(service_workers="block", timezone_id="Asia/Tokyo")
        local = urlparse(self.url).netloc
        ctx.route("**/*", lambda r: r.continue_() if urlparse(r.request.url).netloc == local else r.abort())
        page = ctx.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(self.url, wait_until="load")
        page.wait_for_function("()=>typeof qrCreatePage==='function'")
        page.wait_for_timeout(500)
        page.evaluate(MOCK, role)
        self.addCleanup(ctx.close)
        self.addCleanup(lambda: self.assertEqual(errs, []))
        return page

    EXPECT = ["v186-認証とclerk", "v192-出庫履歴の予備", "v199-認証の再試行", "v1209-書き込み後にキャッシュを捨てる", "v1210-書き込み後に記憶を捨てる",
              "v1215-書き込み後に選択を捨てる", "hq-本社への出庫の知らせ", "c52-規格別のまとめ出庫", "c64-日報の廃棄", "c86-大型容器の総重量",
              "c50-本社便の情報", "v1310-規格別ロット", "v1240-履歴は変わった分だけ", "c236-廃棄報告書", "c238-容器の種類"]

    def test_layers_in_load_order(self):
        page = self.open_app("admin")
        ids = page.evaluate("()=>seikaRpcLayerIds()")
        self.assertEqual(sorted(ids), sorted(self.EXPECT))
        self.assertEqual(len(ids), 15)   # c236・c238 で1つずつ追加
        # 読み込み順（index.html の順）と同じ：前の版の上書きの順番
        self.assertEqual(ids[0], "v186-認証とclerk")
        self.assertLess(ids.index("v192-出庫履歴の予備"), ids.index("v1240-履歴は変わった分だけ"))
        self.assertLess(ids.index("hq-本社への出庫の知らせ"), ids.index("c50-本社便の情報"))
        self.assertLess(ids.index("c52-規格別のまとめ出庫"), ids.index("c86-大型容器の総重量"))

    def test_chain_behaves_like_before(self):
        # 架空のデータ（mock_hq.js）は callRpc を丸ごと差し替えるので、層の重なり（seikaRpcRun）を直接呼んで確かめる
        page = self.open_app("admin")
        got = page.evaluate("""async()=>{const calls=[];const base=seikaRpcFetch;const at=authToken;authToken=()=>'t';
          seikaRpcFetch=async(n,a)=>{calls.push(n);if(n==='list_qr_outbound_history_v1144')throw new Error('x');if(n==='update_app_state_if_version_v187')return{ok:true,v:187};return{ok:true,n}};
          const chain=(...a)=>seikaRpcRun(SEIKA_RPC_LAYERS.length-1,null,a);const out={};
          out.plain=await chain('list_market_mtg_v1199c188',{p_weeks:1});
          out.v187=await chain('update_app_state_if_version',{p_id:'s'});
          let fb=null;try{fb=await chain('list_qr_outbound_history_v1144',{p_limit:1})}catch(e){fb='ERR:'+e.message}
          out.fallbackType=typeof fb;
          const below=seikaRpcCurrent();out.direct=await below('list_market_mtg_v1199c188',{});
          seikaRpcFetch=base;authToken=at;return {out,calls}}""")
        o = got["out"]
        self.assertEqual(o["plain"], {"ok": True, "n": "list_market_mtg_v1199c188"})
        self.assertEqual(o["v187"], {"ok": True, "v": 187})  # v186 の層で _v187 に読み替える
        self.assertNotEqual(o["fallbackType"], "string")       # v192 の層で失敗しても予備の処理に回る
        self.assertIn("update_app_state_if_version_v187", got["calls"])
        self.assertEqual(o["direct"]["ok"], True)

    def test_callrpc_defined_once(self):
        import re
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            s = p.read_text(encoding='utf-8')
            n += len(re.findall(r'(?<![\w.])callRpc\s*=\s*(async\s+)?function', s))
        self.assertEqual(n, 0, "callRpc を上書きせず、seikaRpcLayer で層として登録してください")


    def test_c194_qrhome_layers(self):
        """c194：qrHome も1回だけ定義し、21個の上書きを層として登録（読み込み順）。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrHome')")
        self.assertEqual(len(ids), 23)  # c222・c238 で1つずつ追加
        self.assertEqual(ids[0], "02-core:v199QrHomeCore")
        self.assertEqual(ids[-2], "45-c222-storage-check:c222QrHomeBase")
        self.assertEqual(ids[-1], "52-c238-container-kind:c238QrHomeBase")
        self.assertTrue(page.evaluate("()=>typeof seikaBase_qrHome==='function'&&window.qrHome===qrHome"))
        page.evaluate("()=>qrHome()")
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate("()=>currentScreen"), "qrHome")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrHome\s*=\s*(async\s+)?function', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c199_home_layers(self):
        """c199：home も1回だけ定義し、14個の上書きを層として登録（読み込み順）。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('home')")
        self.assertEqual(len(ids), 17)  # c222・c236・c237 で1つずつ追加
        self.assertEqual(ids[0], "02-core:v195HomeCore")
        self.assertEqual(ids[-3], "45-c222-storage-check:c222HomeBase")
        self.assertEqual(ids[-2], "50-c236-waste-report:c236HomeBase")
        self.assertEqual(ids[-1], "51-c237-capacity:c237HomeBase")
        self.assertTrue(page.evaluate("()=>typeof seikaBase_home==='function'&&window.home===home"))
        page.evaluate("()=>home()")
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate("()=>currentScreen"), "home")
        self.assertGreater(page.evaluate("()=>document.querySelectorAll('button').length"), 3)
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?home\s*=\s*(async\s+)?function', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c200_account_menu_layers(self):
        """c200：accountMenu も1回だけ定義し、12個の上書きを層として登録（読み込み順）。メニューが開き、後の版のボタンも出る。"""
        import re
        page = self.open_app("admin")
        ids = page.evaluate("()=>seikaLayerIds('accountMenu')")
        self.assertEqual(len(ids), 12)
        self.assertEqual(ids[0], "02-core:v161AccountMenuCore")
        self.assertEqual(ids[-1], "39-c168-usage:menuBase")
        self.assertTrue(page.evaluate("()=>typeof seikaBase_accountMenu==='function'&&window.accountMenu===accountMenu"))
        page.evaluate("()=>accountMenu()")
        page.wait_for_selector('.menu')
        page.wait_for_timeout(300)
        self.assertGreater(page.locator('.menu button').count(), 3)
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?accountMenu\s*=\s*(async\s+)?function', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c201_page_shell_layers(self):
        """c201：pageShell も1回だけ定義し、11個の上書きを層として登録（読み込み順）。画面の枠が出る。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('pageShell')")
        self.assertEqual(len(ids), 11)
        self.assertEqual(ids[0], "02-core:v161PageShellCore")
        self.assertEqual(ids[-1], "03-inventory:shell")
        self.assertTrue(page.evaluate("()=>typeof seikaBase_pageShell==='function'&&window.pageShell===pageShell"))
        page.evaluate("()=>pageShell('テスト画面','説明','<p id=\"c201Body\">本文</p>')")
        page.wait_for_selector('#c201Body')
        self.assertIn('テスト画面', page.locator('body').inner_text())
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?pageShell\s*=\s*(async\s+)?function', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c204_qr_save_layers(self):
        """c204：qrSaveLotMovement も1回だけ定義。前の版に戻す書き方（f=X）も層になり、出庫・廃棄の保存が届く。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrSaveLotMovement')")
        self.assertEqual(len(ids), 16)  # c222・c225・c242 で1つずつ追加
        self.assertEqual(ids[0], "02-core:v161QrSaveLotMovementCore")
        self.assertEqual(ids[-1], "52-c238-container-kind:c242MoveBase")
        self.assertEqual(ids.count("02-core:reset:v136QrSaveLotMovementCore"), 2)
        page.evaluate("""()=>{window.__log=[];window.alert=()=>{};window.confirm=()=>true;
          __T.qr_lots=[{id:'11111111-1111-1111-1111-111111111111',qr_key:'QK1',lot_no:'L1',item_name:'キャベツ',supplier:'冨田農園',container_type:'ダンボール',unit:'ケース',pack_weight:'10kg',received_qty:20,current_qty:20,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:ymdKey(new Date())}];
          const b=callRpc;callRpc=async(n,a)=>{__log.push(n);if(n==='apply_qr_lot_operation')return {ok:true,current_qty:18,lot:{...__T.qr_lots[0],current_qty:18}};return b(n,a)}}""")
        page.evaluate("()=>qrOperationLotPage('waste','QK1')")
        page.wait_for_timeout(800)
        page.evaluate("""()=>{for(const e of document.querySelectorAll('input[type=number],input[inputmode=decimal],input[inputmode=numeric]'))if(!e.value){e.value='2';e.dispatchEvent(new Event('input',{bubbles:true}))}
          for(const s of document.querySelectorAll('select'))if(!s.value&&s.options.length>1){s.value=s.options[1].value;s.dispatchEvent(new Event('change',{bubbles:true}))}}""")
        page.evaluate("()=>qrSaveLotMovement('waste','QK1')")
        page.wait_for_function("()=>__log.includes('apply_qr_lot_operation')")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrSaveLotMovement\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c205_qr_save_lot_layers(self):
        """c205：qrSaveLot（QR入庫の保存）も1回だけ定義。仕入先・単協の確認（c130）も層として最後に重なり、保存が届く。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrSaveLot')")
        self.assertEqual(len(ids), 12)   # c238 で1つ追加（容器の種類の確認）
        self.assertEqual(ids[0], "02-core:v161QrSaveLotCore")
        self.assertEqual(ids[-3], "03-inventory:v1310SaveLotBase")
        self.assertEqual(ids[-2], "27-c130-party-gap:c130WrapSave")
        self.assertEqual(ids[-1], "52-c238-container-kind:c238SaveBase")
        self.assertTrue(page.evaluate("()=>window.qrSaveLot===qrSaveLot&&typeof seikaBase_qrSaveLot==='function'"))
        page.evaluate("""()=>{window.__log=[];window.alert=()=>{};window.confirm=()=>true;__T.qr_lots=[];
          const b=callRpc;callRpc=async(n,a)=>{__log.push(n);if(n==='set_qr_party_name_v1280')return {ok:true};if(n==='create_qr_lot_v185')return {ok:true,lot:{id:'22222222-2222-2222-2222-222222222222',qr_key:'NEWQ',lot_no:'L-NEW',item_name:'キャベツ',current_qty:10,unit:'ケース',status:'在庫あり'}};return b(n,a)}}""")
        page.evaluate("()=>qrCreatePage()")
        page.wait_for_timeout(800)
        page.evaluate("""()=>{const set=(id,v)=>{const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))};
          set('qrItemName','キャベツ');set('qrSupplier','冨田農園');set('qrOrigin','茨城');set('qrQty','10');set('qrPackWeight','10');
          for(const s of document.querySelectorAll('select'))if(!s.value&&s.options.length>1){s.value=s.options[1].value;s.dispatchEvent(new Event('change',{bubbles:true}))}}""")
        page.evaluate("()=>qrSaveLot()")
        page.wait_for_function("()=>__log.includes('create_qr_lot_v185')")
        self.assertLess(page.evaluate("()=>__log.indexOf('set_qr_party_name_v1280')"), page.evaluate("()=>__log.indexOf('create_qr_lot_v185')"))
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrSaveLot\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c206_qr_create_page_layers(self):
        """c206：qrCreatePage（QR入庫の画面）も1回だけ定義し、9個の上書きを層として登録。画面が開き、入力欄がそろう。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrCreatePage')")
        self.assertEqual(len(ids), 10)   # c232で写真読み取りのボタンを足す層が1つ増えた
        self.assertEqual(ids[0], "02-core:v1111QrCreatePageCore")
        self.assertEqual(ids[-2], "07-c56-qr-storage:c56CreateBase")
        self.assertEqual(ids[-1], "48-c232-label-read:c232CreateBase")
        page.evaluate("()=>qrCreatePage()")
        page.wait_for_selector('#qrItemName')
        for sel in ('#qrReceivedDate', '#qrPurchaseStaff', '#qrContainerType', '#qrQty', '#qrSupplier', '#qrOrigin'):
            self.assertEqual(page.locator(sel).count(), 1, sel)
        self.assertEqual(page.evaluate("()=>currentScreen"), "qrCreatePage")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrCreatePage\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c207_qr_operation_lot_page_layers(self):
        """c207：qrOperationLotPage（出庫・廃棄・実数調整の画面）も1回だけ定義。11個の層（前の版に戻す2個を含む）。画面とボタンが出る。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrOperationLotPage')")
        self.assertEqual(len(ids), 13)  # c222・c225 で1つずつ追加
        self.assertEqual(ids[0], "02-core:v161QrOperationLotPageCore")
        self.assertEqual(ids.count("02-core:reset:v136QrOperationLotPageCore"), 2)
        self.assertEqual(ids[-1], "46-c225-sai-runs:c225OpBase")
        page.evaluate("""()=>{__T.qr_lots=[{id:'11111111-1111-1111-1111-111111111111',qr_key:'QK1',lot_no:'L1',item_name:'キャベツ',supplier:'冨田農園',container_type:'ダンボール',unit:'ケース',pack_weight:'10kg',received_qty:20,current_qty:20,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:'2026-12-01'}]}""")
        for kind, label in (('out', '出庫を登録'), ('waste', '廃棄を登録'), ('adjust', '実数調整を登録')):
            page.evaluate("k=>qrOperationLotPage(k,'QK1')", kind)
            page.wait_for_selector(f'button:has-text("{label}")')
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrOperationLotPage\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c208_inventory_count_page_layers(self):
        """c208：inventoryCountPage（棚卸しの入力画面）も1回だけ定義し、9個の上書きを層として登録。月末棚卸しと旧仕様の閲覧が開く。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('inventoryCountPage')")
        self.assertEqual(len(ids), 9)
        self.assertEqual(ids[0], "02-core:v120InventoryCountPageCore")
        self.assertEqual(ids[-1], "03-inventory:v188InventoryCountPageLegacy")
        page.evaluate("""()=>{db.inventoryCounts={sessions:[{id:'S1',room:'room2',status:'入力中',monthEndMode:V188_COUNT_MODE,targetMonth:'2026-11',entries:{},lines:[],createdAt:'2026-12-01T00:00:00Z',updatedAt:'2026-12-01T00:00:00Z'},
          {id:'S2',room:'room3',status:'入力中',entries:{},lines:[],createdAt:'2026-12-01T00:00:00Z',updatedAt:'2026-12-01T00:00:00Z'}]};inventoryCountPage('S1')}""")
        page.wait_for_function("()=>currentScreen==='v188CountPage'&&document.body.innerText.includes('2026年11月末')")
        page.evaluate("()=>inventoryCountPage('S2')")
        page.wait_for_function("()=>document.body.innerText.includes('閲覧専用')")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?inventoryCountPage\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c209_qr_auto_fill_staff_layers(self):
        """c209：qrAutoFillStaff（品目から仕入れ担当を自動で入れる）も1回だけ定義し、8個の上書きを層として登録。品目を選ぶと担当が入る。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('qrAutoFillStaff')")
        self.assertEqual(len(ids), 8)
        self.assertEqual(ids[-1], "07-c56-qr-storage:c56FillBase")
        page.evaluate("()=>qrCreatePage()")
        page.wait_for_selector('#qrItemName')
        page.evaluate("""()=>{const e=document.getElementById('qrItemName');e.value='キャベツ';e.dispatchEvent(new Event('change',{bubbles:true}));qrAutoFillStaff()}""")
        page.wait_for_function("()=>document.getElementById('qrPurchaseStaff').value!==''")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?qrAutoFillStaff\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c210_confirm_inventory_count_layers(self):
        """c210：confirmInventoryCount（棚卸しの確定）も1回だけ定義。確定のあとの履歴保存（v1235）も層として最後に重なる。"""
        import re
        page = self.open_app("worker")
        ids = page.evaluate("()=>seikaLayerIds('confirmInventoryCount')")
        self.assertEqual(len(ids), 8)
        self.assertEqual(ids[0], "02-core:v161ConfirmInventoryCountCore")
        self.assertEqual(ids[-1], "03-inventory:v1235SaveHistoryAfterCount")
        self.assertTrue(page.evaluate("()=>window.confirmInventoryCount===confirmInventoryCount"))
        page.evaluate("""()=>{window.__log=[];window.alert=()=>{};window.confirm=()=>true;historyTablesReady=true;window.saveHistoryTablesNow=async()=>{__log.push('history')};
          db.inventoryCounts={sessions:[{id:'S2',room:'room3',status:'入力完了',entries:{},lines:[],createdAt:'2026-12-01T00:00:00Z',updatedAt:'2026-12-01T00:00:00Z'}]}}""")
        page.evaluate("()=>confirmInventoryCount('S2')")
        page.wait_for_function("()=>__log.includes('history')")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?confirmInventoryCount\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c211_nav_layers(self):
        """c211：setScreen（画面の記録）と goBack（戻る）も1回だけ定義。層として登録し、戻るが1つ前の画面へ戻る。"""
        import re
        page = self.open_app("worker")
        self.assertEqual(len(page.evaluate("()=>seikaLayerIds('setScreen')")), 6)
        self.assertEqual(len(page.evaluate("()=>seikaLayerIds('goBack')")), 6)
        page.evaluate("()=>{home();qrHome();qrCreatePage()}")
        page.wait_for_function("()=>currentScreen==='qrCreatePage'")
        page.evaluate("()=>goBack()")
        page.wait_for_function("()=>currentScreen==='qrHome'")
        page.evaluate("()=>goBack()")
        page.wait_for_function("()=>currentScreen==='home'")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?(setScreen|goBack)\s*=', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c212_role_payload_and_trimming_layers(self):
        """c212：v188RolePayload（保存する中身の作り方）と v1115RenderTrimming（日報の画面）も1回だけ定義。
        保存の中身は役割ごとに前と同じ決まり（事務は廃棄と操作記録だけ、本社は空、履歴の表を読めていれば記録は入れない）。"""
        import re
        page = self.open_app("worker")
        self.assertEqual(len(page.evaluate("()=>seikaLayerIds('v188RolePayload')")), 7)
        self.assertEqual(len(page.evaluate("()=>seikaLayerIds('v1115RenderTrimming')")), 7)  # c217 で1つ追加
        keys = page.evaluate("""()=>{const p=JSON.parse(JSON.stringify(cloudPayloadBase()));p.records=[{id:'r1'}];p.wasteRecords=[{id:'w1'}];p.movements=[{id:'m1'}];p.operationLogs=[{id:'o'}];
          const k=(ro,ready)=>{historyTablesReady=ready;return Object.keys(v188RolePayload(JSON.parse(JSON.stringify(p)),ro)).sort()};
          return {clerk:k('clerk',true),hq:k('hq_worker',true),adminReady:k('admin',true),adminNot:k('admin',false)}}""")
        self.assertEqual(keys['clerk'], ['operationLogs', 'wasteRecords'])
        self.assertEqual(keys['hq'], [])
        self.assertNotIn('records', keys['adminReady'])
        self.assertIn('records', keys['adminNot'])
        page.evaluate("()=>trimmingPage()")
        page.wait_for_selector('#trimWorkDate')
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?(v188RolePayload|v1115RenderTrimming)\s*=(?!=)', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c213_language_layers(self):
        """c213：言葉の切り替え（v138T・v138TextNode・v138TranslateScreen・v138LanguageSwitchHtml・v138RestoreLanguage）も1回だけ定義。
        ベトナム語・インドネシア語の人の画面が訳される。"""
        import re
        page = self.open_app("worker")
        for f in ('v138T', 'v138TextNode', 'v138TranslateScreen', 'v138LanguageSwitchHtml', 'v138RestoreLanguage'):
            self.assertGreaterEqual(len(page.evaluate(f"()=>seikaLayerIds('{f}')")), 4, f)
        page.evaluate("()=>{const u=Object.entries(V202_USER_LANGS);db.userId=(u.find(x=>x[1]==='vi')||[])[0];qrCreatePage()}")
        page.wait_for_function("()=>document.body.innerText.includes('Nhập hàng QR')")
        page.evaluate("()=>{const u=Object.entries(V202_USER_LANGS);db.userId=(u.find(x=>x[1]==='id')||[])[0];qrHome()}")
        page.wait_for_function("()=>document.body.innerText.includes('Pengelolaan stok QR')")
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?(v138T|v138TextNode|v138TranslateScreen|v138LanguageSwitchHtml|v138RestoreLanguage)\s*=(?!=)', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    C214 = ['qrLotDetail', 'qrLotListPage', 'v1143LoadQualityTask', 'printInventoryCount', 'qrEditLotPage', 'qrInventoryKgByItemForRoomByDay',
            'qrLotCard', 'qrSecondaryActions', 'v1140QualityCard', 'v1144ReadPurchaseStaff', 'v163SelectAll', 'weeklyData', 'makeLineCopyText',
            'qrFindItemByName', 'qrResolveInventoryItem', 'trimmingPage', 'v1102QualityPage', 'v1103LoadQualityList', 'v1143TodayTaskHtml',
            'v1144PurchaseStaffCandidates', 'v124DeriveStatus', 'v138TranslateElement', 'v171DownloadExcel', 'v188LoginUsers', 'weeklyTableHtml']

    def test_c214_ui_batch_layers(self):
        """c214：画面まわりの25個をまとめて1回だけ定義。どれも層があり、主な画面が開く。"""
        import re
        page = self.open_app("worker")
        counts = page.evaluate("names=>names.map(n=>seikaLayerIds(n).length)", self.C214)
        self.assertTrue(all(c >= 3 for c in counts), dict(zip(self.C214, counts)))
        page.evaluate("""()=>{__T.qr_lots=[{id:'11111111-1111-1111-1111-111111111111',qr_key:'QK1',lot_no:'L1',item_name:'キャベツ',supplier:'冨田農園',container_type:'ダンボール',unit:'ケース',pack_weight:'10kg',received_qty:20,current_qty:12,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:'2026-12-01'}]}""")
        for call, screen in (("qrLotListPage()", "qrLotListPage"), ("qrLotDetail('QK1')", "qrLotDetail"), ("qrEditLotPage('QK1')", "qrEditLotPage"),
                             ("trimmingPage()", "v1200Trimming"), ("weeklyData()", "weeklyData")):
            page.evaluate("c=>{eval(c)}", call)
            page.wait_for_function("s=>currentScreen===s", arg=screen)
        names = '|'.join(self.C214)
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?(' + names + r')\s*=(?!=)', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    C215 = ['qrSaveLotEdit', 'qrSelect', 'startInventoryCount', 'v1102SaveQuality', 'v1115SaveTrimming',
            'cloudPayloadBase', 'deleteWasteRecord', 'loadHistoryTablesToDb', 'reverseInventoryCount', 'saveHistoryTablesNow', 'v135CreateBatch']

    def test_c215_data_batch_layers(self):
        """c215：保存・読み込みまわりの11個をまとめて1回だけ定義。ロット修正の保存は自分を呼び続けない（前の版を呼ぶ）。"""
        import re
        page = self.open_app("worker")
        counts = page.evaluate("names=>names.map(n=>seikaLayerIds(n).length)", self.C215)
        self.assertTrue(all(c >= 2 for c in counts), dict(zip(self.C215, counts)))
        self.assertIn("27-c130-party-gap:c130WrapSave", page.evaluate("()=>seikaLayerIds('qrSaveLotEdit')"))
        self.assertIn("03-inventory:v1235SaveHistoryAfterCount", page.evaluate("()=>seikaLayerIds('reverseInventoryCount')"))
        page.evaluate("""()=>{window.__a=[];window.alert=m=>__a.push(String(m));window.confirm=()=>true;
          __T.qr_lots=[{id:'11111111-1111-1111-1111-111111111111',qr_key:'QK1',lot_no:'L1',item_name:'キャベツ',supplier:'冨田農園',container_type:'ダンボール',unit:'ケース',pack_weight:'10kg',received_qty:20,current_qty:12,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:'2026-12-01'}];
          const b=callRpc;callRpc=async(n,a)=>n==='set_qr_party_name_v1280'?{ok:true}:b(n,a)}""")
        page.evaluate("()=>qrEditLotPage('QK1')")
        page.wait_for_function("()=>currentScreen==='qrEditLotPage'")
        page.evaluate("()=>qrSaveLotEdit('QK1')")
        page.wait_for_function("()=>__a.length>0")
        names = '|'.join(self.C215)
        n = 0
        for p in (ROOT / 'js').glob('*.js'):
            n += len(re.findall(r'(?<![\w.])(window\.)?(' + names + r')\s*=(?!=)', p.read_text(encoding='utf-8')))
        self.assertEqual(n, 0)

    def test_c216_rest_batch(self):
        """c216：残りの小さい上書き（2〜3回）178個をまとめて1回だけ定義。上書きの合計が100か所より少なく、主な画面が開く。"""
        import json
        base = json.loads((ROOT / 'tools/override_baseline.json').read_text(encoding='utf-8'))
        extra = sum(v - 1 for v in base.values() if isinstance(v, int) and v > 1)
        self.assertLess(extra, 100)
        page = self.open_app("worker")
        self.assertGreater(page.evaluate("()=>Object.keys(SEIKA_LAYERS).length"), 200)
        for call, screen in (("home()", "home"), ("qrHome()", "qrHome"), ("qrCreatePage()", "qrCreatePage"), ("settings()", "settings"), ("inventoryCountHome()", "inventoryCountHome")):
            page.evaluate("c=>{eval(c)}", call)
            page.wait_for_function("s=>currentScreen===s", arg=screen)


if __name__ == '__main__':
    unittest.main()
