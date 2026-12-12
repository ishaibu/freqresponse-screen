"""Self-contained HTML dashboard for a screening result (no internet, no libraries).

Layout shared with the other suite tools: sidebar with one view per topic,
sticky header with Print/PDF and Download CSV, KPI cards, light and dark mode,
phone layout, print layout. Results colors (green / amber / red) are used for
results only, always together with a symbol or text.
"""

from __future__ import annotations

import json
from html import escape

from . import __version__
from .netmap import render_svg

TOOL = "FreqResponse-Screen"
TAGLINE = "Frequency response dashboard"
LICENSE = "GPL-3.0-or-later"
#: Zenodo DOIs for all versions (always resolve to the latest).
SOFTWARE_DOI = "10.5281/zenodo.24898826"
DATASET_DOI = "10.5281/zenodo.25109331"
CITE = f"Cite: doi:{SOFTWARE_DOI} · Data: doi:{DATASET_DOI}"

CSS = r"""
:root{--bg:#fff;--fg:#1d2939;--muted:#667085;--line:#e4e7ec;--card:#f8f9fb;--page:#eef1f4;
--vw:#d92d20;--wk:#dc6803;--ok:#079455;--vwbg:#fef3f2;--wkbg:#fffaeb;--okbg:#ecfdf3;--nabg:#f2f4f7;--accent:#0a9396;
--side:#3d2c1e;--side-on:#5a4330;--side-fg:#efe2d3;--side-mut:#c9b29a;--mark:#5fd0d2;color-scheme:light}
:root[data-theme=dark]{--bg:#101828;--fg:#f2f4f7;--muted:#98a2b3;--line:#344054;--card:#1d2939;--page:#0b1220;
--vwbg:#3b1512;--wkbg:#3a2508;--okbg:#0b3321;--nabg:#1d2939;--side:#2a1e14;--side-on:#47331f;color-scheme:dark}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#101828;--fg:#f2f4f7;--muted:#98a2b3;--line:#344054;--card:#1d2939;--page:#0b1220;
--vwbg:#3b1512;--wkbg:#3a2508;--okbg:#0b3321;--nabg:#1d2939;--side:#2a1e14;--side-on:#47331f;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--fg);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
h1{font-size:18px;margin:0}h2{font-size:16px;margin:0 0 10px}h3{font-size:14px;margin:14px 0 6px}
.app{display:grid;grid-template-columns:224px minmax(0,1fr);min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;background:var(--side);color:var(--side-fg);display:flex;flex-direction:column;padding:18px 0 0;z-index:6}
.brand{padding:0 18px 14px;font-weight:700;font-size:17px;color:#fff}
.brand small{display:block;font-weight:400;font-size:12px;color:var(--side-mut);margin-top:2px}
.nav{display:flex;flex-direction:column}
.nav button{font:inherit;font-size:14px;text-align:left;display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 18px;border:0;border-left:3px solid transparent;background:none;color:var(--side-fg);cursor:pointer}
.nav button:hover{background:rgba(255,255,255,.07)}
.nav button[aria-current=page]{background:var(--side-on);border-left-color:var(--mark);color:#fff;font-weight:600}
.nav button:focus-visible,.dbtn:focus-visible,.cell:focus-visible,tr.pick:focus-visible{outline:2px solid var(--mark);outline-offset:-2px}
.badge{font-size:11px;font-weight:700;border-radius:999px;padding:1px 7px;background:#6b5039;color:#fff;font-variant-numeric:tabular-nums}
.badge.vw{background:var(--vw)}.badge.wk{background:var(--wk)}.badge:empty{display:none}
.more{display:none}
.sfoot{margin-top:auto;padding:14px 18px;font-size:11.5px;color:var(--side-mut);line-height:1.5}
.main{min-width:0;display:flex;flex-direction:column}
.dtop{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:3px solid var(--accent)}
.dhead{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 22px}
.sub{color:var(--muted);font-size:13px}
.dbtns{display:flex;gap:8px;flex-wrap:wrap}.hbtns{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.theme{display:inline-flex;border:1px solid var(--line);border-radius:7px;overflow:hidden}
.theme button{font:inherit;font-size:13px;padding:6px 10px;border:0;background:var(--bg);color:var(--fg);cursor:pointer}
.theme button+button{border-left:1px solid var(--line)}
.theme button[aria-pressed=true]{background:var(--accent);color:#fff;font-weight:600}
.theme button:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.gloss td:first-child{font-weight:600;white-space:nowrap;width:1%}
abbr{text-decoration:underline dotted;cursor:help}
.dbtn{font:inherit;font-size:13px;padding:6px 11px;border-radius:7px;border:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}
.dbtn.pri{background:var(--accent);border-color:var(--accent);color:#fff}
.banner{margin:12px 22px 0;padding:8px 12px;border-left:4px solid var(--wk);background:var(--wkbg);border-radius:6px;font-size:13px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;padding:12px 22px 0}
.card{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:10px 14px;animation:rise .5s ease both}
.card:nth-child(2){animation-delay:.06s}.card:nth-child(3){animation-delay:.12s}.card:nth-child(4){animation-delay:.18s}.card:nth-child(5){animation-delay:.24s}
.card .k{font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.card .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}
.card .s{font-size:12px;color:var(--muted)}
.v.vw,.t.vw{color:var(--vw)}.v.wk,.t.wk{color:var(--wk)}.v.ok,.t.ok{color:var(--ok)}
.views{padding:14px 22px 26px;flex:1}
.view{display:none}.view.on{display:block}
.panel{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}
.panel+.panel,.grid2+.panel,.panel+.grid2{margin-top:14px}
.grid2{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:14px;align-items:start}.grid2>.panel{margin-top:0}
.pill{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:1px 9px;white-space:nowrap}
.pill.vw{color:var(--vw);background:var(--vwbg)}.pill.wk{color:var(--wk);background:var(--wkbg)}.pill.ok{color:var(--ok);background:var(--okbg)}.pill.na{color:var(--muted);background:var(--nabg)}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.tablewrap{overflow-x:auto}
tr.pick{cursor:pointer}tr.pick:hover td,tr.pick.sel td{background:var(--card)}tr.pick.sel td{font-weight:600}
.note{font-size:13px;color:var(--muted);margin-top:8px}
ul.reasons{margin:6px 0 0;padding-left:20px;font-size:14px}
.dgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px 12px;margin:4px 0 6px}
.dgrid span{display:block;font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.dgrid b{font-variant-numeric:tabular-nums;font-weight:600}
.chart svg{width:100%;height:auto;display:block}
.chart .ax{stroke:var(--line)}.chart .grid{stroke:var(--line);stroke-dasharray:2 3}
.chart text{fill:var(--muted);font-size:12px}
.chart .fl{fill:none;stroke:var(--accent);stroke-width:2.2;stroke-linejoin:round}
.chart .sfr{fill:none;stroke:var(--fg);stroke-width:1.4;stroke-dasharray:6 4;opacity:.7}
.chart .thr{stroke:var(--vw);stroke-width:1.5;stroke-dasharray:7 4}.chart .thr-t{fill:var(--vw);font-weight:600}
.chart .nom{stroke:var(--muted);stroke-width:1}
.chart .ext{fill:var(--bg);stroke-width:2.5}
.chart .draw{stroke-dasharray:3000;stroke-dashoffset:3000;animation:draw 1.2s ease .2s forwards}
.lgd{display:flex;gap:6px 16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-top:6px}
.lgd i{display:inline-block;width:22px;height:0;vertical-align:4px;margin-right:6px;border-top:2.5px solid var(--accent)}
.lgd i.d{border-top:2px dashed var(--fg);opacity:.7}.lgd i.r{border-top:2px dashed var(--vw)}
.lgd .sq{width:12px;height:12px;border:2px solid var(--fg);border-radius:2px;vertical-align:-1px}
.lgd .ci{width:10px;height:10px;border-radius:50%;background:var(--muted);border:0;vertical-align:0}
.lgd .ib{width:14px;height:14px;border:0;background:var(--fg);clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%);vertical-align:-2px}
.netmap{width:100%;height:auto;display:block;background:var(--card);border-radius:8px}
.netmap .edge{stroke:var(--muted);stroke-opacity:.6;stroke-width:1.6;animation:fade .6s ease both}
.netmap .node{fill:var(--muted);stroke:var(--bg);stroke-width:1.5;transform-box:fill-box;transform-origin:center;animation:pop .45s ease both}
.netmap .node.gen{fill:var(--bg);stroke:var(--fg);stroke-width:2}
.netmap g.ibr .node.gen{fill:var(--fg);stroke:var(--fg);rx:0;transform:rotate(45deg);animation:none}
.netmap g.ibr .tag{fill:var(--bg);font-size:9px;font-weight:700}
.netmap .num{font-size:17px;fill:var(--muted);paint-order:stroke;stroke:var(--card);stroke-width:3px}
.netmap g.ev .num{fill:var(--fg);font-weight:700;font-size:21px}
.netmap .halo{fill:none;stroke-width:2.5;opacity:0;transform-box:fill-box;transform-origin:center;pointer-events:none}
.netmap g.ev .halo{opacity:1;animation:pulse 1.8s ease-out 1.2s infinite both}
.netmap g.ev.ok .halo{stroke:var(--ok)}.netmap g.ev.wk .halo{stroke:var(--wk)}.netmap g.ev.vw .halo{stroke:var(--vw)}.netmap g.ev.na .halo{stroke:var(--muted)}
.netmap g.ev .node{stroke:var(--accent);stroke-width:3}
.heat{display:grid;gap:3px;font-size:12.5px}
.heat.hz{min-width:560px}
.heat.tr .cell{padding:6px 1px;line-height:1.25}.heat.tr .rh{padding-right:4px}
.heat .hd{font-size:11px;color:var(--muted);text-align:center;line-height:1.2;padding:2px}
.heat .rh{font-size:12px;color:var(--muted);text-align:right;padding-right:6px;align-self:center;white-space:nowrap}
.cell{font:inherit;font-size:12.5px;border:1px solid transparent;border-radius:5px;padding:7px 2px;text-align:center;cursor:pointer;font-variant-numeric:tabular-nums;color:var(--fg);animation:fade .5s ease both}
.cell.ok{background:var(--okbg);color:var(--ok)}.cell.wk{background:var(--wkbg);color:var(--wk)}.cell.vw{background:var(--vwbg);color:var(--vw)}
.cell.na{background:repeating-linear-gradient(45deg,var(--nabg),var(--nabg) 4px,transparent 4px,transparent 8px);color:var(--muted)}
.cell.neu{background:var(--card)}
.cell.sel{border-color:var(--fg);font-weight:700}
.htools{display:flex;gap:8px 16px;flex-wrap:wrap;align-items:center;font-size:13px;margin:0 0 10px}
.htools select{font:inherit;padding:3px 6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
.kv td:first-child{color:var(--muted);width:46%}
.howto{margin-top:10px;font-size:13.5px}.howto summary{cursor:pointer;color:var(--accent);font-weight:600}
.htrend svg{width:100%;height:auto;display:block}.htrend text{fill:var(--muted);font-size:11.5px}.htrend .grid{stroke:var(--line);stroke-dasharray:2 3}.htrend .fl{fill:none;stroke:var(--accent);stroke-width:2}
.tgrid{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.dfoot{padding:8px 22px;font-size:12px;color:var(--muted);background:var(--bg);border-top:1px solid var(--line)}
.dfoot a{color:var(--accent);text-decoration:underline;text-underline-offset:2px;overflow-wrap:anywhere}
.narrow{display:none}
.disc{border-left:4px solid var(--wk);background:var(--wkbg);padding:10px 14px;border-radius:6px;font-size:13px;margin-top:14px}
@keyframes fade{from{opacity:0}}
@keyframes rise{from{opacity:0;transform:translateY(8px)}}
@keyframes pop{0%{transform:scale(0)}70%{transform:scale(1.3)}100%{transform:scale(1)}}
@keyframes pulse{0%{transform:scale(1);opacity:.75}100%{transform:scale(2.4);opacity:0}}
@keyframes draw{to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.chart .draw{stroke-dasharray:none;stroke-dashoffset:0}}
@media (max-width:960px){
.app{display:block}.side{position:sticky;top:0;height:auto;padding:8px 0 0;overflow:visible}
.brand{padding:0 14px 6px;font-size:16px}.brand small{display:block;font-size:12.5px;margin-top:1px}.sfoot{display:none}
.navrow{display:flex;align-items:center;gap:4px}
.nav{flex-direction:row;overflow-x:auto;scrollbar-width:none;padding:0 6px;flex:1;min-width:0;scroll-padding-inline:28px}
.nav.fl{-webkit-mask-image:linear-gradient(to right,transparent 0,#000 26px);mask-image:linear-gradient(to right,transparent 0,#000 26px)}
.nav.fr{-webkit-mask-image:linear-gradient(to left,transparent 0,#000 26px);mask-image:linear-gradient(to left,transparent 0,#000 26px)}
.nav.fl.fr{-webkit-mask-image:linear-gradient(to right,transparent 0,#000 26px,#000 calc(100% - 26px),transparent);mask-image:linear-gradient(to right,transparent 0,#000 26px,#000 calc(100% - 26px),transparent)}
.more{display:block;position:relative;flex:none;padding:0 10px 3px 2px}
.morebtn{font:inherit;font-size:13.5px;color:#fff;background:rgba(255,255,255,.06);border:1.5px solid var(--mark);border-radius:999px;padding:5px 12px;cursor:pointer;white-space:nowrap}
.morebtn:focus-visible{outline:2px solid #fff;outline-offset:2px}
.menu{position:absolute;right:8px;top:calc(100% + 6px);min-width:240px;max-width:calc(100vw - 24px);background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:12px;box-shadow:0 12px 32px rgba(16,24,40,.22);padding:6px;z-index:20}
.menu button.mi{display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;font:inherit;font-size:15px;text-align:left;background:none;border:0;border-radius:8px;color:var(--fg);padding:10px 12px;cursor:pointer}
.menu button.mi:hover,.menu button.mi:focus-visible,.menu button.mi[aria-current=page]{background:var(--card);outline:none}
.menu button.mi[aria-current=page]{font-weight:600}
.menu hr{border:0;border-top:1px solid var(--line);margin:6px 4px}
.menu .mtheme{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 12px 8px;font-size:13px;color:var(--muted)}.nav::-webkit-scrollbar{display:none}
.nav button{border-left:0;border-bottom:3px solid transparent;white-space:nowrap;padding:8px 10px;flex:none}
.nav button[aria-current=page]{border-bottom-color:var(--mark);background:none}
.dtop{position:static}.dhead,.kpis,.views{padding-left:14px;padding-right:14px}.banner{margin:10px 14px 0}
.grid2{grid-template-columns:minmax(0,1fr)}
}
@media (max-width:640px){
.tgrid{grid-template-columns:minmax(0,1fr)}
.dbtns{display:none}.dhead .theme{display:none}.dhead h1{font-size:16px}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.card{min-width:0;padding:8px 10px}.card .v{font-size:19px;overflow-wrap:anywhere}.card .k{font-size:10.5px}
.card:last-child:nth-child(odd){grid-column:1/-1}
.wide{display:none}.narrow{display:inline}li.narrow{display:list-item}
.panel{padding:12px}
.heatwrap{overflow-x:auto}
.heat.tr{font-size:11.5px}.heat.tr .cell{font-size:11.5px}.heat.tr .hd{font-size:10.5px}
}
@media (max-width:380px){.dhead,.kpis,.views{padding-left:10px;padding-right:10px}.panel{padding:10px}th,td{padding:6px 6px}table{font-size:13px}.dgrid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media print{
:root,:root[data-theme=dark]{--bg:#fff;--fg:#1d2939;--muted:#667085;--line:#e4e7ec;--card:#f8f9fb;--page:#fff;
--vwbg:#fef3f2;--wkbg:#fffaeb;--okbg:#ecfdf3;--nabg:#f2f4f7;color-scheme:light}
body{background:#fff;font-size:12px}
.tablewrap,.heatwrap{overflow:visible!important}td.n,th.n{white-space:normal}table{font-size:11px}
.heat{min-width:0!important;font-size:10.5px}.howto{display:none}.cell{font-size:10.5px;padding:5px 1px}
.netmap{max-width:430px;margin:0 auto}.chart svg{max-height:290px}.app{display:block}.side,.dbtns,.theme,.more,.htools select{display:none!important}
.dtop{position:static}.view{display:block!important;break-before:page}.view:first-child{break-before:auto}
.panel{border:0;padding:0}.grid2{display:block}.card,tr,.cell,.netmap,.chart{break-inside:avoid}h2{break-after:avoid}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
*,*::before,*::after{animation:none!important;transition:none!important}.chart .draw{stroke-dasharray:none;stroke-dashoffset:0}
.netmap g.ev .halo{opacity:1}
.wide{display:inline!important}li.wide{display:list-item!important}.narrow{display:none!important}.dfoot a{color:inherit;text-decoration:none}
}
"""

SCRIPT = r"""
(function(){
var q=function(s,r){return (r||document).querySelector(s);};
var qa=function(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));};
var D=JSON.parse(q('#frs-data').textContent), C=D.settings.criteria, F0=C.f_nominal_hz;
var CLS={ok:'ok',watch:'wk',flag:'vw',not_solved:'na'}, SYM={ok:'✓',watch:'!',flag:'✕',not_solved:'–'};
var NAME={ok:'OK',watch:'Watch',flag:'Flag',not_solved:'Not solved'};
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function fx(v,d){return (v===null||v===undefined||isNaN(v))?'–':Number(v).toFixed(d);}
function pill(st){return "<span class='pill "+CLS[st]+"'>"+SYM[st]+' '+NAME[st]+"</span>";}
function sgn(v,d){return (v>0?'+':'')+fx(v,d);}

// ---------------- views ----------------
function navFade(){var nv=q('.nav'); if(!nv) return; var over=nv.scrollWidth>nv.clientWidth+1;
  nv.classList.toggle('fl',over&&nv.scrollLeft>2); nv.classList.toggle('fr',over&&nv.scrollLeft+nv.clientWidth<nv.scrollWidth-2);}
function show(v){
  if(!q('.view[data-v="'+v+'"]')) v='overview';
  qa('.view').forEach(function(e){e.classList.toggle('on',e.dataset.v===v);});
  qa('.nav button').forEach(function(b){if(b.dataset.view===v) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');});
  try{history.replaceState(null,'','#'+v);}catch(e){}
  var nv=q('.nav'), ab=q('.nav button[aria-current=page]');
  if(nv&&ab&&nv.scrollWidth>nv.clientWidth){var l=ab.offsetLeft-nv.offsetLeft, r=l+ab.offsetWidth;
    if(l-28<nv.scrollLeft) nv.scrollLeft=Math.max(0,l-28); else if(r+28>nv.scrollLeft+nv.clientWidth) nv.scrollLeft=r-nv.clientWidth+28;}
  navFade();
  qa('.menu button.mi[data-view]').forEach(function(b){if(b.dataset.view===v) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');});
  qa('.view.on .chart').forEach(function(c){if(c._rec) chart(c,c._rec);});
  qa('.view.on .htrend').forEach(function(t){if(t._trend) trend(t,t._trend[0],t._trend[1],t._trend[2]);});
}
qa('.nav button').forEach(function(b){b.addEventListener('click',function(){show(b.dataset.view);window.scrollTo(0,0);});});

// ---------------- chart ----------------
function chart(el,rec,opts){
  opts=opts||{}; el._rec=rec;
  var tr=rec.trace; if(!tr){el.innerHTML="<p class='note'>No trace: the simulation did not solve.</p>";return;}
  var W=Math.round(Math.max(340,Math.min(900,el.clientWidth||760))),H=W<520?250:300,L=52,R=14,T=14,B=38, under=rec.event.under, m=rec.metrics;
  var thr=under?C.ufls_first_step_hz:C.overfreq_limit_hz;
  var fs=tr.f.slice(); if(rec.sfr) fs=fs.concat(rec.sfr.f);
  var lo=Math.min.apply(null,fs.concat([F0])), hi=Math.max.apply(null,fs.concat([F0]));
  if(under) lo=Math.min(lo,thr); else hi=Math.max(hi,thr);
  var pad=(hi-lo)*0.08||0.05; lo-=pad; hi+=pad;
  var t0=tr.t[0], t1=tr.t[tr.t.length-1];
  var X=function(t){return L+(t-t0)/(t1-t0)*(W-L-R);}, Y=function(f){return T+(hi-f)/(hi-lo)*(H-T-B);};
  var s="<svg viewBox='0 0 "+W+" "+H+"' role='img' aria-label='Frequency after the event'>";
  var step=niceStep((hi-lo)/5);
  for(var g=Math.ceil(lo/step)*step; g<=hi; g+=step){s+="<line class='grid' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(g).toFixed(1)+"' y2='"+Y(g).toFixed(1)+"'/><text x='"+(L-6)+"' y='"+(Y(g)+4).toFixed(1)+"' text-anchor='end'>"+g.toFixed(step<0.1?2:1)+"</text>";}
  for(var tt=0; tt<=t1; tt+=(W<520?5:(t1>12?2:1))){s+="<text x='"+X(tt).toFixed(1)+"' y='"+(H-14)+"' text-anchor='middle'>"+tt+"</text>";}
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-1)+"' text-anchor='middle'>Time after the event (s)</text>";
  s+="<text x='12' y='"+(T+(H-T-B)/2)+"' transform='rotate(-90 12 "+(T+(H-T-B)/2)+")' text-anchor='middle'>Frequency (Hz)</text>";
  s+="<line class='ax' x1='"+L+"' x2='"+L+"' y1='"+T+"' y2='"+(H-B)+"'/><line class='ax' x1='"+L+"' x2='"+(W-R)+"' y1='"+(H-B)+"' y2='"+(H-B)+"'/>";
  s+="<line class='nom' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(F0).toFixed(1)+"' y2='"+Y(F0).toFixed(1)+"'/>";
  s+="<line class='thr' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(thr).toFixed(1)+"' y2='"+Y(thr).toFixed(1)+"'/>";
  var segs=[], boxes=[], dots=[], tl=(under?'First UFLS step ':'Over-frequency limit ')+fx(thr,2)+" Hz", lg="Screening threshold";
  function addSegs(ts,fsx){var xs=[],ys=[],n=Math.max(1,Math.floor(ts.length/300));for(var i=0;i<ts.length;i+=n){xs.push(X(ts[i]));ys.push(Y(fsx[i]));}xs.push(X(ts[ts.length-1]));ys.push(Y(fsx[fsx.length-1]));segs=segs.concat(segsOf(xs,ys));}
  addSegs(tr.t,tr.f); if(rec.sfr) addSegs(rec.sfr.t,rec.sfr.f);
  if(m.extreme_hz!==null){dots.push([X(m.t_extreme_s),Y(m.extreme_hz),8]);
    var et=(under?'Nadir ':'Zenith ')+fx(m.extreme_hz,3)+" Hz", ex=X(m.t_extreme_s), ey=Y(m.extreme_hz);
    var ep=placeLabel(et,12,[[ex+9,ey+(under?16:-9),'start'],[ex+9,ey+(under?-9:16),'start'],[ex-9,ey+(under?16:-9),'end'],[ex-9,ey+(under?-9:16),'end'],[ex,ey+(under?20:-13),'middle']],segs,dots,boxes,[L,T-4,W-R,H-B]);}
  var tp=placeLabel(tl,12,lineCands(Y(thr),L,W-R,6,15),segs,dots,boxes,[L,T-4,W-R,H-B]);
  if(tp) s+="<text class='thr-t' x='"+tp[0].toFixed(1)+"' y='"+tp[1].toFixed(1)+"' text-anchor='"+tp[2]+"'>"+tl+"</text>"; else lg=tl;
  if(rec.sfr){var ps=rec.sfr.t.map(function(t,i){return X(t).toFixed(1)+','+Y(rec.sfr.f[i]).toFixed(1);}).join(' ');s+="<polyline class='sfr' points='"+ps+"'/>";}
  var p=tr.t.map(function(t,i){return X(t).toFixed(1)+','+Y(tr.f[i]).toFixed(1);}).join(' ');
  s+="<polyline class='fl draw' points='"+p+"'/>";
  var el2="";
  if(m.extreme_hz!==null){var cls=CLS[m.margin_status]||'ok';
    s+="<circle class='ext' cx='"+ex.toFixed(1)+"' cy='"+ey.toFixed(1)+"' r='5' style='stroke:var(--"+cls+")'/>";
    if(ep) s+="<text x='"+ep[0].toFixed(1)+"' y='"+ep[1].toFixed(1)+"' text-anchor='"+ep[2]+"' style='fill:var(--fg);font-weight:600'>"+et+"</text>";
    else el2="<span><i class='ci' style='background:var(--"+cls+")'></i>"+et+"</span>";}
  el.innerHTML=s+"</svg><div class='lgd'><span><i></i>ANDES simulation (center-of-inertia frequency)</span>"+(rec.sfr?"<span><i class='d'></i>Low-order model check</span>":"")+"<span><i class='r'></i>"+lg+"</span>"+el2+"</div>";
}
// Place a text label where it does not cross the plotted curves, points or other labels.
// segs: [[x1,y1,x2,y2],...]; dots: [[x,y,r],...]; boxes: placed label boxes (updated).
// cands: [[x,y,anchor],...] in order of preference. Returns the chosen candidate or null.
function placeLabel(text,size,cands,segs,dots,boxes,area){
  var w=String(text).length*size*0.58+4, h=size+3;
  function box(c){var x0=c[2]==='end'?c[0]-w:(c[2]==='middle'?c[0]-w/2:c[0]);return [x0,c[1]-size,x0+w,c[1]+3];}
  function hitSeg(b,sg){ // segment vs rectangle (Liang-Barsky clip)
    var x1=sg[0],y1=sg[1],dx=sg[2]-x1,dy=sg[3]-y1,t0=0,t1=1,p=[-dx,dx,-dy,dy],qv=[x1-b[0],b[2]-x1,y1-b[1],b[3]-y1];
    for(var k=0;k<4;k++){if(p[k]===0){if(qv[k]<0) return false;}else{var r=qv[k]/p[k]; if(p[k]<0){if(r>t1) return false; if(r>t0) t0=r;} else {if(r<t0) return false; if(r<t1) t1=r;}}}
    return true;}
  for(var i=0;i<cands.length;i++){var b=box(cands[i]), ok=true;
    if(area&&(b[0]<area[0]||b[2]>area[2]||b[1]<area[1]||b[3]>area[3])) continue;
    for(var k=0;ok&&k<segs.length;k++) if(hitSeg(b,segs[k])) ok=false;
    for(k=0;ok&&k<dots.length;k++){var d=dots[k],cx=Math.max(b[0],Math.min(d[0],b[2])),cy=Math.max(b[1],Math.min(d[1],b[3])); if((cx-d[0])*(cx-d[0])+(cy-d[1])*(cy-d[1])<d[2]*d[2]) ok=false;}
    for(k=0;ok&&k<boxes.length;k++){var o=boxes[k]; if(b[0]<o[2]&&b[2]>o[0]&&b[1]<o[3]&&b[3]>o[1]) ok=false;}
    if(ok){boxes.push(b);return cands[i];}}
  return null;
}
function segsOf(xs,ys){var a=[];for(var i=1;i<xs.length;i++) a.push([xs[i-1],ys[i-1],xs[i],ys[i]]);return a;}
function lineCands(y,L,R,above,below){ // right, left and middle, above then below a horizontal line
  var m=(L+R)/2, c=[];
  [[R-3,'end'],[L+4,'start'],[m,'middle']].forEach(function(p){c.push([p[0],y-above,p[1]]);});
  [[R-3,'end'],[L+4,'start'],[m,'middle']].forEach(function(p){c.push([p[0],y+below,p[1]]);});
  return c;}
function niceStep(x){var p=Math.pow(10,Math.floor(Math.log10(x))), n=x/p; return (n<1.5?1:n<3?2:n<7?5:10)*p;}

// ---------------- details ----------------
function detail(el,rec){
  var m=rec.metrics, h="<h3>"+esc(rec.event.label)+" · "+(rec.step?rec.step+" unit"+(rec.step>1?'s':'')+" replaced by IBRs ("+fx(rec.ibr_share_pct,1)+"% of generation)":"no IBR replacement")+" "+pill(m.status)+"</h3>";
  h+="<div class='dgrid'>"+[
    [rec.event.under?'Nadir':'Zenith',fx(m.extreme_hz,3)+' Hz'],['Time to it',fx(m.t_extreme_s,2)+' s'],
    ['<abbr title="rate of change of frequency">RoCoF</abbr> ('+C.rocof_window_s+' s)',fx(m.rocof_hz_s,3)+' Hz/s'],['Settling',fx(m.settle_hz,3)+' Hz'+(m.settled===false?' (moving)':'')],
    ['Margin',m.margin_hz===null?'–':sgn(m.margin_hz,3)+' Hz'],['Event size',fx(rec.event.mw,0)+' MW'],
    ['Power step seen',rec.dp_step_mw===null?'–':fx(rec.dp_step_mw,0)+' MW'],['Inertia online',fx(rec.ek_mws/1000,1)+' GW·s'],
    ['Lowest V at end',m.v_end_min_pu?fx(m.v_end_min_pu,3)+' pu (bus '+m.v_end_min_bus+')':'–']
  ].concat(rec.ffr?[['FFR battery',rec.ffr.triggered?'triggered '+fx(rec.ffr.t_trigger_s,2)+' s after the event':'not triggered']]:[]).map(function(a){return "<div><span>"+a[0]+"</span><b>"+a[1]+"</b></div>";}).join('')+"</div>";
  h+="<ul class='reasons'>"+m.reasons.map(function(r){return '<li>'+esc(r)+'</li>';}).join('')+"</ul>";
  el.innerHTML=h;
}
function mark(rec){
  var ev=rec.event, st=CLS[rec.metrics.status], units=rec.ibr_units||[];
  qa('.netmap g.bus').forEach(function(g){var b=+g.dataset.bus;
    g.classList.toggle('ibr',units.indexOf(b)>=0);
    q('.tag',g).textContent=units.indexOf(b)>=0?'IBR':'';
    g.classList.remove('ev','ok','wk','vw','na');
    if(b===ev.bus){g.classList.add('ev',st);}
    q('title',g).textContent='Bus '+b+(units.indexOf(b)>=0?' · unit replaced by an IBR':'')+(b===ev.bus?' · event: '+ev.label:'');});
  var n=q('#map-note'); if(n) n.textContent='Event at bus '+ev.bus+' (pulsing ring, bold number). '+(units.length?'Units shown as filled diamonds marked IBR were replaced: buses '+units.join(', ')+'.':'No unit replaced by IBRs.');
}
function kpis(rec){
  var m=rec.metrics, ms=CLS[m.margin_status]||'na', rs=CLS[m.rocof_status]||'na';
  var cards=[[rec.event.under?'Frequency nadir':'Frequency zenith',fx(m.extreme_hz,3)+' Hz',ms,fx(m.t_extreme_s,2)+' s after the event'],
    ['<abbr title="rate of change of frequency">RoCoF</abbr>',fx(m.rocof_hz_s,3)+' Hz/s',rs,'largest over '+C.rocof_window_s+' s windows'],
    ['Settling frequency',fx(m.settle_hz,3)+' Hz','',m.settled===false?'still moving at end':'mean of last 2 s'],
    [rec.event.under?'Margin to first <abbr title="underfrequency load shedding">UFLS</abbr> step':'Margin to over-freq. limit',m.margin_hz===null?'–':sgn(m.margin_hz,3)+' Hz',ms,'threshold '+fx(rec.event.under?C.ufls_first_step_hz:C.overfreq_limit_hz,2)+' Hz'],
    ['Screening result',SYM[m.status]+' '+NAME[m.status],CLS[m.status],rec.step?fx(rec.ibr_share_pct,1)+'% IBR share':'no IBR replacement']];
  q('#kpis').innerHTML=cards.map(function(c){return "<div class='card'><div class='k'>"+c[0]+"</div><div class='v "+c[2]+"'>"+c[1]+"</div><div class='s'>"+c[3]+"</div></div>";}).join('');
}
function focus(rec){kpis(rec);detail(q('#ov-detail'),rec);chart(q('#ov-chart'),rec);mark(rec);
  q('#ov-title').textContent=rec===D.main?'Main event':'Selected event';}

// ---------------- heat maps ----------------
var METRIC={margin:['Margin (Hz)',function(m){return m.margin_hz;},3,'margin_status'],
  extreme:['Nadir / zenith (Hz)',function(m){return m.extreme_hz;},2,'margin_status'],
  rocof:['RoCoF (Hz/s)',function(m){return m.rocof_hz_s;},2,'rocof_status'],
  settle:['Settling (Hz)',function(m){return m.settle_hz;},2,null],
  status:['Overall result',null,0,'status']};
var PHONE=window.matchMedia?window.matchMedia('(max-width:640px)'):{matches:false};
function heat(scan,el,sel){
  var metric=sel.value, M=METRIC[metric], steps=D.steps, sizes=scan.sizes, tr=PHONE.matches, keep=el._sel;
  function cellOf(s,mw){return scan.cells.filter(function(x){return x.step===s.step&&Math.round(x.event.mw)===mw;})[0];}
  function btn(s,mw){
    var c=cellOf(s,mw), m=c.metrics;
    var st=m.status==='not_solved'?'not_solved':(M[3]?m[M[3]]:null);
    var los=m.status==='flag'&&m.extreme_hz===null; if(los) st='flag';
    var gb=los?(/generator at bus (\d+)/.exec(m.reasons.join(' '))||[])[1]:null;
    var dec=tr&&M[1]?Math.min(M[2],2):M[2];
    var cls=st?CLS[st]:'neu', txt=m.status==='not_solved'?'–':(los?'sync'+(gb?(tr?'<br>':'·')+gb:''):(M[1]?fx(M[1](m),dec):SYM[m.status]));
    var sym=st&&M[1]&&st!=='not_solved'?(tr?'<br>':' ')+SYM[st]:'';
    var full=M[1]&&!los&&m.status!=='not_solved'?' ('+fx(M[1](m),M[2])+')':'';
    return "<button class='cell "+cls+"' data-i='"+scan.cells.indexOf(c)+"' title='"+esc(c.event.label)+", "+s.share_pct.toFixed(1)+"% IBR: "+NAME[m.status]+full+(gb?" (generator at bus "+gb+" lost synchronism)":"")+"'>"+txt+sym+"</button>";}
  var h;
  if(!tr){
    h="<div class='heat hz' style='grid-template-columns:auto repeat("+steps.length+",minmax(46px,1fr))'><div class='hd'>Size</div>";
    steps.forEach(function(s){h+="<div class='hd'>"+s.share_pct.toFixed(0)+"%<br><small>"+s.step+" unit"+(s.step===1?'':'s')+"</small></div>";});
    sizes.slice().reverse().forEach(function(mw){h+="<div class='rh'>"+mw+" MW</div>";steps.forEach(function(s){h+=btn(s,mw);});});
  } else {
    h="<div class='heat tr' style='grid-template-columns:auto repeat("+sizes.length+",minmax(0,1fr))'><div class='hd'>IBR<br>share</div>";
    sizes.forEach(function(mw){h+="<div class='hd'>"+mw+"<br><small>MW</small></div>";});
    steps.forEach(function(s){h+="<div class='rh'>"+s.share_pct.toFixed(0)+"%</div>";sizes.forEach(function(mw){h+=btn(s,mw);});});
  }
  el.innerHTML=h+"</div>";
  qa('.cell',el).forEach(function(b){b.addEventListener('click',function(){qa('.cell',el).forEach(function(x){x.classList.remove('sel');});b.classList.add('sel');
    el._sel=b.dataset.i;
    var rec=scan.cells[+b.dataset.i], pane=el.closest('.view');
    detail(q('.hdet',pane),rec);chart(q('.hchart',pane),rec);
    trend(q('.htrend',pane),scan,Math.round(rec.event.mw),rec.step);});});
  if(keep!==undefined){var kb=q(".cell[data-i='"+keep+"']",el); if(kb) kb.classList.add('sel');}
}
// ---------------- trend with IBR share (one event size) ----------------
function trend(el,scan,mw,cur){
  if(!el) return; el._trend=[scan,mw,cur];
  var under=scan.kind==='gen_loss', cells=D.steps.map(function(s){return scan.cells.filter(function(x){return x.step===s.step&&Math.round(x.event.mw)===mw;})[0];});
  var t=q('.trend-title',el.closest('.panel')); if(t) t.textContent=(under?'Generation loss ':'Load trip ')+mw+' MW: how the result changes with IBR share';
  var h="<div class='grid2 tgrid'><div>"+tplot(cells,cur,function(m){return m.extreme_hz;},under?'Nadir (Hz)':'Zenith (Hz)',[{v:under?C.ufls_first_step_hz:C.overfreq_limit_hz,c:'vw',l:under?'First UFLS step':'Over-frequency limit'}],3,'margin_status')
       +"</div><div>"+tplot(cells,cur,function(m){return m.rocof_hz_s;},'RoCoF (Hz/s)',[{v:C.rocof_watch_hz_s,c:'wk',l:'Watch'},{v:C.rocof_flag_hz_s,c:'vw',l:'Flag'}],2,'rocof_status')+"</div></div>";
  var miss=cells.filter(function(c){return c.metrics.extreme_hz===null;}).map(function(c){return fx(c.ibr_share_pct,0)+'%';});
  h+="<p class='note'>Each point is one simulation of the same event as more units are replaced by IBRs; the larger ring marks the selected cell. Symbols as in the map."+(miss.length?" No value (loss of synchronism or not solved) at "+miss.join(', ')+".":"")+"</p>";
  el.innerHTML=h;
}
function tplot(cells,cur,get,label,lines,dec,stk){
  var W=Math.round(Math.max(300,Math.min(560,(q('.htrend')||{}).clientWidth/2||420))),H=210,L=50,R=10,T=12,B=34;
  var xs=cells.map(function(c){return c.ibr_share_pct;}), ys=cells.map(function(c){return get(c.metrics);}).filter(function(v){return v!==null&&v!==undefined;});
  var all=ys.concat(lines.map(function(l){return l.v;})); if(!ys.length) return "<p class='note'>No values for this size.</p>";
  var lo=Math.min.apply(null,all), hi=Math.max.apply(null,all), pad=(hi-lo)*0.1||0.05; lo-=pad; hi+=pad;
  var X=function(x){return L+(x-0)/(100-0)*(W-L-R);}, Y=function(y){return T+(hi-y)/(hi-lo)*(H-T-B);};
  var s="<svg viewBox='0 0 "+W+" "+H+"' role='img' aria-label='"+esc(label)+" against IBR share'>", st=niceStep((hi-lo)/4);
  for(var g=Math.ceil(lo/st)*st; g<=hi; g+=st){s+="<line class='grid' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(g).toFixed(1)+"' y2='"+Y(g).toFixed(1)+"'/><text x='"+(L-5)+"' y='"+(Y(g)+4).toFixed(1)+"' text-anchor='end'>"+g.toFixed(st<0.1?2:(st<1?1:0))+"</text>";}
  [0,25,50,75,100].forEach(function(x){s+="<text x='"+X(x).toFixed(1)+"' y='"+(H-16)+"' text-anchor='"+(x===100?'end':(x===0?'start':'middle'))+"'>"+x+"%</text>";});
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-2)+"' text-anchor='middle'>IBR share of generation</text>";
  s+="<text x='11' y='"+(T+(H-T-B)/2)+"' transform='rotate(-90 11 "+(T+(H-T-B)/2)+")' text-anchor='middle'>"+esc(label)+"</text>";
  var px=[],py=[],dots=[],boxes=[],leg=[];
  cells.forEach(function(c){var v=get(c.metrics); if(v!==null&&v!==undefined){px.push(X(c.ibr_share_pct));py.push(Y(v));dots.push([X(c.ibr_share_pct),Y(v),(c.step===cur?9:6)]);}});
  var segs=segsOf(px,py);
  lines.forEach(function(l){var y=Y(l.v);
    s+="<line x1='"+L+"' x2='"+(W-R)+"' y1='"+y.toFixed(1)+"' y2='"+y.toFixed(1)+"' style='stroke:var(--"+l.c+");stroke-dasharray:6 4;stroke-width:1.4'/>";
    var p=placeLabel(l.l,11.5,lineCands(y,L,W-R,4,14),segs,dots,boxes,[L,T-2,W-R,H-B]);
    if(p) s+="<text x='"+p[0].toFixed(1)+"' y='"+p[1].toFixed(1)+"' text-anchor='"+p[2]+"' style='fill:var(--"+l.c+");font-weight:600'>"+esc(l.l)+"</text>";
    else leg.push(l);});
  s+="<polyline class='fl' points='"+px.map(function(x,i){return x.toFixed(1)+','+py[i].toFixed(1);}).join(' ')+"'/>";
  cells.forEach(function(c){var v=get(c.metrics); var x=X(c.ibr_share_pct);
    if(v===null||v===undefined){s+="<text x='"+x.toFixed(1)+"' y='"+(H-B-4)+"' text-anchor='middle' style='fill:var(--muted)'>×</text>";return;}
    var stt=c.metrics[stk]||'ok', y=Y(v);
    s+="<circle cx='"+x.toFixed(1)+"' cy='"+y.toFixed(1)+"' r='"+(c.step===cur?7:4)+"' style='fill:var(--bg);stroke:var(--"+CLS[stt]+");stroke-width:"+(c.step===cur?3:2)+"'><title>"+fx(c.ibr_share_pct,1)+"% IBR: "+fx(v,dec)+"</title></circle>";});
  s+="</svg>";
  if(leg.length) s+="<div class='lgd'>"+leg.map(function(l){return "<span><i style='border-top:2px dashed var(--"+l.c+")'></i>"+esc(l.l)+" ("+fx(l.v,dec)+")</span>";}).join('')+"</div>";
  return s;
}
D.scans.forEach(function(scan){
  var v=q('.view[data-v="'+scan.kind+'"]'); if(!v) return;
  var sel=q('select',v), grid=q('.heatgrid',v);
  sel.addEventListener('change',function(){heat(scan,grid,sel);});
  heat(scan,grid,sel);
  var first=q('.cell',grid); if(first) first.click();
  var bad=scan.cells.filter(function(c){return c.metrics.status==='flag';}).length, w=scan.cells.filter(function(c){return c.metrics.status==='watch';}).length;
  var b=q('.nav button[data-view="'+scan.kind+'"] .badge'); if(b){b.textContent=bad||w||''; b.className='badge '+(bad?'vw':'wk');}
});

// ---------------- unit trips ----------------
(function(){
  var tb=q('#ut-body'); if(!tb) return;
  tb.innerHTML=D.unit_trips.map(function(r,i){var m=r.metrics, ibr=(r.ibr_units||[]).indexOf(r.event.bus)>=0;
    return "<tr class='pick' tabindex='0' data-i='"+i+"'><td>Bus "+r.event.bus+(ibr?' (IBR)':'')+"</td><td class='n'>"+fx(r.event.mw,0)+"</td><td class='n'>"+fx(m.extreme_hz,3)+"</td><td class='n'>"+fx(m.rocof_hz_s,3)+"</td><td class='n'>"+fx(m.settle_hz,3)+"</td><td class='n'>"+(m.margin_hz===null?'–':sgn(m.margin_hz,3))+"</td><td>"+pill(m.status)+"</td></tr>";}).join('');
  function pick(tr){qa('tr.pick',tb).forEach(function(x){x.classList.remove('sel');});tr.classList.add('sel');
    var r=D.unit_trips[+tr.dataset.i]; detail(q('#ut-detail'),r);chart(q('#ut-chart'),r);}
  qa('tr.pick',tb).forEach(function(tr){tr.addEventListener('click',function(){pick(tr);});tr.addEventListener('keydown',function(e){if(e.key==='Enter') pick(tr);});});
  var worst=D.unit_trips.reduce(function(a,r,i){return (r.metrics.extreme_hz!==null&&(a<0||r.metrics.extreme_hz<D.unit_trips[a].metrics.extreme_hz))?i:a;},-1);
  pick(q('tr.pick[data-i="'+Math.max(worst,0)+'"]',tb));
  var bad=D.unit_trips.filter(function(r){return r.metrics.status==='flag';}).length, w=D.unit_trips.filter(function(r){return r.metrics.status==='watch';}).length;
  var b=q('.nav button[data-view="units"] .badge'); if(b){b.textContent=bad||w||''; b.className='badge '+(bad?'vw':'wk');}
})();

// ---------------- CSV ----------------
function rows(){
  var out=[['record','event','event_bus','event_mw','ibr_step','ibr_share_pct','ibr_units','result','nadir_or_zenith_hz','time_to_extreme_s','rocof_hz_s','settling_hz','settled','margin_hz','ek_mws','power_step_mw','sim_status','notes']];
  function add(kind,r){var m=r.metrics;out.push([kind,r.event.kind,r.event.bus,r.event.mw,r.step,r.ibr_share_pct,(r.ibr_units||[]).join(' '),m.status,m.extreme_hz,m.t_extreme_s,m.rocof_hz_s,m.settle_hz,m.settled,m.margin_hz,r.ek_mws,r.dp_step_mw,r.status_sim,m.reasons.join(' | ')]);}
  add('main',D.main); D.unit_trips.forEach(function(r){add('unit_trip',r);});
  D.scans.forEach(function(s){s.cells.forEach(function(r){add('scan_'+s.kind,r);});});
  return out.map(function(r){return r.map(function(v){if(typeof v==='number'&&!Number.isInteger(v)) v=+v.toFixed(4); v=(v===null||v===undefined)?'':String(v);return /[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}).join(',');}).join('\n');
}
var cb=q('#btn-csv'); if(cb) cb.addEventListener('click',function(){
  var blob=new Blob(["Screening only - FreqResponse-Screen v"+D.version+". Generic screening thresholds; see the report for settings.\n"+rows()],{type:'text/csv'});
  var a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='freqresponse-screen-results.csv'; document.body.appendChild(a); a.click(); setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);});
function setTheme(t,save){
  if(t==='light'||t==='dark') document.documentElement.setAttribute('data-theme',t); else document.documentElement.removeAttribute('data-theme');
  qa('.theme button').forEach(function(b){b.setAttribute('aria-pressed',b.dataset.theme===t?'true':'false');});
  if(save){try{if(t==='auto') localStorage.removeItem('frs-theme'); else localStorage.setItem('frs-theme',t);}catch(e){}}
}
var t0='auto'; try{t0=localStorage.getItem('frs-theme')||'auto';}catch(e){}
setTheme(t0,false);
qa('.theme button').forEach(function(b){b.addEventListener('click',function(){setTheme(b.dataset.theme,true);});});
var pb=q('#btn-print'); if(pb) pb.addEventListener('click',function(){window.print();});
window.addEventListener('beforeprint',function(){focus(D.main);});
var mb=q('#btn-main'); if(mb) mb.addEventListener('click',function(){focus(D.main);});

var cur=null, rz=null;
window.addEventListener('resize',function(){clearTimeout(rz);rz=setTimeout(function(){qa('.chart').forEach(function(c){if(c._rec) chart(c,c._rec);});qa('.view.on .htrend').forEach(function(t){if(t._trend) trend(t,t._trend[0],t._trend[1],t._trend[2]);});navFade();},200);});
(function(){var nv=q('.nav'); if(nv) nv.addEventListener('scroll',navFade,{passive:true});
  function relayout(){D.scans.forEach(function(scan){var v=q('.view[data-v="'+scan.kind+'"]'); if(!v) return; heat(scan,q('.heatgrid',v),q('select',v));});}
  if(PHONE.addEventListener) PHONE.addEventListener('change',relayout); else if(PHONE.addListener) PHONE.addListener(relayout);})();
show((location.hash||'#overview').slice(1));
focus(D.main);
var mainBadge=q('.nav button[data-view="overview"] .badge'); var ms=D.main.metrics.status;
if(mainBadge&&(ms==='flag'||ms==='watch')){mainBadge.textContent='!';mainBadge.className='badge '+CLS[ms];}

// ---------------- phone menu (All ▾) ----------------
(function(){
  var btn=q('.morebtn'), menu=q('#more-menu'); if(!btn||!menu) return;
  var h=qa('.nav button').map(function(b){var bd=q('.badge',b);
    return "<button type='button' class='mi' role='menuitem' data-view='"+b.dataset.view+"'>"+esc(b.firstChild.textContent)+(bd&&bd.textContent?"<span class='"+bd.className+"'>"+esc(bd.textContent)+"</span>":"")+"</button>";}).join('');
  h+="<hr><button type='button' class='mi' role='menuitem' data-act='main'>Show main event</button>"
   +"<button type='button' class='mi' role='menuitem' data-act='print'>Print / PDF</button>"
   +"<button type='button' class='mi' role='menuitem' data-act='csv'>Download CSV</button>"
   +"<hr><div class='mtheme'><span>Theme</span><div class='theme' role='group' aria-label='Color theme'><button data-theme='auto'>Auto</button><button data-theme='light'>Light</button><button data-theme='dark'>Dark</button></div></div>";
  menu.innerHTML=h;
  function close(){menu.hidden=true;btn.setAttribute('aria-expanded','false');}
  btn.addEventListener('click',function(e){e.stopPropagation();var o=menu.hidden;menu.hidden=!o;btn.setAttribute('aria-expanded',o?'true':'false');});
  document.addEventListener('click',function(e){if(!menu.hidden&&!menu.contains(e.target)) close();});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!menu.hidden){close();btn.focus();}});
  qa('button.mi',menu).forEach(function(b){b.addEventListener('click',function(){
    if(b.dataset.view){show(b.dataset.view);window.scrollTo(0,0);}
    else if(b.dataset.act==='print'){close();window.print();return;}
    else if(b.dataset.act==='csv'){q('#btn-csv').click();}
    else if(b.dataset.act==='main'){focus(D.main);show('overview');window.scrollTo(0,0);}
    close();});});
  qa('.theme button',menu).forEach(function(b){b.addEventListener('click',function(e){e.stopPropagation();setTheme(b.dataset.theme,true);});});
  var cur=(location.hash||'#overview').slice(1); show(cur);
  var t=document.documentElement.getAttribute('data-theme')||'auto';
  qa('.theme button',menu).forEach(function(b){b.setAttribute('aria-pressed',b.dataset.theme===t?'true':'false');});
})();
qa('.view.on .chart').forEach(function(c){if(c._rec) chart(c,c._rec);});
})();
"""


def _kv(rows) -> str:
    return "<table class='kv'><tbody>" + "".join(
        f"<tr><td>{escape(str(k))}</td><td>{v}</td></tr>" for k, v in rows) + "</tbody></table>"


def _status_counts(recs):
    out = {"ok": 0, "watch": 0, "flag": 0, "not_solved": 0}
    for r in recs:
        out[r["metrics"]["status"]] += 1
    return out


GLOSSARY = [
    ("ANDES", "Open-source Python library for power system simulation, used here for the time-domain simulations"),
    ("COI", "Center of inertia: the inertia-weighted average speed of the synchronous machines, used as the system frequency"),
    ("CSV", "Comma-separated values (spreadsheet file)"),
    ("FFR", "Fast frequency response (not modeled in this version)"),
    ("GENROU", "Round-rotor synchronous machine model"),
    ("H", "Inertia constant, in seconds: stored rotating energy divided by the machine rating"),
    ("Hz, Hz/s", "Hertz; hertz per second"),
    ("IBR", "Inverter-based resource (for example solar, wind or battery storage connected through power electronics)"),
    ("IEEE", "Institute of Electrical and Electronics Engineers"),
    ("IEEEST", "IEEE power system stabilizer model"),
    ("IEEEX1", "IEEE type 1 excitation system model"),
    ("ISO", "Independent system operator"),
    ("MVA", "Megavolt-ampere (apparent power rating)"),
    ("MW, MW·s, GW·s", "Megawatt; megawatt-second and gigawatt-second (stored rotating energy)"),
    ("Nadir / zenith", "Lowest / highest frequency after the event"),
    ("NERC", "North American Electric Reliability Corporation"),
    ("PDF", "Portable Document Format"),
    ("pu", "Per unit: a value divided by its base (nominal) value"),
    ("REGCA1, REECA1, REPCA1", "WECC generic renewable energy models: generator/converter, electrical control and plant control"),
    ("RoCoF", "Rate of change of frequency"),
    ("RTO", "Regional transmission organization"),
    ("TGOV1N, TGOV1NDB", "Steam turbine-governor model; the same with a deadband"),
    ("UFLS", "Underfrequency load shedding: automatic disconnection of load in steps when frequency falls below set levels"),
    ("WECC", "Western Electricity Coordinating Council"),
]

ASSUMPTIONS = [
    "Screening only: results show where a detailed frequency study is needed. They are not a study and do not show compliance with any standard.",
    "Network and dynamic data are the IEEE 39-bus case shipped with ANDES (ieee39_full.xlsx): GENROU machines, TGOV1N governors (5 % droop, no deadband unless set), IEEEX1 exciters and IEEEST stabilizers, as published.",
    "Generator 39 represents the rest of the interconnection in the original case (H = 50 s on 1,199 MVA). In the default 'standalone' mode its inertia constant is set to the MVA-weighted average of the other units, so the case behaves as an isolated area. Its governor is unchanged.",
    "Frequency is the center-of-inertia frequency of the synchronous machines in service. Local bus frequencies differ during the first second.",
    "Loads: constant current for active power and constant impedance for reactive power during the simulation (ANDES conversion). Constant-power loads are not offered: they failed numerically in testing.",
    "Load frequency damping is zero by default (conservative for the nadir). When set, it is represented as an equal per-unit damping on the synchronous machines in service, which has the same effect on the system frequency.",
    "Units are replaced by IBRs whole, in the order printed in Settings. An IBR keeps the unit's MVA rating and dispatch and has no inertia. Generator 39 is never replaced or tripped.",
    "IBR models: ANDES REGCA1 + REECA1 + REPCA1 (WECC generic models) with the ANDES example parameters; plant voltage control from the WECC Solar PV Plant Modeling and Validation Guideline (2019) example. Not any manufacturer's model.",
    "IBR droop (when on): plant-level droop with the set deadband, closed-loop time constant about 1 s, upward response limited to the set headroom. Grid-forming control is not modeled.",
    "Fast frequency response (FFR, when on): a dedicated battery modeled as five equal power injections switched on in steps over the ramp time after the trigger delay. The trigger is the center-of-inertia frequency, found from a first run without FFR (identical up to the trigger). Under-frequency events only; output held to the end of the run; no state-of-charge or current limits; no reactive power.",
    "Generation loss of a chosen size is represented by an equal sudden load pickup at one bus. A load trip is a large load served by generator 39 before the event and disconnected at the event; its size is limited by generator 39's rating in this case.",
    "UFLS and over-frequency protection actions are not simulated: the margin shows whether the first threshold would be reached.",
    "Governor headroom is as published by default (valve limit 1.01 pu of rating on generator 39 and wide on the other units), which favors the nadir. When a governor headroom is set, each valve limit is lowered to that fraction of the unit rating above its pre-event output. With little headroom and no load damping, frequency may not stop falling.",
    "Thresholds are generic screening values chosen for this tool, user-editable, and are not the criteria of any ISO, RTO, utility or regional UFLS program.",
]


def render(results: dict) -> str:
    """The dashboard HTML for a result from `screen.screen`."""
    st = results["settings"]
    crit, mod = st["criteria"], st["model"]
    main = results["main"]
    data = json.dumps(results, separators=(",", ":")).replace("</", "<\\/")
    def doi_link(doi):
        return (f"<a href='https://doi.org/{doi}' target='_blank' rel='noopener'>"
                f"doi:{doi}</a>")
    footer_html = (f"Screening only · {TOOL} v{__version__} · Developed by Shaibu Ibrahim, "
                   f"P.E. · Cite: {doi_link(SOFTWARE_DOI)} · Data: {doi_link(DATASET_DOI)} · "
                   f"{LICENSE}")
    nav = [("overview", "Overview"), ("gen_loss", "Scan: generation loss"),
           ("load_trip", "Scan: load trip"), ("units", "Unit trips"),
           ("validation", "Validation"), ("settings", "Settings & assumptions")]
    if not results["scans"]:
        nav = [n for n in nav if n[0] not in ("gen_loss", "load_trip")]
    navh = "".join(f"<button data-view='{k}'>{escape(v)}<span class='badge'></span></button>"
                   for k, v in nav)

    steps_tbl = "".join(
        f"<tr><td class='n'>{s['step']}</td><td>{', '.join(str(b) for b in s['units']) or 'none'}</td>"
        f"<td class='n'>{s['share_pct']:.1f}%</td></tr>" for s in results["steps"])
    disp = "".join(f"<tr><td>Bus {b}</td><td class='n'>{v:,.1f}</td></tr>"
                   for b, v in results["dispatch_mw"].items())
    crit_rows = [
        ("First UFLS step (generic)", f"{crit['ufls_first_step_hz']:.2f} Hz"),
        ("Over-frequency limit (generic)", f"{crit['overfreq_limit_hz']:.2f} Hz"),
        ("Margin watch band", f"{crit['margin_watch_hz']:.2f} Hz"),
        ("RoCoF watch / flag", f"{crit['rocof_watch_hz_s']:.2f} / {crit['rocof_flag_hz_s']:.2f} Hz/s"),
        ("RoCoF measurement window", f"{crit['rocof_window_s']:.2f} s"),
        ("Nominal frequency", f"{crit['f_nominal_hz']:.0f} Hz"),
    ]
    h39 = main.get("h39_s")
    mod_rows = [
        ("Generator 39 inertia", f"{escape(mod['h39_mode'].replace('_', ' '))} (H = {h39:.2f} s on its rating)"),
        ("Load model", escape(mod["load_model"].replace("_", " ")) + " (active power); constant impedance (reactive)"),
        ("Governor deadband", f"{mod['gov_deadband_hz'] * 1000:.0f} mHz" if mod["gov_deadband_hz"] else "none (as published)"),
        ("IBR frequency support", escape(mod["ibr_support"])),
        ("IBR droop / deadband / headroom",
         f"{mod['ibr_droop_pct']:.1f} % / {mod['ibr_deadband_hz'] * 1000:.0f} mHz / {mod['ibr_headroom'] * 100:.0f} % of rating"
         + ("" if mod["ibr_support"] == "droop" else " (not used: support is none)")),
        ("Governor headroom", "as published (valve limits in the case data)" if mod.get("gov_headroom", -1) < 0
         else f"{mod['gov_headroom'] * 100:.0f} % of each unit's rating above its pre-event output"),
        ("Load frequency damping", f"{mod.get('load_damping', 0):.1f} % load per % frequency"
         + (" (none, as in version 0.1)" if not mod.get("load_damping") else "")),
        ("FFR battery", "off" if not mod.get("ffr_mw") else
         f"{mod['ffr_mw']:,.0f} MW at bus {mod['ffr_bus']}; trigger {mod['ffr_trigger_hz']:.2f} Hz; "
         f"starts {mod['ffr_delay_s']:.2f} s after the trigger, full after a further {mod['ffr_ramp_s']:.2f} s; "
         "held to the end; under-frequency events only"),
        ("IBR replacement order", ", ".join(f"bus {b}" for b in results["order"])),
        ("Simulated time / event time / step", f"{mod['t_end_s']:.0f} s / {mod['t_event_s']:.1f} s / {mod['step_s'] * 1000:.1f} ms"),
        ("Case", escape(results["case"])),
        ("Software", f"{TOOL} {escape(results['version'])}, ANDES {escape(results['andes_version'])}, Python {escape(results['python'])}"),
        ("Created", escape(results["created_utc"])),
    ]

    # validation table (main event)
    m = main["metrics"]
    val = []
    if m.get("rocof_hand_hz_s") is not None and m.get("rocof_initial_hz_s") is not None:
        hand, sim = m["rocof_hand_hz_s"], m["rocof_initial_hz_s"]
        val.append(("Initial RoCoF: swing equation ΔP·f0 / (2·Ek)",
                    f"{hand:+.3f} Hz/s (ΔP = {main['dp_step_mw']:,.0f} MW, Ek = {main['ek_mws']:,.0f} MW·s)",
                    f"{sim:+.3f} Hz/s (slope over the first 50 ms)",
                    f"{abs(sim - hand) / abs(hand) * 100:.1f} %"))
    s = main.get("sfr")
    if s:
        dev_a = abs(m["extreme_hz"] - crit["f_nominal_hz"])
        dev_s = abs(s["extreme_hz"] - crit["f_nominal_hz"])
        val.append(("Nadir / zenith: low-order model (constant step, no voltage effects)",
                    f"{s['extreme_hz']:.3f} Hz at {s['t_extreme_s']:.2f} s", f"{m['extreme_hz']:.3f} Hz at {m['t_extreme_s']:.2f} s",
                    f"deviation {dev_a:.3f} vs {dev_s:.3f} Hz"))
        val.append(("Settling frequency: low-order model", f"{s['end_hz']:.3f} Hz", f"{m['settle_hz']:.3f} Hz",
                    f"{abs(s['end_hz'] - m['settle_hz']) * 1000:.0f} mHz"))
        val.append(("Inertia online (sum of H·S)", f"{s['ek_mws']:,.0f} MW·s (from case tables)",
                    f"{main['ek_mws']:,.0f} MW·s (from ANDES)", "—"))
    valh = "".join(f"<tr><td>{escape(a)}</td><td class='n'>{escape(b)}</td><td class='n'>{escape(c)}</td>"
                   f"<td class='n'>{escape(d)}</td></tr>" for a, b, c, d in val)

    all_recs = [main] + results["unit_trips"] + [c for sc in results["scans"] for c in sc["cells"]]
    cnt = _status_counts(all_recs)
    not_solved = [r for r in all_recs if r["metrics"]["status"] == "not_solved"]
    skipped = ("".join(f"<li>{escape(r['event']['label'])}, {r['step']} unit(s) replaced "
                       f"({r['ibr_share_pct']:.1f}% IBR): simulation {escape(r['status_sim'].replace('_', ' '))}</li>"
                       for r in not_solved) or "<li>None</li>")

    def scan_view(kind, title, what):
        sc = next((x for x in results["scans"] if x["kind"] == kind), None)
        if sc is None:
            return ""
        return f"""<section class='view' data-v='{kind}'>
<div class='panel'><h2>{title}</h2>
<p class='note' style='margin-top:0'>{what} <span class='wide'>Columns: share of generation from IBRs (units replaced in the order in Settings). Rows: event size.</span><span class='narrow'>Rows: share of generation from IBRs (0% = no unit replaced, then one more unit per row, in the order in Settings). Columns: event size.</span> Each cell is one ANDES simulation; select a cell to see its frequency trace. Symbols: ✓ OK, ! watch, ✕ flag, – not solved (hatched); “sync” means a machine lost synchronism.</p>
<div class='htools'><label>Show <select aria-label='Value shown in the cells'>
<option value='margin'>Margin (Hz)</option><option value='extreme'>{'Nadir' if kind == 'gen_loss' else 'Zenith'} (Hz)</option>
<option value='rocof'>RoCoF (Hz/s)</option><option value='settle'>Settling (Hz)</option><option value='status'>Overall result</option></select></label></div>
<div class='heatwrap'><div class='heatgrid'></div></div>
<details class='howto'><summary>How to read this map</summary><ul class='reasons'>
<li class='wide'>Read a row from left to right: the same event as more synchronous units are replaced by IBRs. Inertia and governor response fall, so margins usually shrink and RoCoF grows.</li>
<li class='wide'>Read a column from bottom to top: larger events at the same IBR share.</li>
<li class='narrow'>Read a column from top to bottom: the same event as more synchronous units are replaced by IBRs. Inertia and governor response fall, so margins usually shrink and RoCoF grows.</li>
<li class='narrow'>Read a row from left to right: larger events at the same IBR share. On a phone, values are rounded to 2 decimals; select a cell for the full value.</li>
<li>Green ✓ means within all screening thresholds; amber ! means close (watch); red ✕ means a threshold was crossed (flag). Hatched – means the simulation did not solve.</li>
<li>“sync·34” means the generator at bus 34 lost synchronism: the frequency value is not meaningful and a stability study is needed.</li>
<li>Thresholds are generic screening values (Settings &amp; assumptions), not any ISO, RTO, utility or regional UFLS criteria.</li></ul></details></div>
<div class='panel'><h2 class='trend-title'>Trend with IBR share</h2><div class='htrend'></div></div>
<div class='grid2'><div class='panel'><h2>Frequency trace</h2><div class='chart hchart'></div></div>
<div class='panel hdet'></div></div></section>"""

    banner = ""
    if mod["h39_mode"] == "as_published":
        banner = ("<div class='banner'>Generator 39 keeps its published inertia (H = 50 s), so the area "
                  "behaves as part of a much larger system and frequency changes are small.</div>")

    return f"""<!DOCTYPE html>
<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>{TOOL} · {escape(main['event']['label'])}</title>
<script>try{{var t=localStorage.getItem('frs-theme');if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t);}}catch(e){{}}</script>
<style>{CSS}</style></head>
<body>
<div class='app'>
<aside class='side'><div class='brand'>{TOOL}<small>{TAGLINE}</small></div>
<div class='navrow'><nav class='nav' aria-label='Views'>{navh}</nav><div class='more'><button type='button' class='morebtn' aria-haspopup='true' aria-expanded='false' aria-controls='more-menu'>All {len(nav)} ▾</button><div class='menu' id='more-menu' role='menu' hidden></div></div></div>
<div class='sfoot'>Screening only.<br>v{__version__} · {LICENSE}</div></aside>
<div class='main'>
<div class='dtop'><div class='dhead'><div><h1>Frequency response screening · IEEE 39-bus</h1>
<div class='sub'>Main event: {escape(main['event']['label'])} · {results['main_step']} unit(s) replaced by inverter-based resources (IBRs) · IBR frequency support: {escape(mod['ibr_support'])} · {escape(results['created_utc'])}</div></div>
<div class='hbtns'><div class='theme' role='group' aria-label='Color theme'><button data-theme='auto' title='Follow the device setting'>Auto</button><button data-theme='light'>Light</button><button data-theme='dark'>Dark</button></div>
<div class='dbtns'><button class='dbtn' id='btn-main'>Show main event</button><button class='dbtn' id='btn-csv' title='Download all results as comma-separated values'>Download CSV</button><button class='dbtn pri' id='btn-print'>Print / PDF</button></div></div></div></div>
{banner}
<div class='kpis' id='kpis' aria-live='polite'></div>
<div class='views'>
<section class='view' data-v='overview'>
<div class='grid2'><div class='panel'><h2 id='ov-title'>Main event</h2><div class='chart' id='ov-chart'></div></div>
<div class='panel'><h2>Network map</h2>{render_svg()}
<div class='lgd'><span><i class='sq'></i>Synchronous unit</span><span><i class='ib'></i>Unit replaced by an IBR</span><span><i class='ci'></i>Bus</span><span>Dashed line: transformer</span></div>
<p class='note' id='map-note'></p></div></div>
<div class='panel' id='ov-detail'></div>
<div class='panel'><h2>Results in this report</h2><p style='margin:0'>{cnt['ok']} OK · {cnt['watch']} watch · {cnt['flag']} flag · {cnt['not_solved']} not solved, out of {len(all_recs)} simulations (main event, every unit trip, and the two scans). Select a heat-map cell or a unit trip to see it here; <b>Show main event</b> returns.</p>
<div class='disc'>Screening only. Thresholds are generic values chosen for this tool, not the criteria of any independent system operator (ISO), regional transmission organization (RTO), utility, or regional underfrequency load shedding (UFLS) program. A flag or watch result means a detailed frequency study is warranted.</div></div>
</section>
{scan_view('gen_loss', 'Scan: generation loss (under-frequency)', f"A sudden loss of generation, represented as an equal load pickup at bus {next((x['bus'] for x in results['scans'] if x['kind'] == 'gen_loss'), '')}.")}
{scan_view('load_trip', 'Scan: load trip (over-frequency)', f"A large load (for example a data center) at bus {next((x['bus'] for x in results['scans'] if x['kind'] == 'load_trip'), '')} disconnects.")}
<section class='view' data-v='units'>
<div class='panel'><h2>Unit trips</h2><p class='note' style='margin-top:0'>Each unit tripped on its own, with {results['main_step']} unit(s) replaced by IBRs. An IBR unit trip removes the IBR. Select a row for its trace.</p>
<div class='tablewrap'><table><thead><tr><th>Unit</th><th class='n'>MW</th><th class='n'>Nadir (Hz)</th><th class='n'>RoCoF (Hz/s)</th><th class='n'>Settling (Hz)</th><th class='n'>Margin (Hz)</th><th>Result</th></tr></thead><tbody id='ut-body'></tbody></table></div></div>
<div class='grid2'><div class='panel'><h2>Frequency trace</h2><div class='chart' id='ut-chart'></div></div><div class='panel' id='ut-detail'></div></div>
</section>
<section class='view' data-v='validation'>
<div class='panel'><h2>Validation of the main event</h2>
<p class='note' style='margin-top:0'>Independent checks of the ANDES result. The low-order model is built from the case tables (one rotating mass, every governor, IBR droop) and uses only the power step from ANDES. It holds that step constant and has no voltage effects, so it usually shows a deeper nadir; the settling frequency should agree closely.</p>
<div class='tablewrap'><table><thead><tr><th>Check</th><th class='n'>Hand / low-order</th><th class='n'>ANDES</th><th class='n'>Difference</th></tr></thead><tbody>{valh}</tbody></table></div>
<p class='note'>The dashed line on the main event chart is the low-order model.</p></div>
</section>
<section class='view' data-v='settings'>
<div class='grid2'><div class='panel'><h2>Screening criteria</h2>{_kv(crit_rows)}<p class='note'>Generic screening values chosen for this tool, user-editable. Not the criteria of any ISO, RTO, utility or regional UFLS program.</p></div>
<div class='panel'><h2>Model settings</h2>{_kv(mod_rows)}</div></div>
<div class='grid2'><div class='panel'><h2>IBR share by step</h2><div class='tablewrap'><table><thead><tr><th class='n'>Step</th><th>Units replaced (bus)</th><th class='n'>IBR share</th></tr></thead><tbody>{steps_tbl}</tbody></table></div>
<p class='note'>Share = dispatch of the replaced units / total pre-event generation.</p></div>
<div class='panel'><h2>Pre-event dispatch (MW)</h2><div class='tablewrap'><table><tbody>{disp}</tbody></table></div></div></div>
<div class='panel'><h2>Abbreviations and terms</h2><div class='tablewrap'><table class='gloss'><tbody>{''.join(f'<tr><td>{escape(a)}</td><td>{escape(b)}</td></tr>' for a, b in GLOSSARY)}</tbody></table></div></div>
<div class='panel'><h2>Assumptions and limitations</h2><ul class='reasons'>{''.join(f'<li>{escape(a)}</li>' for a in ASSUMPTIONS)}</ul>
<h3>Simulations not solved</h3><ul class='reasons'>{skipped}</ul></div>
</section>
</div>
<div class='dfoot'>{footer_html}</div>
</div></div>
<script type='application/json' id='frs-data'>{data}</script>
<script>{SCRIPT}</script>
</body></html>"""
