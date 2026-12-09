#!/usr/bin/env python3
"""Fahrplan der Kundenseite aus dem empiria-Dashboard übernehmen (Projekt SV Akademie, id 1) – Muster: Repo vvde.

Eine Quelle, nichts doppelt pflegen (Daniel, 09.12.2026): Der Plan wird im Dashboard gepflegt (projekt_straenge,
projekt_pakete, aufgaben, projekt_ereignisse). Dieses Skript
  1. lässt die Dashboard-Logik (assets/projekte-crm.js) in einem unsichtbaren Chrome mit den echten Daten laufen,
     nimmt die fertigen Plandaten ab und schreibt sie nach entwicklung-empiria/assets/projekte/ziel-daten.js
     (window.ZIEL_DATEN, window.PROJEKT mit Stand = heute),
  2. übernimmt den Plan-Baustein des Dashboards (assets/ubahn-plan.js/.css) nach entwicklung-empiria/assets/projekte/,
     damit Kundenseite und Dashboard gleich zeichnen. Ergänzt wird nur die Regel für die Kopfleiste der Kundenseite.
Intern bleibt intern: Linien „Projektmanagement“ und „Innovation“ werden entfernt (falls vorhanden).

Läuft nur auf Daniels Always-on-Mac (Datenbank über ~/AlwaysOn/supabase/sql.py).
Aufruf:  python3 werkzeuge/plan_aus_dashboard.py   – danach Seiten bauen (entwicklung_empiria.py), committen, pushen.
"""
import datetime, functools, html as h, http.server, json, os, re, shutil, subprocess, sys, threading

PROJEKT = 1
HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
ZIEL = os.path.join(REPO, "entwicklung-empiria", "assets", "projekte")
DASH = os.path.expanduser("~/Projekte/empiria-dashboard")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
INTERN = re.compile(r"projektmanagement|innovation", re.I)
sys.path.insert(0, os.path.expanduser("~/AlwaysOn/supabase"))
import sql  # noqa: E402


def daten():
    d = {"projekte": sql.ausfuehren(f"select * from projekte where id={PROJEKT}")}
    for t in ["projekt_straenge", "aufgaben", "projekt_pakete", "projekt_ereignisse", "projekt_beteiligte", "projekt_punkte", "projekt_verlauf"]:
        d[t] = sql.ausfuehren(f"select * from {t} where projekt_id={PROJEKT}") or []
    d["kontakte"] = []; d["vorlagen"] = []
    return d


def seite(d):
    s = open(os.path.join(DASH, "strategie/projekte.html"), encoding="utf-8").read()
    js = json.dumps(d, ensure_ascii=False, default=str).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    mock = ("<script>var DATEN=" + js + ";function kette(tab){var einzel=false;var p=new Proxy(function(){},{get:function(o,k){"
            "if(k==='then')return function(a,b){var x=DATEN[tab]||[];return Promise.resolve({data:einzel?(x[0]||null):x,error:null}).then(a,b)};"
            "return function(){if(k==='single'||k==='maybeSingle')einzel=true;return p}}});return p}"
            "window.empiriaDb={auth:{getSession:function(){return Promise.resolve({data:{session:{user:{email:'x'}}}})},"
            "onAuthStateChange:function(){return {data:{subscription:{unsubscribe:function(){}}}}}},from:kette,rpc:function(){return Promise.resolve({data:null})}};</script>")
    s, n = re.subn(r'<script src="/assets/vendor/supabase.js[^"]*"></script>\s*<script src="/assets/db.js[^"]*"></script>', lambda m: mock, s)
    if not n:
        sys.exit("Anmeldung im Dashboard (supabase.js/db.js) nicht gefunden – projekte.html hat sich geändert.")
    # Plandaten abnehmen, bevor der Plan sie beim Zeichnen verändert
    fang = ("<script>(function(){var o=window.UBahnPlan;window.UBahnPlan=function(w,D,O){if(!document.getElementById('plan-export')){"
            "var p=document.createElement('pre');p.id='plan-export';p.textContent=JSON.stringify(D);document.body.appendChild(p);}return o(w,D,O);};})();</script>")
    return re.sub(r'(<script src="/assets/ubahn-plan\.js[^"]*"></script>)', lambda m: m.group(1) + fang, s)


class Leise(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def abnehmen(seite_html):
    datei = os.path.join(DASH, "zz-plan-export.html")
    open(datei, "w", encoding="utf-8").write(seite_html)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Leise, directory=DASH))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/zz-plan-export.html#p={PROJEKT}"
        out = subprocess.run([CHROME, "--headless", "--disable-gpu", "--virtual-time-budget=10000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=120).stdout
    finally:
        srv.shutdown(); os.remove(datei)
    m = re.search(r'<pre id="plan-export">(.*?)</pre>', out, re.S)
    if not m:
        sys.exit("Plandaten nicht gefunden – lädt die Projektseite im Dashboard?")
    return json.loads(h.unescape(m.group(1)))


def bereinigen(D):
    weg = {s["id"] for s in D["straenge"] if INTERN.search(s.get("label", "") or "")}
    D["straenge"] = [s for s in D["straenge"] if s["id"] not in weg]
    raus = {s["id"] for s in D["schritte"] if s.get("strang") in weg}
    D["schritte"] = [s for s in D["schritte"] if s["id"] not in raus]
    D["dauer"] = [s for s in D.get("dauer", []) if s.get("strang") not in weg]
    for s in D["schritte"]:
        s["aufgaben"] = None   # Aufgabenlisten der Pakete bleiben im Dashboard – auf der Kundenseite wären es Häkchen ohne Wirkung
        s["braucht"] = [b for b in s.get("braucht") or [] if b not in raus]
        s["einfluss"] = [b for b in s.get("einfluss") or [] if b not in raus]
    for m in D["meilensteine"]:
        m["braucht"] = [b for b in m.get("braucht") or [] if b not in raus]
    return D


def baustein():
    shutil.copyfile(os.path.join(DASH, "assets/ubahn-plan.js"), os.path.join(ZIEL, "ubahn-plan.js"))
    css = open(os.path.join(DASH, "assets/ubahn-plan.css"), encoding="utf-8").read()
    css += "\n/* Kundenseite: Kopfleiste der Seite tritt in der vollen Breite zurück (ergänzt von werkzeuge/plan_aus_dashboard.py) */\n"
    css += "html.ub-weit-offen .site-header{display:none!important}\n"
    open(os.path.join(ZIEL, "ubahn-plan.css"), "w", encoding="utf-8").write(css)


if __name__ == "__main__":
    d = daten()
    projekt = d["projekte"][0]
    D = bereinigen(abnehmen(seite(d)))
    ps = projekt.get("projektseite") or {}
    kopf = {"name": projekt["name"], "stand": datetime.date.today().strftime("%d.%m.%Y"), "kompakt": bool(ps.get("kompakt"))}
    with open(os.path.join(ZIEL, "ziel-daten.js"), "w", encoding="utf-8") as f:
        f.write("/* erzeugt von werkzeuge/plan_aus_dashboard.py aus dem empiria-Dashboard – nicht von Hand ändern */\n")
        f.write("window.PROJEKT = " + json.dumps(kopf, ensure_ascii=False) + ";\n")
        f.write("window.ZIEL_DATEN = " + json.dumps(D, ensure_ascii=False, indent=1) + ";\n")
    baustein()
    print(f"ziel-daten.js geschrieben: {len(D['schritte'])} Schritte, {len(D.get('dauer', []))} Dauerthemen, {len(D['meilensteine'])} Meilensteine, "
          f"{len(D['straenge'])} Stoßrichtungen ({', '.join(s['label'] for s in D['straenge'])}), Gremientermine: {len(D.get('termine', []))}; "
          "Plan-Baustein aus dem Dashboard übernommen")
