"""c242：1つのロットに容器の種類が混ざっているとき。入庫・直す画面で種類ごとの基数、出庫・廃棄で種類ごとの基数。"""
import unittest
import test_c193 as _c
import test_c238 as _t238

LOTS = """[{qr_key:'M1',lot_no:'L-M1',item_name:'キャベツ',container_type:'網コンテナ',kind:'青紫せき6・オレンジせき4',kinds:[{kind:'青紫せき',qty:6},{kind:'オレンジせき',qty:4}],
  remaining:[{kind:'青紫せき',qty:3},{kind:'オレンジせき',qty:4}],qty:7,received_qty:10,received_date:'2026-12-21',supplier:'パシオス'}]"""


class C242Tests(_c.C193Tests):
    def app(self, role="worker"):
        page = self.open_app(role)
        page.evaluate("""()=>{window.__log=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;
          callRpc=async(n,a)=>{__log.push([n,a]);
            if(n==='list_container_stock_v1200c238')return {ok:true,stock:[],out:[],unset:[],lots:""" + LOTS + """};
            if(n==='set_qr_container_v1200c242')return {ok:true,changed:true};
            if(n==='seika_lot_kinds_v1200c242')return [{kind:'青紫せき',qty:3},{kind:'オレンジせき',qty:4}];
            if(n==='record_container_out_v1200c242')return {ok:true,found:true};
            if(n==='apply_qr_lot_operation')return {ok:true,current_qty:5,lot:{...__T.qr_lots[0],current_qty:5}};
            return []}}""")
        return page

    def test_intake_mixed(self):
        page = self.app()
        page.evaluate("""()=>{__T.qr_lots=[];window.__fetch=[];const b=callRpc;callRpc=async(n,a)=>{if(n==='set_qr_party_name_v1280')return {ok:true};
          if(n==='create_qr_lot_v185'){__fetch.push(c238WithKind(n,a));return {ok:true,lot:{id:'22222222-2222-2222-2222-222222222222',qr_key:'NEWQ',lot_no:'L-NEW',item_name:'キャベツ',current_qty:3,unit:'基',status:'在庫あり'}}}
          return b(n,a)}}""")
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType")
        page.evaluate(_t238.FILL, "網コンテナ")
        page.check("#c238KindMix")
        self.assertFalse(page.is_visible("#c238Kind"))
        page.fill("#c238KindMixQ0", "2")
        page.evaluate("()=>qrSaveLot()"); page.wait_for_timeout(300)
        self.assertIn("2つ以上の種類", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c238KindMixQ1", "2")
        page.evaluate("()=>qrSaveLot()"); page.wait_for_timeout(300)
        self.assertIn("合計（4基）を、入庫数（3基）と同じに", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c238KindMixQ1", "1")
        self.assertEqual(page.inner_text("#c238KindMixSum"), "合計 3基")
        page.evaluate("()=>qrSaveLot()")
        page.wait_for_function("()=>__fetch.length>0", timeout=8000)
        lot = page.evaluate("()=>__fetch[0].p_lot")
        self.assertEqual(lot["container_kind"], "青紫せき2・オレンジせき1")
        self.assertEqual(lot["container_kinds"], [{"kind": "青紫せき", "qty": 2}, {"kind": "オレンジせき", "qty": 1}])

    def test_fix_mixed_on_stock_page(self):
        page = self.app()
        page.evaluate("()=>c238Page()")
        page.wait_for_function("()=>document.body.innerText.includes('いま残っている内訳：青紫せき3・オレンジせき4')")
        page.evaluate("()=>document.querySelector('.c240Lot details').open=true")
        self.assertTrue(page.evaluate("()=>document.getElementById('c240_M1KMix').checked"))
        self.assertEqual(page.input_value("#c240_M1KMixQ0"), "6")
        page.fill("#c240_M1KMixQ0", "5")
        save = page.locator(".c240Lot >> nth=0").locator("button", has_text="保存")
        save.click()
        self.assertIn("合計（9基）を、入庫数（10基）と同じに", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c240_M1KMixQ5", "1")  # WAKO
        save.click()
        page.wait_for_function("()=>__log.some(c=>c[0]==='set_qr_container_v1200c242')")
        self.assertEqual(page.evaluate("()=>__log.find(c=>c[0]==='set_qr_container_v1200c242')[1].p_kinds"),
                         [{"kind": "青紫せき", "qty": 5}, {"kind": "オレンジせき", "qty": 4}, {"kind": "WAKO", "qty": 1}])

    def test_out_needs_breakdown(self):
        page = self.app()
        page.evaluate("""()=>{__T.qr_lots=[{id:'33333333-3333-3333-3333-333333333333',qr_key:'M1',lot_no:'L-M1',item_name:'キャベツ',supplier:'パシオス',container_type:'網コンテナ',
          container_kind:'青紫せき6・オレンジせき4',container_kinds:[{kind:'青紫せき',qty:6},{kind:'オレンジせき',qty:4}],unit:'基',received_qty:10,current_qty:7,status:'在庫あり',active:true,received_date:ymdKey(new Date())}]}""")
        page.evaluate("()=>qrOperationLotPage('waste','M1')")
        page.wait_for_selector("#c242OutBox")
        self.assertIn("残り 3基", page.inner_text("#c242OutBox"))
        page.evaluate("""()=>{for(const e of document.querySelectorAll('input[type=number],input[inputmode=decimal],input[inputmode=numeric]'))if(!e.value&&!e.closest('#c242OutBox')){e.value='2';e.dispatchEvent(new Event('input',{bubbles:true}))}
          for(const s of document.querySelectorAll('select'))if(!s.value&&s.options.length>1){s.value=s.options[1].value;s.dispatchEvent(new Event('change',{bubbles:true}))}}""")
        page.evaluate("()=>qrSaveLotMovement('waste','M1')")
        self.assertIn("種類ごとに、基数を入れてください", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c242OutQ0", "4")
        page.evaluate("()=>qrSaveLotMovement('waste','M1')")
        self.assertIn("青紫せきは残り3基です", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c242OutQ0", "1"); page.fill("#c242OutQ1", "1")
        page.evaluate("()=>qrSaveLotMovement('waste','M1')")
        page.wait_for_function("()=>__log.some(c=>c[0]==='record_container_out_v1200c242')", timeout=5000)
        self.assertEqual(page.evaluate("()=>__log.find(c=>c[0]==='record_container_out_v1200c242')[1]"),
                         {"p_qr_key": "M1", "p_kinds": [{"kind": "青紫せき", "qty": 1}, {"kind": "オレンジせき", "qty": 1}]})

    def test_label_fits_mixed_kinds(self):
        """貼り紙の荷姿：長いときは折り返して、2行に入るまで字を小さくする"""
        page = self.app()
        got = page.evaluate("""()=>{const r=document.createElement('div');r.style.cssText='position:fixed;left:0;top:0;width:600px';
          r.innerHTML='<style>.posterValue{min-width:0;font-size:50px;font-weight:900;line-height:.98;overflow-wrap:anywhere;max-height:2em;overflow:hidden}</style><div class="posterValue container">網コンテナ（青紫せき6・オレンジせき4・新シルバーせき2）</div>';
          document.body.appendChild(r);const el=r.querySelector('.container');seikaBase_qrFitPosterText(r);
          const out={size:parseFloat(el.style.fontSize||'50'),fits:el.scrollHeight<=el.clientHeight+parseFloat(el.style.fontSize||'50')*0.35};r.remove();return out}""")
        self.assertLess(got["size"], 50)
        self.assertGreaterEqual(got["size"], 24)
        self.assertTrue(got["fits"])


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C242Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
