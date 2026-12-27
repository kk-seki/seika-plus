"""c249：出庫・廃棄の画面や品質評価の印で、画面が少し変わるたびにロットを読み直していた（動作記録・通信が増えた）のを止める。"""
import unittest
import test_c193 as _c


class C249Tests(_c.C193Tests):
    def test_out_page_reads_lot_once(self):
        page = self.open_app("worker")
        page.evaluate("""()=>{window.__finds=0;qrFindLot=async q=>{__finds++;return {id:'L1',qr_key:q,container_kinds:null}};
          document.getElementById('app').innerHTML='<div id="box"></div><button data-seika-click-action="qrSaveLotMovement" data-seika-click-args="'+encodeURIComponent(JSON.stringify(['out','Q1']))+'">保存</button>'}""")
        page.wait_for_timeout(200)
        for i in range(10):
            page.evaluate(f"()=>{{document.getElementById('box').insertAdjacentHTML('beforeend','<span>{i}</span>')}}")
            page.wait_for_timeout(30)
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("()=>__finds"), 1)
        # 画面を描き直したら（新しいボタン）、1回だけ調べ直す
        page.evaluate("""()=>{document.getElementById('app').innerHTML='<div id="box"></div><button data-seika-click-action="qrSaveLotMovement" data-seika-click-args="'+encodeURIComponent(JSON.stringify(['waste','Q1']))+'">保存</button>'}""")
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("()=>__finds"), 2)

    def test_pending_mark_checked_once_a_minute(self):
        page = self.open_app("worker")
        page.evaluate("""()=>{window.__finds=0;qrFindLot=async q=>{__finds++;return {id:'L1',qr_key:q}};
          localStorage.setItem(typeof V1111_REQUIRED_QUALITY_KEY==='string'?V1111_REQUIRED_QUALITY_KEY:'seika_v1111_required_quality_qr','Q9');
          document.getElementById('app').innerHTML='<div class="v1111PendingQuality">品質評価が未完了</div><div id="box"></div>'}""")
        for i in range(8):
            page.evaluate(f"()=>{{document.getElementById('box').insertAdjacentHTML('beforeend','<span>{i}</span>')}}")
            page.wait_for_timeout(80)
        page.wait_for_timeout(200)
        self.assertEqual(page.evaluate("()=>__finds"), 1)


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C249Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
