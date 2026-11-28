/* GLOBALG.A.P. Supply Chain Portal（https://prod.osapiens.cloud/portal/webbundle/foodplus/field-service-os/supply-chain-portal?app-route-hash=%252Fcertificates）
   を開いたタブで実行する（ログインしない・1件ごとに間をあける）。
   使い方：window.__ggapRun({ggns:['GGN', ...], products:['Lettuce', ...]}) で始め（すぐ返る）、
          window.__ggapState を5〜10秒ごとに読む。done が true になったら out が結果：
     out.ggns：[{ggn, result:'certified'|'expired'|'not_found'|'not_searched', valid_to:'YYYY-MM-DD', group_ggn, group_name, producer}]
       certified＝「Integrated Farm Assurance (IFA)」が Certified。その中でいちばん新しい Valid to。group_ggn はグループ認証のグループの番号。
     out.products：{'Lettuce': {ids:[日本でその品目の認証がある生産者・グループの番号]} か {error}}
   画面の文字ではなく、表の行のデータ（React の行データ）から読む（画面が裏・狭いと列が描かれないため）。
   待ち時間は setTimeout ではなく MessageChannel を使う（画面が裏でも遅くならない）。 */
(function () {
  const doc = () => {
    const fr = [...document.querySelectorAll('iframe')].find(f => /supply-chain-portal/.test(f.src));
    if (!fr) throw new Error('portal iframe not found');
    return fr.contentDocument;
  };
  const sleep = ms => new Promise(res => {
    const end = performance.now() + ms; const ch = new MessageChannel();
    ch.port1.onmessage = () => { if (performance.now() >= end) { ch.port1.close(); res(); } else ch.port2.postMessage(0); };
    ch.port2.postMessage(0);
  });
  const gridRows = d => {
    for (const e of d.querySelectorAll('[role=grid],[role=row]')) {
      const k = Object.keys(e).find(x => x.startsWith('__reactFiber'));
      let f = k ? e[k] : null;
      for (let i = 0; i < 40 && f; i++, f = f.return) {
        const p = f.memoizedProps;
        if (p && Array.isArray(p.rows)) return p.rows;
      }
    }
    return null;
  };
  const gridFn = (d, name) => {
    for (const e of d.querySelectorAll('[role=grid]')) {
      const k = Object.keys(e).find(x => x.startsWith('__reactFiber'));
      let f = k ? e[k] : null;
      for (let i = 0; i < 60 && f; i++, f = f.return) {
        const p = f.memoizedProps || {};
        if (typeof p[name] === 'function') return p[name];
      }
    }
    return null;
  };
  const setVal = (d, inp, v) => {
    Object.getOwnPropertyDescriptor(d.defaultView.HTMLInputElement.prototype, 'value').set.call(inp, v);
    inp.dispatchEvent(new d.defaultView.Event('input', { bubbles: true }));
  };
  const method = async (d, m) => { d.querySelector(`input[type=radio][value=${m}]`).click(); await sleep(700); };
  const inputs = d => [...d.querySelectorAll('input')].filter(i => i.offsetParent && !['radio', 'checkbox', 'hidden'].includes(i.type));
  const search = async (d, before) => {
    [...d.querySelectorAll('button')].find(b => /Start Search/.test(b.innerText)).click();
    for (let i = 0; i < 40; i++) {
      await sleep(500);
      if (/No results found/.test(d.body.innerText)) return [];
      const r = gridRows(d);
      if (r && r !== before && r.length) return r;
    }
    return null;
  };
  const ymd = ms => ms ? new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Tokyo' }).format(new Date(ms)) : '';

  async function byGgn(ggns) {
    const d = doc(); const out = [];
    for (const g of ggns) {
      const o = { ggn: g };
      try {
        await method(d, 'ProducerId');
        const before = gridRows(d);
        setVal(d, inputs(d)[0], g);
        const rows = await search(d, before);
        if (rows === null) o.result = 'not_searched';
        else {
          const p = rows.find(r => r.producerId === g);
          if (!p) o.result = 'not_found';
          else {
            o.producer = p.producerName || '';
            const certs = (p.certificates || []).map(c => ({ product: c.farmAssuranceProduct || '', status: c.status || '', status_id: c.statusId || '',
              valid_to: ymd(c.validTo), group_ggn: c.producerGroupId || '', group_name: c.producerGroupName || '' }));
            const ok = certs.filter(c => /Integrated Farm Assurance/i.test(c.product) && (/^Certified$/i.test(c.status) || /CERTIFIED$/.test(c.status_id)) && c.valid_to)
              .sort((a, b) => b.valid_to.localeCompare(a.valid_to));
            o.certs = certs;
            if (ok.length) { o.result = 'certified'; o.valid_to = ok[0].valid_to; o.group_ggn = ok[0].group_ggn; o.group_name = ok[0].group_name; }
            else o.result = certs.length ? 'expired' : 'not_searched';
          }
        }
      } catch (e) { o.result = 'not_searched'; o.err = String(e).slice(0, 200); }
      out.push(o);
      await sleep(1000);
    }
    return out;
  }

  async function pick(d, inp, text) {
    inp.focus(); setVal(d, inp, ''); await sleep(300); setVal(d, inp, text);
    for (let i = 0; i < 20; i++) {
      await sleep(300);
      const o = [...d.querySelectorAll('[role=option]')].find(e => e.innerText.trim() === text);
      if (o) { o.click(); await sleep(400); return true; }
    }
    return false;
  }

  async function byProduct(products) {
    const d = doc(); const out = {};
    for (const p of products) {
      try {
        let ok = false;
        for (let t = 0; t < 3 && !ok; t++) {  // 切り替えた直後は候補が出ないことがあるので、3回まで
          await method(d, 'ProductId'); await sleep(800 * t);
          const ins = inputs(d);
          ok = (await pick(d, ins[0], p)) && (await pick(d, ins[1], 'Japan'));
        }
        if (!ok) { out[p] = { error: 'product or country not found' }; continue; }
        let rows = await search(d, gridRows(d));
        if (rows === null) { out[p] = { error: 'timeout' }; continue; }
        // 残りを全部読み込む（表の「下まで来たら次を読む」処理 onRowsScrollEnd を呼ぶ。画面が裏だとスクロールでは読み込まれないため。
        // 数が3回続けて増えなくなるまで。1回3秒待つ）
        let last = rows.length, same = 0;
        for (let i = 0; i < 80 && rows.length; i++) {
          const more = gridFn(d, 'onRowsScrollEnd');
          if (more) more({});
          else { const sc = d.querySelector('.MuiDataGrid-virtualScroller'); if (sc) { sc.scrollTop = sc.scrollHeight; sc.dispatchEvent(new Event('scroll')); } }
          await sleep(3000);
          const r = gridRows(d) || rows;
          if (r.length === last) { if (++same >= 3) break; } else { same = 0; last = r.length; rows = r; }
        }
        out[p] = { ids: rows.map(r => r.producerId) };
      } catch (e) { out[p] = { error: String(e).slice(0, 150) }; }
      await sleep(1000);
    }
    return out;
  }

  window.__ggapRun = function (req) {
    window.__ggapState = { done: false, out: null, error: null };
    (async () => ({ ggns: await byGgn(req.ggns || []), products: await byProduct(req.products || []) }))()
      .then(r => { window.__ggapState = { done: true, out: r, error: null }; })
      .catch(e => { window.__ggapState = { done: true, out: null, error: String(e) }; });
    return 'started';
  };
})();
'ok';
