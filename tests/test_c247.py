"""c247：QR入庫の貼り紙PDFを速く作る（JPEG・1枚ずつ進み具合）。作っている途中なら品質評価のあとに作り直さない。"""
import unittest
import test_c193 as _c

LOT = """{id:'22222222-2222-2222-2222-222222222222',qr_key:'QR20261224-C8RQ8762',lot_no:'L-NEW',item_name:'人参',current_qty:210,received_qty:210,unit:'ケース',
  status:'在庫あり',active:true,container_type:'コンテナ',received_date:ymdKey(new Date()),supplier:'藤田農園',origin:'茨城'}"""


class C247Tests(_c.C193Tests):
    def app(self):
        page = self.open_app("worker")
        page.evaluate(f"async()=>{{window.alert=()=>{{}};__T.qr_lots=[{LOT}];await seikaLoadVendors()}}")
        page.wait_for_function("()=>typeof html2canvas==='function'&&window.jspdf", timeout=20000)
        return page

    def test_jpeg_and_progress(self):
        page = self.app()
        r = page.evaluate("""async()=>{const msgs=[];const st=qrPdfStatus;window.qrPdfStatus=(m,...a)=>{msgs.push(String(m));return st(m,...a)};
          const t0=performance.now();await qrPrintLot('QR20261224-C8RQ8762',{palletQtys:[70,70,70],unit:'ケース',totalQty:210});
          const txt=await qrLastPdfBlob.text();return {ms:performance.now()-t0,dct:(txt.match(/DCTDecode/g)||[]).length,msgs,building:window.c247PdfBuilding}}""")
        self.assertEqual(r["dct"], 3)               # 3枚ともJPEG
        self.assertIn("貼り紙のPDFを作成中です（2/3枚）。しばらくお待ちください...", r["msgs"])
        self.assertEqual(r["building"], 0)

    def test_quality_waits_for_building_pdf(self):
        page = self.app()
        r = page.evaluate("""async()=>{let remade=0;const base=qrPrintLot;window.qrPrintLot=async(...a)=>{remade++;return base(...a)};
          window.c247PdfBuilding=1;qrLastPdfUrl='';setTimeout(()=>{window.c247PdfBuilding=0;qrLastPdfUrl='blob:x'},2500);
          const res=await c239EnsurePrintPanel('QR20261224-C8RQ8762');return {res,remade}}""")
        self.assertEqual(r["remade"], 0)
        self.assertIn(r["res"], ("reopened", "shown"))


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C247Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
