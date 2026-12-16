"""c233：石岡の日報の廃棄がおかしくなる不具合。
① 現場作業の出庫からロットを入れたとき、自動の廃棄（使用原料−出来高）と自動の使用原料がお互いを大きくしていた。
② 日報を修正すると、前の廃棄が固定され、使用原料・出来高を直しても廃棄が変わらなかった。"""
import unittest
from test_c217 import C217Tests


class C233Tests(C217Tests):
    test_field_box_pick_and_auto_fill = None   # c217 の試験はそちらで動かす

    def vals(self, p):
        return p.evaluate("""()=>({lots:v1115Trimming.lots.map(l=>Number(document.getElementById('trimLotAmount_'+l.id).value||0)),
          waste:document.getElementById('trimWasteKg').value})""")

    def type_into(self, p, sel, text):
        p.click(sel, click_count=3); p.keyboard.press('Backspace'); p.keyboard.type(text, delay=20); p.wait_for_timeout(150)

    def test_no_runaway_between_auto_lots_and_auto_waste(self):
        p = self.open_app("worker"); p.evaluate(self.SETUP)
        p.wait_for_function("()=>document.getElementById('c217FieldBox')&&document.getElementById('c217FieldBox').innerText.includes('キャベツ')")
        p.locator('#c217FieldBox button', has_text='キャベツ').click()
        p.wait_for_function("()=>v1115Trimming.lots.length===2")
        ids = p.evaluate("()=>v1115Trimming.lots.map(l=>l.id)"); out = p.evaluate("()=>v1115Trimming.outputs[0].id")
        self.type_into(p, f'#trimOutWeight_{out}', '1245')
        self.type_into(p, f'#trimLotAmount_{ids[0]}', '1000')     # 1つだけ手で入れる
        v = self.vals(p)
        self.assertEqual(v['lots'], [1000, 245])                   # 残りのロットは 出来高−手で入れた分
        self.assertEqual(v['waste'], '0')                          # 廃棄はふくらまない
        self.type_into(p, f'#trimLotAmount_{ids[1]}', '440')
        p.click('body'); p.wait_for_timeout(200)
        v = self.vals(p)
        self.assertEqual(v['lots'], [1000, 440]); self.assertEqual(v['waste'], '195')

    def edit(self, p, waste):
        p.evaluate("""(w)=>{const d=todayKey();
          __T.qr_lots=[{id:'44444444-4444-4444-4444-444444444444',qr_key:'QD',lot_no:'L-D',item_name:'葉付き大根',supplier:'X',container_type:'鉄コンテナ',unit:'基',received_qty:10,current_qty:1,total_weight:4800,current_weight:480,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:d}];
          __T.qr_lot_movements=[];__T.trimming_jobs=[];
          const row={job:{id:'J9',work_date:d,source_item_name:'葉付き大根',input_weight_kg:1440,output_weight_kg:1245,waste_weight_kg:w},
            lots:[{qr_key:'QD',lot_no:'L-D',item_name:'葉付き大根',used_weight_kg:1440}],outputs:[{item_name:'葉付き大根',output_weight_kg:1245}]};
          const base=callRpc;callRpc=async(n,a)=>n==='get_trimming_jobs'?[row]:base(n,a);
          try{v1200RenderDailyReport([row],d,[])}catch(e){}
          return v1203EditJob('J9')}""", waste)
        p.wait_for_function("()=>v1115Trimming.lots.length===1&&document.getElementById('trimWasteKg')")
        p.wait_for_timeout(400)

    def test_edit_waste_follows_when_it_was_automatic(self):
        p = self.open_app("worker"); self.edit(p, 195)               # 195 = 1440−1245（自動の数）
        self.assertEqual(self.vals(p)['waste'], '195')
        lid = p.evaluate("()=>v1115Trimming.lots[0].id")
        self.type_into(p, f'#trimLotAmount_{lid}', '1245')          # 日報どおり 使用原料を直す
        p.click('body'); p.wait_for_timeout(200)
        self.assertEqual(self.vals(p)['waste'], '0')                 # 廃棄も合わせて0になる

    def test_edit_keeps_waste_typed_by_hand(self):
        p = self.open_app("worker"); self.edit(p, 50)                # 手で入れた廃棄（自動の数と違う）
        lid = p.evaluate("()=>v1115Trimming.lots[0].id")
        self.type_into(p, f'#trimLotAmount_{lid}', '1300')
        p.click('body'); p.wait_for_timeout(200)
        self.assertEqual(self.vals(p)['waste'], '50')


if __name__ == '__main__':
    unittest.main()
