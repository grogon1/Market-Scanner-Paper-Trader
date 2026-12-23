"use strict";
// Keep the normalized ID, not text or timestamp, as the event identity.
function dedupeEvents(events) {
  return [...new Map(events.filter(e => typeof e?.id === "string" && e.id.length > 0).map(e => [e.id,e])).values()];
}
if (typeof module !== "undefined") module.exports = {dedupeEvents};
if (typeof document !== "undefined") {
 const el = id => document.getElementById(id);
 const money = n => Number(n).toLocaleString("en",{maximumFractionDigits:2,minimumFractionDigits:2});
 function rows(id,data,keys) {
  const body=el(id);
  body.replaceChildren(...data.map(row=>{
   const tr=document.createElement("tr");
   for(const key of keys){
    const td=document.createElement("td");
    td.textContent=row[key] == null ? "—":typeof row[key]==="number"?money(row[key]):String(row[key]);
    tr.append(td);
   }
   return tr;
  }));
  if(!data.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=keys.length;td.textContent="No records";tr.append(td);body.append(tr)}
 }
 function renderCurve(points){
  const svg=el("curve"), ns="http://www.w3.org/2000/svg";
  svg.replaceChildren();
  const values=points.map(p=>Number(p.equity)).filter(Number.isFinite);
  const low=Math.min(...values), high=Math.max(...values);
  if(!values.length)return;
  const scale=Math.max(high-low,1), x=i=>76+i*650/Math.max(values.length-1,1), y=v=>183-(v-low)*145/scale;
  function shape(tag,attrs,text){
   const node=document.createElementNS(ns,tag);
   Object.entries(attrs).forEach(([k,v])=>node.setAttribute(k,String(v)));
   if(text!==undefined)node.textContent=text;
   svg.append(node);
  }
  for(const v of [low,low+scale/2,low+scale]){
   shape("line",{x1:76,x2:726,y1:y(v),y2:y(v),class:"curve-grid"});
   shape("text",{x:5,y:y(v)+4,class:"curve-label"},money(v));
  }
  shape("polyline",{points: values.map((v,i)=>x(i)+","+y(v)).join(" "),class:"curve-line"});
  shape("circle",{cx:x(values.length-1),cy:y(values.at(-1)),r:4,fill:"#10b981"});
  shape("text",{x:76,y:211,class:"curve-label"},"First mark");
  shape("text",{x:670,y:211,class:"curve-label"},"Latest");
 }
 function render(data){
  const events=dedupeEvents(data.events);
  el("equity").textContent=money(data.equity);
  el("cash").textContent=money(data.cash);
  el("eventCount").textContent=String(events.length);
  el("tradeCount").textContent=String(data.trades.length);
  el("alertBadge").textContent=String(events.length);
  rows("events",events,["title","status","kind","asset","reason"]);
  rows("positions",data.positions,["asset","direction","entry","mark"]);
  rows("trades",data.trades,["asset","direction","entry","exit","pnl","reason"]);
  renderCurve(data.curve);
 }
 let loading=false;
 async function refresh(){
  if(loading)return;
  loading=true;
  try {
   const r=await fetch("/api/state",{cache:"no-store"});
   if(!r.ok)throw Error("HTTP "+r.status);
   render(await r.json()); el("error").textContent="";
  }catch(e){el("error").textContent="Unable to load paper state";}
  finally{loading=false;}
 }
 refresh();setInterval(refresh,5000);
}
