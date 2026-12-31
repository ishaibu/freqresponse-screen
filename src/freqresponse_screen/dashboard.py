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
from .case import max_load_trip_mw, read_case
from .metrics import LOW_V_PU, V_RISE_PU
from .netmap import render_svg
from .settings import Settings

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
.kfor{margin:0;padding:12px 22px 0;font-size:13px;color:var(--muted)}.kfor b{color:var(--fg);font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:10px;padding:8px 22px 0}
.card{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:10px 14px;animation:rise .5s ease both}
.card:nth-child(2){animation-delay:.06s}.card:nth-child(3){animation-delay:.12s}.card:nth-child(4){animation-delay:.18s}.card:nth-child(5){animation-delay:.24s}
.card .k{font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.card .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}
.card .s{font-size:12px;color:var(--muted)}
.v.vw,.t.vw{color:var(--vw)}.v.wk,.t.wk{color:var(--wk)}.v.ok,.t.ok{color:var(--ok)}
.views{padding:14px 22px 26px;flex:1}
.view{display:none}.view.on{display:block}
.panel{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}
.panel+.panel,.grid2+.panel,.panel+.grid2,.grid2+.grid2{margin-top:14px}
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
.phead{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}.phead h2{margin:0}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:7px;overflow:hidden}
.seg button{font:inherit;font-size:12.5px;background:var(--bg);color:var(--fg);border:0;padding:5px 10px;cursor:pointer}
.seg button+button{border-left:1px solid var(--line)}.seg button[aria-pressed=true]{background:var(--accent);color:#fff}
.netmap g.bus{cursor:pointer;outline:none}.netmap .hit{fill:transparent}
.netmap g.bus:hover .num,.netmap g.bus:focus-visible .num{fill:var(--fg);font-weight:700}
.netmap g.bus:focus-visible .hit{stroke:var(--mark);stroke-width:2}
.netmap g.picked .hit{stroke:var(--accent);stroke-width:2.5;stroke-dasharray:4 3}
.netmap .sym{font-size:17px;font-weight:700;paint-order:stroke;stroke:var(--card);stroke-width:3px}
.netmap.trips .sym.ok{fill:var(--ok)}.netmap.trips .sym.wk{fill:var(--wk)}.netmap.trips .sym.vw{fill:var(--vw)}.netmap.trips .sym.na{fill:var(--muted)}
.netmap.trips g.unit .node.gen{stroke-width:3}.netmap.trips g.unit.ok .node.gen{stroke:var(--ok)}.netmap.trips g.unit.wk .node.gen{stroke:var(--wk)}.netmap.trips g.unit.vw .node.gen{stroke:var(--vw)}
.netmap.trips g.ev .halo{opacity:0;animation:none}
.netmap .batt rect{fill:var(--bg);stroke:var(--accent);stroke-width:2}.netmap .batt .bt{fill:var(--accent)}
.netmap .batt text{font-size:13px;font-weight:700;fill:var(--accent);paint-order:stroke;stroke:var(--card);stroke-width:3px}
.lgd i.bat{width:14px;height:9px;border:2px solid var(--accent);border-radius:2px;background:none}
.mapinfo{margin:6px 0 0;font-size:13px;min-height:2.6em;padding:6px 10px;border-left:3px solid var(--accent);background:var(--card);border-radius:4px}
.play{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:2px 0 4px}
.play button{font:inherit;font-size:12.5px;border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:6px;padding:4px 10px;cursor:pointer}
.play button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.play .ro{flex:1 1 100%;font-size:12.5px;color:var(--muted);font-variant-numeric:tabular-nums}
.chart .pdot{fill:var(--accent);stroke:var(--bg);stroke-width:2}.chart .pcur{stroke:var(--accent);stroke-width:1;stroke-dasharray:3 3}
.htrend .fl.draw{stroke-dasharray:3000;stroke-dashoffset:3000;animation:draw 1.1s ease .1s forwards}
svg.hvr{touch-action:pan-y;cursor:crosshair;outline:none}svg.hvr:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.hv{pointer-events:none}.hv .hl{stroke:var(--fg);stroke-width:1;stroke-dasharray:3 3;opacity:.55}.hv .htg{fill:var(--fg)}.hv text.htx{fill:var(--bg)!important;font-size:11.5px;font-weight:600}
.hv .hbx{fill:var(--bg);stroke:var(--line);stroke-width:1.2;opacity:.96}.hv text{fill:var(--fg)!important;font-size:12px;font-variant-numeric:tabular-nums}.hv text.hh{font-weight:600}.hv text.hb{font-weight:600}
.vchart .pdot{stroke:var(--bg);stroke-width:2}.vchart .pcur{stroke:var(--accent);stroke-width:1;stroke-dasharray:3 3}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.note.warn{color:var(--wk)}
.netmap.volts .sym{font-size:13px}.netmap.volts .sym.ok{fill:var(--muted);font-weight:600}.netmap.volts .sym.wk{fill:var(--wk)}.netmap.volts .sym.vw{fill:var(--vw)}
.netmap.volts g.wk .node{stroke:var(--wk);stroke-width:3}.netmap.volts g.vw .node{stroke:var(--vw);stroke-width:3}
.vchart{margin-top:12px}.vchart h3{margin:0 0 4px}.vchart svg{width:100%;height:auto;display:block}
.vchart text,.cchart text{fill:var(--muted);font-size:12px}.vchart .grid,.cchart .grid{stroke:var(--line);stroke-dasharray:2 3}
.vchart .vx{fill:none;stroke:var(--accent);stroke-width:2.2;stroke-linejoin:round}.vchart .vn{fill:none;stroke:var(--fg);stroke-width:1.5;stroke-dasharray:2 3;opacity:.75}
.lgd i.vn{border-top:2px dotted var(--fg);opacity:.75}
.cchart>svg{width:100%;height:auto;display:block}.cchart polyline{fill:none;stroke-width:2.4;stroke-linejoin:round}
:root{--c1:#667085;--c2:#0a9396;--c3:#1849a9;--c4:#7a3e9d}
:root[data-theme=dark]{--c1:#98a2b3;--c2:#2ec4c7;--c3:#84adff;--c4:#d6a5f0}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--c1:#98a2b3;--c2:#2ec4c7;--c3:#84adff;--c4:#d6a5f0}}
#cmp-body td:first-child{min-width:150px}#cmp-body td:nth-child(7),#cmp-body td:nth-child(8),#cmp-body td:nth-child(9){min-width:92px}.cswatch{display:inline-block;width:30px;height:8px;vertical-align:middle;margin-right:6px}
.tp{transform-box:fill-box;transform-origin:center;animation:pop .45s ease both}
.cform{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px 14px;margin:8px 0}
.cform label{display:flex;flex-direction:column;font-size:12px;color:var(--muted);gap:3px}
.cform input,.cform select{font:inherit;font-size:13px;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:5px 7px;min-width:0}
.cform input:disabled{opacity:.45}.cform .ck{flex-direction:row;align-items:center;gap:6px;color:var(--fg)}
.cform fieldset{grid-column:1/-1;border:1px solid var(--line);border-radius:8px;padding:8px 10px;display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px 14px;margin:0}
.cform legend{font-size:12.5px;font-weight:600;color:var(--fg);padding:0 4px}
.cout{display:flex;gap:8px;align-items:flex-start}.cout pre{flex:1;margin:0;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:8px 10px;white-space:pre-wrap;word-break:break-word;font-size:12.5px;min-width:0}
@keyframes fade{from{opacity:0}}
@keyframes rise{from{opacity:0;transform:translateY(8px)}}
@keyframes pop{0%{transform:scale(0)}70%{transform:scale(1.3)}100%{transform:scale(1)}}
@keyframes pulse{0%{transform:scale(1);opacity:.75}100%{transform:scale(2.4);opacity:0}}
@keyframes draw{to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.chart .draw,.htrend .fl.draw{stroke-dasharray:none;stroke-dashoffset:0}}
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
.cout{flex-direction:column}.cout .dbtn{align-self:flex-end}.seg button{padding:5px 8px}
.wide{display:none}.narrow{display:inline}li.narrow{display:list-item}
.panel{padding:12px}
.heatwrap{overflow-x:auto}
.heat.tr{font-size:11.5px}.heat.tr .cell{font-size:11.5px}.heat.tr .hd{font-size:10.5px}
}
@media (max-width:380px){.dhead,.kpis,.views{padding-left:10px;padding-right:10px}.panel{padding:10px}th,td{padding:6px 6px}table{font-size:13px}.dgrid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media print{
:root,:root[data-theme=dark],:root:not([data-theme=light]){--bg:#fff;--fg:#1d2939;--muted:#667085;--line:#e4e7ec;--card:#f8f9fb;--page:#fff;
--vwbg:#fef3f2;--wkbg:#fffaeb;--okbg:#ecfdf3;--nabg:#f2f4f7;--c1:#667085;--c2:#0a9396;--c3:#1849a9;--c4:#7a3e9d;color-scheme:light}
body{background:#fff;font-size:12px}
.tablewrap,.heatwrap{overflow:visible!important}td.n,th.n{white-space:normal}table{font-size:11px}
.heat{min-width:0!important;font-size:10.5px}.howto{display:none}.cell{font-size:10.5px;padding:5px 1px}
.netmap{max-width:430px;margin:0 auto}.chart svg{max-height:290px}.vchart svg{max-height:180px}.cchart>svg{max-height:330px}.app{display:block}.side,.dbtns,.theme,.more,.htools select{display:none!important}
.dtop{position:static}.view{display:block!important;break-before:page}.view:first-child{break-before:auto}
.panel{border:0;padding:0}.grid2{display:block}.card,tr,.cell,.netmap,.chart{break-inside:avoid}h2{break-after:avoid}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
*,*::before,*::after{animation:none!important;transition:none!important}.chart .draw,.htrend .fl.draw{stroke-dasharray:none;stroke-dashoffset:0}
.netmap g.ev .halo{opacity:1}
.play,.hv,.hhint,#map-mode,#cmdb,.mapinfo{display:none!important}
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
var EX=JSON.parse(q('#frs-extra').textContent), UNITS=EX.units, DEF=EX.defaults;
var RM=window.matchMedia?window.matchMedia('(prefers-reduced-motion: reduce)').matches:false;
var MAPMODE='event', PICKED=null;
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
  if(v==='compare') compareView();
  syncCards();
}
qa('.nav button').forEach(function(b){b.addEventListener('click',function(){show(b.dataset.view);window.scrollTo(0,0);});});

// ---------------- read values off the curves ----------------
// One time line per event for both charts: the stored samples plus the exact nadir or
// zenith and the exact voltage peak, so those points are drawn and read at their own values.
function lerp(ts,ys,t){if(t<=ts[0]) return ys[0]; if(t>=ts[ts.length-1]) return ys[ys.length-1];
  var lo=0,hi=ts.length-1; while(hi-lo>1){var mid=(lo+hi)>>1; if(ts[mid]<=t) lo=mid; else hi=mid;}
  return ys[lo]+(ys[hi]-ys[lo])*(t-ts[lo])/(ts[hi]-ts[lo]);}
function runAt(r,i){if(!r) return null; var b=null; for(var k=0;k<r.length&&r[k][0]<=i;k++) b=r[k][1]; return b;}
function tline(rec){
  if(rec._tl) return rec._tl;
  var tr=rec.trace, m=rec.metrics, P=[], hasV=!!tr.vx&&m.v_peak_pu!==undefined&&m.v_peak_pu!==null;
  tr.t.forEach(function(t,i){P.push({t:t,f:tr.f[i],vx:hasV?tr.vx[i]:null,v:tr.v?tr.v[i]:null,xb:runAt(tr.vxb,i),nb:runAt(tr.vb,i)});});
  function add(t,set){if(t===null||t===undefined||t<tr.t[0]||t>tr.t[tr.t.length-1]) return;
    var i=0; while(i<P.length&&P[i].t<t-1e-6) i++;
    var p=P[i]; if(!p||Math.abs(p.t-t)>1e-6){p={t:t,f:lerp(tr.t,tr.f,t),vx:hasV?lerp(tr.t,tr.vx,t):null,v:tr.v?lerp(tr.t,tr.v,t):null,xb:P[Math.max(0,i-1)].xb,nb:P[Math.max(0,i-1)].nb}; P.splice(i,0,p);}
    set(p);}
  if(m.extreme_hz!==null) add(m.t_extreme_s,function(p){p.f=m.extreme_hz;p.fm=1;});
  if(hasV) add(m.t_v_peak_s,function(p){p.vx=m.v_peak_pu;p.xb=m.v_peak_bus;p.vm=1;});
  return (rec._tl=P);
}
function busTxt(b){return b===null||b===undefined?'':' (bus '+b+')';}
var LIVE=null, HVS=[];
// Pointer, touch and keyboard readout for one chart. H: W,H,L,R,T,B (drawing size and margins),
// x: x value of each point, X: x scale, xt: x value as text, tag: short x value for the axis,
// S: series [{n:name, c:color, y(i): value or null, Y: scale, t(i): value as text, a(v): axis text}],
// mark(i): name of a marked point or '', peers(): other charts that follow the same x value.
function hover(svg,H){
  var NS='http://www.w3.org/2000/svg', g=null, cur=-1, PX=null;
  function mk(tag,at,txt,par){var e=document.createElementNS(NS,tag); for(var k in at) e.setAttribute(k,at[k]); if(txt!==undefined) e.textContent=txt; (par||g).appendChild(e); return e;}
  function near(x){var b=0; for(var i=1;i<H.x.length;i++) if(Math.abs(H.x[i]-x)<Math.abs(H.x[b]-x)) b=i; return b;}
  function clear(){if(g){g.remove();g=null;} cur=-1;}
  function draw(i,py){
    if(svg._busy) return; clear(); cur=i;
    g=document.createElementNS(NS,'g'); g.setAttribute('class','hv'); svg.appendChild(g);
    var x=H.X(H.x[i]), bot=H.H-H.B, rows=[], pick=null, best=1e9;
    H.S.forEach(function(s){var v=s.y(i); if(v===null||v===undefined||isNaN(v)) return; var y=s.Y(v); rows.push({s:s,v:v,y:y});
      var d=py===undefined||py===null?rows.length:Math.abs(y-py); if(d<best){best=d;pick=rows[rows.length-1];}});
    mk('line',{class:'hl',x1:x,x2:x,y1:H.T,y2:bot});
    if(pick) mk('line',{class:'hl',x1:H.L,x2:x,y1:pick.y,y2:pick.y});
    rows.forEach(function(r){mk('circle',{cx:x,cy:r.y,r:r===pick?5:4,style:'fill:'+r.s.c+';stroke:var(--bg);stroke-width:2'});});
    function tag(txt,cx,cy,end){var t=mk('text',{class:'htx',x:cx,y:cy+4,'text-anchor':end?'end':'middle'},txt), b=t.getBBox();
      var dx=Math.max(1-(b.x-4),Math.min(0,H.W-1-(b.x+b.width+4))); if(b.x-4>=1&&b.x+b.width+4<=H.W-1) dx=0;
      if(dx) t.setAttribute('x',cx+dx);
      g.insertBefore(mk('rect',{class:'htg',x:b.x-4+dx,y:b.y-1,width:b.width+8,height:b.height+2,rx:3}),t);}
    tag(H.tag(H.x[i]),x,bot+13);
    if(pick) tag(pick.s.a(pick.v),H.L-5,pick.y,true);
    // value box, on the side with more room and away from the points
    var mt=H.mark?H.mark(i):'', head=H.xt(H.x[i])+(mt?' · '+mt:''), bx=mk('g',{}), w=mk('text',{class:'hh',x:0,y:0},head,bx).getBBox().width, h=18;
    rows.forEach(function(r){h+=16; mk('circle',{cx:4,cy:h-22,r:4,style:'fill:'+r.s.c},undefined,bx);
      w=Math.max(w,13+mk('text',{class:r===pick?'hb':'',x:13,y:h-18},r.s.n+': '+r.s.t(i),bx).getBBox().width);});
    var bw=w+16, bhh=h+4, bxX=0, bt=0, bs=1e9, lefts=[];
    if(x+14+bw<=H.W-2) lefts.push(x+14); if(x-14-bw>=H.L+2) lefts.push(x-14-bw);
    if(!lefts.length) lefts=(x-14-bw>=2?[x-14-bw]:[]).concat([Math.max(2,H.W-bw-2),Math.min(H.L+4,Math.max(2,H.W-bw-2))]);
    if(!PX){PX=[]; H.S.forEach(function(s){H.x.forEach(function(xv,k){var v=s.y(k); if(v!==null&&v!==undefined&&!isNaN(v)) PX.push([H.X(xv),s.Y(v)]);});});}
    lefts.forEach(function(lx,li){for(var k=0;k<=12;k++){var ty=H.T+2+(bot-H.T-bhh-4)*k/12, sc=li*2+k*0.1;
      PX.forEach(function(p){if(p[0]>=lx-3&&p[0]<=lx+bw+3&&p[1]>=ty-3&&p[1]<=ty+bhh+3) sc+=1;});
      rows.forEach(function(r){if(x>=lx-6&&x<=lx+bw+6&&r.y>=ty-6&&r.y<=ty+bhh+6) sc+=500;});
      if(sc<bs){bs=sc;bxX=lx;bt=ty;}}});
    bx.setAttribute('transform','translate('+(bxX+8).toFixed(1)+','+(bt+15).toFixed(1)+')');
    var bg=mk('rect',{class:'hbx',x:-8,y:-15,width:w+16,height:h+4,rx:6},undefined,bx); bx.insertBefore(bg,bx.firstChild);
    return head+'. '+rows.map(function(r){return r.s.n+' '+r.s.t(i);}).join(', ');
  }
  function go(i,py,say){var txt=draw(i,py); (H.peers?H.peers():[]).forEach(function(p){if(p&&p._hv) p._hv.at(H.x[i]);});
    if(say&&LIVE) LIVE.textContent=txt||'';}
  function all(){clear(); (H.peers?H.peers():[]).forEach(function(p){if(p&&p._hv) p._hv.clear();});}
  function pt(e){var r=svg.getBoundingClientRect(); if(!r.width) return; var k=H.W/r.width, x=(e.clientX-r.left)*k, y=(e.clientY-r.top)*k;
    if(y<0||y>H.H){all();return;}
    var xv=H.x[0]+(x-H.X(H.x[0]))/((H.X(H.x[H.x.length-1])-H.X(H.x[0]))||1)*(H.x[H.x.length-1]-H.x[0]), i=near(xv);
    if(H.mark) for(var j=0;j<H.x.length;j++) if(H.mark(j)&&Math.abs(H.X(H.x[j])-x)<=5) i=j; // easy to land on marked points
    go(i,y,false);}
  svg._hv={at:function(x){if(!svg._busy) draw(near(x),null);},clear:clear,all:all};
  svg.classList.add('hvr'); svg.setAttribute('tabindex','0');
  svg.setAttribute('aria-label',svg.getAttribute('aria-label')+'. Use the left and right arrow keys to read values.');
  svg.addEventListener('pointerdown',function(e){hideOthers(svg);pt(e);});
  svg.addEventListener('pointermove',pt);
  svg.addEventListener('pointerleave',function(e){if(e.pointerType!=='touch') all();});
  svg.addEventListener('blur',all);
  svg.addEventListener('keydown',function(e){var n=H.x.length, i=cur<0?0:cur, st=e.shiftKey?10:1;
    if(e.key==='ArrowRight') i=cur<0?0:Math.min(n-1,i+st); else if(e.key==='ArrowLeft') i=cur<0?n-1:Math.max(0,i-st);
    else if(e.key==='Home') i=0; else if(e.key==='End') i=n-1; else if(e.key==='Escape'){all();return;} else return;
    e.preventDefault(); go(i,null,true);});
  HVS=HVS.filter(function(s){return document.contains(s);}); HVS.push(svg);
}
(function(){LIVE=document.createElement('div');LIVE.className='sr';LIVE.setAttribute('aria-live','polite');document.body.appendChild(LIVE);})();
function hideOthers(svg){HVS.forEach(function(s){if(s!==svg&&s._hv) s._hv.clear();});}
document.addEventListener('pointerdown',function(e){if(!(e.target.closest&&e.target.closest('svg.hvr'))) hideOthers(null);});
function secs(t){return fx(t,2)+' s';}

// ---------------- chart ----------------
// Drawing width: the real width on screen, so text keeps its size on wide monitors, with the
// height in proportion; a fixed upper limit in print, where a page is narrower than a monitor.
var PRT=false;
function dw(el,lo,base){return Math.round(Math.max(lo,Math.min(PRT?base:2600,(el&&el.clientWidth)||(base<800?420:760))));}
function dh(W,base,h){return W>base?Math.round(h*W/base):h;}
function chart(el,rec,opts){
  opts=opts||{}; el._rec=rec;
  var tr=rec.trace; if(!tr){el.innerHTML="<p class='note'>No trace: the simulation did not solve.</p>";return;}
  var W=dw(el,340,900),H=W<520?250:dh(W,900,300),L=52,R=14,T=14,B=38, under=rec.event.under, m=rec.metrics;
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
  for(var tt=0; tt<=t1; tt+=(W<520?5:(t1>12?2:1))){s+="<text x='"+X(tt).toFixed(1)+"' y='"+(H-20)+"' text-anchor='middle'>"+tt+"</text>";}
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-3)+"' text-anchor='middle'>Time after the event (s)</text>";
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
  var TL=tline(rec), p=TL.map(function(o){return X(o.t).toFixed(1)+','+Y(o.f).toFixed(1);}).join(' ');
  s+="<polyline class='fl draw' points='"+p+"'/>";
  var el2="";
  if(m.extreme_hz!==null){var cls=CLS[m.margin_status]||'ok';
    s+="<circle class='ext' cx='"+ex.toFixed(1)+"' cy='"+ey.toFixed(1)+"' r='5' style='stroke:var(--"+cls+")'/>";
    if(ep) s+="<text x='"+ep[0].toFixed(1)+"' y='"+ep[1].toFixed(1)+"' text-anchor='"+ep[2]+"' style='fill:var(--fg);font-weight:600'>"+et+"</text>";
    else el2="<span><i class='ci' style='background:var(--"+cls+")'></i>"+et+"</span>";}
  if(el._stop) el._stop();
  el.innerHTML="<div class='play'><button type='button' class='pb' aria-label='Play the event: draw the frequency and voltage over time'>▶ Play event</button><span class='ro' aria-live='off'>"+HINT+"</span></div>"
    +s+"</svg><div class='lgd'><span><i></i>ANDES simulation (center-of-inertia frequency)</span>"+(rec.sfr?"<span><i class='d'></i>Low-order model check</span>":"")+"<span><i class='r'></i>"+lg+"</span>"+el2+"</div>";
  var vc=el.parentNode?q('.vchart',el.parentNode):null, VS=vc?vchart(vc,rec):null, svg=q('svg',el), en=under?'nadir':'zenith';
  player(el,rec,X,Y,t0,t1,T,H-B,VS);
  hover(svg,{W:W,H:H,L:L,R:R,T:T,B:B,x:TL.map(function(o){return o.t;}),X:X,xt:secsAfter,tag:secs,
    S:[{n:'Frequency',c:'var(--accent)',Y:Y,y:function(i){return TL[i].f;},t:function(i){return fx(TL[i].f,3)+' Hz';},a:function(v){return fx(v,3);}}]
      .concat(rec.sfr?[{n:'Low-order check',c:'var(--muted)',Y:Y,y:function(i){var t=TL[i].t, a=rec.sfr.t; return t<0?F0:(t>a[a.length-1]+1e-6?null:lerp(a,rec.sfr.f,t));},t:function(i){return fx(this.y(i),3)+' Hz';},a:function(v){return fx(v,3);}}]:[]),
    mark:function(i){return TL[i].fm?en:'';},peers:function(){return VS?[VS.svg]:[];}});
  if(VS) hover(VS.svg,{W:VS.W,H:VS.H,L:VS.L,R:VS.R,T:VS.T,B:VS.B,x:TL.map(function(o){return o.t;}),X:VS.X,xt:secsAfter,tag:secs,
    S:[{n:'Highest',c:'var(--accent)',Y:VS.Y,y:function(i){return TL[i].vx;},t:function(i){return fx(TL[i].vx,3)+' pu'+busTxt(TL[i].xb);},a:function(v){return fx(v,3);}},
       {n:'Lowest',c:'var(--muted)',Y:VS.Y,y:function(i){return TL[i].v;},t:function(i){return fx(TL[i].v,3)+' pu'+busTxt(TL[i].nb);},a:function(v){return fx(v,3);}}],
    mark:function(i){return TL[i].vm?'highest voltage':'';},peers:function(){return [svg];}});
}
var HINT='Point at a curve, or touch and drag, to read its values.';
function secsAfter(t){return t<0?fx(-t,2)+' s before the event':fx(t,2)+' s after the event';}
// Highest and lowest network-bus voltage over time, with the peak watch and flag levels.
function vchart(el,rec){
  var tr=rec.trace, m=rec.metrics; if(!tr||!tr.vx||m.v_peak_pu===undefined||m.v_peak_pu===null){el.innerHTML='';return null;}
  var W=dw(el,340,900),H=W<520?190:dh(W,900,200),L=52,R=14,T=12,B=38;
  var t0=tr.t[0], t1=tr.t[tr.t.length-1], lv=[[C.v_peak_watch_pu,'wk','Peak watch'],[C.v_peak_flag_pu,'vw','Peak flag']].filter(function(x){return x[0]!==undefined;});
  var TL=tline(rec), lo=Math.min.apply(null,tr.v.concat(tr.vx)), hi=Math.max.apply(null,tr.vx.concat([m.v_peak_pu],lv.length?[lv[0][0]]:[]));
  if(lv.length>1&&hi>=lv[1][0]-0.03) hi=Math.max(hi,lv[1][0]);
  var pad=(hi-lo)*0.1||0.02; lo-=pad; hi+=pad;
  var X=function(t){return L+(t-t0)/(t1-t0)*(W-L-R);}, Y=function(v){return T+(hi-v)/(hi-lo)*(H-T-B);};
  var s="<svg viewBox='0 0 "+W+" "+H+"' role='img' aria-label='Highest and lowest bus voltage after the event'>", st=niceStep((hi-lo)/4);
  for(var g=Math.ceil(lo/st)*st; g<=hi; g+=st) s+="<line class='grid' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(g).toFixed(1)+"' y2='"+Y(g).toFixed(1)+"'/><text x='"+(L-6)+"' y='"+(Y(g)+4).toFixed(1)+"' text-anchor='end'>"+g.toFixed(2)+"</text>";
  for(var tt=0; tt<=t1; tt+=(W<520?5:(t1>12?2:1))) s+="<text x='"+X(tt).toFixed(1)+"' y='"+(H-19)+"' text-anchor='middle'>"+tt+"</text>";
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-3)+"' text-anchor='middle'>Time after the event (s)</text><text x='12' y='"+(T+(H-T-B)/2)+"' transform='rotate(-90 12 "+(T+(H-T-B)/2)+")' text-anchor='middle'>Voltage (pu)</text>";
  function xs(a){return tr.t.map(X);} function ys(a){return a.map(Y);}
  var segs=segsOf(TL.map(function(o){return X(o.t);}),TL.map(function(o){return Y(o.vx);})).concat(segsOf(xs(),ys(tr.v))), px=X(m.t_v_peak_s), py=Y(m.v_peak_pu), dots=[[px,py,8]], boxes=[], leg=[];
  var pt='Peak '+fx(m.v_peak_pu,3)+' pu (bus '+m.v_peak_bus+')', pp=placeLabel(pt,12,[[px+9,py-7,'start'],[px+9,py+15,'start'],[px-9,py-7,'end'],[px-9,py+15,'end'],[px+22,py-3,'start'],[px+30,py+26,'start'],[px-9,py+30,'end']],segs.concat(lv.filter(function(l){return l[0]<=hi;}).map(function(l){return [L,Y(l[0]),W-R,Y(l[0])];})),dots,boxes,[L,T-6,W-R,H-B]);
  lv.forEach(function(l){if(l[0]>hi) return; var y=Y(l[0]);
    s+="<line x1='"+L+"' x2='"+(W-R)+"' y1='"+y.toFixed(1)+"' y2='"+y.toFixed(1)+"' style='stroke:var(--"+l[1]+");stroke-dasharray:6 4;stroke-width:1.4'/>";
    var tx=l[2]+' '+fx(l[0],2)+' pu', p=placeLabel(tx,12,lineCands(y,L,W-R,5,14),segs,dots,boxes,[L,T-6,W-R,H-B]);
    if(p) s+="<text x='"+p[0].toFixed(1)+"' y='"+p[1].toFixed(1)+"' text-anchor='"+p[2]+"' style='fill:var(--"+l[1]+");font-weight:600'>"+tx+"</text>"; else leg.push([l[1],tx]);});
  function pts(k){return TL.map(function(o){return X(o.t).toFixed(1)+','+Y(o[k]).toFixed(1);}).join(' ');}
  s+="<polyline class='vn' points='"+pts('v')+"'/><polyline class='vx' points='"+pts('vx')+"'/>";
  s+="<circle cx='"+px.toFixed(1)+"' cy='"+py.toFixed(1)+"' r='5' style='fill:var(--bg);stroke:var(--"+CLS[pkSt(m)]+");stroke-width:2.5'/>";
  if(pp) s+="<text x='"+pp[0].toFixed(1)+"' y='"+pp[1].toFixed(1)+"' text-anchor='"+pp[2]+"' style='fill:var(--fg);font-weight:600'>"+pt+"</text>";
  el.innerHTML="<h3>Bus voltage</h3>"+s+"</svg><div class='lgd'><span><i></i>Highest network-bus voltage</span><span><i class='vn'></i>Lowest</span>"
    +(pp?'':"<span>○ "+pt+"</span>")+leg.map(function(l){return "<span><i style='border-top:2px dashed var(--"+l[0]+")'></i>"+l[1]+"</span>";}).join('')+"</div>";
  return {svg:q('svg',el),X:X,Y:Y,W:W,H:H,L:L,R:R,T:T,B:B};
}
// Voltage results from the metrics and the report's criteria.
function pkSt(m){var v=m.v_peak_pu; if(v===null||v===undefined) return null; return v>=C.v_peak_flag_pu?'flag':(v>=C.v_peak_watch_pu?'watch':'ok');}
function enSt(m){var v=m.v_end_max_pu; if(v===null||v===undefined) return null; if(!(m.v_end_rise_pu>EX.v_rise_pu)) return 'ok'; return v>=C.v_end_flag_pu?'flag':(v>=C.v_end_watch_pu?'watch':'ok');}
function battWords(b){return (b.end_mw||b.peak_mw)<0?['charging','room','absorbed']:['discharging','energy','delivered'];}
// Play the event: both curves grow together, a dot follows each one, and a readout shows
// the time, frequency, RoCoF over the last window and highest voltage. It pauses briefly at
// the voltage peak (when the event raised the voltage) and at the nadir or zenith.
function player(el,rec,X,Y,t0,t1,yTop,yBot,VS){
  var TL=tline(rec), ts=TL.map(function(o){return o.t;}), svg=q('svg',el), btn=q('.play .pb',el), ro=q('.play .ro',el), m=rec.metrics;
  if(!svg||!btn) return;
  var NS='http://www.w3.org/2000/svg', raf=null, extra=[], W=C.rocof_window_s, dur=Math.max(3500,(t1-t0)*210);
  var cv=[{svg:svg,sel:'polyline.fl',k:'f',X:X,Y:Y,c:'var(--accent)'}];
  if(VS) cv.push({svg:VS.svg,sel:'polyline.vx',k:'vx',X:VS.X,Y:VS.Y,c:'var(--accent)'},{svg:VS.svg,sel:'polyline.vn',k:'v',X:VS.X,Y:VS.Y,c:'var(--muted)'});
  cv.forEach(function(c){c.line=q(c.sel,c.svg);c.full=c.line.getAttribute('points');c.ys=TL.map(function(o){return o[c.k];});});
  var stops=[]; if(VS&&m.v_peak_rise_pu>0.01) stops.push([m.t_v_peak_s,'voltage peak']);
  if(m.extreme_hz!==null) stops.push([m.t_extreme_s,rec.event.under?'nadir':'zenith']);
  stops.sort(function(a,b){return a[0]-b[0];});
  function mk(par,tag,cls){var e=document.createElementNS(NS,tag);e.setAttribute('class',cls);par.appendChild(e);extra.push(e);return e;}
  // keep the space of the longest readout free, so the charts do not move while playing
  function room(){if(!ro.offsetWidth) return; var h=ro.innerHTML; ro.style.minHeight=''; ro.textContent='t = 00.00 s · f = 00.000 Hz · RoCoF (last '+W+' s) +0.000 Hz/s'+(VS?' · highest V = 0.000 pu (bus 00)':'')+' · zenith';
    ro.style.minHeight=ro.offsetHeight+'px'; ro.innerHTML=h;}
  room();
  function readout(t,note){var i=0; while(i<TL.length-1&&TL[i+1].t<=t+1e-6) i++;
    var f=lerp(ts,cv[0].ys,t), txt='t = '+fx(Math.max(t,0),2)+' s · f = '+fx(f,3)+' Hz';
    if(t>=W) txt+=' · RoCoF (last '+W+' s) '+sgn((f-lerp(ts,cv[0].ys,t-W))/W,3)+' Hz/s';
    if(VS) txt+=' · highest V = '+fx(lerp(ts,cv[1].ys,t),3)+' pu'+busTxt(TL[i].xb);
    ro.textContent=txt+(note?' · '+note:'');}
  function frame(t,note){
    cv.forEach(function(c){var pts=[]; for(var i=0;i<TL.length&&ts[i]<=t;i++) pts.push(c.X(ts[i]).toFixed(1)+','+c.Y(c.ys[i]).toFixed(1));
      var x=c.X(t).toFixed(1), y=c.Y(lerp(ts,c.ys,t)).toFixed(1); pts.push(x+','+y); c.line.setAttribute('points',pts.join(' '));
      c.dot.setAttribute('cx',x);c.dot.setAttribute('cy',y); if(c.cur){c.cur.setAttribute('x1',x);c.cur.setAttribute('x2',x);}});
    readout(t,note);}
  function stop(done){if(raf) cancelAnimationFrame(raf); raf=null; btn.classList.remove('on'); btn.textContent=done?'↺ Replay':'▶ Play event';
    cv.forEach(function(c){c.line.setAttribute('points',c.full);c.svg._busy=false;}); extra.forEach(function(e){e.remove();}); extra=[];}
  el._stop=function(){stop(false);};
  btn.addEventListener('click',function(){
    if(raf){stop(false);ro.textContent=HINT;return;}
    hideOthers(null); room();
    cv.forEach(function(c){c.svg._busy=true;c.line.classList.remove('draw');
      if(c.k!=='v'){c.cur=mk(c.svg,'line','pcur');c.cur.setAttribute('y1',c.k==='f'?yTop:VS.T);c.cur.setAttribute('y2',c.k==='f'?yBot:VS.H-VS.B);}
      c.dot=mk(c.svg,'circle','pdot');c.dot.setAttribute('r',c.k==='v'?'4':'5.5');c.dot.style.fill=c.c;});
    cv[0].line.style.strokeDasharray='none';
    btn.classList.add('on'); btn.textContent='■ Stop';
    var t=t0, last=null, n=0, until=null;
    function step(now){
      if(last===null) last=now; var dt=Math.min(100,now-last); last=now;
      if(until!==null){if(now<until){raf=requestAnimationFrame(step);return;} until=null; dt=0;}
      t+=dt/dur*(t1-t0);
      if(n<stops.length&&t>=stops[n][0]){t=stops[n][0];frame(t,stops[n][1]);n++;until=now+900;raf=requestAnimationFrame(step);return;}
      if(t>=t1){stop(true);readout(t1);return;}
      frame(t);raf=requestAnimationFrame(step);}
    raf=requestAnimationFrame(step);});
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
var BATT=(function(){var m=D.settings.model,p=[];
  if(m.ffr_mw>0||m.ffr_charge_mw>0) p.push('FFR battery at bus '+m.ffr_bus);
  if(m.storage_mw>0||m.storage_charge_mw>0) p.push('storage (droop) at bus '+m.storage_bus);
  return p.length?' Battery symbol: '+p.join('; ')+'.':'';})();
function detail(el,rec){
  var m=rec.metrics, h="<h3>"+esc(rec.event.label)+" · "+(rec.step?rec.step+" unit"+(rec.step>1?'s':'')+" replaced by IBRs ("+fx(rec.ibr_share_pct,1)+"% of generation)":"no IBR replacement")+" "+pill(m.status)+"</h3>";
  h+="<div class='dgrid'>"+[
    [rec.event.under?'Nadir':'Zenith',fx(m.extreme_hz,3)+' Hz'],['Time to it',fx(m.t_extreme_s,2)+' s'],
    ['<abbr title="rate of change of frequency">RoCoF</abbr> ('+C.rocof_window_s+' s)',fx(m.rocof_hz_s,3)+' Hz/s'],['Settling',fx(m.settle_hz,3)+' Hz'+(m.settled===false?' (moving)':'')],
    ['Margin',m.margin_hz===null?'–':sgn(m.margin_hz,3)+' Hz'],['Event size',fx(rec.event.mw,0)+' MW'],
    ['Power step seen',rec.dp_step_mw===null?'–':fx(rec.dp_step_mw,0)+' MW'],['Inertia online',fx(rec.ek_mws/1000,1)+' GW·s'],
    ['Lowest V at end',m.v_end_min_pu?fx(m.v_end_min_pu,3)+' pu (bus '+m.v_end_min_bus+')':'–']
  ].concat(m.v_peak_pu?[['Highest V, peak',fx(m.v_peak_pu,3)+' pu (bus '+m.v_peak_bus+')'],['Rise from before / when',sgn(m.v_peak_rise_pu,3)+' pu / '+fx(m.t_v_peak_s,2)+' s'],
    ['Time above '+fx(C.v_peak_watch_pu,2)+' pu, peak bus',fx(m.v_above_watch_s,2)+' s (bus '+m.v_peak_bus+')']].concat(m.v_above_longest_s===undefined?[]:[
    ['Time above '+fx(C.v_peak_watch_pu,2)+' pu, longest',fx(m.v_above_longest_s,2)+' s'+(m.v_above_longest_bus?' (bus '+m.v_above_longest_bus+')':'')]],[
    ['Highest V at end',fx(m.v_end_max_pu,3)+' pu (bus '+m.v_end_max_bus+', '+sgn(m.v_end_rise_pu,3)+')'],
    ['Local <abbr title="rate of change of frequency">RoCoF</abbr>, largest',fx(m.rocof_local_hz_s,3)+' Hz/s (bus '+m.rocof_local_bus+')']]):[]).concat(rec.ffr?[['FFR battery'+(rec.ffr.mode?' ('+rec.ffr.mode+')':''),rec.ffr.triggered?'triggered '+fx(rec.ffr.t_trigger_s,2)+' s after the event':'not triggered']]:[]).concat(rec.storage?[['Storage droop, peak / end',sgn(rec.storage.peak_mw,1)+' / '+sgn(rec.storage.end_mw,1)+' MW ('+(rec.storage.end_mw<0?'charging':'discharging')+')']]:[]).concat(battRows(rec)).map(function(a){return "<div><span>"+a[0]+"</span><b>"+a[1]+"</b></div>";}).join('')+"</div>";
  h+="<ul class='reasons'>"+m.reasons.map(function(r){return '<li>'+esc(r)+'</li>';}).join('')+"</ul>";
  el.innerHTML=h;
}
// Battery totals: FFR plus storage = total, energy in the run, and the hold-time check.
function battRows(rec){
  var b=rec.battery; if(!b||(!b.peak_mw&&!b.end_mw)) return [];
  var w=battWords(b), out=[['Battery total, peak ('+w[0]+')',(b.peak_ffr_mw&&b.peak_storage_mw?fx(Math.abs(b.peak_ffr_mw),0)+' FFR + '+fx(Math.abs(b.peak_storage_mw),0)+' storage = ':'')+fx(Math.abs(b.peak_mw),0)+' MW'],
    ['Energy '+w[2]+' in the run',fx(Math.abs(b.energy_run_mwh),2)+' MWh'],['Energy per minute held',fx(b.mwh_per_min,2)+' MWh (at '+fx(Math.abs(b.end_mw),0)+' MW)']];
  if(b.status) out.push(['Battery hold time',SYM[b.status]+' '+(b.can_hold_min===null?'no power to hold':fx(b.can_hold_min,1)+' of '+fx(b.hold_min,0)+' min')],
    [w[1].charAt(0).toUpperCase()+w[1].slice(1)+' available / needed',fx(b.available_mwh,1)+' / '+fx(b.needed_mwh,1)+' MWh']);
  return out;}
function unitTrip(b){return D.unit_trips.filter(function(r){return r.event.bus===b;})[0];}
function mark(rec){
  rec=rec||D.main; var trips=MAPMODE==='trips', volts=MAPMODE==='volts'&&!!rec.buses, ev=rec.event, st=CLS[rec.metrics.status], VB=rec.buses;
  var units=trips?(D.main.ibr_units||[]):(rec.ibr_units||[]), svg=q('.netmap');
  if(svg){svg.classList.toggle('trips',trips);svg.classList.toggle('volts',volts);}
  qa('.netmap g.bus').forEach(function(g){var b=+g.dataset.bus, ibr=units.indexOf(b)>=0;
    g.classList.toggle('ibr',ibr);
    q('.tag',g).textContent=ibr?'IBR':'';
    g.classList.remove('ev','ok','wk','vw','na');
    var sy=q('.sym',g), r=trips?unitTrip(b):null;
    if(sy){sy.textContent=r?SYM[r.metrics.status]:''; sy.setAttribute('class','sym'+(r?' '+CLS[r.metrics.status]:''));}
    if(volts&&sy){var k=VB.bus.indexOf(b), vs=k<0?null:pkSt({v_peak_pu:VB.v_peak[k]});
      if(vs){sy.textContent=vs==='ok'?'':fx(VB.v_peak[k],2)+' '+SYM[vs]; sy.setAttribute('class','sym '+CLS[vs]); if(vs!=='ok') g.classList.add(CLS[vs]);}}
    if(r) g.classList.add(CLS[r.metrics.status]);
    else if(!trips&&!volts&&b===ev.bus) g.classList.add('ev',st);
    q('title',g).textContent='Bus '+b+(ibr?' · unit replaced by an IBR':'')+(r?' · if it trips: '+NAME[r.metrics.status]:'')+(!trips&&b===ev.bus?' · event: '+ev.label:'');});
  var n=q('#map-note'); if(!n) return;
  if(trips) n.textContent='Each unit is marked with the result if it alone trips (✓ OK, ! watch, ✕ flag), with '+D.main_step+' unit(s) replaced by IBRs, as in Unit trips. Generator 39 represents the rest of the interconnection and is not tripped.'+BATT;
  else if(volts){var hi=VB.bus.filter(function(b,i){return pkSt({v_peak_pu:VB.v_peak[i]})!=='ok';}).length;
    n.textContent=ev.label+': '+(hi?hi+' of '+VB.bus.length+' buses peak at or above '+fx(C.v_peak_watch_pu,2)+' pu after the event (value and symbol shown at the bus).':'no bus peaks at or above '+fx(C.v_peak_watch_pu,2)+' pu after the event.')+' Select a bus for its voltages and local RoCoF.'+BATT;}
  else n.textContent='Event at bus '+ev.bus+' (pulsing ring, bold number). '+(units.length?'Units shown as filled diamonds marked IBR were replaced: buses '+units.join(', ')+'.':'No unit replaced by IBRs.')+BATT;
}
function kpis(rec){
  var m=rec.metrics, ms=CLS[m.margin_status]||'na', rs=CLS[m.rocof_status]||'na';
  var vs=m.voltage_status, split=m.freq_status&&vs?'frequency '+NAME[m.freq_status].toLowerCase()+' · voltage '+NAME[vs].toLowerCase()+(m.battery_status?' · battery '+NAME[m.battery_status].toLowerCase():''):'';
  var cards=[[rec.event.under?'Frequency nadir':'Frequency zenith',fx(m.extreme_hz,3)+' Hz',ms,fx(m.t_extreme_s,2)+' s after the event'],
    ['<abbr title="rate of change of frequency">RoCoF</abbr>',fx(m.rocof_hz_s,3)+' Hz/s',rs,'largest over '+C.rocof_window_s+' s windows'],
    ['Settling frequency',fx(m.settle_hz,3)+' Hz','',m.settled===false?'still moving at end':'mean of last 2 s'],
    [rec.event.under?'Margin to first <abbr title="underfrequency load shedding">UFLS</abbr> step':'Margin to over-freq. limit',m.margin_hz===null?'–':sgn(m.margin_hz,3)+' Hz',ms,'threshold '+fx(rec.event.under?C.ufls_first_step_hz:C.overfreq_limit_hz,2)+' Hz'],
  ].concat(m.v_peak_pu?[['Highest bus voltage',fx(m.v_peak_pu,3)+' pu',CLS[pkSt(m)],'bus '+m.v_peak_bus+(m.v_peak_rise_pu>5e-4?', '+fx(m.t_v_peak_s,2)+' s':', same as before')+' · '+fx(m.v_end_max_pu,3)+' pu at end']]:[]).concat([
    ['Screening result',SYM[m.status]+' '+NAME[m.status],CLS[m.status],split?split:rec.step?fx(rec.ibr_share_pct,1)+'% IBR share':'no IBR replacement']]);
  q('#kpis').innerHTML=cards.map(function(c){return "<div class='card'><div class='k'>"+c[0]+"</div><div class='v "+c[2]+"'>"+c[1]+"</div><div class='s'>"+c[3]+"</div></div>";}).join('');
  countUp();
}
// Summary values count up to their result (frequencies from nominal, others from zero).
function countUp(){
  if(RM||PRT) return;                       // never print a value that is still counting
  qa('#kpis .v').forEach(function(v){
    var mt=/^([+\-]?)(\d+)\.(\d+)(.*)$/.exec(v.textContent); if(!mt) return;
    var sign=mt[1], dec=mt[3].length, to=parseFloat(mt[2]+'.'+mt[3]), suf=mt[4];
    var from=to>40?F0:0, t0=null, d=700;
    function f(now){if(t0===null) t0=now; var k=Math.min(1,(now-t0)/d), e=1-Math.pow(1-k,3);
      v.textContent=sign+(from+(to-from)*e).toFixed(dec)+suf; if(k<1) requestAnimationFrame(f);}
    requestAnimationFrame(f);});
}
var FOCUS=null;
// The cards always describe the event selected in the open view, and name it. Views without a
// selection (Compare, Validation, Settings) show the main event.
var CARDS=null;
function setCards(rec){
  if(rec===CARDS) return; CARDS=rec; kpis(rec);
  q('#kfor').innerHTML='Shown in the cards: <b>'+(rec===D.main?'Main event: ':'')+esc(rec.event.label)+'</b> · '+(rec.step?rec.step+' unit'+(rec.step>1?'s':'')+' replaced by IBRs ('+fx(rec.ibr_share_pct,1)+'% of generation)':'no IBR replacement');
}
function syncCards(){
  var v=q('.view.on'), c=v?q(v.dataset.v==='units'?'#ut-chart':'.hchart',v):null;
  setCards(v&&v.dataset.v==='overview'?(FOCUS||D.main):((c&&c._rec)||D.main));
}
function focus(rec){FOCUS=rec;syncCards();detail(q('#ov-detail'),rec);chart(q('#ov-chart'),rec);mark(rec);
  q('#ov-title').textContent=rec===D.main?'Main event':(rec.event.kind==='gen_trip'&&unitTrip(rec.event.bus)===rec?'Selected unit trip':'Selected event');}

// ---------------- heat maps ----------------
var METRIC={margin:['Margin (Hz)',function(m){return m.margin_hz;},3,'margin_status'],
  extreme:['Nadir / zenith (Hz)',function(m){return m.extreme_hz;},2,'margin_status'],
  rocof:['RoCoF (Hz/s)',function(m){return m.rocof_hz_s;},2,'rocof_status'],
  settle:['Settling (Hz)',function(m){return m.settle_hz;},2,null],
  vpeak:['Highest bus voltage (pu)',function(m){return m.v_peak_pu;},3,pkSt],
  vend:['Highest voltage at end (pu)',function(m){return m.v_end_max_pu;},3,enSt],
  rlocal:['Largest local RoCoF (Hz/s)',function(m){return m.rocof_local_hz_s;},2,null],
  status:['Overall result',null,0,'status']};
var PHONE=window.matchMedia?window.matchMedia('(max-width:640px)'):{matches:false};
function heat(scan,el,sel){
  var metric=sel.value, M=METRIC[metric], steps=D.steps, sizes=scan.sizes, tr=PHONE.matches, keep=el._sel;
  function cellOf(s,mw){return scan.cells.filter(function(x){return x.step===s.step&&Math.round(x.event.mw)===mw;})[0];}
  function btn(s,mw){
    var c=cellOf(s,mw), m=c.metrics;
    var st=m.status==='not_solved'?'not_solved':(typeof M[3]==='function'?M[3](m):(M[3]?m[M[3]]:null));
    var los=m.status==='flag'&&m.extreme_hz===null; if(los) st='flag';
    var gb=los?(/generator at bus (\d+)/.exec(m.reasons.join(' '))||[])[1]:null;
    var dec=tr&&M[1]?Math.min(M[2],2):M[2];
    var cls=st?CLS[st]:'neu', txt=m.status==='not_solved'?'–':(los?'sync'+(gb?(tr?'<br>':'·')+gb:''):(M[1]?fx(M[1](m),dec):SYM[m.status]));
    var sym=st&&M[1]&&st!=='not_solved'?(tr?'<br>':' ')+SYM[st]:'';
    var full=M[1]&&!los&&m.status!=='not_solved'?' ('+fx(M[1](m),M[2])+')':'';
    return "<button class='cell "+cls+"' style='animation-delay:"+(s.step*35)+"ms' data-i='"+scan.cells.indexOf(c)+"' title='"+esc(c.event.label)+", "+s.share_pct.toFixed(1)+"% IBR: "+NAME[m.status]+full+(gb?" (generator at bus "+gb+" lost synchronism)":"")+"'>"+txt+sym+"</button>";}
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
    detail(q('.hdet',pane),rec);chart(q('.hchart',pane),rec);syncCards();
    trend(q('.htrend',pane),scan,Math.round(rec.event.mw),rec.step);});});
  if(keep!==undefined){var kb=q(".cell[data-i='"+keep+"']",el); if(kb) kb.classList.add('sel');}
}
// ---------------- trend with IBR share (one event size) ----------------
function trend(el,scan,mw,cur){
  if(!el) return; el._trend=[scan,mw,cur]; HQ=[]; TW.clientWidth=window.innerWidth<=960?el.clientWidth:Math.max(0,(el.clientWidth-14)/2);
  var under=scan.kind==='gen_loss', cells=D.steps.map(function(s){return scan.cells.filter(function(x){return x.step===s.step&&Math.round(x.event.mw)===mw;})[0];});
  var t=q('.trend-title',el.closest('.panel')); if(t) t.textContent=(under?'Generation loss ':'Load trip ')+mw+' MW: how the result changes with IBR share';
  var h="<div class='grid2 tgrid'><div>"+tplot(cells,cur,function(m){return m.extreme_hz;},under?'Nadir (Hz)':'Zenith (Hz)',[{v:under?C.ufls_first_step_hz:C.overfreq_limit_hz,c:'vw',l:under?'First UFLS step':'Over-frequency limit'}],3,'margin_status')
       +"</div><div>"+tplot(cells,cur,function(m){return m.rocof_hz_s;},'RoCoF (Hz/s)',[{v:C.rocof_watch_hz_s,c:'wk',l:'Watch'},{v:C.rocof_flag_hz_s,c:'vw',l:'Flag'}],2,'rocof_status')+"</div>"
       +(cells.some(function(c){return c.metrics.v_peak_pu;})?"<div>"+tplot(cells,cur,function(m){return m.v_peak_pu;},'Highest bus voltage (pu)',[{v:C.v_peak_watch_pu,c:'wk',l:'Watch'},{v:C.v_peak_flag_pu,c:'vw',l:'Flag'}],3,pkSt)+"</div>":"")+"</div>";
  var miss=cells.filter(function(c){return c.metrics.extreme_hz===null;}).map(function(c){return fx(c.ibr_share_pct,0)+'%';});
  h+="<p class='note'>Each point is one simulation of the same event as more units are replaced by IBRs; the larger ring marks the selected cell. Symbols as in the map."+(miss.length?" No value (loss of synchronism or not solved) at "+miss.join(', ')+".":"")+" <span class='hhint'>"+HINT+"</span></p>";
  el.innerHTML=h; qa('svg[role=img]',el).forEach(function(v,i){if(HQ[i]) hover(v,HQ[i]);});
}
var HQ=[], TW={clientWidth:0};
function tplot(cells,cur,get,label,lines,dec,stk){
  var W=dw(TW,300,560),H=Math.min(300,dh(W,560,210)),L=50,R=10,T=12,B=34;
  var xs=cells.map(function(c){return c.ibr_share_pct;}), ys=cells.map(function(c){return get(c.metrics);}).filter(function(v){return v!==null&&v!==undefined;});
  var all=ys.concat(lines.map(function(l){return l.v;})); if(!ys.length) return "<p class='note'>No values for this size.</p>";
  var lo=Math.min.apply(null,all), hi=Math.max.apply(null,all), pad=(hi-lo)*0.1||0.05; lo-=pad; hi+=pad;
  var X=function(x){return L+(x-0)/(100-0)*(W-L-R);}, Y=function(y){return T+(hi-y)/(hi-lo)*(H-T-B);};
  var U=/\((.*)\)/.exec(label), nm=label.replace(/ \(.*/,''), OK=cells.filter(function(c){var v=get(c.metrics);return v!==null&&v!==undefined;});
  function stOf(c){return (typeof stk==='function'?stk(c.metrics):c.metrics[stk])||'ok';}
  HQ.push({W:W,H:H,L:L,R:R,T:T,B:B,x:OK.map(function(c){return c.ibr_share_pct;}),X:X,xt:function(x){return fx(x,1)+' % IBR share';},tag:function(x){return fx(x,1)+'%';},
    S:[{n:nm,c:'var(--accent)',Y:Y,y:function(i){return get(OK[i].metrics);},t:function(i){var c=OK[i];return fx(get(c.metrics),dec)+' '+U[1]+' '+SYM[stOf(c)]+' '+NAME[stOf(c)];},a:function(v){return fx(v,dec);}}],
    mark:function(i){return OK[i].step+' unit'+(OK[i].step===1?'':'s')+' replaced';}});
  var s="<svg viewBox='0 0 "+W+" "+H+"' role='img' aria-label='"+esc(label)+" against IBR share'>", st=niceStep((hi-lo)/4);
  for(var g=Math.ceil(lo/st)*st; g<=hi; g+=st){s+="<line class='grid' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(g).toFixed(1)+"' y2='"+Y(g).toFixed(1)+"'/><text x='"+(L-5)+"' y='"+(Y(g)+4).toFixed(1)+"' text-anchor='end'>"+g.toFixed(st<0.1?2:(st<1?1:0))+"</text>";}
  [0,25,50,75,100].forEach(function(x){s+="<text x='"+X(x).toFixed(1)+"' y='"+(H-18)+"' text-anchor='"+(x===100?'end':(x===0?'start':'middle'))+"'>"+x+"%</text>";});
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-4)+"' text-anchor='middle'>IBR share of generation</text>";
  s+="<text x='11' y='"+(T+(H-T-B)/2)+"' transform='rotate(-90 11 "+(T+(H-T-B)/2)+")' text-anchor='middle'>"+esc(label)+"</text>";
  var px=[],py=[],dots=[],boxes=[],leg=[];
  cells.forEach(function(c){var v=get(c.metrics); if(v!==null&&v!==undefined){px.push(X(c.ibr_share_pct));py.push(Y(v));dots.push([X(c.ibr_share_pct),Y(v),(c.step===cur?9:6)]);}});
  var segs=segsOf(px,py);
  lines.forEach(function(l){var y=Y(l.v);
    s+="<line x1='"+L+"' x2='"+(W-R)+"' y1='"+y.toFixed(1)+"' y2='"+y.toFixed(1)+"' style='stroke:var(--"+l.c+");stroke-dasharray:6 4;stroke-width:1.4'/>";
    var p=placeLabel(l.l,11.5,lineCands(y,L,W-R,4,14),segs,dots,boxes,[L,T-2,W-R,H-B]);
    if(p) s+="<text x='"+p[0].toFixed(1)+"' y='"+p[1].toFixed(1)+"' text-anchor='"+p[2]+"' style='fill:var(--"+l.c+");font-weight:600'>"+esc(l.l)+"</text>";
    else leg.push(l);});
  s+="<polyline class='fl draw' points='"+px.map(function(x,i){return x.toFixed(1)+','+py[i].toFixed(1);}).join(' ')+"'/>";
  cells.forEach(function(c,ci){var v=get(c.metrics); var x=X(c.ibr_share_pct);
    if(v===null||v===undefined){s+="<text x='"+x.toFixed(1)+"' y='"+(H-B-4)+"' text-anchor='middle' style='fill:var(--muted)'>×</text>";return;}
    var stt=(typeof stk==='function'?stk(c.metrics):c.metrics[stk])||'ok', y=Y(v);
    s+="<circle class='tp' cx='"+x.toFixed(1)+"' cy='"+y.toFixed(1)+"' r='"+(c.step===cur?7:4)+"' style='animation-delay:"+(ci*90)+"ms;fill:var(--bg);stroke:var(--"+CLS[stt]+");stroke-width:"+(c.step===cur?3:2)+"'/>";});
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

// ---------------- compare support options (main event) ----------------
var SHORT={none:'No support',ibr_droop:'IBR droop',ffr:'FFR',storage:'Storage',ffr_storage:'FFR + storage'}; // small screens
function compareView(){
  var el=q('#cmp-chart'), tb=q('#cmp-body'), L0=D.compare||[]; if(!el||!tb||!L0.length) return;
  var CS=[['--c1',''],['--c2','14 5'],['--c3','5 4'],['--c4','12 4 2 4']], under=D.main.event.under, thr=under?C.ufls_first_step_hz:C.overfreq_limit_hz;
  var W=dw(el,340,1100),H=W<520?270:dh(W,1100,330),L=52,R=14,T=14,B=38, all=[F0,thr], ref=null;
  L0.forEach(function(c){if(c.record.trace){all=all.concat(c.record.trace.f); ref=ref||c.record.trace;}});
  if(!ref){el.innerHTML="<p class='note'>No option solved.</p>";return;}
  var lo=Math.min.apply(null,all), hi=Math.max.apply(null,all), pad=(hi-lo)*0.08||0.05; lo-=pad; hi+=pad;
  var t0=ref.t[0], t1=ref.t[ref.t.length-1], X=function(t){return L+(t-t0)/(t1-t0)*(W-L-R);}, Y=function(f){return T+(hi-f)/(hi-lo)*(H-T-B);};
  var s="<svg viewBox='0 0 "+W+" "+H+"' role='img' aria-label='Frequency after the main event for each support option'>", st=niceStep((hi-lo)/5), segs=[], dots=[];
  for(var g=Math.ceil(lo/st)*st; g<=hi; g+=st) s+="<line class='grid' x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(g).toFixed(1)+"' y2='"+Y(g).toFixed(1)+"'/><text x='"+(L-6)+"' y='"+(Y(g)+4).toFixed(1)+"' text-anchor='end'>"+g.toFixed(st<0.1?2:1)+"</text>";
  for(var tt=0; tt<=t1; tt+=(W<520?5:2)) s+="<text x='"+X(tt).toFixed(1)+"' y='"+(H-20)+"' text-anchor='middle'>"+tt+"</text>";
  s+="<text x='"+((L+W-R)/2)+"' y='"+(H-3)+"' text-anchor='middle'>Time after the event (s)</text><text x='12' y='"+(T+(H-T-B)/2)+"' transform='rotate(-90 12 "+(T+(H-T-B)/2)+")' text-anchor='middle'>Frequency (Hz)</text>";
  L0.forEach(function(c,i){var tr=c.record.trace, m=c.record.metrics; if(!tr) return;
    segs=segs.concat(segsOf(tr.t.map(X),tr.f.map(Y)));
    s+="<polyline points='"+tr.t.map(function(t,k){return X(t).toFixed(1)+','+Y(tr.f[k]).toFixed(1);}).join(' ')+"' style='stroke:var("+CS[i][0]+");stroke-dasharray:"+(CS[i][1]||'none')+"'/>";
    if(m.extreme_hz!==null){dots.push([X(m.t_extreme_s),Y(m.extreme_hz),7]); s+="<circle cx='"+X(m.t_extreme_s).toFixed(1)+"' cy='"+Y(m.extreme_hz).toFixed(1)+"' r='4.5' style='fill:var(--bg);stroke:var("+CS[i][0]+");stroke-width:2.5'/>";}});
  var tl=(under?'First UFLS step ':'Over-frequency limit ')+fx(thr,2)+' Hz', p=placeLabel(tl,12,lineCands(Y(thr),L,W-R,6,15),segs,dots,[],[L,T-4,W-R,H-B]);
  s+="<line x1='"+L+"' x2='"+(W-R)+"' y1='"+Y(thr).toFixed(1)+"' y2='"+Y(thr).toFixed(1)+"' style='stroke:var(--vw);stroke-width:1.5;stroke-dasharray:7 4'/>";
  if(p) s+="<text x='"+p[0].toFixed(1)+"' y='"+p[1].toFixed(1)+"' text-anchor='"+p[2]+"' style='fill:var(--vw);font-weight:600'>"+tl+"</text>";
  function sw(i){return "<svg class='cswatch' viewBox='0 0 30 8' aria-hidden='true'><line x1='0' x2='30' y1='4' y2='4' style='stroke:var("+CS[i][0]+");stroke-width:3;stroke-dasharray:"+(CS[i][1]||'none')+"'/></svg>";}
  el.innerHTML=s+"</svg><div class='lgd'>"+L0.map(function(c,i){return "<span>"+sw(i)+esc(c.label)+"</span>";}).join('')+(p?'':"<span><i class='r'></i>"+tl+"</span>")+"</div><p class='note hhint'>"+HINT+"</p>";
  var LL=L0.map(function(c){return c.record.trace?tline(c.record):null;}), xs=[];
  LL.forEach(function(a){if(a) a.forEach(function(o){xs.push(o.t);});}); xs=xs.sort(function(a,b){return a-b;}).filter(function(x,i){return !i||x-xs[i-1]>1e-6;});
  var ext={}; L0.forEach(function(c){var m=c.record.metrics; if(c.record.trace&&m.extreme_hz!==null){var k=fx(m.t_extreme_s,3); ext[k]=(ext[k]?ext[k]+', ':(under?'nadir: ':'zenith: '))+c.label;}});
  var LA=LL.map(function(a){return a?[a.map(function(o){return o.t;}),a.map(function(o){return o.f;})]:null;});
  hover(q('svg',el),{W:W,H:H,L:L,R:R,T:T,B:B,x:xs,X:X,xt:secsAfter,tag:secs,mark:function(i){return ext[fx(xs[i],3)]||'';},
    S:L0.map(function(c,j){return {n:W<520?(SHORT[c.option]||c.label):c.label,c:'var('+CS[j][0]+')',Y:Y,y:function(i){return LA[j]?lerp(LA[j][0],LA[j][1],xs[i]):null;},t:function(i){return fx(this.y(i),3)+' Hz';},a:function(v){return fx(v,3);}};})});
  tb.innerHTML=L0.map(function(c,i){var m=c.record.metrics, b=c.record.battery, pw='–', en='–', ho='–';
    if(b&&(b.peak_mw||b.end_mw)){pw=fx(Math.abs(b.peak_mw),0)+' MW '+battWords(b)[0]; en=fx(Math.abs(b.energy_run_mwh),2)+' MWh; '+fx(b.mwh_per_min,2)+' per min';
      if(b.status) ho=SYM[b.status]+' '+(b.can_hold_min===null?'–':fx(b.can_hold_min,1)+' of '+fx(b.hold_min,0)+' min');}
    return "<tr><td>"+sw(i)+esc(c.label)+"</td><td class='n'>"+fx(m.extreme_hz,3)+"</td><td class='n'>"+(m.margin_hz===null?'–':sgn(m.margin_hz,3))+"</td><td class='n'>"+fx(m.rocof_hz_s,3)+"</td><td class='n'>"+fx(m.settle_hz,3)+"</td><td class='n'>"+(m.v_peak_pu?fx(m.v_peak_pu,3)+' ('+m.v_peak_bus+')':'–')+"</td><td>"+pw+"</td><td>"+en+"</td><td>"+ho+"</td><td>"+pill(m.freq_status||m.status)+"</td><td>"+(m.voltage_status?pill(m.voltage_status):'–')+"</td></tr>";}).join('');
}

// ---------------- unit trips ----------------
(function(){
  var tb=q('#ut-body'); if(!tb) return;
  tb.innerHTML=D.unit_trips.map(function(r,i){var m=r.metrics, ibr=(r.ibr_units||[]).indexOf(r.event.bus)>=0;
    return "<tr class='pick' tabindex='0' data-i='"+i+"'><td>Bus "+r.event.bus+(ibr?' (IBR)':'')+"</td><td class='n'>"+fx(r.event.mw,0)+"</td><td class='n'>"+fx(m.extreme_hz,3)+"</td><td class='n'>"+fx(m.rocof_hz_s,3)+"</td><td class='n'>"+fx(m.settle_hz,3)+"</td><td class='n'>"+(m.margin_hz===null?'–':sgn(m.margin_hz,3))+"</td><td class='n'>"+fx(m.v_peak_pu,3)+"</td><td>"+pill(m.status)+"</td></tr>";}).join('');
  function pick(tr){qa('tr.pick',tb).forEach(function(x){x.classList.remove('sel');});tr.classList.add('sel');
    var r=D.unit_trips[+tr.dataset.i]; detail(q('#ut-detail'),r);chart(q('#ut-chart'),r);syncCards();}
  qa('tr.pick',tb).forEach(function(tr){tr.addEventListener('click',function(){pick(tr);});tr.addEventListener('keydown',function(e){if(e.key==='Enter') pick(tr);});});
  var worst=D.unit_trips.reduce(function(a,r,i){return (r.metrics.extreme_hz!==null&&(a<0||r.metrics.extreme_hz<D.unit_trips[a].metrics.extreme_hz))?i:a;},-1);
  pick(q('tr.pick[data-i="'+Math.max(worst,0)+'"]',tb));
  var bad=D.unit_trips.filter(function(r){return r.metrics.status==='flag';}).length, w=D.unit_trips.filter(function(r){return r.metrics.status==='watch';}).length;
  var b=q('.nav button[data-view="units"] .badge'); if(b){b.textContent=bad||w||''; b.className='badge '+(bad?'vw':'wk');}
})();

// ---------------- CSV ----------------
function rows(){
  var out=[['record','event','event_bus','event_mw','ibr_step','ibr_share_pct','ibr_units','result','nadir_or_zenith_hz','time_to_extreme_s','rocof_hz_s','settling_hz','settled','margin_hz','ek_mws','power_step_mw','sim_status','notes',
    'frequency_result','voltage_result','v_peak_pu','v_peak_bus','v_peak_time_s','v_peak_rise_pu','v_above_watch_s','v_end_max_pu','v_end_max_bus','v_end_rise_pu','local_rocof_hz_s','local_rocof_bus','battery_result','battery_peak_mw','battery_end_mw','battery_energy_run_mwh','battery_can_hold_min','v_above_longest_s','v_above_longest_bus']];
  function add(kind,r){var m=r.metrics, b=r.battery||{};out.push([kind,r.event.kind,r.event.bus,r.event.mw,r.step,r.ibr_share_pct,(r.ibr_units||[]).join(' '),m.status,m.extreme_hz,m.t_extreme_s,m.rocof_hz_s,m.settle_hz,m.settled,m.margin_hz,r.ek_mws,r.dp_step_mw,r.status_sim,m.reasons.join(' | '),
    m.freq_status,m.voltage_status,m.v_peak_pu,m.v_peak_bus,m.t_v_peak_s,m.v_peak_rise_pu,m.v_above_watch_s,m.v_end_max_pu,m.v_end_max_bus,m.v_end_rise_pu,m.rocof_local_hz_s,m.rocof_local_bus,m.battery_status,b.peak_mw,b.end_mw,b.energy_run_mwh,b.can_hold_min,m.v_above_longest_s,m.v_above_longest_bus]);}
  add('main',D.main); D.unit_trips.forEach(function(r){add('unit_trip',r);});
  D.scans.forEach(function(s){s.cells.forEach(function(r){add('scan_'+s.kind,r);});});
  (D.compare||[]).forEach(function(c){add('compare_'+c.option,c.record);});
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
function redraw(all){qa('.chart').forEach(function(c){if(c._rec) chart(c,c._rec);});
  qa(all?'.htrend':'.view.on .htrend').forEach(function(t){if(t._trend) trend(t,t._trend[0],t._trend[1],t._trend[2]);}); compareView();}
window.addEventListener('beforeprint',function(){PRT=true;CARDS=null;focus(D.main);setCards(D.main);redraw(true);});
window.addEventListener('afterprint',function(){PRT=false;redraw(true);syncCards();});
var mb=q('#btn-main'); if(mb) mb.addEventListener('click',function(){focus(D.main);show('overview');window.scrollTo(0,0);});

var cur=null, rz=null;
window.addEventListener('resize',function(){clearTimeout(rz);rz=setTimeout(function(){redraw(false);navFade();},200);});
(function(){var nv=q('.nav'); if(nv) nv.addEventListener('scroll',navFade,{passive:true});
  function relayout(){D.scans.forEach(function(scan){var v=q('.view[data-v="'+scan.kind+'"]'); if(!v) return; heat(scan,q('.heatgrid',v),q('select',v));});}
  if(PHONE.addEventListener) PHONE.addEventListener('change',relayout); else if(PHONE.addListener) PHONE.addListener(relayout);})();
show((location.hash||'#overview').slice(1));
focus(D.main);
compareView();
var mainBadge=q('.nav button[data-view="overview"] .badge'); var ms=D.main.metrics.status;
if(mainBadge&&(ms==='flag'||ms==='watch')){mainBadge.textContent='!';mainBadge.className='badge '+CLS[ms];}

// ---------------- network map: hover, select, modes, battery ----------------
(function(){
  var svg=q('.netmap'), info=q('#map-info'); if(!svg||!info) return;
  var dflt=info.textContent, units=D.main.ibr_units||[];
  function scanAt(b){return D.scans.filter(function(sc){return sc.bus===b;});}
  function describe(b){
    var u=UNITS[String(b)], sc=scanAt(b), t;
    if(u){var ibr=units.indexOf(b)>=0;
      t='Bus '+b+': '+(b===39?'generator 39 (the rest of the interconnection)':(ibr?'unit replaced by an IBR':'synchronous unit'))
        +' · rating '+fx(u.mva,0)+' MVA'+(u.mw!==null&&u.mw!==undefined?' · output '+fx(u.mw,0)+' MW':'')+(ibr?' · no inertia':' · H = '+fx(u.h,2)+' s')+'.';
      var r=unitTrip(b);
      if(r){var m=r.metrics; t+=' If it trips: '+(m.extreme_hz===null?m.reasons[0]:'nadir '+fx(m.extreme_hz,3)+' Hz, RoCoF '+fx(m.rocof_hz_s,3)+' Hz/s, margin '+sgn(m.margin_hz,3)+' Hz')+' → '+SYM[m.status]+' '+NAME[m.status]+'.';}
      else if(b===39) t+=' It is not tripped in this tool.';
    } else t='Bus '+b+': network bus.';
    var fr=FOCUS||D.main, vb=fr.buses, k=vb?vb.bus.indexOf(b):-1;
    if(k>=0&&(MAPMODE==='volts'||!u)) t+=' '+fr.event.label+': voltage '+fx(vb.v_pre[k],3)+' pu before, '+fx(vb.v_peak[k],3)+' highest after, '+fx(vb.v_end[k],3)+' at the end'+(vb.above_s?', '+fx(vb.above_s[k],2)+' s above '+fx(C.v_peak_watch_pu,2)+' pu':'')+(vb.rocof?'; local RoCoF '+fx(vb.rocof[k],3)+' Hz/s':'')+'.';
    sc.forEach(function(x){t+=' Event bus of the '+(x.kind==='gen_loss'?'generation-loss':'load-trip')+' scan: select to open it.';});
    var m0=D.settings.model;
    if((m0.ffr_mw>0||m0.ffr_charge_mw>0)&&m0.ffr_bus===b) t+=' FFR battery here.';
    if((m0.storage_mw>0||m0.storage_charge_mw>0)&&m0.storage_bus===b) t+=' Battery storage (droop) here.';
    return t;}
  function restore(){info.textContent=PICKED===null?dflt:describe(PICKED);}
  function pick(g){var b=+g.dataset.bus, sc=scanAt(b), r=unitTrip(b);
    qa('g.bus',svg).forEach(function(x){x.classList.remove('picked');});
    PICKED=b; g.classList.add('picked'); info.textContent=describe(b);
    if(MAPMODE==='volts') return;
    if(r){focus(r);}
    else if(sc.length&&!UNITS[String(b)]){show(sc[0].kind);window.scrollTo(0,0);}}
  qa('g.bus',svg).forEach(function(g){
    g.addEventListener('click',function(){pick(g);});
    g.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(g);}});
    g.addEventListener('mouseenter',function(){info.textContent=describe(+g.dataset.bus);});
    g.addEventListener('mouseleave',restore);
    g.addEventListener('focus',function(){info.textContent=describe(+g.dataset.bus);});
    g.addEventListener('blur',restore);});
  qa('#map-mode button').forEach(function(b){b.addEventListener('click',function(){
    MAPMODE=b.dataset.mode;
    qa('#map-mode button').forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});
    mark(MAPMODE==='trips'?D.main:(FOCUS||D.main));});});
  // battery symbol at the FFR and storage buses (shape and text, not color alone)
  var m0=D.settings.model, bb={}, NS='http://www.w3.org/2000/svg', layer=q('g.batt',svg);
  if(m0.ffr_mw>0||m0.ffr_charge_mw>0) bb[m0.ffr_bus]=(bb[m0.ffr_bus]||[]).concat('FFR');
  if(m0.storage_mw>0||m0.storage_charge_mw>0) bb[m0.storage_bus]=(bb[m0.storage_bus]||[]).concat('storage');
  Object.keys(bb).forEach(function(b){var g=q("g.bus[data-bus='"+b+"']",svg); if(!g||!layer) return;
    var x=+g.dataset.x, y=+g.dataset.y, bx=x-34, by=y+14;
    var gg=document.createElementNS(NS,'g'); gg.innerHTML="<rect x='"+bx+"' y='"+by+"' width='22' height='12' rx='2'/><rect class='bt' x='"+(bx+22)+"' y='"+(by+3.5)+"' width='3' height='5'/>"
      +"<text x='"+(bx+11)+"' y='"+(by+27)+"' text-anchor='middle'>BESS</text><title>Battery at bus "+b+": "+bb[b].join(' and ')+"</title>";
    layer.appendChild(gg);});
  if(Object.keys(bb).length){var lg=q('#map-lgd'); if(lg) lg.insertAdjacentHTML('beforeend',"<span><i class='bat'></i>Battery (BESS: battery energy storage system)</span>");}
})();

// ---------------- command builder ----------------
(function(){
  var box=q('#cmdb'); if(!box) return;
  var form=q('form',box), out=q('#cmd-text'), note=q('#cmd-note'), md=DEF.model, cd=DEF.criteria, m0=D.settings.model, c0=D.settings.criteria;
  var EVBUS={gen_trip:38,gen_loss:16,load_trip:20};
  var F=[
    ['Event',[['event','Event','sel',[['gen_trip','Unit trip'],['gen_loss','Generation loss (size in MW)'],['load_trip','Load trip (size in MW)']],D.main.event.kind],
      ['bus','Bus (unit trip: 30–38)','num',[1,39,1],D.main.event.bus],
      ['mw','Event size, MW','num',[1,3000,10],D.main.event.kind==='gen_trip'?'':D.main.event.mw],
      ['ibr_step','Units replaced by IBRs (0–9)','num',[0,9,1],D.main_step]]],
    ['Runs and speed',[['scan','Run the two scans (140 simulations; slower)','chk',null,D.scans.length>0],
      ['compare','Compare support options (4 simulations)','chk',null,D.compare===undefined||D.compare.length>0],
      ['jobs','Parallel simulations','num',[1,32,1],1]]],
    ['Frequency support',[['ibr_support','IBR frequency support','sel',[['none','none'],['droop','droop']],m0.ibr_support],
      ['ibr_droop','IBR droop, %','num',[1,20,0.5],m0.ibr_droop_pct],
      ['ffr_mw','FFR battery, discharge MW (0 = off)','num',[0,3000,10],m0.ffr_mw],
      ['ffr_charge_mw','Two-way FFR, charge MW (0 = off)','num',[0,3000,10],m0.ffr_charge_mw||0],
      ['ffr_bus','FFR bus','num',[1,39,1],m0.ffr_bus],
      ['ffr_trigger','FFR trigger, Hz (below nominal)','num',[55,59.99,0.01],m0.ffr_trigger_hz],
      ['ffr_over_trigger','FFR charge trigger, Hz (above nominal)','num',[60.01,65,0.01],m0.ffr_over_trigger_hz||md.ffr_over_trigger_hz],
      ['storage_mw','Storage droop, discharge MW (0 = off)','num',[0,3000,10],m0.storage_mw||0],
      ['storage_charge_mw','Storage charge MW (blank = same)','num',[0,3000,10],(m0.storage_charge_mw===undefined||m0.storage_charge_mw<0)?'':m0.storage_charge_mw],
      ['storage_bus','Storage bus','num',[1,39,1],m0.storage_bus||md.storage_bus],
      ['storage_droop','Storage droop, %','num',[1,20,0.5],m0.storage_droop_pct||md.storage_droop_pct]]],
    ['Battery energy check',[['battery_mwh','Battery energy, MWh (0 = off)','num',[0,100000,10],m0.battery_mwh||0],
      ['battery_soc','State of charge at the event, %','num',[0,100,1],m0.battery_soc_pct===undefined?md.battery_soc_pct:m0.battery_soc_pct],
      ['battery_hold','Time to hold its power, minutes','num',[1,1440,1],m0.battery_hold_min||md.battery_hold_min]]],
    ['System',[['gov_headroom','Governor headroom, fraction (blank = as published)','num',[0,1,0.01],m0.gov_headroom<0?'':m0.gov_headroom],
      ['load_damping','Load damping, % per %','num',[0,5,0.1],m0.load_damping],
      ['gov_deadband','Governor deadband, Hz','num',[0,0.5,0.001],m0.gov_deadband_hz],
      ['h39','Generator 39 inertia','sel',[['standalone','standalone'],['as_published','as published']],m0.h39_mode]]],
    ['Criteria (generic screening values)',[['ufls','First UFLS step, Hz','num',[55,59.99,0.01],c0.ufls_first_step_hz],
      ['overfreq','Over-frequency limit, Hz','num',[60.01,65,0.01],c0.overfreq_limit_hz],
      ['v_peak_watch','Peak voltage, watch, pu','num',[1,2,0.01],c0.v_peak_watch_pu||cd.v_peak_watch_pu],
      ['v_peak_flag','Peak voltage, flag, pu','num',[1,2,0.01],c0.v_peak_flag_pu||cd.v_peak_flag_pu],
      ['v_end_watch','End voltage, watch, pu','num',[1,2,0.01],c0.v_end_watch_pu||cd.v_end_watch_pu],
      ['v_end_flag','End voltage, flag, pu','num',[1,2,0.01],c0.v_end_flag_pu||cd.v_end_flag_pu]]],
    ['Output',[['out','Dashboard file','txt',null,'freqresponse_report.html'],['json','Also save results as JSON','chk',null,true]]]];
  var DFLT={ibr_support:md.ibr_support,ibr_droop:md.ibr_droop_pct,ffr_mw:md.ffr_mw,ffr_charge_mw:md.ffr_charge_mw,ffr_bus:md.ffr_bus,
    ffr_trigger:md.ffr_trigger_hz,ffr_over_trigger:md.ffr_over_trigger_hz,storage_mw:md.storage_mw,storage_bus:md.storage_bus,
    storage_droop:md.storage_droop_pct,load_damping:md.load_damping,gov_deadband:md.gov_deadband_hz,h39:md.h39_mode,
    battery_mwh:md.battery_mwh,battery_soc:md.battery_soc_pct,battery_hold:md.battery_hold_min,
    v_peak_watch:cd.v_peak_watch_pu,v_peak_flag:cd.v_peak_flag_pu,v_end_watch:cd.v_end_watch_pu,v_end_flag:cd.v_end_flag_pu,
    ufls:cd.ufls_first_step_hz,overfreq:cd.overfreq_limit_hz,jobs:1,ibr_step:0,out:'freqresponse_report.html'};
  var h='';
  F.forEach(function(sec){h+="<fieldset><legend>"+esc(sec[0])+"</legend>";
    sec[1].forEach(function(f){var id='cb-'+f[0], v=f[4];
      if(f[2]==='sel') h+="<label for='"+id+"'>"+esc(f[1])+"<select id='"+id+"' name='"+f[0]+"'>"+f[3].map(function(o){return "<option value='"+o[0]+"'"+(o[0]===v?' selected':'')+">"+esc(o[1])+"</option>";}).join('')+"</select></label>";
      else if(f[2]==='chk') h+="<label class='ck' for='"+id+"'><input type='checkbox' id='"+id+"' name='"+f[0]+"'"+(v?' checked':'')+">"+esc(f[1])+"</label>";
      else if(f[2]==='txt') h+="<label for='"+id+"'>"+esc(f[1])+"<input type='text' id='"+id+"' name='"+f[0]+"' value='"+esc(v)+"'></label>";
      else h+="<label for='"+id+"'>"+esc(f[1])+"<input type='number' id='"+id+"' name='"+f[0]+"' min='"+f[3][0]+"' max='"+f[3][1]+"' step='"+f[3][2]+"' value='"+(v===''||v===null||v===undefined?'':v)+"' inputmode='decimal'></label>";});
    h+="</fieldset>";});
  form.innerHTML=h;
  function val(n){var e=form.elements[n]; if(!e) return null; if(e.type==='checkbox') return e.checked; return e.value.trim();}
  function num(n){var v=val(n); return v===''||v===null?null:Number(v);}
  function build(){
    var ev=val('event'), a=['freqresponse-screen','run'], warn=[];
    var mwi=form.elements.mw; mwi.disabled=ev==='gen_trip';
    a.push('--event',ev);
    var bus=num('bus'); if(bus!==null&&bus!==EVBUS[ev]) a.push('--bus',bus);
    if(ev==='gen_trip'&&bus!==null&&(bus<30||bus>38)) warn.push('A unit trip needs a unit bus from 30 to 38.');
    if(ev!=='gen_trip'){var mw=num('mw'); if(mw===null) warn.push('Enter the event size in MW.'); else a.push('--mw',mw);
      if(ev==='load_trip'&&mw>EX.lt_cap_mw) warn.push('Load trips above about '+fx(EX.lt_cap_mw,0)+' MW exceed what generator 39 can serve before the event in this case.');}
    var st=num('ibr_step'); if(st!==null&&st!==0) a.push('--ibr-step',st);
    if(!val('scan')) a.push('--no-scan');
    if(!val('compare')) a.push('--no-compare');
    var j=num('jobs'); if(j!==null&&j!==1) a.push('--jobs',j);
    [['ibr_support','--ibr-support'],['h39','--h39']].forEach(function(p){var v=val(p[0]); if(v!==DFLT[p[0]]) a.push(p[1],v);});
    [['ibr_droop','--ibr-droop'],['ffr_mw','--ffr-mw'],['ffr_charge_mw','--ffr-charge-mw'],['ffr_bus','--ffr-bus'],['ffr_trigger','--ffr-trigger'],
     ['ffr_over_trigger','--ffr-over-trigger'],['storage_mw','--storage-mw'],['storage_bus','--storage-bus'],['storage_droop','--storage-droop'],
     ['load_damping','--load-damping'],['gov_deadband','--gov-deadband'],['ufls','--ufls'],['overfreq','--overfreq'],
     ['battery_mwh','--battery-mwh'],['battery_soc','--battery-soc'],['battery_hold','--battery-hold'],
     ['v_peak_watch','--v-peak-watch'],['v_peak_flag','--v-peak-flag'],['v_end_watch','--v-end-watch'],['v_end_flag','--v-end-flag']].forEach(function(p){
       var v=num(p[0]); if(v!==null&&Math.abs(v-DFLT[p[0]])>1e-9) a.push(p[1],v);});
    var sc=num('storage_charge_mw'); if(sc!==null) a.push('--storage-charge-mw',sc);
    var gh=num('gov_headroom'); if(gh!==null) a.push('--gov-headroom',gh);
    if(val('ibr_support')==='none'&&Math.abs((num('ibr_droop')||0)-DFLT.ibr_droop)>1e-9) warn.push('IBR droop applies only when IBR frequency support is droop.');
    if((num('battery_mwh')||0)>0&&!((num('ffr_mw')||0)>0||(num('ffr_charge_mw')||0)>0||(num('storage_mw')||0)>0||(num('storage_charge_mw')||0)>0)) warn.push('Battery energy needs an FFR or storage size.');
    if(num('v_peak_watch')>num('v_peak_flag')||num('v_end_watch')>num('v_end_flag')) warn.push('A voltage watch value must not be above its flag value.');
    var o=val('out')||'freqresponse_report.html'; if(o!==DFLT.out) a.push('--out',/\s/.test(o)?'"'+o+'"':o);
    if(val('json')) a.push('--json',o.replace(/\.html?$/i,'')+'.json');
    out.textContent=a.join(' ');
    var n=(val('scan')?140:10)+(val('compare')?4:0);
    note.textContent=(warn.length?'Check: '+warn.join(' ')+' ':'')+'This command runs about '+n+' simulations'+(val('scan')?' (about 10–20 minutes with 4 parallel simulations; each uses 0.3–0.5 GB of memory)':' (1–3 minutes)')+'. Options left at their defaults are not written.';
    note.className='note'+(warn.length?' warn':'');}
  form.elements.event.addEventListener('change',function(){var ev=val('event');
    form.elements.bus.value=EVBUS[ev]; if(ev==='gen_trip') form.elements.mw.value='';
    else if(!form.elements.mw.value) form.elements.mw.value=ev==='gen_loss'?800:500;});
  form.addEventListener('input',build); form.addEventListener('change',build); build();
  q('#cmd-copy').addEventListener('click',function(){var b=this, txt=out.textContent;
    function done(){b.textContent='Copied ✓';setTimeout(function(){b.textContent='Copy';},1600);}
    if(navigator.clipboard&&navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done,fallback); else fallback();
    function fallback(){var r=document.createRange();r.selectNodeContents(out);var sel=window.getSelection();sel.removeAllRanges();sel.addRange(r);
      try{document.execCommand('copy');done();}catch(e){b.textContent='Select and copy';}}});
})();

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
    ("BESS", "Battery energy storage system"),
    ("CSV", "Comma-separated values (spreadsheet file)"),
    ("FFR", "Fast frequency response: a fast, pre-set power change from a battery when frequency crosses a trigger"),
    ("GENROU", "Round-rotor synchronous machine model"),
    ("H", "Inertia constant, in seconds: stored rotating energy divided by the machine rating"),
    ("Hz, Hz/s", "Hertz; hertz per second"),
    ("IBR", "Inverter-based resource (for example solar, wind or battery storage connected through power electronics)"),
    ("IEEE", "Institute of Electrical and Electronics Engineers"),
    ("IEEEST", "IEEE power system stabilizer model"),
    ("IEEEX1", "IEEE type 1 excitation system model"),
    ("ISO", "Independent system operator"),
    ("MVA", "Megavolt-ampere (apparent power rating)"),
    ("Local RoCoF", "RoCoF of one bus's frequency rather than of the system's center of inertia"),
    ("MWh", "Megawatt-hour of energy: 1 MW for one hour, or 3,600 MW·s"),
    ("SOC", "State of charge: stored energy as a percentage of a battery's usable energy"),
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
    "Results use the center-of-inertia frequency of the synchronous machines in service. Local bus frequencies differ during the first second (see local RoCoF).",
    "Loads: constant current for active power and constant impedance for reactive power during the simulation (ANDES conversion). Constant-power loads are not offered: they failed numerically in testing.",
    "Load frequency damping is zero by default (conservative for the nadir). When set, it is represented as an equal per-unit damping on the synchronous machines in service, which has the same effect on the system frequency.",
    "Units are replaced by IBRs whole, in the order printed in Settings. An IBR keeps the unit's MVA rating and dispatch and has no inertia. Generator 39 is never replaced or tripped.",
    "IBR models: ANDES REGCA1 + REECA1 + REPCA1 (WECC generic models) with the ANDES example parameters; plant voltage control from the WECC Solar PV Plant Modeling and Validation Guideline (2019) example. Not any manufacturer's model.",
    "IBR droop (when on): plant-level droop with the set deadband, closed-loop time constant about 1 s, upward response limited to the set headroom. Grid-forming control is not modeled.",
    "Fast frequency response (FFR, when on): a dedicated battery modeled as five equal power steps switched on over the ramp time after the trigger delay. It discharges after under-frequency events (trigger below nominal) and, when a charge size is set (two-way FFR), charges after over-frequency events (trigger above nominal). The trigger is the center-of-inertia frequency, found from a first run without FFR (identical up to the trigger). Output held to the end of the run, or until the battery energy runs out when a battery energy is set; no current limits; no reactive power. Each step is a load-model device, so its power follows the load model with the bus voltage (constant current: power in proportion to voltage).",
    "Battery storage in droop mode (when on): a REGCA1 + REECA1 + REPCA1 plant with zero output before the event, on its own bus behind a step-up transformer (15 % on its rating). Closed-loop droop in both directions on its rating (the larger of the discharge and charge limits), with the set deadband and a closed-loop time constant of about 1 s; output limited to the discharge and charge limits. Reactive power is held constant (no voltage control; plant reactive-power control gains Kp = 1, Ki = 1), so the plant adds only its active-power droop. ANDES 2.0.0's REECA1 cannot charge (its lower active-current limit is fixed at zero), so the tool sets that limit to the negative current limit for this plant only. State of charge is assumed sufficient unless a battery energy is set; no inertia, no grid-forming control. Its own bus is excluded from the voltage checks.",
    "Battery energy (when set): one energy store shared by the FFR battery and the storage plant, with losses ignored. Energy available = capacity × state of charge (discharging) or capacity × (1 − state of charge) (charging). If it is used up within the simulated time, the battery is switched off from that moment. The hold-time check is separate arithmetic, not a simulation: time it can hold = energy available ÷ power at the end of the run, compared with the hold time asked for (15 minutes is a generic assumption, not a standard or market rule).",
    "Bus voltages: the highest voltage at the 39 network buses after the event and at the end of the run. Some buses of this case sit above 1.05 pu before any event, so the end check counts only buses that rose by more than 0.01 pu. This is a positive-sequence simulation with one-cycle steps: it does not show switching or other fast transient overvoltages, transformer saturation, capacitor or reactor switching, tap changers, or the tripping of equipment on high voltage.",
    "Local bus frequency is estimated from the machine speeds with the frequency divider formula (Milano and Ortega, IEEE Transactions on Power Systems, 2017), using series reactances and each machine's transient reactance. Local RoCoF is reported for information and does not change the result.",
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
           ("load_trip", "Scan: load trip"), ("compare", "Compare support"), ("units", "Unit trips"),
           ("validation", "Validation"), ("settings", "Settings & assumptions")]
    if not results["scans"]:
        nav = [n for n in nav if n[0] not in ("gen_loss", "load_trip")]
    if not results.get("compare"):
        nav = [n for n in nav if n[0] != "compare"]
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
    ] + ([] if "v_peak_watch_pu" not in crit else [
        ("Highest bus voltage after the event, watch / flag", f"{crit['v_peak_watch_pu']:.2f} / {crit['v_peak_flag_pu']:.2f} pu"),
        ("Highest bus voltage at the end, watch / flag", f"{crit['v_end_watch_pu']:.2f} / {crit['v_end_flag_pu']:.2f} pu "
         f"(buses that rose more than {V_RISE_PU:.2f} pu)"),
        ("Lowest bus voltage at the end, watch", f"below {LOW_V_PU:.2f} pu"),
    ]) + [        ("Nominal frequency", f"{crit['f_nominal_hz']:.0f} Hz"),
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
         "held to the end; discharges after under-frequency events"),
        ("Two-way FFR (charging)", "off" if not mod.get("ffr_charge_mw") else
         f"{mod['ffr_charge_mw']:,.0f} MW at bus {mod['ffr_bus']}; trigger {mod['ffr_over_trigger_hz']:.2f} Hz (generic); "
         "same delay and ramp; charges after over-frequency events"),
        ("Battery storage, droop", "off" if not (mod.get("storage_mw", 0) > 0 or mod.get("storage_charge_mw", -1) > 0) else
         f"at bus {mod['storage_bus']}; discharge limit {mod['storage_mw']:,.0f} MW, charge limit "
         f"{(mod['storage_mw'] if mod['storage_charge_mw'] < 0 else mod['storage_charge_mw']):,.0f} MW; "
         f"droop {mod['storage_droop_pct']:.1f} % on {max(mod['storage_mw'], mod['storage_mw'] if mod['storage_charge_mw'] < 0 else mod['storage_charge_mw']):,.0f} MW; "
         f"deadband {mod['storage_deadband_hz'] * 1000:.0f} mHz; both directions"),
        ("Battery energy check", "off" if not mod.get("battery_mwh") else
         f"{mod['battery_mwh']:,.0f} MWh shared by FFR and storage, {mod['battery_soc_pct']:g} % charged at the event; "
         f"should hold its end-of-run power for {mod['battery_hold_min']:g} min (generic)"),
        ("IBR replacement order", ", ".join(f"bus {b}" for b in results["order"])),
        ("Simulated time / event time / step", f"{mod['t_end_s']:.0f} s / {mod['t_event_s']:.1f} s / {mod['step_s'] * 1000:.1f} ms"),
        ("Case", escape(results["case"])),
        ("Software", f"{TOOL} {escape(results['version'])}, ANDES {escape(results['andes_version'])}, Python {escape(results['python'])}"),
        ("Created", escape(results["created_utc"])),
    ]

    # unit data for the map (from the case tables; generator 39's inertia as used)
    g = read_case()["GENROU"]
    units = {}
    for _, r in g.iterrows():
        b = int(r["bus"])
        units[str(b)] = {"mva": round(float(r["Sn"]), 1), "h": round(float(r["M"]) / 2, 2),
                         "mw": results.get("dispatch_mw", {}).get(str(b))}
    h39 = main.get("h39_s")
    if "39" in units and isinstance(h39, (int, float)) and h39 == h39:   # not None or NaN
        units["39"]["h"] = round(float(main["h39_s"]), 2)
    extra = json.dumps({"units": units, "defaults": Settings().to_dict(),
                        "v_rise_pu": V_RISE_PU,
                        "lt_cap_mw": round(max_load_trip_mw(read_case()), 1)},
                       separators=(",", ":")).replace("</", "<\\/")

    batt = []
    if mod.get("ffr_mw", 0) > 0 or mod.get("ffr_charge_mw", 0) > 0:
        batt.append("FFR battery " + " / ".join(x for x in (
            f"{mod['ffr_mw']:,.0f} MW discharge" if mod.get("ffr_mw", 0) > 0 else "",
            f"{mod['ffr_charge_mw']:,.0f} MW charge" if mod.get("ffr_charge_mw", 0) > 0 else "") if x))
    if mod.get("storage_mw", 0) > 0 or mod.get("storage_charge_mw", -1) > 0:
        batt.append(f"storage droop {max(mod['storage_mw'], mod['storage_charge_mw']):,.0f} MW")
    batt_sub = (" · " + escape("; ".join(batt))) if batt else ""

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
    all_recs += [c["record"] for c in results.get("compare") or []]
    freq = {"ok": 0, "watch": 0, "flag": 0, "not_solved": 0}
    for r in all_recs:
        freq[r["metrics"].get("freq_status") or r["metrics"]["status"]] += 1
    cnt = _status_counts(all_recs)
    not_solved = [r for r in all_recs if r["metrics"]["status"] == "not_solved"]
    skipped = ("".join(f"<li>{escape(r['event']['label'])}, {r['step']} unit(s) replaced "
                       f"({r['ibr_share_pct']:.1f}% IBR): simulation {escape(r['status_sim'].replace('_', ' '))}</li>"
                       for r in not_solved) or "<li>None</li>")

    volt_opts = ("<option value='vpeak'>Highest bus voltage (pu)</option><option value='vend'>Highest voltage "
                 "at the end (pu)</option><option value='rlocal'>Largest local RoCoF (Hz/s)</option>"
                 if "v_peak_watch_pu" in crit else "")

    def scan_view(kind, title, what):
        sc = next((x for x in results["scans"] if x["kind"] == kind), None)
        if sc is None:
            return ""
        return f"""<section class='view' data-v='{kind}'>
<div class='panel'><h2>{title}</h2>
<p class='note' style='margin-top:0'>{what} <span class='wide'>Columns: share of generation from IBRs (units replaced in the order in Settings). Rows: event size.</span><span class='narrow'>Rows: share of generation from IBRs (0% = no unit replaced, then one more unit per row, in the order in Settings). Columns: event size.</span> Each cell is one ANDES simulation; select a cell to see its frequency trace. Symbols: ✓ OK, ! watch, ✕ flag, – not solved (hatched); “sync” means a machine lost synchronism.</p>
<div class='htools'><label>Show <select aria-label='Value shown in the cells'>
<option value='margin'>Margin (Hz)</option><option value='extreme'>{'Nadir' if kind == 'gen_loss' else 'Zenith'} (Hz)</option>
<option value='rocof'>RoCoF (Hz/s)</option><option value='settle'>Settling (Hz)</option>{volt_opts}<option value='status'>Overall result</option></select></label></div>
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
<div class='grid2'><div class='panel'><h2>Frequency and voltage traces</h2><div class='chart hchart'></div><div class='vchart'></div></div>
<div class='panel hdet'></div></div></section>"""

    compare_html = "" if not results.get("compare") else f"""<section class='view' data-v='compare'>
<div class='panel'><h2>Compare support options: {escape(main['event']['label'])}</h2>
<p class='note' style='margin-top:0'>The main event ({main['step']} unit(s) replaced, {main['ibr_share_pct']:.1f}% IBR share) simulated once per option, with every other setting unchanged. “FFR + storage droop” is two battery blocks acting together, not one battery of either size. Circles mark each {'nadir' if main['event']['under'] else 'zenith'}.</p>
<div class='cchart' id='cmp-chart'></div></div>
<div class='panel'><h2>Results by option</h2><div class='tablewrap'><table><thead><tr><th>Option</th><th class='n'>{'Nadir' if main['event']['under'] else 'Zenith'} (Hz)</th><th class='n'>Margin (Hz)</th><th class='n'>RoCoF (Hz/s)</th><th class='n'>Settling (Hz)</th><th class='n'>Highest V, pu (bus)</th><th>Battery peak</th><th>Battery energy</th><th>Can hold</th><th>Frequency</th><th>Voltage</th></tr></thead><tbody id='cmp-body'></tbody></table></div>
<p class='note'>Battery energy: the energy moved in the {mod['t_end_s'] - mod['t_event_s']:.0f} s simulated after the event, then the energy needed for each minute at the end-of-run power. “Can hold” appears when a battery energy is set (<code>--battery-mwh</code>). One event on one test case: other events and settings can rank the options differently.</p></div></section>"""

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
<div class='sub'>Main event: {escape(main['event']['label'])} · {results['main_step']} unit(s) replaced by inverter-based resources (IBRs) · IBR frequency support: {escape(mod['ibr_support'])}{batt_sub} · {escape(results['created_utc'])}</div></div>
<div class='hbtns'><div class='theme' role='group' aria-label='Color theme'><button data-theme='auto' title='Follow the device setting'>Auto</button><button data-theme='light'>Light</button><button data-theme='dark'>Dark</button></div>
<div class='dbtns'><button class='dbtn' id='btn-main'>Show main event</button><button class='dbtn' id='btn-csv' title='Download all results as comma-separated values'>Download CSV</button><button class='dbtn pri' id='btn-print'>Print / PDF</button></div></div></div></div>
{banner}
<p class='kfor' id='kfor'></p><div class='kpis' id='kpis' aria-live='polite'></div>
<div class='views'>
<section class='view' data-v='overview'>
<div class='grid2'><div class='panel'><h2 id='ov-title'>Main event</h2><div class='chart' id='ov-chart'></div><div class='vchart'></div></div>
<div class='panel'><div class='phead'><h2>Network map</h2><div class='seg' role='group' aria-label='Map mode' id='map-mode'><button data-mode='event' aria-pressed='true'>Event</button><button data-mode='trips' aria-pressed='false' title='Mark every unit with its own trip result'>If each unit trips</button><button data-mode='volts' aria-pressed='false' title='Highest voltage at every bus after the event'>Bus voltage</button></div></div>{render_svg()}
<div class='lgd' id='map-lgd'><span><i class='sq'></i>Synchronous unit</span><span><i class='ib'></i>Unit replaced by an IBR</span><span><i class='ci'></i>Bus</span><span>Dashed line: transformer</span></div>
<p class='mapinfo' id='map-info' aria-live='polite'>Select a unit to see what happens if it trips; select bus 16 or 20 for the event scans.</p>
<p class='note' id='map-note'></p></div></div>
<div class='panel' id='ov-detail'></div>
<div class='panel'><h2>Results in this report</h2><p style='margin:0'>{cnt['ok']} OK · {cnt['watch']} watch · {cnt['flag']} flag · {cnt['not_solved']} not solved, out of {len(all_recs)} simulations (main event, every unit trip, the two scans and the comparison, when run). From the frequency checks alone: {freq['ok']} OK · {freq['watch']} watch · {freq['flag']} flag; any difference comes from the voltage and battery checks. Select a heat-map cell or a unit trip to see it here; <b>Show main event</b> returns.</p>
<div class='disc'>Screening only. Thresholds are generic values chosen for this tool, not the criteria of any independent system operator (ISO), regional transmission organization (RTO), utility, or regional underfrequency load shedding (UFLS) program. A flag or watch result means a detailed frequency study is warranted.</div></div>
</section>
{scan_view('gen_loss', 'Scan: generation loss (under-frequency)', f"A sudden loss of generation, represented as an equal load pickup at bus {next((x['bus'] for x in results['scans'] if x['kind'] == 'gen_loss'), '')}.")}
{scan_view('load_trip', 'Scan: load trip (over-frequency)', f"A large load (for example a data center) at bus {next((x['bus'] for x in results['scans'] if x['kind'] == 'load_trip'), '')} disconnects.")}
{compare_html}
<section class='view' data-v='units'>
<div class='panel'><h2>Unit trips</h2><p class='note' style='margin-top:0'>Each unit tripped on its own, with {results['main_step']} unit(s) replaced by IBRs. An IBR unit trip removes the IBR. Select a row for its trace.</p>
<div class='tablewrap'><table><thead><tr><th>Unit</th><th class='n'>MW</th><th class='n'>Nadir (Hz)</th><th class='n'>RoCoF (Hz/s)</th><th class='n'>Settling (Hz)</th><th class='n'>Margin (Hz)</th><th class='n'>Highest V (pu)</th><th>Result</th></tr></thead><tbody id='ut-body'></tbody></table></div></div>
<div class='grid2'><div class='panel'><h2>Frequency and voltage traces</h2><div class='chart' id='ut-chart'></div><div class='vchart'></div></div><div class='panel' id='ut-detail'></div></div>
</section>
<section class='view' data-v='validation'>
<div class='panel'><h2>Validation of the main event</h2>
<p class='note' style='margin-top:0'>Independent checks of the ANDES result. The low-order model is built from the case tables (one rotating mass, every governor, IBR and storage droop, the FFR battery) and uses only the power step from ANDES. It holds that step constant and has no voltage effects, so it usually shows a deeper nadir; the settling frequency should agree closely.</p>
<div class='tablewrap'><table><thead><tr><th>Check</th><th class='n'>Hand / low-order</th><th class='n'>ANDES</th><th class='n'>Difference</th></tr></thead><tbody>{valh}</tbody></table></div>
<p class='note'>The dashed line on the main event chart is the low-order model.</p></div>
</section>
<section class='view' data-v='settings'>
<div class='panel' id='cmdb'><h2>Build a run command</h2>
<p class='note' style='margin-top:0'>This page cannot run new simulations: they run in Python. Choose the event and options here, then copy the command and run it in a terminal where FreqResponse-Screen is installed (in Google Colab, start the line with <code>!</code>). The form starts with this report's settings.</p>
<form class='cform' onsubmit='return false'></form>
<div class='cout'><pre><code id='cmd-text'></code></pre><button type='button' class='dbtn pri' id='cmd-copy'>Copy</button></div>
<p class='note' id='cmd-note'></p></div>
<div class='grid2'><div class='panel'><h2>Screening criteria</h2>{_kv(crit_rows)}<p class='note'>Generic screening values chosen for this tool, user-editable. Not the criteria of any ISO, RTO, utility or regional UFLS program.</p></div>
<div class='panel'><h2>Model settings</h2>{_kv(mod_rows)}</div></div>
<div class='grid2'><div class='panel'><h2>IBR share by step</h2><div class='tablewrap'><table><thead><tr><th class='n'>Step</th><th>Units replaced (bus)</th><th class='n'>IBR share</th></tr></thead><tbody>{steps_tbl}</tbody></table></div>
<p class='note'>Share = dispatch of the replaced units / total pre-event generation.</p></div>
<div class='panel'><h2>Pre-event dispatch (MW)</h2><div class='tablewrap'><table><tbody>{disp}</tbody></table></div></div></div>
<div class='panel'><h2>Abbreviations and terms</h2><div class='tablewrap'><table class='gloss'><tbody>{''.join(f'<tr><td>{escape(a)}</td><td>{escape(b)}</td></tr>' for a, b in sorted(GLOSSARY, key=lambda x: x[0].lower()))}</tbody></table></div></div>
<div class='panel'><h2>Assumptions and limitations</h2><ul class='reasons'>{''.join(f'<li>{escape(a)}</li>' for a in ASSUMPTIONS)}</ul>
<h3>Simulations not solved</h3><ul class='reasons'>{skipped}</ul></div>
</section>
</div>
<div class='dfoot'>{footer_html}</div>
</div></div>
<script type='application/json' id='frs-data'>{data}</script>
<script type='application/json' id='frs-extra'>{extra}</script>
<script>{SCRIPT}</script>
</body></html>"""
