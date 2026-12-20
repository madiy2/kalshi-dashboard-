#!/usr/bin/env python3
"""Read-only Kalshi BTC 15m dashboard. Python 3, standard library only."""
import json, time, math, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from datetime import datetime

K="https://api.elections.kalshi.com/trade-api/v2"
C="https://api.exchange.coinbase.com/products/BTC-USD"
def get(url):
    req=Request(url,headers={"User-Agent":"BTC-Paper-Dashboard/1.0","Accept":"application/json"})
    with urlopen(req,timeout=12) as r: return json.load(r)
def num(x):
    try: return float(x) if x is not None and x!="" else None
    except (ValueError,TypeError): return None
def ema(a,n):
    v=a[0]; k=2/(n+1)
    for x in a[1:]: v=x*k+v*(1-k)
    return v
def snapshot():
    out={"time":time.time(),"errors":[]}
    try:
        ms=get(K+"/markets?series_ticker=KXBTC15M&status=open&limit=100")["markets"]
        now=time.time()
        def epoch(s): return datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()
        active=[m for m in ms if epoch(m["open_time"])<=now<epoch(m["close_time"])]
        if active:
            m=min(active,key=lambda m:epoch(m["close_time"]))
            out["market"]={"ticker":m["ticker"],"target":num(m.get("floor_strike")),
                "close":epoch(m["close_time"]),"rules":m.get("rules_primary",""),
                "yes":num(m.get("yes_ask_dollars")),"no":num(m.get("no_ask_dollars"))}
        else: out["errors"].append("No currently open Kalshi BTC 15m market found.")
    except Exception as e: out["errors"].append("Kalshi unavailable: "+str(e))
    try:
        candles=get(C+"/candles?granularity=60")
        # Coinbase candles: time, low, high, open, close, volume.
        now=time.time()
        candles=sorted([x for x in candles if x[0]+60<=now],key=lambda x:x[0])[-60:]
        if len(candles)<30: raise ValueError("Not enough closed candles")
        a=[x[4] for x in candles]; fast=ema(a,9); slow=ema(a,21)
        changes=[a[i]-a[i-1] for i in range(1,len(a))]
        gain=sum(max(x,0) for x in changes[-14:])/14
        loss=sum(max(-x,0) for x in changes[-14:])/14
        rsi=100-100/(1+gain/loss) if loss else (100 if gain else 50)
        out["spot"]={"price":a[-1],"fast":fast,"slow":slow,"rsi":rsi,"at":candles[-1][0]+60,
                     "closes":a[-30:],"vol":candles[-1][5]}
    except Exception as e: out["errors"].append("Coinbase unavailable: "+str(e))
    return out
HTML=r"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>BTC • Kalshi paper dashboard</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10151d;color:#e9eef5;font:16px system-ui,sans-serif}main{max-width:900px;margin:auto;padding:22px}h1{font-size:26px;margin:0 0 5px}h2{font-size:18px;margin:0 0 12px}p{line-height:1.5}.muted{color:#a6b4c6;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:16px 0}.card{background:#1b2431;border:1px solid #344154;border-radius:14px;padding:17px}.big{font-size:30px;font-weight:700;margin:6px 0}.up{color:#53d9a0}.down{color:#ff8585}.neutral{color:#f2c66d}button{background:#d8e8ff;color:#10213b;border:0;border-radius:8px;padding:10px 16px;cursor:pointer}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:9px;border-bottom:1px solid #344154}svg{width:100%;height:90px}a{color:#a9caff}.warn{color:#f2c66d}#status{white-space:pre-wrap}label{display:block;margin:10px 0}input{width:100%;padding:8px;border-radius:6px;border:1px solid #526278;background:#10151d;color:white}
</style></head><body><main>
<h1>BTC / Kalshi 15-minute monitor</h1><div class="muted">Read-only • paper research • refreshes every 15 seconds</div>
<div class="grid"><section class="card"><div class="muted">Market countdown</div><div id="clock" class="big">—</div><div id="ticker" class="muted">Loading</div></section>
<section class="card"><div class="muted">Kalshi target</div><div id="target" class="big">—</div><div id="diff" class="muted">Spot vs target</div></section>
<section class="card"><div class="muted">Coinbase BTC (last closed 1m)</div><div id="price" class="big">—</div><div id="age" class="muted"></div></section></div>
<section class="card"><h2>Momentum signal</h2><div id="signal" class="big neutral">WAIT</div><div id="why" class="muted">Waiting for data</div><svg viewBox="0 0 500 90" preserveAspectRatio="none"><polyline id="line" fill="none" stroke="#86baff" stroke-width="2"/></svg><div class="muted">Last 30 closed Coinbase minute candles</div></section>
<div class="grid"><section class="card"><h2>Indicators</h2><table><tr><td>EMA 9</td><td id="fast">—</td></tr><tr><td>EMA 21</td><td id="slow">—</td></tr><tr><td>RSI 14 (simple)</td><td id="rsi">—</td></tr></table></section>
<section class="card"><h2>Kalshi quotes</h2><table><tr><td>YES ask</td><td id="yes">—</td></tr><tr><td>NO ask</td><td id="no">—</td></tr></table><p class="muted">Ask prices are not model probabilities. Fees extra.</p></section></div>
<section class="card"><h2>Paper journal</h2><p class="muted">Record the current signal and later enter the official outcome. Stored only in this browser. No trades are placed.</p>
<button id="record">Record signal</button> <button id="export">Export CSV</button><p id="score" class="muted"></p><div id="journal"></div></section>
<p><button id="refresh">Refresh now</button></p><div id="status" class="muted"></div>
<p class="muted warn">Experimental heuristic, not a validated probability or trading recommendation. Coinbase is not the CF BRTI settlement index. Kalshi uses the contract's specified averaging and rules. Data can be delayed; fees and spreads matter. You can lose the entire stake.</p>
<details><summary>Market rules</summary><p id="rules" class="muted"></p></details>
</main><script>
const $=id=>document.getElementById(id);
const money=n=>n==null?'—':'$'+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const cents=n=>n==null?'—':(n*100).toFixed(1)+'¢';
let current=null,signal='WAIT',busy=false;
let journal=[];try{journal=JSON.parse(localStorage.getItem('btc-paper-journal')||'[]')}catch(e){}
function save(){try{localStorage.setItem('btc-paper-journal',JSON.stringify(journal))}catch(e){}}
function renderJournal(){
 let wins=journal.filter(r=>r.result&&r.signal===r.result).length;
 let graded=journal.filter(r=>r.result).length;
 $('score').textContent=graded?`${wins}/${graded} correct (${(100*wins/graded).toFixed(1)}%) — small, self-selected sample`:'No graded predictions yet.';
 const box=$('journal');box.replaceChildren();
 journal.slice().reverse().forEach(r=>{
 let d=document.createElement('div');d.className='muted';d.style.padding='8px 0';
 d.textContent=r.ticker+' • '+r.signal+' • '+new Date(r.time*1000).toLocaleTimeString()+' ';
 let sel=document.createElement('select');['','UP','DOWN'].forEach(v=>{let o=document.createElement('option');o.value=v;o.textContent=v||'Outcome?';sel.append(o)});sel.value=r.result||'';sel.onchange=()=>{r.result=sel.value;save();renderJournal()};d.append(sel);box.append(d);
 });
}
function tick(){let m=current?.market;if(!m){$('clock').textContent='—';return}let s=Math.max(0,Math.ceil(m.close-Date.now()/1000));$('clock').textContent=Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
async function refresh(){
 if(busy)return;busy=true;
 try{
 let res=await fetch('/data',{cache:'no-store'});if(!res.ok)throw Error('Local server error');
 let d=await res.json();current=d;let m=d.market,s=d.spot;
 $('ticker').textContent=m?.ticker||'No active market';$('target').textContent=money(m?.target);
 $('yes').textContent=cents(m?.yes);$('no').textContent=cents(m?.no);$('rules').textContent=m?.rules||'See the market on Kalshi.';
 $('price').textContent=money(s?.price);$('fast').textContent=money(s?.fast);$('slow').textContent=money(s?.slow);$('rsi').textContent=s?s.rsi.toFixed(1):'—';
 let age=s?Math.round(Date.now()/1000-s.at):null;
 $('age').textContent=age==null?'No spot data':`Candle closed ${age}s ago`;
 let delta=m?.target!=null&&s?s.price-m.target:null;
 $('diff').textContent=delta==null?'Target unavailable':`Spot minus target: ${delta>=0?'+':''}${money(delta)}`;
 signal='WAIT';let why='Missing or stale data; no signal.';
 if(m&&s&&delta!=null&&age<120&&m.close>Date.now()/1000){
 let up=s.fast>s.slow&&s.rsi>50&&delta>0,down=s.fast<s.slow&&s.rsi<50&&delta<0;
 signal=up?'UP BIAS':down?'DOWN BIAS':'WAIT';
 why=up?'EMA, RSI and spot vs target agree upward.':down?'EMA, RSI and spot vs target agree downward.':'Indicators disagree or price is at target.';
 }
 $('signal').textContent=signal;$('signal').className='big '+(signal==='UP BIAS'?'up':signal==='DOWN BIAS'?'down':'neutral');$('why').textContent=why;
 if(s){let a=s.closes,lo=Math.min(...a),hi=Math.max(...a);$('line').setAttribute('points',a.map((v,i)=>`${i*500/(a.length-1)},${85-80*(v-lo)/(hi-lo||1)}`).join(' '))}else $('line').setAttribute('points','');
 $('status').textContent='Updated '+new Date().toLocaleTimeString()+(d.errors.length?'\n'+d.errors.join('\n'):'');tick();
 }catch(e){current=null;signal='WAIT';$('signal').textContent='OFFLINE';$('signal').className='big neutral';$('why').textContent='Refresh failed; displayed values may be stale.';$('status').textContent=String(e)}
 finally{busy=false}
}
$('record').onclick=()=>{if(!current?.market||!current?.spot||!['UP BIAS','DOWN BIAS'].includes(signal)||Date.now()/1000>=current.market.close||Date.now()/1000-current.spot.at>=120){$('status').textContent='No fresh directional signal to record.';return}let m=current.market;if(journal.some(r=>r.ticker===m.ticker)){$('status').textContent='Already recorded this market.';return}journal.push({ticker:m.ticker,time:Date.now()/1000,signal:signal.split(' ')[0],target:m.target,spot:current.spot.price,result:''});save();renderJournal()};
$('export').onclick=()=>{let rows=[['ticker','time_unix','signal','target','spot','result'],...journal.map(r=>[r.ticker,r.time,r.signal,r.target,r.spot,r.result])];let blob=new Blob([rows.map(r=>r.join(',')).join('\n')],{type:'text/csv'});let u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='btc-paper-journal.csv';a.click();URL.revokeObjectURL(u)};
$('refresh').onclick=refresh;renderJournal();refresh();setInterval(refresh,15000);setInterval(tick,1000);
</script></body></html>"""
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/":
            b=HTML.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
        elif self.path=="/data":
            b=json.dumps(snapshot()).encode(); self.send_response(200); self.send_header("Content-Type","application/json")
        else:
            self.send_error(404); return
        self.send_header("Cache-Control","no-store"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self,*args): pass
if __name__=="__main__":
    server=ThreadingHTTPServer(("127.0.0.1",8765),Handler)
    print("Open http://127.0.0.1:8765 in your browser. Ctrl+C stops the dashboard.",flush=True)
    threading.Timer(1,lambda:webbrowser.open("http://127.0.0.1:8765")).start()
    try: server.serve_forever()
    except KeyboardInterrupt: server.server_close()
