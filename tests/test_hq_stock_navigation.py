"""本社・石岡閲覧の動線をローカルモックだけで検証する。"""
import functools
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
MOCK = (ROOT / 'tests/mock_hq.js').read_text(encoding='utf-8')


class HqStockNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = type('Quiet', (SimpleHTTPRequestHandler,), {'log_message': lambda *args: None})
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(handler, directory=str(ROOT)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.origin = f'http://127.0.0.1:{cls.server.server_port}'
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def app(self, role='hq_worker'):
        context = self.browser.new_context(viewport={'width': 820, 'height': 1180}, service_workers='block')
        self.addCleanup(context.close)
        blocked = []

        def route_request(route):
            request = route.request
            url = urlparse(request.url)
            # 同一ポートの静的ファイルだけ。外部通信・API・書き込みはすべて遮断。
            allowed = (f'{url.scheme}://{url.netloc}' == self.origin and request.method == 'GET'
                       and (url.path == '/index.html' or url.path.startswith(('/js/', '/css/', '/vendor/', '/icons/'))
                            or url.path in ('/manifest.webmanifest', '/release-notes.json')))
            if allowed:
                route.continue_()
            else:
                blocked.append(request.url)
                route.abort()

        context.route('**/*', route_request)
        page = context.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto(self.origin + '/index.html', wait_until='load')
        page.wait_for_timeout(1000)
        page.evaluate(MOCK, role)
        page.evaluate('''() => {
          window.__blockedTestCalls=[];
          const t=window.__T;
          t.hq_lots_v1400.push(
            {...t.hq_lots_v1400[0],id:'L4',qr_key:'K4',lot_no:'H-04',item_name:'キャベツ大',current_qty:50},
            {...t.hq_lots_v1400[0],id:'L5',qr_key:'K5',lot_no:'H-05',item_name:'キャベツ',current_qty:3},
            {...t.hq_lots_v1400[0],id:'L6',qr_key:'K6',lot_no:'H-06',item_name:'キャベツ',status:'在庫なし',current_qty:0});
          t.qr_lots=[{id:'Q1',qr_key:'QK1',lot_no:'Q-01',item_name:'キャベツ',active:true,current_qty:4,unit:'case',pack_weight:'10kg',received_date:ymdKey(new Date()),supplier:'架空',origin:'茨城'}];
          const old=qrSelect;
          qrSelect=async (name,q)=>{window.__blockedTestCalls.push([name,q]);return old(name,q)};
          const rpc=callRpc;callRpc=async(name,args)=>{window.__blockedTestCalls.push(['rpc',name]);return rpc(name,args)};
        }''')
        page._blocked_for_test = blocked
        return page

    def click(self, page, action):
        page.locator(f'[data-seika-click-action="{action}"]').first.click()

    def screen(self, page, expected):
        page.wait_for_function('(name)=>currentScreen===name', arg=expected)

    def actions(self, page):
        return page.locator('.hqHomeGrid > button').evaluate_all("els=>els.map(e=>e.dataset.seikaClickAction)")

    def colors_unique(self, page):
        colors = page.locator('.hqHomeGrid > button').evaluate_all('els=>els.map(e=>getComputedStyle(e).backgroundImage)')
        self.assertEqual(len(colors), len(set(colors)), colors)
        self.assertNotIn('none', colors)

    def test_purpose_hubs_roles_and_colors(self):
        cases = {
            'admin': {'hqPrepCheckPage', 'hqPrepMasterPage', 'hqStaffPage', 'hqYieldPage'},
            'hq_worker': {'hqPrepCheckPage', 'hqPrepMasterPage', 'hqStaffPage', 'hqYieldPage'},
            'hq_clerk': {'hqYieldPage', 'hqWorkTimePage'},
            'hq_receiver': set(),
            'buyer': {'hqYieldPage', 'hqWorkTimePage'},
            'viewer': set(),
        }
        common = {'hqReceiveHub', 'hqStockHub', 'hqOperationsHub', 'hqRecordsHub'}
        for role, prep in cases.items():
            with self.subTest(role=role):
                page = self.app(role)
                page.evaluate("()=>hqSetSite('honsha')")
                self.screen(page, 'hqHome')
                self.assertEqual(set(self.actions(page)), common | prep)
                self.colors_unique(page)
                self.click(page, 'hqStockHub')
                self.screen(page, 'hqStockHub')
                self.assertEqual(self.actions(page), ['hqTablePage', 'hqStockPage'])
                self.colors_unique(page)
                page.evaluate('goBack()')
                self.screen(page, 'hqHome')
                self.click(page, 'hqReceiveHub')
                self.screen(page, 'hqReceiveHub')
                acts = self.actions(page)
                self.assertIn('hqPendingPage', acts)
                self.assertEqual('hqDirectPage' in acts, role in ('admin', 'hq_worker', 'hq_receiver'))
                self.assertEqual('hqScanPage' in acts, role in ('admin', 'hq_worker', 'hq_receiver'))
                self.colors_unique(page)
                page.evaluate('goBack()')
                self.click(page, 'hqOperationsHub')
                self.screen(page, 'hqOperationsHub')
                acts = self.actions(page)
                self.assertEqual('hqNormalPage' in acts, role in ('admin', 'hq_worker', 'hq_receiver'))
                self.assertEqual('hqOutPage' in acts, role in ('admin', 'hq_worker'))
                self.assertEqual('hqStocktakePage' in acts, role in ('admin', 'hq_worker'))
                self.colors_unique(page)
                page.evaluate('goBack()')
                self.click(page, 'hqRecordsHub')
                self.screen(page, 'hqRecordsHub')
                acts = self.actions(page)
                self.assertIn('hqHistoryPage', acts)
                self.assertIn('hqQualityPage', acts)
                self.assertIn('v195RoleGuidePage', acts)
                self.assertEqual('hqWastePage' in acts, role in ('admin', 'hq_worker', 'hq_clerk', 'buyer'))
                self.assertEqual('hqItemsPage' in acts, role in ('admin', 'hq_worker'))
                self.assertEqual('hqItemRulesPage' in acts, role in ('admin', 'hq_worker'))
                self.assertEqual('hqExcelPage' in acts, role in ('admin', 'hq_worker', 'hq_clerk', 'buyer'))
                self.colors_unique(page)

    def test_stock_select_exact_search_status_and_back(self):
        page = self.app()
        page.evaluate('hqHome()')
        self.click(page, 'hqStockHub')
        self.click(page, 'hqStockPage')
        page.wait_for_function("()=>document.querySelectorAll('#hqStockItem option').length>=4")
        self.assertEqual(page.locator('.hqLotCard').count(), 0)
        page.select_option('#hqStockItem', 'キャベツ')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotCard').length===2")
        self.assertEqual(page.locator('.hqLotCard').count(), 2)
        self.assertNotIn('キャベツ大', page.locator('#hqList').inner_text())
        self.assertIn('11', page.locator('#hqList table').inner_text())
        page.fill('#hqStockFilter', 'H-05')
        page.locator('#hqStockFilter').press('Tab')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotCard').length===1")
        self.assertIn('H-05', page.locator('#hqList').inner_text())
        self.assertEqual(page.locator('#hqStockItem').input_value(), 'キャベツ')
        self.click(page, 'hqStockOpenLot')
        self.screen(page, 'hqLotPage')
        page.wait_for_selector('.hqLotCard')
        page.evaluate('goBack()')
        self.screen(page, 'hqStockPage')
        page.wait_for_function("()=>document.querySelector('#hqStockItem').value==='キャベツ' && document.querySelectorAll('.hqLotCard').length===1")
        self.assertEqual(page.locator('#hqStockFilter').input_value(), 'H-05')
        page.fill('#hqStockFilter', '')
        page.locator('#hqStockFilter').press('Tab')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotCard').length===2")
        page.get_by_role('button', name='在庫なし', exact=True).click()
        page.wait_for_function("()=>document.querySelectorAll('.hqLotCard').length===1")
        self.assertIn('H-06', page.locator('#hqList').inner_text())
        self.assertEqual(page.locator('#hqStockItem').input_value(), 'キャベツ')
        self.assertEqual(page.locator('#hqList table').count(), 0)
        page.select_option('#hqStockItem', '')
        page.fill('#hqStockFilter', 'さくら')
        page.locator('#hqStockFilter').press('Tab')
        page.wait_for_function("()=>document.querySelector('#hqList').textContent.includes('該当するロットはありません')")
        page.get_by_role('button', name='すべて', exact=True).click()
        page.wait_for_function("()=>document.querySelector('#hqList').textContent.includes('玉ねぎ')")
        self.assertNotIn('キャベツ大', page.locator('#hqList').inner_text())
        page.evaluate("()=>{__T.hq_lots_v1400=[]}")
        page.evaluate("()=>hqStockPage('', '在庫あり', '')")
        page.wait_for_function("()=>document.querySelector('#hqList').textContent.includes('該当するロットはありません')")

    def test_c195_grouped_list_date_filter_and_count(self):
        page = self.app()
        page.evaluate("""()=>{const t=__T,b=t.hq_lots_v1400[0];
          t.hq_lots_v1400.push({...b,id:'L7',qr_key:'K7',lot_no:'H-07',item_name:'キャベツ',hq_received_date:'2026-11-20',current_qty:2},
            {...b,id:'L8',qr_key:'K8',lot_no:'H-08',item_name:'大根',unit:'kg',pack_weight:'',current_qty:300,received_qty:600,measured_count:2,hq_received_date:'2026-11-20'})}""")
        page.evaluate("()=>hqStockPage('', '在庫あり', '')")
        page.wait_for_selector('.hqGroup')
        heads = page.locator('.hqGroup .itemHead > b').all_inner_texts()
        self.assertEqual(heads, page.evaluate("h=>[...h].sort((a,b)=>a.localeCompare(b,'ja'))", heads))  # 品目の順
        self.assertEqual(heads[:2], ['キャベツ', 'キャベツ大'])
        cab = page.locator('.hqGroup', has_text='キャベツ').filter(has_not_text='キャベツ大').first
        rows = cab.locator('.hqLotRow').all_inner_texts()
        self.assertIn('H-07', rows[0])  # 入荷の古い順
        txt = page.locator('#hqList').inner_text()
        self.assertIn('入荷 2基・残り約1基', txt)
        page.fill('#hqStockDate', '2026-11-20')
        page.locator('#hqStockDate').dispatch_event('change')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotRow').length===2")
        page.locator('.hqLotRow', has_text='H-08').click()
        self.screen(page, 'hqLotPage')
        page.wait_for_selector('.hqLotCard')
        card = page.evaluate("()=>hqLotCard(__T.hq_lots_v1400.find(l=>l.id==='L8'),false)")
        self.assertIn('<span>基数</span><b>入荷 2基・残り約1基</b>', card)
        page.evaluate('goBack()')
        self.screen(page, 'hqStockPage')
        page.wait_for_function("()=>document.querySelector('#hqStockDate').value==='2026-11-20' && document.querySelectorAll('.hqLotRow').length===2")
        page.evaluate("()=>hqOutPage('', '2026-11-20')")
        self.screen(page, 'hqOutPage')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotRow').length===2")
        page.evaluate("()=>hqOutPage('', '2026-01-01')")
        page.wait_for_function("()=>document.querySelector('#hqList').textContent.includes('条件に合う在庫はありません')")

    def test_c195_coop_on_receive_and_prep_check(self):
        page = self.app('hq_worker')
        page.evaluate("()=>{const t=__T.hq_lots_v1400;const i=t.findIndex(l=>l.id==='L3');t.unshift(...t.splice(i,1));t[0].supplier='みどり農園';t[0].cooperative_name='JAテスト';hqLotPage('K3')}")
        page.wait_for_selector('#hqRecvCoop')
        self.assertEqual(page.locator('#hqRecvCoop').input_value(), 'JAテスト')
        self.assertIn('仕入先：みどり農園', page.locator('.hqReceive').inner_text())
        page.fill('#hqRecvCoop', 'JA新しい')
        page.evaluate("()=>{window.confirm=()=>true;window.__rpcs=[];const b=callRpc;callRpc=async(n,a)=>{__rpcs.push([n,a]);if(n==='hq_set_lot_coop_v1199c195'||n==='hq_receive_v1400')return {ok:true};return b(n,a)}}")
        self.click(page, 'hqDoReceive')
        page.wait_for_function("()=>__rpcs.some(r=>r[0]==='hq_receive_v1400')")
        rpcs = page.evaluate("()=>__rpcs.map(r=>[r[0],r[1].p_coop||null])")
        names = [r[0] for r in rpcs]
        self.assertLess(names.index('hq_set_lot_coop_v1199c195'), names.index('hq_receive_v1400'))
        self.assertIn(['hq_set_lot_coop_v1199c195', 'JA新しい'], rpcs)
        page.evaluate("()=>{__T.hq_lots_v1400.find(l=>l.id==='L1').cooperative_name='JAみどり';hqPrepCheckPage('2020-01-01','2099-12-31','すべて')}")
        self.screen(page, 'hqPrepCheckPage')
        page.wait_for_function("()=>document.querySelector('#h2CkList').textContent.includes('単協 JAみどり')")
        self.assertIn('仕入先 ', page.locator('#h2CkList').inner_text())

    def test_c196_yield_page_standards_and_home_alert(self):
        page = self.app('hq_worker')
        page.evaluate("""()=>{const T=__T,d=ymdKey(new Date()),at=(h)=>new Date(Date.now()-h*3600e3).toISOString();authProfile={...(authProfile||{}),id:'U1'};
          T.hq_works_v1500.push({id:'W6',kind:'下処理',status:'完了',confirm_status:'確定',work_date:d,raw_item_name:'白菜',product_name:'半割芯取り',outputs:[{name:'半割芯取り',yield_kg:50}],yield_kg:50,waste_kg:50,report_raw_kg:100,started_at:at(3)},
            {id:'W7',kind:'下処理',status:'完了',confirm_status:'確定',work_date:d,raw_item_name:'キャベツ',product_name:'キンレイ 葉',outputs:[{name:'キンレイ 葉',yield_kg:120}],yield_kg:120,waste_kg:30,report_raw_kg:150,started_at:at(3)});
          T.hq_work_members_v1500.push({id:'P8',work_id:'W6',staff_id:'S1',phase:'作業',start_at:at(3),end_at:at(1)},{id:'P9',work_id:'W7',staff_id:'S2',phase:'作業',start_at:at(3),end_at:at(1)});
          T.hq_yield_item_standards_v1199c196=[{item_name:'白菜',standard_rate:70,standard_kg_per_hour:60,focus:true},{item_name:'キャベツ',standard_rate:70,standard_kg_per_hour:50,focus:true},{item_name:'長葱',standard_rate:60,standard_kg_per_hour:30,focus:true}];
          T.hq_yield_alert_dismiss_v1199c196=[];window.__rpcs=[];const b=callRpc;callRpc=async(n,a)=>{__rpcs.push([n,a]);if(n.endsWith('_v1199c196'))return {ok:true};return b(n,a)}}""")
        page.evaluate("()=>hqYieldPage('', 'まとめ')")
        page.wait_for_function("()=>document.querySelector('#h2YdBody').textContent.includes('重点品目')")
        body = page.locator('#h2YdBody').inner_text()
        self.assertIn('白菜', body)
        self.assertIn('長葱', body)  # 下処理がなくても重点品目は出る
        hakusai = page.locator('#h2YdBody .card', has_text='白菜').first.inner_text()
        self.assertIn('50.0', hakusai)   # 歩留まり 50%
        self.assertIn('25.0', hakusai)   # 50kg ÷ 2人時
        self.assertIn('下回り', hakusai)
        self.assertIn('目標まであと 35.0kg', hakusai)  # c220：人時生産性は目標（60kg）
        self.assertIn('人時生産性が目標に届かなかった 1回', hakusai)
        cab = page.locator('#h2YdBody .card', has_text='キャベツ').first.inner_text()
        self.assertNotIn('下回り', cab)  # 80%・60kg/人時は達成
        self.assertIn('目標達成', cab)
        page.evaluate("()=>hqYieldPage('', '日報')")
        page.wait_for_function("()=>document.querySelector('#h2YdBody').textContent.includes('標準を下回り')")
        for tab in ('推移', '平均'):
            page.evaluate("t=>hqYieldPage('', t)", tab)
            page.wait_for_function("()=>!document.querySelector('#h2YdBody').textContent.includes('読み込んでいます')")
            self.assertEqual(page.locator('#h2YdBody .err').count(), 0, page.locator('#h2YdBody').inner_text())
            self.assertIn('白菜', page.locator('#h2YdBody').inner_text())
        page.evaluate("()=>hqYieldPage('', '標準')")
        page.wait_for_selector('.y196Std[data-item="長葱"]')
        box = page.locator('.y196Std[data-item="長葱"]')
        box.locator('.y196Kgph').fill('35')
        box.locator('button').click()
        page.wait_for_function("()=>__rpcs.some(r=>r[0]==='hq_yield_item_standard_save_v1199c196')")
        args = page.evaluate("()=>__rpcs.find(r=>r[0]==='hq_yield_item_standard_save_v1199c196')[1]")
        self.assertEqual(args, {'p_item_name': '長葱', 'p_standard_rate': 60, 'p_kg_per_hour': 35, 'p_focus': True})
        page.evaluate('hqHome()')
        page.wait_for_selector('#y196Alert')
        alert = page.locator('#y196Alert').inner_text()
        self.assertIn('1件', alert)
        self.assertIn('白菜', alert)
        self.assertNotIn('キャベツ', alert)
        self.assertIn('目標60kg・あと35.0kg', alert)
        page.locator('#y196Alert button', has_text='確認しました').click()
        page.wait_for_function("()=>!document.getElementById('y196Alert')")
        self.assertIn(['hq_yield_alert_dismiss_v1199c196', {'p_work_ids': ['W6']}], page.evaluate("()=>__rpcs"))

    def test_c197_work_page_shows_results(self):
        page = self.app('hq_worker')
        page.evaluate("""()=>{const T=__T,d=ymdKey(new Date()),at=(h)=>new Date(Date.now()-h*3600e3).toISOString();
          T.hq_works_v1500.push({id:'W8',kind:'下処理',status:'完了',confirm_status:'確定',c120_flow:true,review_status:'confirmed',work_date:d,raw_item_name:'長葱',product_name:'白身',outputs:[{name:'白身',yield_kg:40}],yield_kg:40,waste_kg:20,report_raw_kg:80,started_at:at(3),ended_at:at(1)});
          T.hq_work_members_v1500.push({id:'P10',work_id:'W8',staff_id:'S1',staff_name:'佐藤 花子',phase:'作業',start_at:at(3),end_at:at(1)});
          T.hq_work_materials_v1500.push({id:'M8',work_id:'W8',lot_id:'L1',lot_no:'H261025-01',item_name:'長葱',unit:'case',qty:8,pack_kg:10});
          T.hq_lots_v1400.find(l=>l.id==='L1').cooperative_name='JAみどり';
          T.hq_yield_item_standards_v1199c196=[{item_name:'長葱',standard_rate:60,standard_kg_per_hour:30,focus:true}];
          hqWorkPage('W8')}""")
        page.wait_for_selector('#c197Summary')
        text = page.locator('#c197Summary').inner_text()
        self.assertIn('50.0', text)     # 歩留まり 40÷80
        self.assertIn('20.0', text)     # 40kg ÷ 2人時
        self.assertIn('下回り', text)
        self.assertIn('目標まであと 10.0kg', text)  # c220
        self.assertIn('出来高', text)
        self.assertIn('単協 JAみどり', text)

    def test_stage2_and_prep_home_unchanged(self):
        page = self.app('hq_worker')
        page.evaluate("()=>{__T.hq_settings_v1500[0].value=true; __h2.H2.s2=null;}")
        page.evaluate('hqHome()')
        self.click(page, 'hqOperationsHub')
        self.screen(page, 'hqOperationsHub')
        self.assertNotIn('hqOutPage', self.actions(page))
        self.assertIn('hqStocktakePage', self.actions(page))
        prep = self.app('hq_prep')
        prep.evaluate('hqHome()')
        self.screen(prep, 'hqPrepHome')
        prep.wait_for_selector('[data-seika-click-action="hqPrepNew"]')
        self.assertEqual(prep.locator('[data-seika-click-action="hqPrepNew"]').count(), 3)
        self.assertEqual(prep.locator('[data-seika-click-action="hqOutPage"]').count(), 1)
        self.click(prep, 'hqOutPage')
        self.screen(prep, 'hqOutPage')
        prep.evaluate('goBack()')
        self.screen(prep, 'hqPrepHome')

    def test_ishioka_two_entries_and_real_total_to_lot(self):
        page = self.app('hq_worker')
        page.evaluate("()=>hqSetSite('ishioka')")
        self.assertEqual(self.actions(page)[:2], ['weeklyData', 'qrTotalsPage'])
        self.assertNotIn('qrLotListPage', self.actions(page))
        self.colors_unique(page)
        self.click(page, 'qrTotalsPage')
        self.screen(page, 'qrTotalsPage')
        page.wait_for_selector('[data-seika-click-action="qrLotListPage"]')
        self.assertIn('キャベツ', page.locator('body').inner_text())
        item = page.locator('a[data-seika-click-action="qrLotListPage"]').filter(has_text='キャベツ')
        item.click()
        self.screen(page, 'qrLotListPage')
        page.wait_for_selector('#qrLotItemFilter')
        self.assertEqual(page.locator('#qrLotItemFilter').input_value(), 'キャベツ')
        self.assertIn('Q-01', page.locator('body').inner_text())
        self.assertEqual(page.locator('[data-seika-click-action="qrCreatePage"]').count(), 0)
        page.evaluate('goBack()')
        self.screen(page, 'qrTotalsPage')

    def test_existing_destinations_and_back_paths(self):
        page = self.app('hq_worker')
        page.evaluate("()=>hqSetSite('honsha')")
        for hub, target, screen in [
            ('hqReceiveHub', 'hqPendingPage', 'hqPendingPage'),
            ('hqReceiveHub', 'hqDirectPage', 'hqDirectPage'),
            ('hqStockHub', 'hqTablePage', 'hqTablePage'),
            ('hqOperationsHub', 'hqNormalPage', 'hqNormalPage'),
            ('hqOperationsHub', 'hqStocktakePage', 'hqStocktakePage'),
            ('hqRecordsHub', 'hqHistoryPage', 'hqHistoryPage'),
            ('hqRecordsHub', 'hqItemsPage', 'hqItemsPage'),
            ('hqRecordsHub', 'hqQualityPage', 'hqQualityPage'),
            ('hqRecordsHub', 'hqUsagePage', 'hqUsagePage'),
        ]:
            with self.subTest(target=target):
                page.evaluate("()=>hqSetSite('honsha')")
                self.click(page, hub)
                page.wait_for_selector(f'[data-seika-click-action="{target}"]')
                self.click(page, target)
                self.screen(page, screen)
                page.wait_for_timeout(100)
                page.evaluate('goBack()')
                self.screen(page, hub)
        for target in ['hqPrepCheckPage', 'hqPrepMasterPage', 'hqStaffPage', 'hqYieldPage']:
            page.evaluate("()=>hqSetSite('honsha')")
            self.click(page, target)
            self.screen(page, target)
            page.wait_for_timeout(100)
            page.evaluate('goBack()')
            self.screen(page, 'hqHome')

    def test_stock_race_and_view_only_lot(self):
        page = self.app('hq_clerk')
        page.evaluate("""()=>{
          const old=qrSelect;
          qrSelect=async(t,q)=>{if(t==='hq_lots_v1400' && q.includes('status=eq.在庫あり'))await new Promise(r=>setTimeout(r,350));return old(t,q)};
        }""")
        page.evaluate("()=>hqSetSite('honsha')")
        self.click(page, 'hqStockHub')
        self.click(page, 'hqStockPage')
        page.get_by_role('button', name='在庫なし', exact=True).click()
        page.wait_for_function("()=>document.querySelector('#hqStockItem option[value=キャベツ]')")
        page.wait_for_timeout(500)
        self.assertIn('在庫なし', page.locator('.filterBtn.on').inner_text())
        page.select_option('#hqStockItem', 'キャベツ')
        page.wait_for_function("()=>document.querySelectorAll('.hqLotCard').length===1")
        self.click(page, 'hqStockOpenLot')
        self.screen(page, 'hqLotPage')
        page.wait_for_selector('.hqLotCard')
        self.assertEqual(page.locator('[data-seika-click-action=hqDoOut]').count(), 0)
        self.assertEqual(page.locator('[data-seika-click-action=hqDoAdjust]').count(), 0)
        self.assertEqual(page.locator('[data-seika-click-action=hqDoReceive]').count(), 0)

    def test_guides_and_network_boundary(self):
        page = self.app('hq_worker')
        page.evaluate('hqHome()')
        self.click(page, 'hqRecordsHub')
        self.click(page, 'v195RoleGuidePage')
        self.screen(page, 'v195RoleGuidePage')
        guide = page.locator('body').text_content()
        self.assertIn('在庫を見る', guide)
        self.assertIn('品目別在庫・ロット', guide)
        self.assertIn('入荷・受け入れ', guide)
        self.assertIn('下処理の確認', guide)
        self.assertIn('スタッフQR', guide)
        ishioka = page.evaluate("()=>V195_ROLE_GUIDES.hq_worker.sections.find(s=>s.title==='本社のアカウントで石岡の情報を見る').steps.join(' ')")
        self.assertIn('品目名を押すとロット一覧', ishioka)
        # 静的リソース以外の通信は route_request が必ず遮断する。
        self.assertFalse(any(url.startswith(self.origin + '/rest/') for url in page._blocked_for_test))


if __name__ == '__main__':
    unittest.main()
