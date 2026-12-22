"""「自己的紀錄」元件：首頁放 ETF 低點計畫，個股頁放買前檢查、上限與手癢紀錄。

紀錄只存在瀏覽器（localStorage meV1），兩頁共用；頁面本身不含任何個人資料。
沒有紀錄的人不會下載行情，按了按鈕才抓。me.html 是舊網址，只負責轉到首頁。
"""
import datetime as dt
import html
import json
import os

import config as cfg

_JS = r"""<script>(function(){
var root=document.getElementById('me');if(!root)return;
var MODE=root.dataset.mode,MK=JSON.parse(root.dataset.mk),KEY='meV1',P=null,U={},F={},E={cash:[],lots:[],l1:10,s1:50,l2:20,wait:12,cap:20,one:10,urge:[]},S,form=null,U1={},msg='';
try{S=JSON.parse(localStorage.getItem(KEY))}catch(e){}
S=Object.assign({},E,S&&typeof S==='object'?S:{});
var WHY=['跌深了','怕跌','怕錯過','看到新聞','朋友說的'];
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
/* 舊版的每月定額轉成一筆一筆的買進（當天有錢當天買） */
function oldPlan(o){var r=[];(Array.isArray(o.plan)?o.plan:[]).forEach(function(p){if(!/^\d{4}-\d\d$/.test(p.from)||!(p.a>0))return;var y=+p.from.slice(0,4),m=+p.from.slice(5,7);
for(;;){var k=y+'-'+p2(m),d=k+'-'+p2(p.day);if(d>T||(p.to&&k>p.to))break;
if((o.skip||[]).indexOf(k)<0&&(k!==YM||(o.done||[]).indexOf(k)>=0))r.push({c:p.c,d:d,a:p.a});if(++m>12){m=1;y++}}});return r}
function etf(c){return c.slice(0,2)==='00'}
function addM(d,n){var y=+d.slice(0,4),m=+d.slice(5,7)-1+n;y+=Math.floor(m/12);m=(m%12+12)%12;return y+'-'+p2(m+1)+'-'+p2(Math.min(+d.slice(8),28))}
/* base：回傳「拿來比的那個做法」的報酬。個股＝同一天買 0050；ETF＝錢一到手就買同一檔 */
function tally(list,base){var n=P.w.length-1,r={cost:0,me:0,etf:0,open:0,old:0,n:0};list.forEach(function(l){
if((l.r||l.d)<P.w[0]){r.old++;return}var i=wk(l.d),j=l.x?wk(l.x):n,x=ret(l.c,i,j),y=base(l,i,j);if(x==null||y==null){r.old++;return}
r.n++;r.cost+=l.a;r.me+=l.a*(1+x);r.etf+=l.a*(1+y);if(!l.x)r.open+=l.a*(1+x)});return r}
function vs50(l,i,j){return ret('0050',i,j)}
function direct(l,i,j){var k=wk(l.r||l.d),y=ret(l.c,k,j);return y==null?ret('0050',k,j):y}
function sum(){var n=P.w.length-1,R={e:tally(S.lots.filter(function(l){return etf(l.c)}),direct),s:tally(S.lots.filter(function(l){return !etf(l.c)}),vs50),cash:0};
R.wait=R.e.me-R.e.etf;S.cash.forEach(function(k){R.cash+=k.a;var y=k.d<P.w[0]?null:ret('0050',wk(k.d),n);if(y!=null)R.wait-=k.a*y});
R.tot=R.cash+R.e.open+R.s.open;R.one={};S.lots.forEach(function(l){if(!l.x&&!etf(l.c)){var x=tally([l],vs50);R.one[l.c]=(R.one[l.c]||0)+x.open}});return R}
/* 從這波高點以後，每條線買過就不再提醒；大盤創新高後重新開始 */
function lines(R){var got=S.lots.filter(function(l){return l.k&&l.d>MK.peak}),used=got.reduce(function(t,l){return t+l.a},0),base=R.cash+used,down=-MK.dd*100,
want=(down>=S.l1?base*S.s1/100:0)+(down>=S.l2?base*(100-S.s1)/100:0);return {down:down,due:Math.round(Math.min(R.cash,Math.max(0,want-used))),next:down<S.l1?S.l1:down<S.l2?S.l2:null}}
function b(act,t,cls,x){return '<button type="button" class="mb '+(cls||'')+'" data-act="'+act+'"'+(x||'')+'>'+t+'</button>'}
function card(h){return '<div class="card mec">'+h+'</div>'}
function judge(u){var e=plus(u.d,91);if(e>P.w[P.w.length-1])return null;var i=wk(u.d),j=wk(e),x=ret(u.c,i,j),y=ret('0050',i,j);
if(x==null||y==null)return null;return {x:x,y:y,ok:u.t==='buy'?x>y:x<y}}
function todayEtf(R){var L=lines(R),li=[],title='還沒到，不用動',buy=false;
if(L.next)li.push('再跌 '+Math.max(1,Math.ceil(L.next-L.down))+' 個百分點，才到你訂的 '+L.next+'% 線。');
if(L.due>0){title='你訂的線到了';buy=true;li=['照你的計畫，這次買 <b>'+yuan(L.due)+'</b>。','跌到這裡還可能再跌：1998 年以來，跌 10% 或 20% 之後，最慘都又跌了 48%。']}
else if(!L.next){title='不用動';li.push(R.cash<1?'等低點的錢都買完了。':'這條線該買的都買了。')}
var late=S.cash.filter(function(k){return addM(k.d,S.wait)<=T}).reduce(function(t,k){return t+k.a},0);
if(late>0){if(!L.due)title='等太久了';buy=true;li.push('有 '+yuan(late)+' 等超過 '+S.wait+' 個月，到你訂的期限。')}
return '<div class="mt">'+title+'</div>'+li.map(function(x){return '<div class="ml">'+x+'</div>'}).join('')+'<div class="mrow2">'+(buy?b('buy','我買了','pri')+b('cash','放錢進來'):b('cash','放錢進來')+b('buy','我買了'))+b('rule','改計畫')+'</div>'}
function todayStk(R){var li=[];
if(R.tot){var sh=R.s.open/R.tot*100;if(sh>S.cap)li.push('個股一共占 '+sh.toFixed(0)+'%，超過你訂的 '+S.cap+'%。');
Object.keys(R.one).forEach(function(c){var x=R.one[c]/R.tot*100;if(x>S.one)li.push(esc(name(c))+'占 '+x.toFixed(0)+'%，超過單檔上限 '+S.one+'%。')})}
Object.keys(R.one).forEach(function(c){if(U[c]&&U[c].fg)li.push('<b>'+esc(name(c))+'</b> '+esc(U[c].fg)+(U[c].ft?'：'+esc(U[c].ft):''))});
var rv=S.urge.filter(function(u){return !u.seen&&judge(u)}).length;if(rv)li.push('有 '+rv+' 次判斷滿三個月了，下面有答案。');
return li.length?card('<div class="mt">有 '+li.length+' 件事看一下</div>'+li.map(function(x){return '<div class="ml">'+x+'</div>'}).join('')):''}
function vs(d,t){return Math.abs(d)<0.5?'和'+t+'一樣':'<b>'+(d>=0?'比'+t+'多 ':'比'+t+'少 ')+yuan(d)+'</b>'}
function rows(f,base,t){var h=S.lots.map(function(l,i){if(!f(l))return '';var r=tally([l],base);return '<div class="mi"><div><b>'+esc(name(l.c))+'</b> <span class="muted">'+l.d+(l.x?' → '+l.x+' 賣出':'')+(l.r&&l.r<l.d?'，錢從 '+l.r+' 開始等':'')+'</span><br>'+(r.n?vs(r.me-r.etf,t):'<span class="muted">沒有當時的價格</span>')+'</div><div>'
+(l.x?'':b('sell','賣了','sm',' data-i="'+i+'"'))+b('del','刪','sm',' data-i="'+i+'"')+'</div></div>'}).join('');return h?'<details><summary>每一筆</summary>'+h+'</details>':''}
function bookEtf(R){if(!R.cash&&!R.e.n&&!R.e.old)return intro();
return card(todayEtf(R)+'<div class="mp"><div>'+vs(R.wait,'當初直接買')+'</div><div class="muted">還在等 '+yuan(R.cash)+'，已買的現在值 '+yuan(R.e.open)+'</div>'
+'<div class="muted">計畫：跌 '+S.l1+'% 買 '+S.s1+'%，跌 '+S.l2+'% 買剩下的，最多等 '+S.wait+' 個月。</div>'
+(R.e.old?'<div class="muted">有 '+R.e.old+' 筆沒有當時的價格，沒算進去。</div>':'')+'</div>'
+(S.cash.length?'<details><summary>還在等的錢</summary>'+S.cash.map(function(k,i){return '<div class="mi"><div>'+yuan(k.a)+' <span class="muted">'+k.d+' 開始等</span></div>'+b('dc','刪','sm',' data-i="'+i+'"')+'</div>'}).join('')+'</details>':'')
+rows(function(l){return etf(l.c)},direct,'直接買'))}
function bookStk(R){return !R.s.n&&!R.s.old?'':card('<div class="mh">我的個股</div>'+(R.s.n?'<div>'+vs(R.s.me-R.s.etf,'買 0050 ')+'</div><div class="muted">你 '+pc(R.s.me/R.s.cost-1)+'　同一天買 0050 '+pc(R.s.etf/R.s.cost-1)+'</div>':'<div class="muted">買了就記一筆，看有沒有贏 0050。</div>')
+(R.s.n?'<div class="muted">占全部 '+(R.tot?R.s.open/R.tot*100:0).toFixed(0)+'%，上限 '+S.cap+'%，單檔上限 '+S.one+'%。</div>':'')
+(R.s.old?'<div class="muted">有 '+R.s.old+' 筆沒有當時的價格，沒算進去。</div>':'')+'<div class="mrow2">'+b('lot','買了個股')+(R.s.n?b('cap','改上限'):'')+'</div>'+rows(function(l){return !etf(l.c)},vs50,'買 0050 '))}
/* 沒有紀錄時的畫面：不用先下載行情 */
function intro(){return MODE==='etf'?card('<div class="mh">我的低點計畫</div><div class="muted">先訂好跌多少買多少，到了就告訴你該買多少，也會算等低點有沒有比直接買划算。</div><div class="mrow2">'+b('cash','開始設定','pri')+'</div>')
:card('<div class="mh">想買或想賣？先檢查</div><div class="muted">先看它為什麼跌，再記下你的理由，三個月後告訴你對不對。</div><div class="mrow2">'+b('ut','想買','',' data-v="buy"')+b('ut','想賣','',' data-v="sell"')+b('lot','記一筆買進')+'</div>')}
function backup(){return '<details class="mbk"><summary>備份與還原</summary><div class="muted">紀錄只存在這台裝置，不會上傳；清除瀏覽資料會一起刪掉。</div><div class="mrow2">'+(has()?b('dump','複製備份'):'')+b('load','還原備份')+'</div></details>'}
function has(){return ['cash','lots','urge','plan'].some(function(k){return Array.isArray(S[k])&&S[k].length})}
/* 個股為什麼跌：只列事實，不下買賣結論 */
function check(c,R){var n=P.w.length-1,s=P.s[c],i=Math.max(0,n-52,s[1]),m=i,k;for(k=i;k<=n;k++)if(val(c,k)>=val(c,m))m=k;
var x=ret(c,m,n),y=ret('0050',m,n),f=F[c]||{},o=[],q=R.tot?(R.one[c]||0)/R.tot*100:0;
o.push('離一年高點 '+pc(x)+'。同一段時間 0050 是 '+pc(y)+'，'+(x>-0.05?'其實沒跌多少。':x>=y-0.05?'大致是跟著大盤跌。':'<b>比大盤多跌 '+((y-x)*100).toFixed(0)+' 個百分點，不只是大盤的關係。</b>'));
if(f.yoy!=null)o.push('最近一個月營收年增 '+pc(f.yoy/100)+(f.cyoy!=null?'，今年累計 '+pc(f.cyoy/100):'')+(f.yoy<0?'，<b>生意在變差。</b>':'。'));else o.push('查不到月營收。');
if(U[c]&&U[c].fg)o.push(esc(U[c].fg)+(U[c].ft?'：'+esc(U[c].ft):''));
if(q)o.push('你手上已經有 '+q.toFixed(0)+'%，單檔上限 '+S.one+'%。');
return '<div class="mk"><b>'+esc(name(c))+'為什麼跌？</b>'+o.map(function(t){return '<div class="ml">'+t+'</div>'}).join('')+'<div class="muted">個股跌深不一定會回來。說不出為什麼跌，就先不要買。</div></div>'}
function urges(R){var h='<div class="mh">想買或想賣？先檢查</div>';
if(!U1.t)h+='<div class="mrow2">'+b('ut','想買','',' data-v="buy"')+b('ut','想賣','',' data-v="sell"')+(R.s.n||R.s.old?'':b('lot','記一筆買進'))+'</div>';
else if(!U1.c){var cs={};S.lots.forEach(function(l){if(!l.x)cs[l.c]=1});if(U1.t==='buy')cs['0050']=1;
h+='<div class="muted">想'+(U1.t==='buy'?'買':'賣')+'哪一檔？</div><div class="mrow2">'+Object.keys(cs).map(function(c){return b('uc',esc(name(c)),'',' data-v="'+esc(c)+'"')}).join('')+b('uo','其他')+b('ux','取消')+'</div>'
+(U1.o?'<div class="mf"><label>代碼或名稱<input id="uq" autocomplete="off"></label>'+b('uq','下一步','pri')+'</div>':'')}
else h+=(U1.t==='buy'&&!etf(U1.c)?check(U1.c,R):'')+'<div class="muted">想'+(U1.t==='buy'?'買':'賣')+esc(name(U1.c))+'，因為？</div><div class="mrow2">'+WHY.filter(function(w){return w!==(U1.t==='buy'?'怕跌':'跌深了')}).map(function(w){return b('uw',w,'',' data-v="'+w+'"')}).join('')+b('ux','取消')+'</div>';
var done=[],wait=[];S.urge.forEach(function(u,i){var j=judge(u);(j?done:wait).push([u,j,i])});
if(done.length){var g={};done.forEach(function(x){var k=g[x[0].w]=g[x[0].w]||[0,0];k[0]++;if(x[1].ok)k[1]++});
h+='<div class="mp"><div class="mh">你的判斷準不準</div>'+Object.keys(g).map(function(k){return '<div>'+esc(k)+'：'+g[k][0]+' 次，對 '+g[k][1]+' 次</div>'}).join('')+'</div>'}
var all=done.reverse().map(function(x){var u=x[0],j=x[1];return '<div class="mi"><div><b>'+(j.ok?'想對了':'想錯了')+'</b> 想'+(u.t==='buy'?'買':'賣')+esc(name(u.c))+'<span class="muted">（'+esc(u.w)+'）<br>'+u.d+' 起三個月 '+pc(j.x)+'，0050 '+pc(j.y)+'</span></div>'+b('ud','刪','sm',' data-i="'+x[2]+'"')+'</div>'})
.concat(wait.reverse().map(function(x){var u=x[0];return '<div class="mi"><div>想'+(u.t==='buy'?'買':'賣')+esc(name(u.c))+'<span class="muted">（'+esc(u.w)+'）<br>'+u.d+' 記的，'+plus(u.d,91)+' 之後看答案</span></div>'+b('ud','刪','sm',' data-i="'+x[2]+'"')+'</div>'}));
if(all.length)h+='<details'+(done.some(function(x){return !x[0].seen})?' open':'')+'><summary>全部紀錄</summary>'+all.join('')+'</details>';
return card(h)}
function inp(id,l,v,x){return '<label>'+l+'<input id="'+id+'" value="'+esc(v)+'" '+(x||'')+'></label>'}
function formHtml(){if(!form)return '';var h='';
if(form.k==='cash')h=inp('f1','多少錢','','inputmode="numeric" placeholder="例：60000"')+inp('f2','哪天開始等',T,'type="date" max="'+T+'"');
if(form.k==='rule')h=inp('f1','第一條線：跌幾 % 買',S.l1,'inputmode="numeric"')+inp('f2','第一條線用掉幾 % 的錢',S.s1,'inputmode="numeric"')+inp('f3','第二條線：跌幾 % 買剩下的',S.l2,'inputmode="numeric"')+inp('f4','最多等幾個月',S.wait,'inputmode="numeric"');
if(form.k==='buy'||form.k==='lot'){var L=form.k==='buy'?lines(sum()).due:0;h=inp('f1','哪一檔',form.k==='buy'?'0050':'','placeholder="代碼或名稱" autocomplete="off"')+inp('f2','買了多少錢',L||'','inputmode="numeric" placeholder="例：30000"')+inp('f3','哪天買',T,'type="date" max="'+T+'"')}
if(form.k==='sell')h='<div>'+esc(name(S.lots[form.i].c))+'整筆賣出</div>'+inp('f1','哪天賣',T,'type="date" min="'+S.lots[form.i].d+'" max="'+T+'"');
if(form.k==='cap')h=inp('f1','個股一共最多占幾 %',S.cap,'inputmode="numeric"')+inp('f2','單檔最多占幾 %',S.one,'inputmode="numeric"');
if(form.k==='load')h='<label>貼上備份文字<textarea id="f1" rows="4"></textarea></label><div class="muted">會蓋掉這台裝置現在的紀錄。</div>';
return '<div class="card mec mf" id="mform">'+h+(form.err?'<div class="me2" role="alert">'+form.err+'</div>':'')+'<div class="mrow2">'+b('ok','存起來','pri')+b('no','取消')+'</div></div>'}
function clean(o){function A(x){return Array.isArray(x)?x:[]}function D(x){return /^\d{4}-\d\d-\d\d$/.test(x)}
function C(x){return /^[0-9A-Z]{4,7}$/.test(x)}function N(k,lo,hi){return typeof o[k]==='number'&&o[k]>=lo&&o[k]<=hi?o[k]:E[k]}
var r={cash:A(o.cash).filter(function(k){return k.a>0&&D(k.d)}),lots:A(o.lots).concat(oldPlan(o)).filter(function(l){return C(l.c)&&l.a>0&&D(l.d)&&(!l.x||D(l.x))&&(!l.r||D(l.r))}),
l1:N('l1',1,90),s1:N('s1',0,100),l2:N('l2',1,90),wait:N('wait',1,60),cap:N('cap',0,100),one:N('one',0,100),urge:A(o.urge).filter(function(u){return C(u.c)&&D(u.d)&&(u.t==='buy'||u.t==='sell')&&WHY.indexOf(u.w)>=0})};
if(r.l2<=r.l1){r.l1=E.l1;r.l2=E.l2}return r}
function submit(){function v(i){var e=document.getElementById('f'+i);return e?e.value.trim():''}
function bad(t){form.err=t;form.keep=[1,2,3,4].map(v);draw();form.keep.forEach(function(x,i){var e=document.getElementById('f'+(i+1));if(e)e.value=x})}
var c,a,d;
if(form.k==='cash'){a=num(v(1));d=v(2);if(!(a>0))return bad('請填多少錢。');if(!d||d>T)return bad('請選哪天開始等。');if(d<P.w[0])return bad('只有 '+P.w[0]+' 以後的行情，請選那之後。');
S.cash.push({d:d,a:a});S.cash.sort(function(x,y){return x.d<y.d?-1:1})}
if(form.k==='rule'){var q=[1,2,3,4].map(function(i){return v(i)===''?NaN:num(v(i))});if(!(q[0]>=1&&q[2]<=90&&q[0]<q[2]))return bad('第二條線要比第一條線跌得更深。');if(!(q[1]>=0&&q[1]<=100))return bad('第一條線的比例請填 0 到 100。');
if(!(q[3]>=1&&q[3]<=60))return bad('期限請填 1 到 60 個月。');S.l1=q[0];S.s1=q[1];S.l2=q[2];S.wait=q[3]}
if(form.k==='lot'||form.k==='buy'){c=find(v(1));a=num(v(2));d=v(3);if(!c)return bad('找不到這檔，請填代碼。');
if(form.k==='buy'&&!etf(c))return bad('這是個股，請按「買了個股」。');if(form.k==='lot'&&etf(c))return bad('這是 ETF，請按「買了 ETF」。');
if(!(a>0))return bad('請填買了多少錢。');if(!d||d>T)return bad('請選買進日期。');
if(d<P.w[0])return bad('只有 '+P.w[0]+' 以後的行情，更早的算不了。');if(val(c,wk(d))==null)return bad('那天還沒有這檔的價格。');
/* ETF 先用等最久的錢；不夠的部分當作當天才有的錢 */
if(form.k==='buy')S.cash=S.cash.filter(function(k){if(a<=0||k.d>d)return true;var u=Math.min(a,k.a);S.lots.push({c:c,d:d,a:u,r:k.d,k:1});a-=u;k.a-=u;return k.a>0});
if(a>0)S.lots.push({c:c,d:d,a:a})}
if(form.k==='sell'){d=v(1);if(!d||d<S.lots[form.i].d||d>T)return bad('賣出日期不對。');S.lots[form.i].x=d}
if(form.k==='cap'){a=num(v(1));c=num(v(2));if(v(1)===''||v(2)===''||!(a>=0&&a<=100&&c>=0&&c<=100))return bad('請填 0 到 100。');S.cap=a;S.one=c}
if(form.k==='load'){try{var o=JSON.parse(v(1));if(!o||!Array.isArray(o.lots))throw 0;S=clean(o)}catch(e){return bad('這不是備份文字。')}}
form=null;save();draw()}
function draw(){var R=P&&sum(),m=msg?'<div class="card mec" role="status">'+msg+'</div>':'';
var bk=has()||MODE==='etf'?backup():'';
root.innerHTML=m+(!P?intro():MODE==='etf'?(form&&!R.cash&&!R.e.n?'':bookEtf(R))+formHtml():todayStk(R)+urges(R)+formHtml()+bookStk(R))+bk;
if(P&&MODE==='stk')S.urge.forEach(function(u){if(judge(u))u.seen=1})}
root.addEventListener('click',function(e){var t=e.target.closest('[data-act]');if(!t||t.disabled)return;
if(P)return act(t);t.disabled=true;t.textContent='讀取行情中…';load(function(){act(t)})});
function act(t){var a=t.dataset.act,v=t.dataset.v,i=+t.dataset.i;msg='';
if(a==='ok')return submit();
if(a==='no')form=null;
if(a==='cash'||a==='rule'||a==='buy'||a==='lot'||a==='cap'||a==='load'||a==='sell')form={k:a,i:i};
if(a==='del'&&confirm('刪掉這筆？')){var g=S.lots.splice(i,1)[0];if(g.k){S.cash.push({d:g.r,a:g.a});S.cash.sort(function(x,y){return x.d<y.d?-1:1})}}
if(a==='dc'&&confirm('刪掉這筆錢？'))S.cash.splice(i,1);
if(a==='ud'&&confirm('刪掉這筆？'))S.urge.splice(i,1);
if(a==='ut')U1={t:v};if(a==='uc')U1.c=v;if(a==='uo')U1.o=1;if(a==='ux')U1={};
if(a==='uq'){var c=find(document.getElementById('uq').value);if(c)U1.c=c;else msg='找不到這檔，請填代碼。'}
if(a==='uw'){S.urge.push({t:U1.t,c:U1.c,d:T,w:v});U1={};msg='記下了，今天先別動。'+md(plus(T,91))+'之後告訴你對不對。'}
if(a==='dump'){navigator.clipboard.writeText(JSON.stringify(S)).then(function(){t.textContent='已複製，貼到備忘錄存著'},function(){t.textContent='複製失敗'});return}
save();draw();var f=document.getElementById(form?'mform':'me');if(form||msg)f.scrollIntoView({block:form?'center':'start',behavior:'smooth'})}
function get(u){return fetch(u).then(function(r){if(!r.ok)throw 0;return r.json()})}
function load(then){function ok(r){window.__meD=r;P=r[0];F=r[2].rows||{};r[1].forEach(function(x){U[x.c]=x});
if(S.plan)try{localStorage.setItem('meV1old',localStorage.getItem(KEY))}catch(e){}
S=clean(S);save();then()}
if(window.__meD)return ok(window.__meD);
Promise.all([get('prices.json'),get('universe.json').catch(function(){return []}),get('fundamentals.json').catch(function(){return {}})]).then(ok,
function(){root.innerHTML='<div class="card mec">行情讀取失敗，紀錄還在。<div class="mrow2"><button type="button" class="mb">再試一次</button></div></div>';root.querySelector('button').onclick=function(){load(then)}})}
/* 名單每一列的「檢查」：在那一列下面展開，不用捲來捲去 */
/* 名單在這支程式後面，直接開頁時要等整頁讀完才找得到 */
function bindList(){var list=document.getElementById('reclist');if(list)list.addEventListener('click',function(e){var t=e.target.closest('button');if(!t)return;var tr=t.closest('tr'),c;
if(t.dataset.chk){c=t.dataset.chk;var n=tr.nextElementSibling;if(n&&n.className==='mchk'){n.remove();t.textContent='檢查';t.setAttribute('aria-expanded','false');return}
t.textContent='讀取中…';var show=function(){draw();if(!P.s[c]){t.textContent='查不到';return}var x=document.createElement('tr');x.className='mchk';x.innerHTML='<td colspan="3">'+check(c,sum())+'<div class="muted">想買的話，為什麼？</div><div class="mrow2">'
+WHY.filter(function(w){return w!=='怕跌'}).map(function(w){return '<button type="button" class="mb" data-why="'+w+'" data-c="'+c+'">'+w+'</button>'}).join('')+'</div></td>';tr.after(x);t.textContent='收起';t.setAttribute('aria-expanded','true')};
if(P)show();else load(show)}
if(t.dataset.why){S.urge.push({t:'buy',c:t.dataset.c,d:T,w:t.dataset.why});save();draw();t.closest('td').innerHTML='<div class="mk">記下了，今天先別動。'+md(plus(T,91))+'之後，在上面的「全部紀錄」看答案。</div>'}})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bindList);else bindList();
/* 開著超過一小時就換新資料；填到一半不動 */
setTimeout(function again(){if(!document.contains(root))return;if(form||U1.t||document.querySelector('.mchk'))return void setTimeout(again,60000);location.reload()},3600000);
if(has()){root.innerHTML='<div class="card mec muted">讀取你的紀錄中…</div>';load(draw);if(navigator.storage&&navigator.storage.persist)navigator.storage.persist()}else draw();
})();</script>"""

_CSS = """<style>.mec{display:block;padding:16px 18px;margin:14px 0;line-height:1.65}.mt{font-size:26px;font-weight:800;margin:2px 0 6px}
.ml{padding:6px 0;font-size:14.5px}.mh{font-weight:700;font-size:15.5px}.mp{padding:12px 0 4px}.mrow2{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 4px}
.mb{min-height:44px;padding:0 16px;border-radius:12px;font-size:15px;font-weight:700;border:1px solid #2f7cc4;background:none;color:#1f6bb0}
.mb.pri{background:#1f6bb0!important;color:#fff!important}.mb.sm{padding:0 10px;font-size:13px;margin-left:6px}
.mi{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 0;border-top:1px solid rgba(120,140,170,.22);font-size:14px}.mi>div:last-child{white-space:nowrap}
.mec details{margin-top:8px}.mec summary{min-height:44px;display:list-item;line-height:44px;font-size:14px}
.mf label{display:block;font-size:13px;margin:8px 0}.mf input,.mf textarea{display:block;width:100%;box-sizing:border-box;min-height:44px;margin-top:3px;padding:8px 10px;font-size:16px;border:1px solid #cfdbe7;border-radius:10px;background:#fff;color:inherit}
.mk{padding:12px 14px;margin:8px 0;border-radius:12px;background:rgba(47,124,196,.08)}.lowq{margin-top:8px;font-size:13.5px;line-height:1.7}.lowq summary{min-height:44px;line-height:44px;color:#1f6bb0;font-weight:700}.mbk{margin:-4px 4px 10px}.mbk summary{min-height:44px;line-height:44px;font-size:13px;color:#5b6d80}.mchk td{padding:0 0 12px}.me2{color:#b3261e;font-size:14px;font-weight:700}</style>"""


def market(yh):
    """加權指數離近 252 日最高收盤多遠，和高點日期。"""
    h = (yh or {}).get("twii") or {}
    px = [(t, p) for t, p in zip(h.get("timestamps") or [], h.get("close") or [], strict=False) if p][-252:]
    if len(px) < 252:
        raise ValueError("加權指數資料不足")
    top = max(px, key=lambda x: x[1])
    return {"dd": round(px[-1][1] / top[1] - 1, 4),
            "peak": dt.datetime.fromtimestamp(top[0], dt.timezone.utc).date().isoformat()}


def etf_lows():
    """ETF 離一年高點多遠（還原價）；上市未滿一年就從上市算起。抓不到的略過。"""
    import list_rule
    import sources as src
    out = []
    for code in ("0050", "009816"):
        h = src.yahoo_history(code + ".TW", rng="1y")
        px = [p for p in list_rule.clean((h or {}).get("adjclose") or []) if p]
        if len(px) > 20:
            out.append({"c": code, "dd": round(px[-1] / max(px) - 1, 4)})
    return out


def block(mode, mk) -> str:
    """mode：etf＝首頁低點計畫；stk＝個股頁買前檢查。"""
    adv = html.escape(json.dumps(mk), quote=True)
    return _CSS + '<div id="me" data-mode="%s" data-mk="%s"></div>' % (mode, adv) + _JS


def low_card(mk, tail="") -> str:
    """大盤和 ETF 離一年高點多遠，並排三格。只描述，不說現在是不是低點。"""
    peak = dt.date.fromisoformat(mk["peak"])
    cells = "".join('<div><div class="tn">%s</div><div class="tv" style="font-size:23px;color:var(--accent)">%s</div></div>' % (n, _pct(v))
                    for n, v in [("大盤", mk["dd"])] + [(x["c"], x["dd"]) for x in mk.get("etf") or []])
    return ('<div class="card" id="low" style="display:block;padding:16px 20px">'
            '<div class="tn">離一年高點（大盤高點 %d 月 %d 日）</div><div class="tm" style="margin-top:8px">%s</div>'
            '<details class="lowq"><summary>等低點划算嗎？</summary>%s</details>%s</div>'
            % (peak.month, peak.day, cells, DIP_NOTE, tail))


def _pct(x):
    return "0%" if abs(x) < 0.0005 else "%s%.1f%%" % ("−" if x < 0 else "+", abs(x) * 100)


# dip_check.py 的結果（算到 2026-12-22）；重跑後要一起改
DIP_NOTE = ("多半不划算。2010 年以後的 0050，每次看 5 年：等跌 10% 才買，沒有一次贏過每月直接買；"
            "等跌 20% 才買，贏的機會 18%，通常少 3.3%。用 1998 年以後的加權指數算，等跌 20% 有 68% 會贏，但沒算等待時少領的配息。"
            "所以要等的話，記得訂期限。")


def render() -> None:
    """舊網址轉到首頁；同一個網站，填過的紀錄會留著。"""
    with open(os.path.join(cfg.OUTPUT_DIR, "me.html"), "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                '<meta http-equiv="refresh" content="0;url=index.html"><title>Stock Tracker</title></head>'
                '<body><a href="index.html">前往首頁</a></body></html>')
