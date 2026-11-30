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


if __name__ == '__main__':
    unittest.main()
