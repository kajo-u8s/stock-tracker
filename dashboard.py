# -*- coding: utf-8 -*-
"""把彙整結果渲染成一份自包含的 HTML 儀表板（圖表用 ECharts CDN）。"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List

import config as cfg
from config import PILLAR_WEIGHTS

_LIGHT_LABEL = {"green": "偏多／加碼", "amber": "中性", "red": "偏空／保守", "gray": "無資料"}

# HTML 靜態骨架（不含 Python 變數，避免大括號轉義問題；資料以 JSON 注入）
_HEAD = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta http-equiv="refresh" content="__REFRESH__">
<title>市場進場儀表板</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
<script>window.echarts||document.write('<script src="https://unpkg.com/echarts@5.5.0/dist/echarts.min.js"><\\/script>');</script>
<style>
:root{
  --bg:#f5f8fb; --panel:#ffffff; --panel2:#eef3f8; --line:#dbe4ee;
  --text:#17293a; --muted:#5b6d80; --green:#1f9d55; --amber:#c98a1e; --red:#d63838; --accent:#2478c8; --gray:#6b7280;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
  font-family:"Segoe UI","Microsoft JhengHei",system-ui,sans-serif;line-height:1.5}
a{color:var(--accent)}
.wrap{max-width:1180px;margin:0 auto;padding:24px 18px 60px}
h1{font-size:24px;margin:0 0 2px}
html{scroll-behavior:smooth}
.section-title{scroll-margin-top:calc(env(safe-area-inset-top,0px) + 14px)}
.sub{color:var(--muted);font-size:13px;margin-bottom:20px}
.hero{display:grid;grid-template-columns:300px 1fr;gap:20px;background:var(--panel);
  border:1px solid var(--line);border-radius:16px;padding:20px;margin-bottom:22px}
@media(max-width:760px){.hero{grid-template-columns:1fr}}
#gauge{width:300px;height:230px;margin:auto}
.verdict{display:flex;flex-direction:column;justify-content:center}
.badge{display:inline-block;padding:4px 12px;border-radius:999px;font-weight:700;font-size:15px;width:fit-content}
.verdict h2{font-size:30px;margin:6px 0}
.verdict p{color:var(--muted);margin:6px 0 14px}
.mult{font-size:15px}
.mult b{font-size:26px;color:var(--accent)}
.hist{height:60px;margin-top:14px}
.pillars{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:26px}
@media(max-width:860px){.pillars{grid-template-columns:repeat(2,1fr)}}
.pcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}
.pcard .pn{font-size:13px;color:var(--muted)}
.pcard .ps{font-size:26px;font-weight:700;margin:2px 0}
.pcard .pw{font-size:11px;color:var(--muted)}
.section-title{font-size:15px;font-weight:700;margin:26px 0 12px;padding-left:10px;border-left:3px solid var(--accent)}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
@media(max-width:760px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;
  display:grid;grid-template-columns:1fr 150px;gap:10px 14px;align-items:center}
.card .top{grid-column:1/3;display:flex;align-items:center;gap:8px}
.dot{width:10px;height:10px;border-radius:50%;flex:none}
.name{font-weight:600;font-size:15px}
.val{font-size:13px;color:var(--muted);margin-top:2px}
.barwrap{grid-column:1/2}
.bar{height:8px;background:var(--panel2);border-radius:6px;overflow:hidden}
.bar > i{display:block;height:100%;border-radius:6px}
.scoretxt{font-size:12px;color:var(--muted);margin-top:4px}
.spark{grid-column:2/3;grid-row:2/4;width:150px;height:54px}
.note{grid-column:1/3;font-size:12.5px;color:var(--muted)}
.detail{grid-column:1/3;font-size:12px;color:var(--accent);opacity:.9}
.foot{margin-top:34px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}
.warn{background:rgba(234,84,85,.12);border:1px solid rgba(234,84,85,.4);color:#ffb3b3;
  padding:8px 12px;border-radius:8px;font-size:12.5px;margin-bottom:16px}
.legend{font-size:12px;color:var(--muted);margin-top:6px}
.legend span{margin-right:14px}
.navbar{position:sticky;top:0;z-index:50;background:rgba(11,14,19,.92);backdrop-filter:blur(6px);
  border-bottom:1px solid #222936}
.navbar .inner{max-width:1320px;margin:0 auto;padding:9px 16px;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.navbar .brand{font-weight:800;color:#17293a;text-decoration:none;margin-right:10px}
.navbar a.tab{text-decoration:none;padding:6px 13px;border-radius:8px;font-size:14px;color:#aeb8c8}
.navbar a.tab:hover{background:#1a2030}
.navbar a.tab.on{background:#1f6feb;color:#fff}
</style>
</head>
<body>
"""

_TAIL = """
</div>
<script>
const C={green:'#28c76f',amber:'#f6a821',red:'#ea5455',gray:'#6b7280'};
const fmt=v=>(v>0?'+':'')+v.toFixed(1);

// 綜合分數儀表
(function(){
  const el=document.getElementById('gauge'); if(!el)return;
  if(typeof echarts==='undefined'){el.innerHTML='<div style="padding:40px 10px;color:#5b6d80;font-size:13px;text-align:center">圖表元件載入失敗（離線或網路受阻），分數與文字不受影響。</div>';return;}
  const g=echarts.init(el,null,{renderer:'canvas'});
  g.setOption({series:[{type:'gauge',min:0,max:100,radius:'100%',center:['50%','62%'],
    startAngle:210,endAngle:-30,
    axisLine:{lineStyle:{width:16,color:[[0.35,'#ea5455'],[0.45,'#f6862a'],[0.58,'#f6a821'],[0.70,'#7cc24a'],[1,'#28c76f']]}},
    pointer:{width:5,length:'62%',itemStyle:{color:'#2f7cc4'}},
    axisTick:{show:false},splitLine:{length:14,lineStyle:{color:'#39414f'}},
    axisLabel:{color:'#7a8a99',fontSize:10,distance:-30},
    progress:{show:false},
    detail:{valueAnimation:true,fontSize:40,fontWeight:'bold',offsetCenter:[0,'38%'],
      color:'#17293a',formatter:'{value}'},
    title:{show:false},
    data:[{value:DASH.composite}]}]});
  window.addEventListener('resize',()=>g.resize());
})();

// 分數歷史
(function(){
  const el=document.getElementById('score-hist'); if(!el||!DASH.score_history||DASH.score_history.length<2)return;
  const h=echarts.init(el); const xs=DASH.score_history.map(d=>d[0]); const ys=DASH.score_history.map(d=>d[1]);
  h.setOption({grid:{left:4,right:4,top:6,bottom:4},xAxis:{type:'category',data:xs,show:false},
    yAxis:{type:'value',min:0,max:100,show:false},
    tooltip:{trigger:'axis',formatter:p=>p[0].axisValue+'：'+p[0].data},
    series:[{type:'line',data:ys,smooth:true,symbol:'none',lineStyle:{color:C.accent||'#2478c8',width:2},
      areaStyle:{color:'rgba(91,156,255,.15)'}}]});
  window.addEventListener('resize',()=>h.resize());
})();

// 各指標走勢迷你圖
DASH.indicators.forEach(ind=>{
  if(!ind.series||ind.series.length<3)return;
  const el=document.getElementById('spark-'+ind.key); if(!el)return;
  const c=echarts.init(el); const col=C[ind.light]||C.gray;
  c.setOption({grid:{left:2,right:2,top:4,bottom:2},
    xAxis:{type:'category',show:false,data:ind.series.map((_,i)=>i)},
    yAxis:{type:'value',scale:true,show:false},
    tooltip:{trigger:'axis',formatter:p=>p[0].data},
    series:[{type:'line',data:ind.series,smooth:true,symbol:'none',
      lineStyle:{color:col,width:1.8},areaStyle:{color:col+'22'}}]});
  window.addEventListener('resize',()=>c.resize());
});
</script>
</body></html>"""


def _esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# PWA：加入主畫面變成 App（圖示、全螢幕、離線）。放進每頁 <head>。
_OG_DESC = ("幾十項指標 → 一個 0–100 進場分數。法人 vs 散戶背離、景氣循環、AI 噴發偵測、"
            "個股搜尋（上市＋上櫃）、推薦回測。每日自動更新・非投資建議。")
_OG_BASE = cfg.SITE_URL.rstrip("/")
PWA_HEAD = ('<link rel="manifest" href="manifest.webmanifest">'
            '<meta name="theme-color" content="#f5f8fb">'
            '<link rel="apple-touch-icon" href="apple-icon-v9.png">'
            '<meta name="apple-mobile-web-app-capable" content="yes">'
            '<meta name="mobile-web-app-capable" content="yes">'
            '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
            '<meta name="apple-mobile-web-app-title" content="Stock Tracker">'
            # SEO + 社群分享預覽（Threads/LINE/FB 連結會帶大圖）
            '<meta name="description" content="' + _OG_DESC + '">'
            '<meta property="og:site_name" content="Stock Tracker">'
            '<meta property="og:title" content="Stock Tracker — 進場時機儀表板">'
            '<meta property="og:description" content="' + _OG_DESC + '">'
            '<meta property="og:image" content="' + _OG_BASE + '/cover.png">'
            '<meta property="og:type" content="website">'
            '<meta name="twitter:card" content="summary_large_image">'
            '<meta name="twitter:title" content="Stock Tracker — 進場時機儀表板">'
            '<meta name="twitter:description" content="' + _OG_DESC + '">'
            '<meta name="twitter:image" content="' + _OG_BASE + '/cover.png">'
            '<script>if("serviceWorker" in navigator){addEventListener("load",function(){'
            'navigator.serviceWorker.register("sw.js").catch(function(){})})}</script>')


def _stale_js() -> str:
    """引擎每天都跑；超過 2 天沒重產就在頁面最上面提醒，免得讀者把舊分數當今天的。"""
    import datetime as _dt
    built = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ('<script id="stalejs">addEventListener("DOMContentLoaded",function(){'
            'var d=Math.floor((Date.now()-Date.parse("%s"))/864e5);if(d<2)return;'
            'var e=document.createElement("div");e.id="stale";'
            'e.style.cssText="margin:10px 0;padding:10px 14px;border-radius:12px;font-size:13.5px;line-height:1.6;'
            'background:rgba(201,138,30,.14);border:1px solid rgba(201,138,30,.5);color:#7a5310";'
            'e.textContent="資料已經 "+d+" 天沒有更新，下面的分數和名單是舊的，請不要當成今天的狀況。";'
            'var w=document.querySelector(".wrap");if(w)w.insertBefore(e,w.firstChild);});</script>' % built)


def with_pwa(html: str) -> str:
    """把 PWA 標籤與過期提醒插進 <head>。"""
    return html.replace("</head>", PWA_HEAD + _stale_js() + "</head>", 1)



# 縮放鎖：網頁版 iOS Safari 無視 user-scalable=no，捏縮讓 fixed 分頁列位移且保持。
# gesturestart/gesturechange preventDefault 實際擋下；補丁層有同款（id 守門互不重複）。
ZOOM_JS = ('<script id="zoomlock">(function(){if(window.__zoomlock)return;'
           'window.__zoomlock=1;var f=function(e){e.preventDefault()};'
           "document.addEventListener('gesturestart',f,{passive:false});"
           "document.addEventListener('gesturechange',f,{passive:false});"
           '})();</script>')


_NAV_CSS = """<style>
/* iOS 26 風格：置中浮動的玻璃膠囊（外觀玻璃由 GLASS_CSS 提供） */
/* 置中不靠 transform：iOS WebKit 上元素帶 transform 會讓 backdrop-filter 毛玻璃失效
   （頂欄 brandbar 用 left:0;right:0 無 transform 所以正常）。比照頂欄改 margin:auto 置中。 */
.tabbar{position:fixed;left:0;right:0;margin-left:auto;margin-right:auto;bottom:calc(11px + env(safe-area-inset-bottom,0px));
 z-index:60;display:flex;gap:5px;padding:6px;width:min(340px,calc(100vw - 36px));box-sizing:border-box;touch-action:none}
.tabbar a.tab{position:relative;z-index:1;flex:1 1 0;min-width:0;box-sizing:border-box;
 display:flex;flex-direction:column;align-items:center;gap:2px;
 text-decoration:none;color:#aeb8c8;font-size:11px;padding:9px 4px;border-radius:999px;
 transition:color .15s;-webkit-user-drag:none;user-select:none;-webkit-touch-callout:none}
.tabbar a.tab .ic{font-size:20px;line-height:1}
.tabbar a.tab.on,.tabbar a.tab.hl{color:#fff}
.tabbar a.tab.on .ic,.tabbar a.tab.hl .ic{filter:drop-shadow(0 2px 10px rgba(232,168,60,.6))}
/* 選取分頁靜態高光（分頁列已是靜態；補丁層另加可拖曳玻璃膠囊 .tabcap） */
.tabbar a.tab.on{background:rgba(232,168,60,.22)}
.wrap{padding-top:calc(16px + env(safe-area-inset-top,0px))!important;padding-bottom:calc(84px + env(safe-area-inset-bottom,0px))!important}
/* 切換分頁：不做任何特效（navigation:none）→ 即時切換，分頁列不因轉場位移。 */
@view-transition{navigation:none}
::view-transition-group(*){animation:none!important}
::view-transition-old(root),::view-transition-new(root){animation:none!important;mix-blend-mode:normal!important}
::view-transition-old(tabbar){display:none!important}
::view-transition-new(tabbar){animation:none!important;opacity:1!important}
@media(prefers-reduced-motion:reduce){::view-transition-group(*){animation:none!important}}
</style>"""

# Apple Liquid Glass（深色，盡力逼近）：強霧面 vibrancy + 頂緣鏡面高光 + 折射亮邊 + 連續大圓角。
GLASS_CSS = """<style>
:root{color-scheme:dark}
html{background:#f5f8fb}
body{background:transparent;color:#17293a}
/* 鎖住水平溢出：內容過寬（如寬表格）會把版面撐開，固定定位的分頁列跟著縮小位移 */
html,body{max-width:100vw;overflow-x:hidden;overflow-x:clip}
html,body{touch-action:pan-x pan-y}
html{overflow-y:scroll;scrollbar-gutter:stable}
@media(max-width:700px){.wrap table{display:block;overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%}}
body::before{content:"";position:fixed;inset:-12%;z-index:-1;pointer-events:none;
 background:
  radial-gradient(1500px 660px at 50% -14%, rgba(61,132,214,.14), transparent 62%),
  radial-gradient(820px 640px at 98% 4%, rgba(108,192,240,.12), transparent 56%),
  radial-gradient(760px 720px at 80% 55%, rgba(232,168,60,.07), transparent 55%),
  radial-gradient(900px 820px at 24% 116%, rgba(40,96,160,.10), transparent 60%),
  linear-gradient(180deg,#eaf2fa,#f5f8fb 40%,#f5f8fb)}
.card,.box,.pcard,.hero,.brief{position:relative;
 background:linear-gradient(180deg,#ffffff,#fbfdff)!important;
 -webkit-backdrop-filter:blur(30px) saturate(1.15);backdrop-filter:blur(30px) saturate(1.15);
 border:1px solid #dde6ef!important;border-radius:24px!important;
 box-shadow:0 10px 26px rgba(30,60,100,.08),inset 0 1px 0 #fff}
.hero{border-radius:30px!important}
/* 底部浮動分頁列：同款玻璃 + 邊緣高光 */
.tabbar{background:linear-gradient(180deg, rgba(255,255,255,.12), rgba(255,255,255,.05))!important;
 -webkit-backdrop-filter:blur(30px) saturate(1.9);backdrop-filter:blur(30px) saturate(1.9);
 border:1px solid rgba(255,255,255,.14)!important;border-radius:999px!important;
 box-shadow:0 16px 48px rgba(0,0,0,.55), inset 0 1px 0.5px rgba(255,255,255,.5)!important}
.tabbar::after{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
 box-shadow:inset 0 1px 0.5px rgba(255,255,255,.5), inset 0 0 0 1px rgba(255,255,255,.05);
 background:linear-gradient(135deg, rgba(255,255,255,.10), rgba(255,255,255,0) 45%)}
/* 靜態玻璃：邊緣高光 + 固定柔光（無任何動畫/互動） */
.card::after,.box::after,.pcard::after,.hero::after,.brief::after{
 content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
 box-shadow:inset 0 1px 0.5px rgba(255,255,255,.5), inset 0 0 0 1px rgba(255,255,255,.05);
 background:linear-gradient(125deg, rgba(255,255,255,.085), rgba(255,255,255,0) 42%)}
.navbar{background:linear-gradient(180deg, rgba(255,255,255,.07), rgba(255,255,255,.025))!important;
 -webkit-backdrop-filter:blur(28px) saturate(1.9);backdrop-filter:blur(28px) saturate(1.9);
 border-bottom:1px solid rgba(255,255,255,.08)!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.28)}
.navbar .brand{color:#17293a}.navbar a.tab{color:#cfd8e6}
.navbar a.tab.on{background:rgba(120,170,255,.92)!important;color:#04070d!important;box-shadow:0 3px 16px rgba(120,170,255,.45)}
input{background:rgba(255,255,255,.06)!important;border:1px solid rgba(255,255,255,.12)!important;
 -webkit-backdrop-filter:blur(18px) saturate(1.6);backdrop-filter:blur(18px) saturate(1.6);border-radius:16px!important;color:#17293a}
.searchwrap{background:transparent!important}
.badge{box-shadow:0 3px 16px rgba(0,0,0,.32)}
/* 進階：SVG 位移折射（支援的瀏覽器才套用，否則自動退回上面的模糊） */
@supports (backdrop-filter: url("#lglass")) or (-webkit-backdrop-filter: url("#lglass")){
 .card,.box,.pcard,.hero,.brief,.tabbar{
  -webkit-backdrop-filter:url(#lglass) blur(6px) saturate(2);
  backdrop-filter:url(#lglass) blur(6px) saturate(2)!important}
}
</style>"""

# 真・液態玻璃：用物理算出的「邊緣折射位移圖」(glassmap.png) 做 feImage + feDisplacementMap。
# 中心不動、邊緣像鏡片把背景彎曲。注意：backdrop-filter:url() 主要 Chrome 支援，Safari 多半退回模糊。
GLASS_SVG = ('<svg width="0" height="0" style="position:absolute;pointer-events:none" aria-hidden="true">'
             '<filter id="lglass" x="0%" y="0%" width="100%" height="100%" color-interpolation-filters="sRGB">'
             '<feImage href="glassmap.png" preserveAspectRatio="none" x="0%" y="0%" width="100%" height="100%" result="map"/>'
             # 色散：RGB 三通道各以不同位移量折射，邊緣產生彩虹色散（chromatic aberration，Chrome 可見）
             '<feDisplacementMap in="SourceGraphic" in2="map" scale="30" xChannelSelector="R" yChannelSelector="G" result="dR"/>'
             '<feDisplacementMap in="SourceGraphic" in2="map" scale="34" xChannelSelector="R" yChannelSelector="G" result="dG"/>'
             '<feDisplacementMap in="SourceGraphic" in2="map" scale="38" xChannelSelector="R" yChannelSelector="G" result="dB"/>'
             '<feColorMatrix in="dR" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="cR"/>'
             '<feColorMatrix in="dG" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="cG"/>'
             '<feColorMatrix in="dB" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="cB"/>'
             '<feBlend in="cR" in2="cG" mode="screen" result="rg"/>'
             '<feBlend in="rg" in2="cB" mode="screen"/>'
             '</filter></svg>')


def nav(active="", include_css=False):
    """底部分頁列（iOS 風格）。消息＝首頁。回測收進大盤子頁，不在主分頁。
    active ∈ news/index/stocks（在回測頁傳 index，視為大盤子頁）。"""
    tabs = [("index.html", "index", "📊", "進場"), ("stocks.html", "stocks", "📈", "個股"),
            ("perspectives.html", "debate", "🗣️", "觀點"), ("news.html", "news", "📰", "消息")]
    items = "".join('<a class="tab%s" href="%s"><span class="ic">%s</span><span>%s</span></a>'
                    % (" on" if k == active else "", href, ic, lb) for href, k, ic, lb in tabs)
    css = (_NAV_CSS + GLASS_CSS) if include_css else ""
    # 不再輸出 SWIPE_JS 拖曳膠囊：它在分頁列插入會合成的 .thumb 子元素，iOS 上會讓
    # 分頁列的 backdrop-filter 毛玻璃失效（換頁後消失、切回也沒有）。分頁列改為靜態
    # <a href> 導頁（像頂欄一樣穩定），選取狀態由 .on 樣式表示。
    return css + GLASS_SVG + '<nav class="tabbar">' + items + '</nav>' + ZOOM_JS


def _pillar_weight_txt(p: Dict, total: float = 100) -> str:
    share = p.get("weight", 0) / total * 100 if total else 0
    if p.get("key") == "chips":
        return "占 %.0f%%（未經長期驗證）" % share
    if not p.get("weight"):
        return "不計分（回測看不出預測力，僅供參考）"
    return "占 %.0f%%" % share


def _score_note(result: Dict) -> str:
    """分數由哪幾項組成、在過去紀錄裡排哪裡；只陳述數字，不形容。"""
    ps = [p for p in result.get("pillars", []) if p.get("weight")]
    tot = sum(p["weight"] for p in ps)
    txt = "由 %s 加權而成；58 以上偏買方，42 以下偏保守。" % "、".join(
        "%s %.0f（占 %.0f%%）" % (_esc(p["name"]), p["score"], p["weight"] / tot * 100) for p in ps) if ps else ""
    if result.get("rank_pct") is not None:
        txt += "跟過去 %d 天比，高於其中約 %d%% 的日子。" % (result["rank_n"], result["rank_pct"])
    return txt


def _load_json(name: str):
    try:
        import config as _cfg
        with open(os.path.join(_cfg.DATA_DIR, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                   # noqa: BLE001 — 缺檔就不顯示
        return None


def _record_section() -> str:
    """「這個建議過去的成績」：無腦定額 vs 每條事先寫死的規則（0050、SPY 年化 IRR）。"""
    ab = _load_json("advice_backtest.json")
    out = ['<div class="section-title">這個建議過去的成績 '
           '<a href="backtest.html" style="font-size:12px;color:#2478c8;font-weight:400;margin-left:8px">完整回測 →</a></div>']
    if not ab or not ab.get("rules"):
        out.append('<div class="note">回測資料準備中。</div>')
        return "".join(out)
    syms = [("0050.TW", "0050"), ("SPY", "SPY")]
    out.append('<div class="card" style="grid-template-columns:1fr">'
               '<table style="width:100%;border-collapse:collapse;font-size:13px">'
               '<thead><tr style="color:var(--muted)"><th style="text-align:left;padding:5px 4px">做法（每月投一次）</th>'
               + "".join('<th style="text-align:right">%s 年化</th>' % lb for _, lb in syms) + '</tr></thead><tbody>')
    first = next(iter(ab["rules"].values()))
    out.append('<tr><td style="padding:5px 4px">無腦定額</td>' + "".join(
        '<td style="text-align:right">%s</td>' % _pct(first["assets"].get(s, {}).get("irr_dca")) for s, _ in syms) + '</tr>')
    for r in ab["rules"].values():
        tag = ('<span style="color:var(--green);font-weight:700">已採用</span>' if r.get("adopted")
               else '<span style="color:var(--muted)">未採用</span>')
        n = sum(v.get("n_trigger", 0) for v in r["assets"].values()) // max(1, len(r["assets"]))
        out.append('<tr style="border-top:1px solid rgba(127,127,127,.15)"><td style="padding:5px 4px">'
                   '觸發「%s」時多投 1 倍 %s<br><span style="font-size:11px;color:var(--muted)">%s 期間觸發 %d 個月%s</span></td>'
                   % (_esc(r["label"]), tag, _esc(ab.get("period", "")), n, _esc(_half_note(r)))
                   + "".join('<td style="text-align:right">%s</td>' % _pct(r["assets"].get(s, {}).get("irr_rule"))
                             for s, _ in syms) + '</tr>')
    out.append('</tbody></table><div class="note" style="margin-top:8px">規則事先寫死、不調參；'
               '要在 0050 與 SPY、前後兩半段都不輸無腦定額才採用；某半段沒觸發過就等於平手，那一半不算驗證過。照分數高低加減碼的做法回測輸給無腦定額，所以不採用。'
               '過去績效不代表未來。</div></div>')
    return "".join(out)


def _half_note(r: Dict) -> str:
    ev = next(iter(r.get("assets", {}).values()), {})
    if not ev.get("n_trigger") or ev.get("n_h2") is None:
        return ""
    return "（前半 %d、後半 %d）" % (ev["n_h1"], ev["n_h2"])


def _pct(v) -> str:
    return "—" if v is None else "%.1f%%" % (v * 100)


def render_details(result: Dict, indicators: List[Dict], meta: Dict,
                   regime: Dict = None, cycle: Dict = None, forecast: List = None) -> str:
    """details.html：首頁移下來的支柱、AI 泡沫、景氣時鐘、條件式預期與全部指標卡。"""
    from config import REFRESH_SECONDS
    parts: List[str] = [_HEAD.replace("__REFRESH__", str(REFRESH_SECONDS))
                        .replace("<title>市場進場儀表板</title>", "<title>指標細節</title>")]
    parts.append(nav("index", include_css=True))
    parts.append('<div class="wrap">')
    parts.append('<h1>指標細節 <span style="font-size:14px;color:var(--muted)">溫度計是怎麼算出來的</span></h1>')
    parts.append('<div class="sub"><a href="index.html">← 回首頁</a>　資料時間：%s　｜　'
                 '各支柱和未來報酬的關聯都還在雜訊範圍內，占比是設計上的選擇，不是證明過有效；不計分的支柱只展示</div>'
                 % _esc(meta.get("generated_at", "")))
    # Pillars
    parts.append('<div class="pillars">')
    for p in result["pillars"]:
        parts.append(
            '<a class="pcard" href="#sec-%s" style="text-decoration:none;color:inherit;cursor:pointer">'
            '<div class="pn">%s</div>'
            '<div class="ps" style="color:var(--%s)">%.0f</div>'
            '<div class="pw">%s・%d 指標</div></a>'
            % (_esc(p["key"]), _esc(p["name"]), p["light"], p["score"], _pillar_weight_txt(p, sum(q["weight"] for q in result["pillars"])), p["n"]))
    parts.append('</div>')

    # AI 噴發 / 泡沫 情境面板
    if regime:
        st = regime.get("status", "正常")
        st_color = {"噴發中": "amber", "高檔轉弱": "red", "正常": "green"}.get(st, "amber")
        frag = regime.get("fragility", 0)
        fl = regime.get("fragility_light", "amber")
        parts.append('<div class="section-title">AI 噴發 / 泡沫 情境</div>')
        parts.append('<div class="card" style="grid-template-columns:1fr">')
        parts.append('<div class="top" style="justify-content:space-between">'
                     '<div><span class="dot" style="background:var(--%s)"></span>'
                     '<span class="name" style="font-size:16px">狀態：%s</span></div>'
                     '<div style="font-size:12px;color:var(--muted)">泡沫脆弱度（越高越像晚期泡沫）</div></div>'
                     % (st_color, _esc(st)))
        parts.append('<div class="barwrap" style="grid-column:1/3"><div class="bar">'
                     '<i style="width:%.0f%%;background:var(--%s)"></i></div>'
                     '<div class="scoretxt">脆弱度 %d / 100</div></div>' % (frag, fl, frag))
        parts.append('<div class="note" style="grid-column:1/3">%s</div>' % _esc(regime.get("status_note", "")))
        # 組成
        parts.append('<div style="grid-column:1/3;display:grid;grid-template-columns:repeat(2,1fr);gap:6px 16px;'
                     'margin-top:6px;font-size:12.5px">')
        for label, disp, fr in regime.get("components", []):
            c = "red" if fr >= 66 else "amber" if fr >= 40 else "green"
            parts.append('<div style="display:flex;justify-content:space-between;gap:8px">'
                         '<span style="color:var(--muted)">%s</span>'
                         '<span style="color:var(--%s);text-align:right">%s</span></div>'
                         % (_esc(label), c, _esc(disp)))
        parts.append('</div>')
        if regime.get("derisk_text"):
            parts.append('<div class="detail" style="grid-column:1/3">%s</div>' % _esc(regime["derisk_text"]))
        if meta.get("meltup_aware"):
            parts.append('<div class="note" style="grid-column:1/3;color:var(--accent)">'
                         '噴發感知已開啟：噴發期定額倍數已設下限，改以跌破 50 日線為減碼訊號。</div>')
        parts.append('</div>')

    # 景氣循環（投資時鐘）面板
    if cycle:
        ph = cycle.get("phase", "")
        col = cycle.get("color", "amber")
        parts.append('<div class="section-title">景氣循環階段（投資時鐘）</div>')
        parts.append('<div class="card" style="grid-template-columns:1fr">')
        parts.append('<div class="top" style="justify-content:space-between">'
                     '<div><span class="dot" style="background:var(--%s)"></span>'
                     '<span class="name" style="font-size:16px">階段：%s</span></div>'
                     '<div style="font-size:12px;color:var(--muted)">%s</div></div>'
                     % (col, _esc(ph), _esc(cycle.get("position", ""))))
        parts.append('<div class="note" style="grid-column:1/3">%s</div>' % _esc(cycle.get("implication", "")))
        parts.append('<div style="grid-column:1/3;display:grid;grid-template-columns:repeat(3,1fr);'
                     'gap:6px 16px;margin-top:6px;font-size:12.5px">')
        for label, disp, c in cycle.get("components", []):
            parts.append('<div><div style="color:var(--muted)">%s</div>'
                         '<div style="color:var(--%s)">%s</div></div>'
                         % (_esc(label), c, _esc(disp)))
        parts.append('</div></div>')

    # 歷史條件式預期（base rates）
    if forecast:
        parts.append('<div class="section-title">歷史條件式預期（過去同類情況的後續・非保證）</div>')
        parts.append('<div class="grid">')
        for t in forecast:
            parts.append('<div class="card">')
            parts.append('<div class="top"><span class="dot" style="background:var(--%s)"></span>'
                         '<div><div class="name">%s</div>'
                         '<div class="val">距200日均 %+.0f%%（第%d十分位）→ 歷史機率 %s</div></div></div>'
                         % (t.get("lean_light", "amber"), _esc(t["label"]), t["ext"] * 100,
                            t["decile"], _esc(t["lean"])))
            for h in t["horizons"]:
                c = "#ea5455" if h["mean"] > 0 else "#28c76f"      # 台股慣例：紅漲綠跌
                parts.append('<div class="note" style="grid-column:1/3;display:flex;justify-content:space-between">'
                             '<span style="color:var(--muted)">未來%s</span>'
                             '<span style="color:%s">平均 %+.1f%%</span>'
                             '<span style="color:var(--muted)">上漲機率 %.0f%%</span>'
                             '<span style="color:var(--muted)">樣本 %d</span></div>'
                             % (_esc(h["label"]), c, h["mean"] * 100, h["win"] * 100, h["n"]))
            parts.append('</div>')
        parts.append('</div>')
        parts.append('<div class="note" style="margin-top:6px">依「距200日均乖離」的歷史十分位推估，'
                     '過去≠未來、樣本有限，僅為客觀基準、<b>非預測也非投資建議</b>。</div>')

    # Indicators grouped by pillar
    from config import PILLAR_NAMES
    by_cat: Dict[str, List[Dict]] = {}
    for ind in indicators:
        by_cat.setdefault(ind["category"], []).append(ind)
    for cat in PILLAR_WEIGHTS:
        items = by_cat.get(cat)
        if not items:
            continue
        parts.append('<div class="section-title" id="sec-%s">%s</div><div class="grid">'
                     % (_esc(cat), _esc(PILLAR_NAMES.get(cat, cat))))
        for ind in items:
            parts.append('<div class="card">')
            parts.append('<div class="top"><span class="dot" style="background:var(--%s)"></span>'
                         '<div><div class="name">%s</div><div class="val">%s</div></div></div>'
                         % (ind["light"], _esc(ind["name"]), _esc(ind["value_display"])))
            parts.append('<div class="barwrap"><div class="bar"><i style="width:%.0f%%;background:var(--%s)"></i></div>'
                         '<div class="scoretxt">進場機會分數 %.0f / 100</div></div>'
                         % (ind["score"], ind["light"], ind["score"]))
            parts.append('<div class="spark" id="spark-%s"></div>' % _esc(ind["key"]))
            parts.append('<div class="note">%s</div>' % _esc(ind["note"]))
            if ind.get("detail"):
                parts.append('<div class="detail">%s</div>' % _esc(ind["detail"]))
            parts.append('</div>')
        parts.append('</div>')

    parts.append('<div class="foot">共 %d 項指標・產生時間 %s・不構成任何投資建議</div>'
                 % (result["n_indicators"], _esc(meta.get("generated_at", ""))))
    dash = {"composite": result["composite"], "score_history": [],
            "indicators": [{"key": i["key"], "series": i["series"], "light": i["light"]} for i in indicators]}
    parts.append('<script>const DASH=%s;</script>' % json.dumps(dash, ensure_ascii=False))
    parts.append(_TAIL)
    return with_pwa("".join(parts))


def render(result: Dict, indicators: List[Dict], score_history: List, meta: Dict,
           regime: Dict = None, cycle: Dict = None, forecast: List = None,
           perspectives: List = None) -> str:
    from config import REFRESH_SECONDS
    parts: List[str] = [_HEAD.replace("__REFRESH__", str(REFRESH_SECONDS))]
    parts.append(nav("index", include_css=True))
    parts.append('<div class="wrap">')

    parts.append('<h1>市場進場儀表板 <span style="font-size:14px;color:var(--muted)">台股・美股</span></h1>')
    parts.append('<div class="sub">資料時間：%s　｜　每天開盤前自動更新・非投資建議</div>'
                 % _esc(meta.get("generated_at", "")))

    failed = meta.get("sources_failed") or []
    if failed:
        parts.append('<div class="warn">部分資料源本次無法取得，已自動跳過並重新分配權重：%s</div>'
                     % _esc("、".join(failed)))

    # ① 今天怎麼做（讀者真正要做的決定；預設定額照扣，只有通過回測的規則才偏離）
    adv = result.get("advice") or {"action": "定額照扣", "why": "", "mult": 1.0}
    _acol = "green" if adv.get("mult", 1.0) > 1 else "accent"
    parts.append('<div class="card" id="advice" style="grid-template-columns:1fr;margin:10px 0 14px">'
                 '<div style="font-size:12.5px;color:var(--muted)">今天怎麼做</div>'
                 '<div style="font-size:26px;font-weight:800;margin:4px 0 6px;color:var(--%s)">%s</div>'
                 '<div style="font-size:13.5px;line-height:1.7">%s</div>'
                 '<div style="font-size:11.5px;color:var(--muted);margin-top:6px">'
                 '下面的溫度計描述市場現在的狀態，<b>不是</b>買賣訊號；建議只在有回測證據時才會改變。</div></div>'
                 % (_acol, _esc(adv.get("action", "")), _esc(adv.get("why", ""))))

    # ② 市場溫度計
    parts.append('<div class="section-title">市場溫度計</div>')
    # Hero
    band_color = {"遍地黃金區": "green", "機會偏多區": "green", "中性區": "amber",
                  "偏熱謹慎區": "red", "過熱危險區": "red",
                  "恐慌觀望區": "red", "恐慌亂流區": "red",
                  "偏弱謹慎區": "red", "轉弱警戒區": "red"}.get(result["band"], "amber")
    parts.append('<div class="hero"><div id="gauge"></div><div class="verdict">')
    parts.append('<span class="badge" style="background:var(--%s);color:#ffffff">%s</span>'
                 % (band_color, _esc(result["band"])))
    parts.append('<h2>進場分數 %.1f</h2>' % result["composite"])
    parts.append('<p>%s</p>' % _esc(result["action"]))
    if result.get("band_orig") or result.get("band_reason") == "hot":
        _rlab = {"panic": "恐慌", "hot": "過熱", "weak": "轉弱"}.get(result.get("band_reason"), "")
        parts.append('<p style="font-size:12px;opacity:.7;margin-top:-4px">低分原因判斷：%s（%s）</p>'
                     % (_esc(_rlab), _esc(result.get("band_reason_why", ""))))
    # 0–100 分數圖例（對應儀表板色帶與建議倍數）
    parts.append('<div class="legend" style="display:flex;flex-wrap:wrap;gap:7px 10px;margin:6px 0 2px">'
                 + ''.join(
                     '<span style="white-space:nowrap;font-size:11.5px">'
                     '<span style="display:inline-block;width:9px;height:9px;border-radius:2px;'
                     'background:%s;margin-right:3px"></span>%s</span>' % (c, t)
                     for c, t in [("var(--red)", "0–35 宜保守"), ("#f6862a", "35–45 謹慎"),
                                  ("var(--amber)", "45–58 中性"), ("#7cc24a", "58–70 機會"),
                                  ("var(--green)", "70–100 遍地黃金")])
                 + '</div>')
    if result.get("news_delta"):
        _nd = result["news_delta"]
        _ncol = "green" if _nd > 0 else "red"
        parts.append('<div style="font-size:12.5px;color:var(--muted);margin-top:8px">'
                     '已含<b>消息面微調 <span class="" style="color:var(--%s)">%+.1f</span></b>'
                     '（量化基準 %.1f）<br>%s</div>'
                     % (_ncol, _nd, result.get("composite_base", result["composite"]),
                        _esc(result.get("news_reason") or "")))
    parts.append('<div style="font-size:12px;color:var(--muted);margin-top:6px">%s</div>' % _score_note(result))
    parts.append('<div id="score-hist" class="hist"></div>')
    n_hist = len(score_history) if score_history else 0
    if n_hist >= 2:
        parts.append('<div style="font-size:11px;color:var(--muted);margin-top:2px">'
                     '綜合分數走勢（近 %d 日，含回測；滑過看數值）</div>' % n_hist)
    else:
        parts.append('<div style="font-size:11px;color:var(--muted);margin-top:2px">'
                     '綜合分數走勢將於累積數日後顯示</div>')
    parts.append('</div></div>')

    # ③ 這個建議過去的成績
    parts.append(_record_section())

    # ④ 入口卡
    first = ""
    if perspectives and perspectives[0].get("monologue"):
        first = perspectives[0]["monologue"][0]
    cards = [("stocks.html", "📈 長線強勢股名單", "離一年高點最近的強勢股，持有 3–6 個月參考，附 0050 對照。"),
             ("perspectives.html", "🗣️ 盤後碎念", ("「%s」" % first) if first else "機器照當日數據寫的一段話。"),
             ("details.html", "🔎 全部指標與支柱", "恐慌、總經、籌碼、趨勢、估值 %d 項指標，AI 泡沫、景氣循環。"
              % result.get("n_indicators", 0))]
    parts.append('<div class="grid" style="margin-top:14px">')
    for href, title, desc in cards:
        parts.append('<a class="card" href="%s" style="grid-template-columns:1fr;text-decoration:none;color:inherit">'
                     '<div class="name" style="font-size:15px;font-weight:700">%s →</div>'
                     '<div class="note" style="margin-top:4px">%s</div></a>' % (href, title, _esc(desc)))
    parts.append('</div>')

    # Footer
    parts.append('<div class="foot">')
    parts.append('<div class="legend"><span>🟢 數據偏買方</span><span>🟡 中性</span><span>🔴 偏保守</span></div>')
    parts.append('資料來源：Yahoo Finance、美國勞工統計局(BLS) CPI、美國財政部殖利率曲線、'
                 '臺灣證交所(TWSE) 三大法人／融資融券／估值／成交量、櫃買中心(TPEX) 三大法人、'
                 '國家發展委員會 景氣對策信號。<br>')
    parts.append('本頁為個人研究與決策輔助工具，所有指標與分數僅供參考，<b>不構成任何投資建議</b>，'
                 '投資前請自行評估風險。<br>')
    parts.append('共 %d 項指標・產生時間 %s' % (result["n_indicators"], _esc(meta.get("generated_at", ""))))
    parts.append('</div>')

    # Inject data
    dash = {
        "composite": result["composite"],
        "band": result["band"],
        "band_reason": result.get("band_reason"),   # panic/hot/weak；網站盤前分數用來選區名
        "advice": result.get("advice"),             # 今天怎麼做；網站 ETF 頁讀 action/mult
        "score_history": score_history,
        "indicators": [{"key": i["key"], "series": i["series"], "light": i["light"]} for i in indicators],
    }
    parts.append('<script>const DASH=%s;</script>'
                 % json.dumps(dash, ensure_ascii=False))
    parts.append(_TAIL)
    return with_pwa("".join(parts))


def render_perspectives_page(perspectives: List, meta: Dict) -> str:
    """獨立的「🗣️ 觀點」分頁：五方立場＋「換你問」問答面板。寫出 output/perspectives.html。

    互嗆辯論已移除（使用者要求）；問答面板 ASK_PANEL 與 patch_site 逐字節相同，
    patch 端以 data-v 守門自動跳過 → 頁面出生就是最終版，補丁只是安全網。
    """
    import os
    from config import REFRESH_SECONDS
    from ask_panel import ASK_PANEL, GRID5_STYLE
    mono = (perspectives[0].get("monologue") if perspectives else None) or []
    p: List[str] = [_HEAD.replace("__REFRESH__", str(REFRESH_SECONDS))]
    p.append(nav("debate", include_css=True))
    p.append('<div class="wrap">')
    if mono:
        p.append('<h1>🗣️ 盤後碎念 <span style="font-size:14px;color:var(--muted)">一個人把今天講完</span></h1>')
        p.append('<div class="sub">資料時間：%s　｜　機器照當日數據生成・口語風格・<b>非投資建議</b></div>'
                 % _esc(meta.get("generated_at", "")))
        p.append('<div class="card" style="grid-template-columns:1fr">')
        icons = ["📊", "🧾", "🌐", "💰", "🔥", "🛒", "🏦", "🧘", "⚠️"]
        for i, para in enumerate(mono):
            p.append('<div class="note" style="grid-column:1/3;font-size:15.5px;'
                     'line-height:1.95;color:var(--text);padding:7px 0%s">%s %s</div>'
                     % (";border-top:1px solid rgba(255,255,255,.07)" if i else "",
                        icons[i % len(icons)], _esc(para)))
        p.append('</div>')
        p.append('</div></body></html>')
        html = with_pwa("".join(p))
        import config as cfg
        os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
        with open(os.path.join(cfg.OUTPUT_DIR, "perspectives.html"), "w", encoding="utf-8") as f:
            f.write(html)
        return "perspectives.html"
    p.append('<h1>🗣️ 市場觀點・問三派 <span style="font-size:14px;color:var(--muted)">同一份數據・三派解讀</span></h1>')
    p.append('<div class="sub">資料時間：%s　｜　以公開投資流派為「框架」推演・<b>非本人發言・非投資建議</b></div>'
             % _esc(meta.get("generated_at", "")))
    if perspectives and len(perspectives) > 1:
        env = perspectives[0].get("env_line")
        if env:
            p.append('<div class="card" style="grid-template-columns:1fr;margin-bottom:14px">'
                     '<div class="note" style="grid-column:1/3;display:flex;gap:9px;align-items:baseline">'
                     '<span class="dot" style="background:var(--%s);flex:none;align-self:center"></span>'
                     '<span>🌐 <b>%s</b>　%s</span></div></div>'
                     % (env.get("light", "amber"), _esc(env.get("lean", "")),
                        _esc(env.get("text", ""))))
        p.append('<div class="section-title">三派立場</div>')
        p.append('<div class="grid">')
        for pp in perspectives[1:]:
            p.append('<div class="card">')
            p.append('<div class="top"><span class="dot" style="background:var(--%s)"></span>'
                     '<div><div class="name">%s</div><div class="val">%s → %s</div></div></div>'
                     % (pp.get("lean_light", "amber"), _esc(pp["name"]),
                        _esc(pp["school"]), _esc(pp["lean"])))
            _take = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', _esc(pp["take"]))
            p.append('<div class="note" style="grid-column:1/3">%s</div>' % _take)
            p.append('<div class="detail" style="grid-column:1/3">原則：%s</div>' % _esc(pp["principles"]))
            pks = pp.get("picks")
            if pks:
                seg = "、".join("<b>%s %s</b>（%s）" % (_esc(k["name"]), _esc(k["code"]),
                                                        _esc(k["why"])) for k in pks)
                p.append('<div class="note" style="grid-column:1/3;font-size:12px;'
                         'border-top:1px solid rgba(255,255,255,.08);padding-top:8px">'
                         '📌 這派今天會看：%s <span style="color:var(--muted)">'
                         '（同一股票池、依本派邏輯排序・非投資建議）</span></div>' % seg)
            elif pp.get("picks_note"):
                p.append('<div class="note" style="grid-column:1/3;font-size:12px;'
                         'border-top:1px solid rgba(255,255,255,.08);padding-top:8px">'
                         '📌 %s</div>' % _esc(pp["picks_note"]))
            p.append('</div>')
        p.append('</div>')
        anchor = perspectives[0].get("anchor_line")
        if anchor:
            p.append('<div style="font-size:12px;color:var(--muted);margin:2px 2px 14px">'
                     '⚓ %s</div>' % _esc(anchor))
        p.append(ASK_PANEL)
    else:
        p.append('<div class="card"><div class="note">本次無觀點資料。</div></div>')
    p.append('</div>')
    p.append(GRID5_STYLE)
    p.append('</body></html>')
    html = with_pwa("".join(p))
    import config as cfg
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(cfg.OUTPUT_DIR, "perspectives.html"), "w", encoding="utf-8") as f:
        f.write(html)
    return "perspectives.html"
