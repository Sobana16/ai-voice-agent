"""Backend APIs + SQLite. Standard library only:  python3 server.py  ->  http://localhost:8000"""
import json, os, re, sqlite3, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

os.chdir(os.path.dirname(os.path.abspath(__file__)))
import llm, engine

llm.load_env()
DB = os.environ.get("DB_PATH", "calls.db")
LOCK = threading.Lock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(phone TEXT PRIMARY KEY, facts TEXT, lang TEXT, dnc INTEGER DEFAULT 0, updated REAL);
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, phone TEXT, direction TEXT, status TEXT, started REAL, ended REAL,
  outcome TEXT, failure TEXT, grade TEXT, score INTEGER, summary TEXT, state TEXT, audio TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, call_id INTEGER, role TEXT, text TEXT, at REAL, meta TEXT);
"""


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def rules():
    return json.load(open("rules.json", encoding="utf-8"))


def add_msg(c, call_id, role, text, meta=""):
    c.execute("INSERT INTO messages(call_id,role,text,at,meta) VALUES(?,?,?,?,?)", (call_id, role, text, time.time(), meta))


def save(c, call_id, state, cfg):
    q = engine.qualify(state["facts"], cfg)
    c.execute("UPDATE calls SET state=?,status=?,outcome=?,failure=?,grade=?,score=?,summary=?,ended=? WHERE id=?",
              (json.dumps(state, ensure_ascii=False), "completed" if state["ended"] else "in_progress", state["outcome"],
               state["failure"], q["grade"], q["score"], engine.summary(state, cfg), time.time() if state["ended"] else None, call_id))
    phone = c.execute("SELECT phone FROM calls WHERE id=?", (call_id,)).fetchone()["phone"]
    c.execute("INSERT INTO customers(phone,facts,lang,dnc,updated) VALUES(?,?,?,?,?) ON CONFLICT(phone) DO UPDATE SET "
              "facts=excluded.facts, lang=excluded.lang, dnc=max(dnc,excluded.dnc), updated=excluded.updated",
              (phone, json.dumps({k: v for k, v in state["facts"].items() if k != "callback_time"}, ensure_ascii=False),
               state["lang"], int(state["outcome"] == "do_not_call"), time.time()))


def view(c, call_id):
    row = c.execute("SELECT * FROM calls WHERE id=?", (call_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["state"] = json.loads(d["state"])
    d["duration"] = round((d["ended"] or time.time()) - d["started"])
    d["messages"] = [dict(m) for m in c.execute("SELECT role,text,at,meta FROM messages WHERE call_id=? ORDER BY id", (call_id,))]
    return d


def start_call(c, phone, direction, lang):
    cfg = rules()
    cust = c.execute("SELECT * FROM customers WHERE phone=?", (phone,)).fetchone()
    if cust and cust["dnc"] and direction == "outbound":
        return {"error": "This number is on the do-not-call list."}
    state = engine.new_state(direction, cust["lang"] if cust else lang, json.loads(cust["facts"]) if cust else None)
    call_id = c.execute("INSERT INTO calls(phone,direction,status,started,state) VALUES(?,?,?,?,'{}')",
                        (phone, direction, "in_progress", time.time())).lastrowid
    reply = engine.start(state, cfg)
    add_msg(c, call_id, "agent", reply)
    save(c, call_id, state, cfg)
    return {"id": call_id, "reply": reply, "call": view(c, call_id)}


def do_turn(c, call_id, body):
    cfg = rules()
    call = view(c, call_id)
    if not call:
        return None
    state, event, text = call["state"], body.get("event"), str(body.get("text", ""))[:500]
    if state["ended"]:
        return {"reply": "", "call": call}
    meta = event or ""
    if body.get("interrupted"):
        state["interruptions"] += 1
        meta = "barge-in"
    add_msg(c, call_id, "customer", text or f"({event})", meta)
    reply = engine.turn(state, text, cfg, event)
    add_msg(c, call_id, "agent", reply, state["engine"])
    save(c, call_id, state, cfg)
    return {"reply": reply, "call": view(c, call_id)}


def hang_up(c, call_id, reason):
    call = view(c, call_id)
    if not call:
        return None
    state = call["state"]
    if not state["ended"]:
        state.update(ended=True, outcome="dropped", failure=reason or "call disconnected before completion")
        save(c, call_id, state, rules())
    return {"call": view(c, call_id)}


def stats(c):
    rows = [dict(r) for r in c.execute("SELECT id,phone,direction,status,started,ended,outcome,failure,grade,score,summary,audio FROM calls ORDER BY id DESC")]
    for r in rows:
        r["duration"] = round((r["ended"] or time.time()) - r["started"])
    done = [r for r in rows if r["status"] == "completed"]
    count = lambda key: {v: sum(1 for r in done if r[key] == v) for v in sorted({r[key] for r in done if r[key]})}
    return {"total": len(rows), "completed": len(done), "avg_duration": round(sum(r["duration"] for r in done) / len(done)) if done else 0,
            "outcomes": count("outcome"), "grades": count("grade"), "failures": count("failure"), "calls": rows}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, ctype="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 15_000_000:
            raise ValueError("body too large")
        return self.rfile.read(n)

    def route(self, method):
        path = urlparse(self.path).path
        m = re.fullmatch(r"/api/calls/(\d+)(/turn|/end|/audio)?", path)
        with LOCK:
            c = db()
            try:
                if method == "GET" and path == "/":
                    return self.send(200, open("static/index.html", "rb").read(), "text/html; charset=utf-8")
                if method == "GET" and path == "/api/stats":
                    return self.send(200, stats(c))
                if method == "GET" and path == "/api/rules":
                    return self.send(200, rules())
                if method in ("POST", "PUT") and self.headers.get("X-App") != "voice-agent":
                    return self.send(403, {"error": "missing X-App header"})
                if method == "PUT" and path == "/api/rules":
                    new = json.loads(self.body())
                    missing = set(rules()) - set(new)
                    if missing:
                        return self.send(400, {"error": f"missing keys: {sorted(missing)}"})
                    json.dump(new, open("rules.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                    return self.send(200, {"ok": True})
                if method == "POST" and path == "/api/calls":
                    b = json.loads(self.body())
                    phone = re.sub(r"[^\d+]", "", str(b.get("phone", ""))) or "unknown"
                    out = start_call(c, phone, "outbound" if b.get("direction") == "outbound" else "inbound",
                                     "ta" if b.get("lang") == "ta" else "en")
                    c.commit()
                    return self.send(409 if "error" in out else 200, out)
                if m:
                    cid, action = int(m.group(1)), m.group(2)
                    out = None
                    if method == "GET" and not action:
                        out = view(c, cid)
                    elif method == "GET" and action == "/audio":
                        f = f"recordings/call_{cid}.webm"
                        if os.path.exists(f):
                            return self.send(200, open(f, "rb").read(), "audio/webm")
                    elif method == "POST" and action == "/turn":
                        out = do_turn(c, cid, json.loads(self.body()))
                    elif method == "POST" and action == "/end":
                        out = hang_up(c, cid, json.loads(self.body() or b"{}").get("reason"))
                    elif method == "POST" and action == "/audio" and view(c, cid):
                        os.makedirs("recordings", exist_ok=True)
                        open(f"recordings/call_{cid}.webm", "wb").write(self.body())
                        c.execute("UPDATE calls SET audio=? WHERE id=?", (f"/api/calls/{cid}/audio", cid))
                        out = {"ok": True}
                    c.commit()
                    if out is not None:
                        return self.send(200, out)
                return self.send(404, {"error": "not found"})
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            finally:
                c.close()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Open http://localhost:{port}   LLM: {'ON' if llm.enabled() else 'OFF (rules only - set LLM_API_KEY in .env)'}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
