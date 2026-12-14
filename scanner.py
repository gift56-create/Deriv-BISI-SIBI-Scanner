import asyncio, json, time
from datetime import datetime
import websockets

URL = "wss://api.derivws.com/trading/v1/options/ws/public"
TIMEFRAMES = {"H1": 3600, "M15": 900}
COUNT = 100
MAX_SETUP_AGE = 24 * 3600

class DerivScanner:
    """Mobile UI adapter for the user's V3.4 first-purge scanner.

    The strategy conditions are retained here. Events are sent to the Kivy UI
    through a thread-safe queue.
    """
    def __init__(self, events, stop_event):
        self.events, self.stop_event = events, stop_event
        self.markets, self.data, self.setups = {}, {}, {}
        self.detected, self.signal_ids = set(), set()
        self.stats = {"BISI":0,"SIBI":0,"H1_CONFIRMED":0,"OB_PURGE":0,
                      "CISD":0,"FAILED_CISD":0,"SIGNALS":0}

    def log(self, msg):
        self.events.put(("log", f"[{datetime.now():%H:%M:%S}] {msg}"))

    def status(self, msg):
        self.events.put(("status", msg))

    def publish(self):
        self.events.put(("stats", {**self.stats, "markets":len(self.markets),
                                   "signals":self.stats["SIGNALS"]}))

    def closed(self, symbol, tf):
        d = self.data.get((symbol,tf), [])
        sec = TIMEFRAMES[tf]
        now = int(time.time())
        return [c for c in d if int(c["epoch"])+sec <= now]

    def direction(self, name):
        n=name.lower()
        return "BEARISH" if n.startswith("boom") else ("BULLISH" if n.startswith("crash") else None)

    def detect_h1(self, symbol):
        name=self.markets[symbol]; direction=self.direction(name)
        cs=self.closed(symbol,"H1")
        for i in range(2,len(cs)):
            a,b,c=cs[i-2:i+1]
            e1,e2,e3=map(lambda x:int(x["epoch"]),(a,b,c))
            key=(symbol,e1,e2,e3)
            if key in self.detected: continue
            self.detected.add(key)
            if time.time()-e3>MAX_SETUP_AGE: continue
            f=None
            if direction=="BEARISH" and float(c["high"])<float(a["low"]):
                f=("SIBI",float(c["high"]),float(a["low"]))
            elif direction=="BULLISH" and float(c["low"])>float(a["high"]):
                f=("BISI",float(a["high"]),float(c["low"]))
            if not f: continue
            typ,lo,hi=f; sid=(symbol,e3)
            if sid in self.setups: continue
            self.setups[sid]={"symbol":symbol,"name":name,"type":typ,"low":lo,"high":hi,
                "formation":e3,"stage":"WAIT_H1_RETEST","last_h1":e3,"h1":None,
                "ob":None,"ob_tried":False,"cisd":None,"extreme":None,"last":None,
                "frozen":False}
            self.stats[typ]+=1
            self.log(f"New {typ}: {name} | FVG {lo} - {hi}")

    def check_h1(self,s):
        for c in self.closed(s["symbol"],"H1"):
            e=int(c["epoch"])
            if e<=s["last_h1"] or e<=s["formation"]: continue
            s["last_h1"]=e
            hi,lo,cl=map(float,(c["high"],c["low"],c["close"]))
            tapped=hi>=s["high"] if s["type"]=="SIBI" else lo<=s["low"]
            rejected=s["low"]<cl<s["high"]
            if tapped and rejected:
                s["stage"]="WAIT_M15_OB"; s["h1"]=e
                self.stats["H1_CONFIRMED"]+=1
                self.log(f"H1 rejection confirmed: {s['name']} {s['type']}")
                return

    def find_ob(self,s):
        if s["ob_tried"]: return
        level=s["high"] if s["type"]=="SIBI" else s["low"]
        start=s["h1"]+3600
        for c in self.closed(s["symbol"],"M15"):
            e=int(c["epoch"])
            if e<start: continue
            o,cl,hi,lo=map(float,(c["open"],c["close"],c["high"],c["low"]))
            valid=(cl>o and hi>level) if s["type"]=="SIBI" else (cl<o and lo<level)
            if not valid: continue
            s["ob_tried"]=True
            s["ob"]={"epoch":e,"open":o,"high":hi,"low":lo}
            s["stage"]="WAIT_CISD"; self.stats["OB_PURGE"]+=1
            self.log(f"FIRST-PURGE OB: {s['name']} | open {o}")
            return

    def check_cisd(self,s):
        ob=s["ob"]
        cs=[c for c in self.closed(s["symbol"],"M15") if int(c["epoch"])>ob["epoch"]]
        if len(cs)<2: return
        for c in cs[:2]:
            o,cl= float(c["open"]),float(c["close"])
            ok=(cl<o and cl<ob["open"]) if s["type"]=="SIBI" else (cl>o and cl>ob["open"])
            if ok:
                s["stage"]="TRACK_FIB"; s["cisd"]=int(c["epoch"])
                s["extreme"]=float(c["low"] if s["type"]=="SIBI" else c["high"])
                s["last"]=c; self.stats["CISD"]+=1
                self.log(f"CISD CONFIRMED: {s['name']} — tracking Fibonacci")
                return
        s["stage"]="EXPIRED"; self.stats["FAILED_CISD"]+=1
        self.log(f"SETUP DEAD — first purge failed CISD: {s['name']}")

    def fib(self,s):
        if s["frozen"]: return
        cs=[c for c in self.closed(s["symbol"],"M15") if int(c["epoch"])>int(s["last"]["epoch"])]
        for c in cs:
            prev=s["last"]; hi,lo=float(c["high"]),float(c["low"])
            if s["type"]=="SIBI":
                if hi>float(prev["high"]): s["frozen"]=True
                elif lo<s["extreme"]: s["extreme"]=lo
            else:
                if lo<float(prev["low"]): s["frozen"]=True
                elif hi>s["extreme"]: s["extreme"]=hi
            s["last"]=c
            if s["frozen"]:
                ob=s["ob"]; d=(ob["high"]-s["extreme"]) if s["type"]=="SIBI" else (s["extreme"]-ob["low"])
                if d<=0: s["stage"]="EXPIRED"; return
                if s["type"]=="SIBI":
                    levels=(s["extreme"]+d*.618,s["extreme"]+d*.705,s["extreme"]-d*.27,s["extreme"]-d)
                else:
                    levels=(s["extreme"]-d*.618,s["extreme"]-d*.705,s["extreme"]+d*.27,s["extreme"]+d)
                key=(s["symbol"],s["type"],round(levels[0],5))
                if key in self.signal_ids: s["stage"]="EXPIRED"; return
                self.signal_ids.add(key); s["stage"]="SIGNAL_READY"
                self.stats["SIGNALS"]+=1
                self.log(f"QUALIFIED {s['type']} SIGNAL: {s['name']} | 0.618 {levels[0]:.5f} | 0.705 {levels[1]:.5f} | T1 {levels[2]:.5f} | T2 {levels[3]:.5f}")
                return

    def process(self):
        now=int(time.time())
        for s in list(self.setups.values()):
            if s["stage"] in ("EXPIRED","SIGNAL_READY"): continue
            if now-s["formation"]>MAX_SETUP_AGE:
                s["stage"]="EXPIRED"; continue
            stage=s["stage"]
            if stage=="WAIT_H1_RETEST": self.check_h1(s)
            elif stage=="WAIT_M15_OB": self.find_ob(s)
            elif stage=="WAIT_CISD": self.check_cisd(s)
            elif stage=="TRACK_FIB": self.fib(s)
        self.publish()

    def update(self,symbol,tf,candles):
        old={int(c["epoch"]):c for c in self.data.get((symbol,tf),[])}
        for c in candles: old[int(c["epoch"])]=c
        self.data[(symbol,tf)]=sorted(old.values(),key=lambda x:int(x["epoch"]))[-COUNT:]
        if tf=="H1": self.detect_h1(symbol)
        self.process()

    async def run(self):
        delay=5
        while not self.stop_event.is_set():
            try:
                await self.run_once()
            except Exception as e:
                if self.stop_event.is_set(): break
                self.log(f"Connection issue: {e}; reconnecting in {delay}s")
                self.status("RECONNECTING…")
                await asyncio.sleep(delay)
        self.status("STOPPED")
        self.log("Scanner stopped.")

    async def run_once(self):
        self.status("CONNECTING…")
        async with websockets.connect(URL,ping_interval=20,close_timeout=3,
                                      additional_headers=[("Origin","https://app.deriv.com")]) as ws:
            self.log("Connected to Deriv.")
            await ws.send(json.dumps({"active_symbols":"brief","req_id":1}))
            while not self.stop_event.is_set():
                msg=json.loads(await asyncio.wait_for(ws.recv(),timeout=20))
                if msg.get("req_id")==1:
                    if "error" in msg or "errors" in msg: raise RuntimeError(str(msg))
                    for m in msg.get("active_symbols",[]):
                        n=m.get("underlying_symbol_name","") or m.get("display_name","")
                        sym=m.get("underlying_symbol","") or m.get("symbol","")
                        if sym and n.lower().startswith(("boom","crash")): self.markets[sym]=n
                    break
            self.log(f"Market discovery complete: {len(self.markets)} pairs")
            if not self.markets: return
            reqmap={}; rid=1000
            for sym in self.markets:
                for tf,sec in TIMEFRAMES.items():
                    reqmap[rid]=(sym,tf)
                    await ws.send(json.dumps({"ticks_history":sym,"style":"candles",
                        "granularity":sec,"count":COUNT,"end":"latest","subscribe":1,"req_id":rid}))
                    rid+=1
                    await asyncio.sleep(.06)
            self.status("SCANNING")
            subs={}; loaded=set(); expected=len(reqmap)
            while not self.stop_event.is_set():
                try: msg=json.loads(await asyncio.wait_for(ws.recv(),timeout=1))
                except asyncio.TimeoutError: continue
                rid=msg.get("req_id"); stream=reqmap.get(rid)
                subid=(msg.get("subscription") or {}).get("id")
                if subid and stream: subs[subid]=stream
                if stream is None and subid: stream=subs.get(subid)
                if stream is None:
                    echo=msg.get("echo_req",{}); sym=echo.get("ticks_history")
                    tf={3600:"H1",900:"M15"}.get(echo.get("granularity"))
                    if sym and tf: stream=(sym,tf)
                if stream is None: continue
                sym,tf=stream
                candles=(msg.get("history") or {}).get("candles") or msg.get("candles")
                if candles:
                    self.update(sym,tf,candles); loaded.add((sym,tf))
                    if len(loaded)==expected: self.log("Historical candle load complete.")
                elif "ohlc" in msg:
                    self.update(sym,tf,[msg["ohlc"]])
        self.status("STOPPED")
