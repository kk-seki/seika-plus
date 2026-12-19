"""c235：出庫先に「廃棄」を出さない（出庫先を廃棄にすると、廃棄一覧・廃棄金額に入らなかった）。"""
import unittest
import test_dest_master as _d


class C235Tests(_d.DestMasterTests):
    def test_waste_is_not_an_outbound_destination(self):
        page = self.open_app("worker")
        # クラウドの納品先に「廃棄」が出庫先として残っていても出さない
        page.evaluate("()=>{__srv.push({name:'廃棄',formal:'',kind:'内',group:'社内',outbound:true,weight:false,active:true,sort:9});return c160LoadDests(true)}")
        dests = page.evaluate("()=>[...QR_OUT_DESTINATIONS]")
        self.assertNotIn("廃棄", dests)
        self.assertIn("本社", dests)
        # 端末の中の初期の出庫先にも入っていない
        self.assertNotIn("廃棄", page.evaluate("()=>{db.v194Destinations=[];c160State.loaded=false;c160State.rows=[];v194SyncOutDestinations();return [...QR_OUT_DESTINATIONS]}"))


for _n in [n for n in vars(_d.DestMasterTests) if n.startswith("test_")]:
    setattr(C235Tests, _n, None)   # 元の試験は test_dest_master.py で動かす


if __name__ == "__main__":
    unittest.main()
