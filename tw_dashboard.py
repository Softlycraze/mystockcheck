#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dashboard 產生模組：把每日資料寫成一個獨立的 HTML 檔，用瀏覽器直接打開即可。
由 tw_institutional_daily.py 自動呼叫，不需要單獨執行。
"""
import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>台股三大法人 Dashboard</title>
<style>
:root{--bg:#f5f6f8;--card:#fff;--text:#1d2330;--muted:#6b7385;--line:#e3e6ec;--up:#d6322e;--down:#1a9a55;--c1:#3b6fd4;--c2:#d98a1c;--c3:#8a55c7}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--card:#1b2029;--text:#e8ebf2;--muted:#9aa3b5;--line:#2c3340;--up:#ff6b64;--down:#3ecf86;--c1:#6b95ee;--c2:#f0a840;--c3:#b088e8}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:"PingFang TC","Microsoft JhengHei","Noto Sans TC",system-ui,sans-serif;line-height:1.5}
.wrap{max-width:1000px;margin:0 auto;padding:18px 14px 40px}
h1{font-size:20px;margin:0}.sub{color:var(--muted);font-size:13px;margin:2px 0 14px}
.grid{display:grid;gap:12px}.kpis{grid-template-columns:repeat(auto-fit,minmax(140px,1fr))}.two{grid-template-columns:repeat(auto-fit,minmax(290px,1fr));margin-top:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card h2{font-size:15px;margin:0 0 10px}.lab{font-size:12px;color:var(--muted)}.val{font-size:22px;font-weight:700}
.up{color:var(--up)}.down{color:var(--down)}
.env{border-radius:8px;padding:8px 12px;font-size:13px;margin-bottom:12px;background:var(--card);border:1px solid var(--line)}
.env.weak{background:rgba(240,168,64,.15);border-color:rgba(240,168,64,.45);color:var(--c2)}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 6px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}th:first-child,td:first-child{text-align:left}th{color:var(--muted);font-weight:500}
.dv{display:grid;grid-template-columns:64px 1fr;align-items:center;gap:8px;margin:8px 0;font-size:13px}
.track{position:relative;height:18px}.track:before{content:"";position:absolute;left:50%;top:0;bottom:0;border-left:1px solid var(--line)}
.bar{position:absolute;top:2px;height:14px;border-radius:3px}
ol{margin:0;padding:0;list-style:none}li{display:flex;gap:10px;align-items:center;padding:6px 0;border-bottom:1px solid var(--line);font-size:14px}
li:last-child{border:0}.rk{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-size:12px;color:#fff;flex:none}
.buy .rk{background:var(--up)}.sell .rk{background:var(--down)}.code{color:var(--muted);font-size:12px;margin-left:auto}.q{font-size:13px;min-width:80px;text-align:right}
.ph{color:var(--muted);font-size:13px;padding:18px 8px;text-align:center;border:1px dashed var(--line);border-radius:8px}
.note{color:var(--muted);font-size:12px;margin-top:18px}.leg{display:flex;gap:12px;font-size:12px;color:var(--muted);margin-top:6px;flex-wrap:wrap}
.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}
.fb{border:1px solid var(--line);background:transparent;color:var(--text);border-radius:999px;padding:4px 12px;font-size:12px;cursor:pointer;margin:0 6px 8px 0;font-family:inherit}.fb.on{background:var(--text);color:var(--card)}
.sc{display:inline-block;min-width:34px;text-align:center;border-radius:6px;padding:1px 6px;color:#fff;font-weight:700}
.s-hi{background:var(--up)}.s-mid{background:var(--c2)}.s-lo{background:var(--down)}
td.tg,td.wn{white-space:normal;text-align:left;font-size:12px;min-width:170px}td.tg{color:var(--muted)}td.wn{color:var(--c2)}.na{color:var(--muted);font-style:italic;font-size:12px}
details.sec{border-bottom:1px solid var(--line)}details.sec:last-child{border:0}
details.sec>summary{display:flex;gap:10px;align-items:center;padding:7px 0;font-size:14px;cursor:pointer;list-style:none}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary:after{content:"▾";color:var(--muted);font-size:11px;transition:transform .15s}
details.sec[open]>summary:after{transform:rotate(180deg)}
.cko{color:var(--c1)}.ckw{color:var(--c2);font-weight:700}.nm{flex:1}.sub{margin:0 0 10px 6px}.sub h4{font-size:12px;margin:10px 0 4px}.sub table{font-size:12px}
</style>
</head>
<body><div class="wrap">
<h1>台股三大法人 Dashboard</h1>
<div class="sub" id="sub"></div>
<div class="env" id="env"></div>
<div class="grid kpis" id="kpis"></div>

<div class="card" style="margin-top:12px"><h2>① 三大法人買賣金額（億元）</h2>
<div id="diverge"></div><div class="scroll"><table id="amt"></table></div></div>

<div class="card" style="margin-top:12px"><h2>近期三大法人買賣超趨勢（億元）</h2>
<div id="trendf"></div>
<svg id="trend" viewBox="0 0 560 225" width="100%" role="img" aria-label="外資、投信、自營商近期買賣超折線圖"></svg>
<div class="leg"><span><i style="background:var(--c1)"></i>外資</span><span><i style="background:var(--c2)"></i>投信</span><span><i style="background:var(--c3)"></i>自營商</span><span><i style="background:var(--text)"></i>三大法人合計（虛線）</span></div></div>

<div class="grid two" id="tops"></div>
<div class="grid two" id="total"></div>
<div class="grid two" id="sectors"></div>
<div class="lab" id="etfnote" style="margin-top:8px"></div>

<div class="card" style="margin-top:12px"><h2>⑤ 每日候選清單：法人買超 × 技術面 × 月營收</h2>
<div id="candf"></div><div class="scroll"><table id="cand"></table></div>
<div class="lab" style="margin-top:8px">技術分滿分 100：70 以上＝強、50 到 69＝中性偏多、50 以下＝偏弱。月營收欄位預計在第三階段加入。</div></div>

<div class="card" style="margin-top:12px"><h2 id="ckh">⑥ 資料來源與完整性檢查</h2>
<div id="cks"></div>
<details style="margin-top:10px"><summary class="lab" style="cursor:pointer">資料來源清單</summary><div class="scroll"><table id="srcs"></table></div></details></div>
<p class="note" id="note"></p>
</div>
<script>
const D=__DATA__;
const $=i=>document.getElementById(i);
const fmt=(n,d=2)=>(n>0?"+":n<0?"−":"")+Math.abs(n).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const fz=n=>fmt(n,0), cl=n=>n>=0?"up":"down";
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const empty='<div class="ph">今日無資料</div>';

$("sub").textContent=D.date+"（週"+D.weekday+"）｜上市｜紅＝買超、綠＝賣超｜更新時間 "+D.generated+(D.price_note?"｜"+D.price_note:"");
$("env").textContent=D.env||"大盤環境：無資料";
if(D.env_weak)$("env").classList.add("weak");

const k=[];
if(D.index)k.push(["加權指數",D.index.close.toLocaleString("en-US",{minimumFractionDigits:2}),fmt(D.index.chg)+" 點",cl(D.index.chg)]);
D.amt.forEach(r=>k.push([r[0]==="三大法人合計"?"三大法人合計（億）":r[0]+"（億）",fmt(r[3]),r[3]>=0?"買超":"賣超",cl(r[3])]));
$("kpis").innerHTML=k.map(x=>`<div class="card"><div class="lab">${x[0]}</div><div class="val ${x[3]}">${x[1]}</div><div class="lab ${x[3]}">${x[2]}</div></div>`).join("");

const mx=Math.max(1e-9,...D.amt.map(r=>Math.abs(r[3])));
$("diverge").innerHTML=D.amt.map(r=>`<div class="dv"><span>${r[0].replace("三大法人","")}</span><div class="track"><div class="bar" style="background:var(--${r[3]>=0?"up":"down"});${r[3]>=0?"left:50%":"right:50%"};width:${Math.abs(r[3])/mx*50}%"></div></div></div>`).join("");
$("amt").innerHTML="<tr><th>法人</th><th>買進(億)</th><th>賣出(億)</th><th>買賣超(億)</th><th>買賣超(張)</th></tr>"+D.amt.map(r=>`<tr><td>${r[0]}</td><td>${fmt(r[1]).replace("+","")}</td><td>${fmt(r[2]).replace("+","")}</td><td class="${cl(r[3])}">${fmt(r[3])}</td><td class="${cl(r[4])}">${fz(r[4])}</td></tr>`).join("");

let tmode="daily";
function nice(r){const p=Math.pow(10,Math.floor(Math.log10(r))),f=r/p;return(f<=1?1:f<=2?2:f<=5?5:10)*p}
function drawTrend(){const s=$("trend"),H=D.history||[];
if(!H.length){s.outerHTML=empty;return}
$("trendf").innerHTML=[["daily","每日買賣超"],["cum","累計買賣超"]].map(x=>`<button class="fb${x[0]===tmode?" on":""}" data-m="${x[0]}">${x[1]}</button>`).join("");
document.querySelectorAll("#trendf .fb").forEach(b=>b.onclick=()=>{tmode=b.dataset.m;drawTrend()});
const names=["外資","投信","自營商","三大法人合計"],keys=["f","t","d","total"],cs=["var(--c1)","var(--c2)","var(--c3)","var(--text)"];
const ser=keys.map(k=>{let a=H.map(x=>x[k]);if(tmode==="cum"){let c=0;a=a.map(v=>c+=v)}return a});
const all=[].concat(...ser),mn=Math.min(0,...all),mx=Math.max(0,...all),pad=(mx-mn)*0.08||1,lo=mn-pad,hi=mx+pad;
const L=48,R=512,T=12,B=196,n=H.length,x=i=>n===1?(L+R)/2:L+i*(R-L)/(n-1),y=v=>T+(hi-v)/(hi-lo)*(B-T);
const step=nice((hi-lo)/4);let h="";
for(let t=Math.ceil(lo/step)*step;t<=hi+1e-9;t+=step){const zero=Math.abs(t)<step/1000;
h+=`<line x1="${L}" x2="${R+4}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)" stroke-width="${zero?1.6:0.6}"${zero?"":' stroke-dasharray="3 3"'}/><text x="${L-6}" y="${y(t)+3.5}" font-size="10" text-anchor="end" fill="var(--muted)">${Math.round(t)}</text>`}
const every=Math.ceil(n/8);
H.forEach((d,i)=>{if(i%every===0||i===n-1)h+=`<text x="${x(i)}" y="216" font-size="11" text-anchor="middle" fill="var(--muted)">${d.date}</text>`});
ser.forEach((a,j)=>{const dash=j===3?' stroke-dasharray="6 4"':"";
if(n>1)h+=`<path d="${a.map((v,i)=>(i?"L":"M")+x(i).toFixed(1)+","+y(v).toFixed(1)).join(" ")}" fill="none" stroke="${cs[j]}" stroke-width="${j===3?1.8:2.2}"${dash} stroke-linejoin="round"/>`;
a.forEach((v,i)=>{h+=`<circle cx="${x(i)}" cy="${y(v)}" r="${j===3?2.5:3.2}" fill="${cs[j]}"/><circle cx="${x(i)}" cy="${y(v)}" r="10" fill="transparent"><title>${H[i].date} ${names[j]}${tmode==="cum"?" 累計":""} ${fmt(v)} 億</title></circle>`});
h+=`<text x="${x(n-1)+7}" y="${y(a[n-1])+3.5}" font-size="10" font-weight="700" fill="${cs[j]}">${fmt(a[n-1],1)}</text>`});
s.innerHTML=h}
drawTrend();

$("tops").innerHTML=["外資","投信","自營商"].flatMap(n=>["buy","sell"].map(s=>{const l=D.tops[n][s];
return `<div class="card ${s}"><h2>② ${n}${s==="buy"?"買超":"賣超"}前 10</h2>`+(l.length?`<ol>${l.map((x,i)=>`<li><span class="rk">${i+1}</span>${esc(x[1])}<span class="code">${x[0]}</span><span class="q ${s==="buy"?"up":"down"}">${x[3]!=null?fmt(x[3])+" 億":fz(x[2])+" 張"}<span class="lab" style="display:block">${fz(x[2])} 張</span></span></li>`).join("")}</ol>`:empty)+`</div>`})).join("");

$("total").innerHTML=["buy","sell"].map(s=>{const l=D.total_top[s];
return `<div class="card ${s}"><h2>③ 三大法人合計${s==="buy"?"買超":"賣超"}前 10（張）</h2>`+(l.length?`<div class="scroll"><table><tr><th>名次</th><th>個股</th><th>合計</th>${l[0]&&l[0][6]!=null?"<th>估算(億)</th>":""}<th>外資</th><th>投信</th><th>自營商</th></tr>${l.map((x,i)=>`<tr><td>${i+1}</td><td>${esc(x[1])} <span class="lab">${x[0]}</span></td><td class="${cl(x[2])}">${fz(x[2])}</td>${x[6]!=null?`<td class="${cl(x[6])}">${fmt(x[6])}</td>`:""}<td>${fz(x[3])}</td><td>${fz(x[4])}</td><td>${fz(x[5])}</td></tr>`).join("")}</table></div>`:empty)+`</div>`}).join("");

function stTable(st,A){st=st||{buy:[],sell:[]};
const part=(l,s)=>{const c=s==="buy"?"up":"down",ttl=s==="buy"?"買超前 5":"賣超前 5";
return `<h4 class="${c}">${ttl}</h4>`+(l.length?`<div class="scroll"><table><tr><th>個股</th><th>合計(張)</th>${A?"<th>估算(億)</th>":""}<th>外資</th><th>投信</th><th>自營商</th></tr>${l.map(r=>`<tr><td>${esc(r[1])} <span class="lab">${r[0]}</span></td><td class="${cl(r[2])}">${fz(r[2])}</td>${A?`<td class="${cl(r[3])}">${fmt(r[3])}</td>`:""}<td>${fz(r[4])}</td><td>${fz(r[5])}</td><td>${fz(r[6])}</td></tr>`).join("")}</table></div>`:`<div class="lab">此類股今日沒有${s==="buy"?"買超":"賣超"}個股</div>`)};
return `<div class="sub">${part(st.buy,"buy")}${part(st.sell,"sell")}</div>`}
$("sectors").innerHTML=["buy","sell"].map(s=>{const l=D.sectors[s],A=D.sectors.use_amount;
return `<div class="card ${s}"><h2>④ 類股${s==="buy"?"被買入":"被賣出"}前 10${A?"（估算金額，億元）":"（張）"}</h2><div class="lab" style="margin:-4px 0 6px">點選類股，可展開該類股買超、賣超前 5 名個股</div>`+(l.length?l.map((x,i)=>`<details class="sec"><summary><span class="rk">${i+1}</span><span class="nm">${esc(x[0])}</span><span class="code">${fz(x[2])} 張</span><span class="q ${s==="buy"?"up":"down"}">${A?fmt(x[1])+" 億":fz(x[2])+" 張"}</span></summary>${stTable(x[3],A)}</details>`).join(""):empty)+`</div>`}).join("");
const E=D.etf;$("etfnote").textContent=(E&&E.count)?`另有 ETF／受益憑證 ${E.count} 檔，三大法人合計${E.shares>=0?"買超":"賣超"} ${fz(E.shares)} 張${E.amount!==null?"（估算 "+fmt(E.amount)+" 億）":""}。ETF 的申購贖回不代表類股輪動，所以不納入上方類股排名。`:"";

let flt="全部";
function drawCand(){const fs=["全部","強","中性偏多","偏弱"];
$("candf").innerHTML=fs.map(x=>`<button class="fb${x===flt?" on":""}" data-f="${x}">${x}</button>`).join("");
document.querySelectorAll("#candf .fb").forEach(b=>b.onclick=()=>{flt=b.dataset.f;drawCand()});
const rows=(D.cand||[]).filter(r=>flt==="全部"||r[4]===flt);
$("cand").innerHTML="<tr><th>代號</th><th>名稱</th><th>法人來源</th><th>技術分</th><th>趨勢</th><th>成立的訊號</th><th>風險提醒</th><th>月營收年增／連續成長</th></tr>"+(rows.length?rows.map(r=>`<tr><td>${r[0]}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td><span class="sc ${r[3]>=70?"s-hi":r[3]>=50?"s-mid":"s-lo"}">${r[3]}</span></td><td>${r[4]}</td><td class="tg">${esc(r[5])}</td><td class="wn">${esc(r[6])}</td><td class="na">第三階段</td></tr>`).join(""):`<tr><td colspan="8" class="na">${D.tech_run?"沒有符合的股票":"本次未執行技術面檢查（使用了 --no-tech）"}</td></tr>`)}
drawCand();
(function(){const C=D.checks||[],bad=C.filter(c=>c.ok===false).length;
$("ckh").textContent="⑥ 資料來源與完整性檢查："+(C.length?(bad?bad+" 項需注意 ⚠":"全部通過 ✓"):"無資料");
$("cks").innerHTML=C.length?`<div class="scroll"><table><tr><th>檢查項目</th><th>結果</th><th>說明</th></tr>${C.map(c=>`<tr><td>${esc(c.name)}</td><td class="${c.ok===false?"ckw":"cko"}">${c.ok===false?"⚠ 注意":c.ok?"✓ 正常":"— 資訊"}</td><td class="tg">${esc(c.detail)}</td></tr>`).join("")}</table></div>`:"";
$("srcs").innerHTML="<tr><th>資料</th><th>來源</th><th>用在哪裡</th></tr>"+(D.sources||[]).map(r=>`<tr><td class="tg" style="color:var(--text)">${esc(r[0])}</td><td class="tg">${esc(r[1])}</td><td class="tg">${esc(r[2])}</td></tr>`).join("")})();
$("note").textContent="資料來源：臺灣證券交易所（僅含上市股票，不含上櫃）。個股與類股買賣超為三大法人合計；排名與類股金額皆依「買賣超股數 × 當日收盤價」估算，非官方公布數字。技術分為依規則計算的參考指標，不是買賣建議。";
</script>
</body></html>
"""


def write(data, path):
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    Path(path).write_text(TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
