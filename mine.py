"""「你有沒有贏 0050」頁。只在瀏覽器裡算，不上傳任何資料。"""
import os

import config as cfg

_JS = r"""<script>(function(){
var P=null,box=document.getElementById('mrows'),out=document.getElementById('mout');if(!box)return;
var KEY='mineRows',rows;try{rows=JSON.parse(localStorage.getItem(KEY))}catch(e){}
if(!Array.isArray(rows)||!rows.length)rows=[{c:'',d:'',a:''}];
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function save(){try{localStorage.setItem(KEY,JSON.stringify(rows))}catch(e){}}
function draw(){box.innerHTML=rows.map(function(r,i){return '<div class="mrow">'
+'<label>股票<input data-i="'+i+'" data-k="c" value="'+esc(r.c)+'" placeholder="代碼或名稱" autocomplete="off"></label>'
+'<label>買進日期<input data-i="'+i+'" data-k="d" type="date" value="'+esc(r.d)+'"></label>'
+'<label>買了多少錢<input data-i="'+i+'" data-k="a" inputmode="numeric" value="'+esc(r.a)+'" placeholder="例：50000"></label>'
+(rows.length>1?'<button type="button" class="mdel" data-del="'+i+'" aria-label="刪除這筆">✕</button>':'')+'</div>'}).join('')}
function find(q){q=q.trim();if(P.s[q])return q;var k=Object.keys(P.s).filter(function(c){return P.s[c][0]===q});
if(k.length)return k[0];k=Object.keys(P.s).filter(function(c){return P.s[c][0].indexOf(q)>=0});return k.length===1?k[0]:null}
function val(c,i){var s=P.s[c];if(typeof s[2]==='string')s[2]=s[2].split(',').map(Number);return i<s[1]?null:s[2][i-s[1]]}
function pc(x){return (x>=0?'+':'−')+Math.abs(x*100).toFixed(1)+'%'}
function yuan(x){return Math.round(Math.abs(x)).toLocaleString('en-US')+' 元'}
function calc(){var n=P.w.length-1,h='',me=0,etf=0,cost=0,ok=0;
rows.forEach(function(r){if(!r.c.trim()&&!r.d&&!r.a)return;
var c=r.c.trim()?find(r.c):null,a=Number(String(r.a).replace(/[,\s]/g,'')),nm=c?P.s[c][0]+' '+c:esc(r.c||'這筆');
function bad(t){h+='<div class="mres"><b>'+nm+'</b><div class="muted">'+t+'</div></div>'}
if(!c)return bad('找不到這檔，請改用 4～6 位代碼。');
if(!r.d)return bad('請填買進日期。');if(!(a>0))return bad('請填買了多少錢。');
var i=0;while(i<=n&&P.w[i]<r.d)i++;
if(r.d<P.w[0])return bad('只有 '+P.w[0]+' 以後的資料，更早的算不了。');
if(i>=n)return bad('買進不到一週，還看不出結果。');
var p=val(c,i),b=val('0050',i);if(p==null)return bad('那時候還沒有這檔的價格，請確認日期。');
var x=val(c,n)/p-1,y=val('0050',n)/b-1,g=a*(x-y);cost+=a;me+=a*(1+x);etf+=a*(1+y);ok++;
h+='<div class="mres"><b>'+nm+'</b> <span class="mtag '+(g>=0?'win':'lose')+'">'+(g>=0?'贏':'輸')+' 0050 '+yuan(g)+'</span>'
+'<div class="muted">你 '+pc(x)+'　同一週買 0050 '+pc(y)+'</div></div>'});
if(!ok){out.innerHTML=h||'<div class="muted">先填一筆再按計算。</div>';return}
var d=me-etf,t=d>=0?'你贏了 0050':'你輸給 0050';
out.innerHTML='<div class="card msum"><div class="muted">'+(ok>1?ok+' 筆合計':'結果')+'・算到 '+P.w[n]+'</div><div class="mbig">'+t+' '+yuan(d)+'</div>'
+'<div>你 '+pc(me/cost-1)+'，同樣的錢同一週買 0050 是 '+pc(etf/cost-1)+'。</div>'
+'<button type="button" id="mcopy">複製結果（不含金額）</button></div>'+h;
document.getElementById('mcopy').onclick=function(){var b=this,s='我的持股 '+pc(me/cost-1)+'，同樣的錢買 0050 是 '+pc(etf/cost-1)+'。'
+(d>=0?'贏了大盤。':'輸給大盤。')+'\n你有沒有贏 0050？自己算：https://kajo-u8s.github.io/stock-tracker/mine.html';
navigator.clipboard.writeText(s).then(function(){b.textContent='已複製'},function(){b.textContent='複製失敗，請手動截圖'})}}
box.addEventListener('input',function(e){var t=e.target;if(t.dataset.k){rows[+t.dataset.i][t.dataset.k]=t.value;save()}});
box.addEventListener('click',function(e){var i=e.target.dataset.del;if(i!=null){rows.splice(+i,1);save();draw()}});
document.getElementById('madd').onclick=function(){rows.push({c:'',d:'',a:''});save();draw()};
document.getElementById('mgo').onclick=function(){var b=this;if(P)return calc();b.disabled=true;b.textContent='讀取行情中…';
fetch('prices.json').then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){P=d;calc()})
.catch(function(){out.innerHTML='<div class="muted">行情讀取失敗，請再按一次。</div>'})
.then(function(){b.disabled=false;b.textContent='算給我看'})};
draw();})();</script>"""

_CSS = """<style>.mrow{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:8px 10px;padding:12px 0;border-bottom:1px solid rgba(120,140,170,.22)}
.mrow label{font-size:12.5px;color:var(--muted,#5b6d80);min-width:0}.mrow label:first-child{grid-column:1/-1}.mrow:has(.mdel) label:first-child{padding-right:44px}
.mrow input{display:block;width:100%;box-sizing:border-box;min-height:44px;margin-top:3px;padding:8px 10px;font-size:16px;border:1px solid #cfdbe7;border-radius:10px;background:#fff;color:inherit}
.mdel{position:absolute;right:0;top:12px;width:40px;height:40px;border:0;background:none;font-size:16px;color:#5b6d80}
#madd,#mgo,#mcopy{min-height:46px;border-radius:12px;font-size:15px;font-weight:700;border:1px solid #2f7cc4;background:none;color:#1f6bb0;padding:0 16px;margin-top:12px}
#mgo{background:#1f6bb0;color:#fff;width:100%}.mbig{font-size:24px;font-weight:800;margin:4px 0 6px}
.mres{padding:12px 0;border-bottom:1px solid rgba(120,140,170,.22)}.mtag{font-size:13px;font-weight:700;margin-left:4px}
.mtag.win{color:#c23030}.mtag.lose{color:#1a7f4b}.msum{display:block;padding:16px 18px;margin:16px 0 4px}</style>"""


def page() -> str:
    import stock
    from dashboard import nav, with_pwa
    body = (_CSS + '<h1>你有沒有贏 0050</h1>'
            '<div class="muted">填你買了什麼，看看同一時間買 0050 會怎樣。</div>'
            '<div class="card" style="display:block;padding:6px 18px 18px;margin-top:14px"><div id="mrows"></div>'
            '<button type="button" id="madd">＋ 再加一筆</button><button type="button" id="mgo">算給我看</button></div>'
            '<div id="mout" aria-live="polite"></div>'
            '<div class="muted" style="margin-top:16px;line-height:1.7">你填的內容只存在這台裝置，不會上傳。'
            '用每週最後一個交易日的收盤價估算，買進當週的價格和你實際成交價會有落差；'
            '已把配息算進去，沒有扣手續費和稅。行情每週更新一次，涵蓋近 5 年。非投資建議。</div>')
    html = stock._page_html("你有沒有贏 0050", nav("index", include_css=True), body, _JS)
    return with_pwa(html.replace('class="wrap wide"', 'class="wrap"')
                    .replace('<meta http-equiv="refresh" content="%d">' % getattr(cfg, "STOCKS_REFRESH_SECONDS", 3600), ""))


def render() -> None:
    with open(os.path.join(cfg.OUTPUT_DIR, "mine.html"), "w", encoding="utf-8") as f:
        f.write(page())
