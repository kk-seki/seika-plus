"""c182：本社の人は起動のときに石岡の在庫の履歴の表を読まない。石岡の人は今までどおり読む。"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class C182Tests(unittest.TestCase):
    def test_hq_roles_skip_history_tables(self):
        import subprocess, json
        js = (ROOT / 'js/03-inventory.js').read_text(encoding='utf-8')
        tail = js[js.index('/* ===== c182'):]
        prog = """
        let calls=0;let db={role:''};var window={};
        let loadHistoryTablesToDb=async function(){calls++};
        /* c215：層のしくみ（seikaLayer）の代わり */
        const seikaLayerCurrent=n=>{let f;try{f=eval(n)}catch(e){f=window[n]}return function(...a){return f.apply(this,a)}};
        const seikaLayer=(n,id,fn)=>{try{eval(n+'=fn')}catch(e){window[n]=fn}return fn};
        """ + tail + """
        (async()=>{const out=[];for(const r of ['hq_prep','hq_worker','hq_receiver','hq_clerk','admin','worker','buyer','clerk']){db.role=r;const before=calls;await loadHistoryTablesToDb();out.push([r,calls-before])}console.log(JSON.stringify(out))})();
        """
        res = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        got = dict(json.loads(res.stdout))
        self.assertEqual(got, {'hq_prep': 0, 'hq_worker': 0, 'hq_receiver': 0, 'hq_clerk': 0, 'admin': 1, 'worker': 1, 'buyer': 1, 'clerk': 1})


    def test_c183_save_payload_skips_history_when_tables_ready(self):
        import subprocess, json
        js = (ROOT / 'js/03-inventory.js').read_text(encoding='utf-8')
        tail = js[js.index('/* ===== c183'):]
        prog = """
        let db={role:'worker'};var window={};let historyTablesReady=false;
        let v188RolePayload=function(p,role){return {...p}};
        /* c212：層のしくみ（seikaLayer）の代わり */
        const seikaLayerCurrent=n=>{let f;try{f=eval(n)}catch(e){f=window[n]}return function(...a){return f.apply(this,a)}};
        const seikaLayer=(n,id,fn)=>{try{eval(n+'=fn')}catch(e){window[n]=fn}return fn};
        """ + tail + """
        const p={records:[1],movements:[2],wasteRecords:[3],specialRecords:[4],inventoryCounts:{}};
        const out=[];
        out.push(Object.keys(v188RolePayload(p)).sort());
        historyTablesReady=true;
        out.push(Object.keys(v188RolePayload(p)).sort());
        out.push(Object.keys(v188RolePayload(p,'admin')).sort());
        out.push(Object.keys(v188RolePayload(p,'clerk')).sort());
        console.log(JSON.stringify(out));
        """
        res = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        full = sorted(['records', 'movements', 'wasteRecords', 'specialRecords', 'inventoryCounts'])
        slim = sorted(['specialRecords', 'inventoryCounts'])
        self.assertEqual(json.loads(res.stdout), [full, slim, slim, full])


    def test_c186_send_only_changed_keys_when_base_matches(self):
        import subprocess, json
        js = (ROOT / 'js/03-inventory.js').read_text(encoding='utf-8')
        tail = js[js.index('/* ===== c186'):]
        prog = """
        let db={role:'worker'};var window={};const V188_SYNC_SCHEMA=3;let BASE=null;
        const v188Equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
        const v188ReadBase=()=>BASE;
        const v188RolePayload=(p)=>({...p});
        let got=[];let v188SendSyncItem=async function(item,payload,v){got.push(Object.keys(payload).sort());return {ok:true}};
        /* c216：層のしくみ（seikaLayer）の代わり */
        const seikaLayerCurrent=n=>{let f;try{f=eval(n)}catch(e){f=window[n]}return function(...a){return f.apply(this,a)}};
        const seikaLayer=(n,id,fn)=>{try{eval(n+'=fn')}catch(e){window[n]=fn}return fn};
        """ + tail + """
        (async()=>{
          const p={specialRecords:[1,2],inventoryCounts:{s:1},qrManagedItems:[{n:'a'}],operationLogs:[9]};
          await v188SendSyncItem({}, p, 5);                                   // 基準なし→全部
          BASE={schema:3,version:5,payload:{specialRecords:[1,2],inventoryCounts:{s:1},qrManagedItems:[{n:'a'}],operationLogs:[8]}};
          await v188SendSyncItem({}, p, 5);                                   // 同じ版→変わった項目だけ
          await v188SendSyncItem({}, p, 6);                                   // 版が違う→全部
          BASE={schema:2,version:5,payload:p};await v188SendSyncItem({}, p, 5); // 基準の形が古い→全部
          BASE={schema:3,version:5,payload:{specialRecords:[1,2]}};await v188SendSyncItem({}, p, 5); // 基準に無い項目は送る
          db.role='clerk';BASE={schema:3,version:5,payload:p};await v188SendSyncItem({}, p, 5); // 事務→全部
          console.log(JSON.stringify(got));
        })();
        """
        res = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        full = sorted(['specialRecords', 'inventoryCounts', 'qrManagedItems', 'operationLogs'])
        self.assertEqual(json.loads(res.stdout), [full, ['operationLogs'], full, full, sorted(['inventoryCounts', 'qrManagedItems', 'operationLogs']), full])


if __name__ == '__main__':
    unittest.main()
