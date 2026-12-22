"""個人頁：今天要不要做事、核心與實驗區各自跟 0050 比、手癢紀錄。

持股只存在瀏覽器（localStorage meV1），頁面本身不含任何個人資料。沒有從公開頁連過來。
"""
import json
import os

import config as cfg

_JS = r"""<script>(function(){
var root=document.getElementById('me');if(!root)return;
var ADV=JSON.parse(root.dataset.adv),KEY='meV1',P=null,U={},E={plan:[],lots:[],cap:20,done:[],skip:[],urge:[]},S,form=null,U1={},msg='';
try{S=JSON.parse(localStorage.getItem(KEY))}catch(e){}
S=Object.assign({},E,S&&typeof S==='object'?S:{});
var WHY=['怕跌','怕錯過','看到新聞','朋友說的'];
function save(){try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){msg='這台裝置存不進去，請先關掉無痕模式。'}}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function p2(n){return (n<10?'0':'')+n}
function iso(d){return d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate())}
var T=iso(new Date()),YM=T.slice(0,7);
function plus(d,n){var x=new Date(d+'T12:00:00');x.setDate(x.getDate()+n);return iso(x)}
function md(d){return +d.slice(5,7)+' 月 '+(+d.slice(8))+' 日'}
function pc(x){return (x>=0?'+':'−')+Math.abs(x*100).toFixed(1)+'%'}
function yuan(x){return Math.round(Math.abs(x)).toLocaleString('en-US')+' 元'}
function num(s){return Number(String(s).replace(/[,\s]/g,''))}
function name(c){return P.s[c]?P.s[c][0]:c}
function find(q){q=String(q||'').trim();if(!q)return null;if(P.s[q])return q;var a=Object.keys(P.s),k=a.filter(function(c){return P.s[c][0]===q});
if(k.length)return k[0];k=a.filter(function(c){return P.s[c][0].indexOf(q)>=0});return k.length===1?k[0]:null}
function val(c,i){var s=P.s[c];if(!s)return null;if(typeof s[2]==='string')s[2]=s[2].split(',').map(Number);return i<s[1]?null:s[2][i-s[1]]}
function wk(d){var n=P.w.length-1,i=0;while(i<n&&P.w[i]<d)i++;return i}
function ret(c,a,b){var x=val(c,a),y=val(c,b);return x&&y?y/x-1:null}
/* 定額計畫展開成每月一筆；標記沒扣的月份不算 */
function planBuys(){var o=[];S.plan.forEach(function(p){var y=+p.from.slice(0,4),m=+p.from.slice(5,7);
for(;;){var k=y+'-'+p2(m),d=k+'-'+p2(p.day);if(d>T||(p.to&&k>p.to))break;
if(S.skip.indexOf(k)<0&&(k!==YM||S.done.indexOf(k)>=0))o.push({c:p.c,d:d,a:p.a});if(++m>12){m=1;y++}}});return o}
function tally(list){var n=P.w.length-1,r={cost:0,me:0,etf:0,open:0,old:0,n:0};list.forEach(function(l){
if(l.d<P.w[0]){r.old++;return}var i=wk(l.d),j=l.x?wk(l.x):n,x=ret(l.c,i,j),y=ret('0050',i,j);if(x==null||y==null){r.old++;return}
r.n++;r.cost+=l.a;r.me+=l.a*(1+x);r.etf+=l.a*(1+y);if(!l.x)r.open+=l.a*(1+x)});return r}
function b(act,t,cls,x){return '<button type="button" class="mb '+(cls||'')+'" data-act="'+act+'"'+(x||'')+'>'+t+'</button>'}
function card(h){return '<div class="card mec">'+h+'</div>'}
function due(){return S.plan.filter(function(p){return !p.to&&p.from<=YM&&YM+'-'+p2(p.day)<=T})}
function judge(u){var e=plus(u.d,91);if(e>P.w[P.w.length-1])return null;var i=wk(u.d),j=wk(e),x=ret(u.c,i,j),y=ret('0050',i,j);
if(x==null||y==null)return null;return {x:x,y:y,ok:u.t==='buy'?x>y:x<y}}
function today(core,exp){var li=[],btn='',title='沒事，照舊';
var crash=ADV.action!=='定額照扣';if(crash){title='大跌中，照扣，別停';li.push(esc(ADV.why))}
var held={};S.lots.forEach(function(l){if(!l.x)held[l.c]=1});S.plan.forEach(function(p){held[p.c]=1});
var fl=Object.keys(held).filter(function(c){return U[c]&&U[c].fg});
fl.forEach(function(c){li.push('<b>'+esc(name(c))+'</b> '+esc(U[c].fg)+(U[c].ft?'：'+esc(U[c].ft):''))});
var tot=core.open+exp.open,sh=tot?exp.open/tot*100:0;
if(tot&&sh>S.cap)li.push('實驗區占 '+sh.toFixed(0)+'%，超過你自己訂的 '+S.cap+'%。');
var rv=S.urge.filter(function(u){return !u.seen&&judge(u)}).length;if(rv)li.push('有 '+rv+' 次手癢滿三個月了，下面有答案。');
if(!crash&&li.length)title='有 '+li.length+' 件事看一下';
var d=due();if(d.length&&S.done.indexOf(YM)<0&&S.skip.indexOf(YM)<0){title=crash?'大跌中，照扣，別停':'該扣款了';
li.unshift('這個月：'+d.map(function(p){return esc(name(p.c))+' '+yuan(p.a)}).join('、'));btn='<div class="mrow2">'+b('paid','扣了','pri')+b('unpaid','這個月沒扣')+'</div>'}
else if(d.length)btn='<div class="mrow2">'+b('redo','這個月'+(S.done.indexOf(YM)>=0?'扣了 ✓':'沒扣')+'，按錯了？','sm')+'</div>';
return card('<div class="muted">今天</div><div class="mt">'+title+'</div>'+li.map(function(x){return '<div class="ml">'+x+'</div>'}).join('')+btn)}
function vs(r){var d=r.me-r.etf;return Math.abs(d)<0.5?'和 0050 一樣':'<b>'+(d>=0?'贏':'輸')+' 0050 '+yuan(d)+'</b>'}
function books(core,exp,buys){var h='',n=P.w.length-1,tot=core.open+exp.open;
function part(t,r,empty){h+='<div class="mp"><div class="mh">'+t+'</div>'+(r.n?'<div>'+vs(r)+'</div><div class="muted">你 '+pc(r.me/r.cost-1)+'　同樣時間買 0050 '+pc(r.etf/r.cost-1)+'</div>':'<div class="muted">'+empty+'</div>')
+(r.old?'<div class="muted">有 '+r.old+' 筆沒有當時的價格，沒算進去。</div>':'')+'</div>'}
part('核心：每月定額',core,'還沒設定。');
h+='<div class="mrow2">'+b('plan',S.plan.some(function(p){return !p.to})?'改定額':'設定定額',S.plan.length?'':'pri')+'</div>';
part('實驗區：自己選的',exp,'還沒有。');
if(tot)h+='<div class="muted">實驗區占 '+(exp.open/tot*100).toFixed(0)+'%，你訂的上限是 '+S.cap+'%。</div>';
h+='<div class="mrow2">'+b('lot','加一筆')+b('cap','改上限')+'</div>';
if(S.lots.length)h+='<details><summary>每一筆</summary>'+S.lots.map(function(l,i){var r=tally([l]);return '<div class="mi"><div><b>'+esc(name(l.c))+'</b> <span class="muted">'+l.d+(l.x?' → '+l.x+' 賣出':'')+'</span><br>'+(r.n?vs(r):'<span class="muted">沒有當時的價格</span>')+'</div><div>'
+(l.x?'':b('sell','賣了','sm',' data-i="'+i+'"'))+b('del','刪','sm',' data-i="'+i+'"')+'</div></div>'}).join('')+'</details>';
var a=P.s['009816'],z=P.s['0050'];if(a&&z){var i=Math.max(a[1],z[1]);h+='<div class="mp"><div class="mh">009816 和 0050</div><div>'+pc(ret('009816',i,n))+'　對　'+pc(ret('0050',i,n))+'</div><div class="muted">'+P.w[i]+' 起，含息。時間還短，看不出誰比較好。</div></div>'}
return card(h)}
function urges(){var h='<div class="mh">手癢了？先記下來</div>';
if(!U1.t)h+='<div class="mrow2">'+b('ut','想買','',' data-v="buy"')+b('ut','想賣','',' data-v="sell"')+'</div>';
else if(!U1.c){var cs={};S.lots.forEach(function(l){if(!l.x)cs[l.c]=1});S.plan.forEach(function(p){if(!p.to)cs[p.c]=1});
h+='<div class="muted">想'+(U1.t==='buy'?'買':'賣')+'哪一檔？</div><div class="mrow2">'+Object.keys(cs).map(function(c){return b('uc',esc(name(c)),'',' data-v="'+esc(c)+'"')}).join('')+b('uo','其他')+b('ux','取消')+'</div>'
+(U1.o?'<div class="mf"><label>代碼或名稱<input id="uq" autocomplete="off"></label>'+b('uq','下一步','pri')+'</div>':'')}
else h+='<div class="muted">想'+(U1.t==='buy'?'買':'賣')+esc(name(U1.c))+'，因為？</div><div class="mrow2">'+WHY.map(function(w){return b('uw',w,'',' data-v="'+w+'"')}).join('')+b('ux','取消')+'</div>';
var done=[],wait=[];S.urge.forEach(function(u,i){var j=judge(u);(j?done:wait).push([u,j,i])});
if(done.length){var g={};done.forEach(function(x){var k=g[x[0].w]=g[x[0].w]||[0,0];k[0]++;if(x[1].ok)k[1]++});
h+='<div class="mp"><div class="mh">你的手癢準不準</div>'+Object.keys(g).map(function(k){return '<div>'+esc(k)+'：'+g[k][0]+' 次，對 '+g[k][1]+' 次</div>'}).join('')+'</div>'}
var all=done.reverse().map(function(x){var u=x[0],j=x[1];return '<div class="mi"><div><b>'+(j.ok?'想對了':'想錯了')+'</b> 想'+(u.t==='buy'?'買':'賣')+esc(name(u.c))+'<span class="muted">（'+esc(u.w)+'）<br>'+u.d+' 起三個月 '+pc(j.x)+'，0050 '+pc(j.y)+'</span></div>'+b('ud','刪','sm',' data-i="'+x[2]+'"')+'</div>'})
.concat(wait.reverse().map(function(x){var u=x[0];return '<div class="mi"><div>想'+(u.t==='buy'?'買':'賣')+esc(name(u.c))+'<span class="muted">（'+esc(u.w)+'）<br>'+u.d+' 記的，'+plus(u.d,91)+' 之後看答案</span></div>'+b('ud','刪','sm',' data-i="'+x[2]+'"')+'</div>'}));
if(all.length)h+='<details'+(done.some(function(x){return !x[0].seen})?' open':'')+'><summary>全部紀錄</summary>'+all.join('')+'</details>';
return card(h)}
function inp(id,l,v,x){return '<label>'+l+'<input id="'+id+'" value="'+esc(v)+'" '+(x||'')+'></label>'}
function formHtml(){if(!form)return '';var h='',p;
if(form.k==='plan'){p=S.plan.filter(function(q){return !q.to})[0]||{c:'0050',a:'',day:6,from:YM};
h=inp('f1','定額哪一檔',p.c,'autocomplete="off"')+inp('f2','每月多少錢',p.a,'inputmode="numeric" placeholder="例：5000"')+inp('f3','每月幾號扣',p.day,'inputmode="numeric"')+inp('f4',form.edit?'新設定從哪個月開始':'從哪個月開始扣',form.edit?YM:p.from,'type="month"')}
if(form.k==='lot')h=inp('f1','哪一檔','','placeholder="代碼或名稱" autocomplete="off"')+inp('f2','買了多少錢','','inputmode="numeric" placeholder="例：30000"')+inp('f3','哪天買',T,'type="date" max="'+T+'"');
if(form.k==='sell')h='<div>'+esc(name(S.lots[form.i].c))+'整筆賣出</div>'+inp('f1','哪天賣',T,'type="date" min="'+S.lots[form.i].d+'" max="'+T+'"');
if(form.k==='cap')h=inp('f1','實驗區最多占幾 %',S.cap,'inputmode="numeric"');
if(form.k==='load')h='<label>貼上備份文字<textarea id="f1" rows="4"></textarea></label><div class="muted">會蓋掉這台裝置現在的紀錄。</div>';
return '<div class="card mec mf" id="mform">'+h+(form.err?'<div class="me2" role="alert">'+form.err+'</div>':'')+'<div class="mrow2">'+b('ok','存起來','pri')+b('no','取消')+'</div></div>'}
function clean(o){function A(x){return Array.isArray(x)?x:[]}function D(x){return /^\d{4}-\d\d-\d\d$/.test(x)}function M(x){return /^\d{4}-\d\d$/.test(x)}
function C(x){return /^[0-9A-Z]{4,7}$/.test(x)}
return {plan:A(o.plan).filter(function(p){return C(p.c)&&p.a>0&&p.day>=1&&p.day<=28&&M(p.from)&&(!p.to||M(p.to))}),lots:A(o.lots).filter(function(l){return C(l.c)&&l.a>0&&D(l.d)&&(!l.x||D(l.x))}),
cap:o.cap>=0&&o.cap<=100?+o.cap:20,done:A(o.done).filter(M),skip:A(o.skip).filter(M),urge:A(o.urge).filter(function(u){return C(u.c)&&D(u.d)&&(u.t==='buy'||u.t==='sell')&&WHY.indexOf(u.w)>=0})}}
function submit(){function v(i){var e=document.getElementById('f'+i);return e?e.value.trim():''}
function bad(t){form.err=t;form.keep=[1,2,3,4].map(v);draw();form.keep.forEach(function(x,i){var e=document.getElementById('f'+(i+1));if(e)e.value=x})}
var c,a,d;
if(form.k==='plan'){c=find(v(1));a=num(v(2));d=num(v(3));if(!c)return bad('找不到這檔，請填代碼。');if(!(a>0))return bad('請填每月金額。');if(!(d>=1&&d<=28&&d%1===0))return bad('扣款日請填 1 到 28。');
if(!/^\d{4}-\d\d$/.test(v(4)))return bad('請選開始的月份。');var f=v(4);
if(f<P.w[0].slice(0,7))return bad('只有 '+P.w[0].slice(0,7)+' 以後的行情，請從那之後開始。');
S.plan=S.plan.filter(function(p){return p.from<f});S.plan.forEach(function(p){if(!p.to||p.to>=f){var y=+f.slice(0,4),m=+f.slice(5,7)-1;if(!m){m=12;y--}p.to=y+'-'+p2(m)}});
S.plan.push({c:c,a:a,day:d,from:f})}
if(form.k==='lot'){c=find(v(1));a=num(v(2));d=v(3);if(!c)return bad('找不到這檔，請填代碼。');if(!(a>0))return bad('請填買了多少錢。');if(!d||d>T)return bad('請選買進日期。');
if(d<P.w[0])return bad('只有 '+P.w[0]+' 以後的行情，更早的算不了。');if(val(c,wk(d))==null)return bad('那天還沒有這檔的價格。');S.lots.push({c:c,d:d,a:a})}
if(form.k==='sell'){d=v(1);if(!d||d<S.lots[form.i].d||d>T)return bad('賣出日期不對。');S.lots[form.i].x=d}
if(form.k==='cap'){a=num(v(1));if(v(1)===''||!(a>=0&&a<=100))return bad('請填 0 到 100。');S.cap=a}
if(form.k==='load'){try{var o=JSON.parse(v(1));if(!o||!Array.isArray(o.lots)||!Array.isArray(o.plan))throw 0;S=clean(o)}catch(e){return bad('這不是備份文字。')}}
form=null;save();draw()}
function draw(){var buys=planBuys(),core=tally(buys),exp=tally(S.lots);
root.innerHTML=(msg?'<div class="card mec" role="status">'+msg+'</div>':'')+today(core,exp)+formHtml()+urges()+books(core,exp,buys)
+'<div class="mrow2">'+b('dump','複製備份')+b('load','還原備份')+'</div>';
S.urge.forEach(function(u){if(judge(u))u.seen=1})}
root.addEventListener('click',function(e){var t=e.target.closest('[data-act]');if(!t)return;var a=t.dataset.act,v=t.dataset.v,i=+t.dataset.i;msg='';
if(a==='ok')return submit();
if(a==='no')form=null;
if(a==='plan')form={k:a,edit:S.plan.length>0};
if(a==='lot'||a==='cap'||a==='load'||a==='sell')form={k:a,i:i};
if(a==='redo'){S.done=S.done.filter(function(x){return x!==YM});S.skip=S.skip.filter(function(x){return x!==YM})}
if(a==='paid')S.done.push(YM);if(a==='unpaid')S.skip.push(YM);
if(a==='del'&&confirm('刪掉這筆？'))S.lots.splice(i,1);
if(a==='ud'&&confirm('刪掉這筆？'))S.urge.splice(i,1);
if(a==='ut')U1={t:v};if(a==='uc')U1.c=v;if(a==='uo')U1.o=1;if(a==='ux')U1={};
if(a==='uq'){var c=find(document.getElementById('uq').value);if(c)U1.c=c;else msg='找不到這檔，請填代碼。'}
if(a==='uw'){S.urge.push({t:U1.t,c:U1.c,d:T,w:v});U1={};msg='記下了，今天先別動。'+md(plus(T,91))+'之後告訴你對不對。'}
if(a==='dump'){navigator.clipboard.writeText(JSON.stringify(S)).then(function(){t.textContent='已複製，貼到備忘錄存著'},function(){t.textContent='複製失敗'});return}
save();draw();if(form){var f=document.getElementById('mform');if(f)f.scrollIntoView({block:'center'})}else if(msg)scrollTo(0,0)});
function get(u){return fetch(u).then(function(r){if(!r.ok)throw 0;return r.json()})}
function start(){root.innerHTML='<div class="muted">讀取行情中…</div>';
Promise.all([get('prices.json'),get('universe.json').catch(function(){return []})]).then(function(r){P=r[0];r[1].forEach(function(x){U[x.c]=x});S=Object.assign({},E,clean(S));draw();save()},
function(){root.innerHTML='<div>行情讀取失敗，紀錄還在。</div>'+b('retry','再試一次');root.querySelector('button').onclick=start})}
start();if(navigator.storage&&navigator.storage.persist)navigator.storage.persist();
})();</script>"""

_CSS = """<style>.mec{display:block;padding:16px 18px;margin:14px 0;line-height:1.65}.mt{font-size:26px;font-weight:800;margin:2px 0 6px}
.ml{padding:6px 0;font-size:14.5px}.mh{font-weight:700;font-size:15.5px}.mp{padding:12px 0 4px}.mrow2{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 4px}
.mb{min-height:44px;padding:0 16px;border-radius:12px;font-size:15px;font-weight:700;border:1px solid #2f7cc4;background:none;color:#1f6bb0}
.mb.pri{background:#1f6bb0!important;color:#fff!important}.mb.sm{padding:0 10px;font-size:13px;margin-left:6px}
.mi{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 0;border-top:1px solid rgba(120,140,170,.22);font-size:14px}.mi>div:last-child{white-space:nowrap}
.mec details{margin-top:8px}.mec summary{min-height:44px;display:list-item;line-height:44px;font-size:14px}
.mf label{display:block;font-size:13px;margin:8px 0}.mf input,.mf textarea{display:block;width:100%;box-sizing:border-box;min-height:44px;margin-top:3px;padding:8px 10px;font-size:16px;border:1px solid #cfdbe7;border-radius:10px;background:#fff;color:inherit}
.me2{color:#b3261e;font-size:14px;font-weight:700}</style>"""


def page(advice) -> str:
    import html as h

    import stock
    from dashboard import nav, with_pwa
    adv = h.escape(json.dumps({"action": advice.get("action", "定額照扣"), "why": advice.get("why", "")}, ensure_ascii=False), quote=True)
    body = (_CSS + '<h1>我的</h1><div id="me" data-adv="%s"></div>'
            '<div class="muted" style="margin-top:12px;line-height:1.7">紀錄只存在這台裝置，不會上傳。清除瀏覽資料會一起刪掉，記得偶爾備份。'
            '用每週收盤價估算，含息，沒扣手續費和稅；手癢對不對，是看之後三個月有沒有贏 0050。</div>' % adv)
    out = with_pwa(stock._page_html("我的", nav("", include_css=True), body, _JS))
    out = out.replace('class="wrap wide"', 'class="wrap"').replace("</head>", '<meta name="robots" content="noindex"></head>', 1)
    # 不掛 manifest：加到主畫面時才會打開這一頁，而不是首頁
    out = out.replace('<link rel="manifest" href="manifest.webmanifest">', "")
    return out.replace('<meta http-equiv="refresh" content="%d">' % getattr(cfg, "STOCKS_REFRESH_SECONDS", 3600), "")


def render(advice) -> None:
    with open(os.path.join(cfg.OUTPUT_DIR, "me.html"), "w", encoding="utf-8") as f:
        f.write(page(advice))
