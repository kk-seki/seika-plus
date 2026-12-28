"""c250：通信の動作記録は、遅い・大きい・失敗したものだけ全部残し、ほかは20回に1回だけ残す。"""
import unittest
import test_c193 as _c


class C250Tests(_c.C193Tests):
    def test_net_sampling(self):
        page = self.open_app("worker")
        r = page.evaluate("""()=>{const before=c152Perf.queue().length,R=Math.random;Math.random=()=>0.5;
          c152Perf.add('net','rest:qr_lots',40,2000,{status:200});          // 速くて小さい → 残さない
          c152Perf.add('net','rest:qr_lots',1500,2000,{status:200});        // 遅い → 残す
          c152Perf.add('net','rest:qr_lots',40,300000,{status:200});        // 大きい → 残す
          c152Perf.add('net','rest:qr_lots',40,100,{status:500});           // 失敗 → 残す
          c152Perf.add('screen','home',null,null,{});                        // 画面はそのまま
          Math.random=()=>0.01;c152Perf.add('net','rest:hq_lots_v1400',40,100,{status:200});  // 20回に1回
          Math.random=R;return c152Perf.queue().slice(before).map(x=>x.kind+':'+(x.ms??''))}""")
        self.assertEqual(r, ["net:1500", "net:40", "net:40", "screen:", "net:40"])


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C250Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
