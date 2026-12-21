"""c238：容器の種類（網コンテナ・鉄コンテナ・パレテーナ）。入庫で必須・在庫の画面・あとから入れる。"""
import unittest
import test_c193 as _c

FILL = """(type)=>{const set=(id,v)=>{const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))};
  set('qrItemName','キャベツ');set('qrSupplier','冨田農園');set('qrOrigin','茨城');
  set('qrContainerType',type);if(typeof qrRenderContainerFields==='function')qrRenderContainerFields();
  const q=document.getElementById('qrQty');if(q){q.value='3';q.dispatchEvent(new Event('input',{bubbles:true}))}
  for(const s of document.querySelectorAll('select'))if(s.id!=='c238Kind'&&!s.value&&s.options.length>1){s.value=s.options[1].value;s.dispatchEvent(new Event('change',{bubbles:true}))}}"""


class C238Tests(_c.C193Tests):
    def app(self, role="worker"):
        page = self.open_app(role)
        page.evaluate("""()=>{window.__log=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;__T.qr_lots=[];
          window.__fetch=[];
          // 本物の callRpc では c238 の層が容器の種類を足す。ここでは同じ関数を通して送られる中身を見る
          callRpc=async(n,a)=>{__log.push([n,a]);if(n==='set_qr_party_name_v1280')return {ok:true};
            if(n==='create_qr_lot_v185'){__fetch.push(c238WithKind(n,a));return {ok:true,lot:{id:'22222222-2222-2222-2222-222222222222',qr_key:'NEWQ',lot_no:'L-NEW',item_name:'キャベツ',current_qty:3,unit:'基',status:'在庫あり'}}}
            if(n==='list_container_stock_v1200c238')return {ok:true,stock:[{container_type:'網コンテナ',kind:'青紫せき',qty:12,lots:3},{container_type:'網コンテナ',kind:'未設定',qty:5,lots:2}],
              out:[{container_type:'網コンテナ',kind:'青紫せき',destination:'本社',qty:5},{container_type:'網コンテナ',kind:'青紫せき',destination:'藤田農園',qty:3}],
              unset:[{qr_key:'U1',lot_no:'L-U1',item_name:'トヨシロ',container_type:'鉄コンテナ',qty:2,received_date:'2026-11-20',supplier:'藤田農園'}]};
            if(n==='set_qr_container_v1200c242')return {ok:true,changed:true};
            return []}}""")
        return page

    def test_kind_required_for_large_containers(self):
        page = self.app()
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType")
        page.evaluate(FILL, "網コンテナ")
        self.assertEqual(page.locator("#c238Kind").count(), 1)
        opts = page.evaluate("()=>[...document.querySelectorAll('#c238Kind option')].map(o=>o.textContent)")
        self.assertEqual(opts, ["選んでください", "青紫せき", "オレンジせき", "新オレンジせき", "新シルバーせき", "日建せき", "WAKO", "その他（記入）"])
        page.evaluate("()=>qrSaveLot()"); page.wait_for_timeout(300)
        self.assertIn("容器の種類」を選んでください", page.evaluate("()=>__alerts.join('|')"))
        self.assertEqual(page.evaluate("()=>__fetch.length"), 0)
        # その他は記入が必須
        page.select_option("#c238Kind", "__other")
        page.evaluate("()=>qrSaveLot()"); page.wait_for_timeout(300)
        self.assertIn("記入してください", page.evaluate("()=>__alerts.join('|')"))
        page.fill("#c238KindOther", "東海せき")
        page.evaluate("()=>qrSaveLot()")
        page.wait_for_function("()=>__fetch.length>0", timeout=8000)
        lot = page.evaluate("()=>__fetch[0].p_lot")
        self.assertEqual((lot["container_type"], lot["container_kind"]), ("網コンテナ", "東海せき"))

    def test_kind_lists_and_cardboard_has_none(self):
        page = self.app()
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType")
        page.evaluate(FILL, "鉄コンテナ")
        self.assertEqual(page.evaluate("()=>[...document.querySelectorAll('#c238Kind option')].map(o=>o.textContent).slice(1,-1)"), ["せき", "ニチノウ", "ASIR", "丸米", "JAようてい", "JAめまんべつ"])
        page.evaluate(FILL, "パレテーナ")
        self.assertEqual(page.evaluate("()=>[...document.querySelectorAll('#c238Kind option')].map(o=>o.textContent).slice(1,-1)"), ["せき", "ニチノウ"])
        page.evaluate(FILL, "ダンボール")
        self.assertEqual(page.locator("#c238Kind").count(), 0)

    def test_stock_page_and_set_unset(self):
        page = self.app()
        page.evaluate("()=>c238Page()")
        page.wait_for_function("()=>document.body.innerText.includes('在庫のロット')")
        body = page.inner_text("#app")
        for s in ["網コンテナ", "石岡にある 計 17基", "青紫せき", "12基", "本社 5基", "藤田農園 3基", "計 8基", "種類 未設定", "トヨシロ"]:
            self.assertIn(s, body)
        # c240 から：未設定のロットは開いた状態で、荷姿と種類をいっしょに入れる
        page.select_option("#c240_U1K", "ニチノウ")
        page.locator("button", has_text="保存").first.click()
        page.wait_for_function("()=>document.body.innerText.includes('鉄コンテナ（ニチノウ）にしました')")
        self.assertEqual(page.evaluate("()=>__log.find(c=>c[0]==='set_qr_container_v1200c242')[1]"), {"p_qr_key": "U1", "p_container_type": "鉄コンテナ", "p_kinds": [{"kind": "ニチノウ", "qty": 1}]})

    def test_label_and_card_show_kind(self):
        page = self.app()
        html = page.evaluate("""()=>seikaBase_qrLotCard?seikaBase_qrLotCard({qr_key:'Q',lot_no:'L',item_name:'トヨシロ',container_type:'鉄コンテナ',container_kind:'ニチノウ',unit:'基',current_qty:2,received_qty:2,status:'在庫あり',received_date:'2026-12-01'}):qrLotCard({qr_key:'Q',lot_no:'L',item_name:'トヨシロ',container_type:'鉄コンテナ',container_kind:'ニチノウ',unit:'基',current_qty:2,received_qty:2,status:'在庫あり',received_date:'2026-12-01'})""")
        self.assertIn("（ニチノウ）", html); self.assertIn("容器を直す", html)


    def test_guide_photos(self):
        """c241：荷姿の選択の下に、パレテーナ・網コンテナ・鉄コンテナの見分け方（写真）がいつも出る"""
        page = self.app()
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#c241Guide", timeout=5000)
        page.locator("#c241Guide summary").click()
        imgs = page.evaluate("()=>[...document.querySelectorAll('#c241Guide img')].map(i=>[i.getAttribute('src'),i.complete&&i.naturalWidth>0])")
        self.assertEqual([i[0] for i in imgs], ["./img/container-ami.jpg", "./img/container-paletena.jpg", "./img/container-tetsu.jpg"])
        page.wait_for_function("()=>[...document.querySelectorAll('#c241Guide img')].every(i=>i.complete&&i.naturalWidth>0)", timeout=5000)
        txt = page.inner_text("#c241Guide")
        for s in ["網コンテナ（小）", "パレテーナ（中）", "鉄コンテナ（大）", "ネットでは見分けない"]:
            self.assertIn(s, txt)
        page.evaluate(FILL, "鉄コンテナ")
        self.assertEqual(page.locator("#c241Guide").count(), 1)     # 何度選び直しても1つだけ


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C238Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
