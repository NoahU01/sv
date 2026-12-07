#!/usr/bin/env python3
"""Strategieworkshop SV Akademie – Projektplan zum Anpinnen (Daniel, 07.12.2026).

Zwei PDFs im Corporate Design der SV (Muster: werkzeuge/onepager_plan.py, Abteilungsbesprechung 11/2026):
  1  Arbeitsblatt A3 quer: das Raster des Fahrplans ohne Inhalt – links Stoßrichtungen und Stränge,
     nach rechts „bis Dezember 2026“ und die Monate Januar bis Dezember 2027, oben die Monatsnamen.
  2  Karten zum Anpinnen, A4 hoch zum Ausschneiden: Monate, Stoßrichtungen und Stränge (drei je Blatt),
     Meilensteine und Arbeitspakete (zwei je Blatt, A5), Statustermine als Kreise, leere Karten.

Schriftsystem (wie Abteilungsbesprechung, 1:1):
  SV Head (Sparkasse Head)  – Überschrift im roten Balken; auf den Karten eine Größe für den Kartentitel (34 pt, Kreise 20 pt)
  SV Text Lt / Rg           – Text 11 pt (Lt), Zeile über dem Titel und Zeitraum 12 pt (Rg, Grau)
  Farben: Schwarz, ein Grau (#666666), SV-Rot nur im Kopfbalken; Stoßrichtungen in den SV-Akzentfarben
  (Steuerung & Strategie als begleitende Linie in Grau).

Quelle: empiria-Dashboard (Projekt 1). Die Schriften sind lizenziert und werden nur eingebettet.
Aufruf:  python3 werkzeuge/workshop_projektplan.py [zielordner]
"""
import base64, datetime as dt, html, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path.home() / "AlwaysOn/supabase"))
import sql  # noqa: E402
import fitz  # noqa: E402

HIER = Path(__file__).resolve().parent
P = 1
SCHRIFTEN = Path.home() / "nextcloud_EMP/empiria GmbH - Intern/Webseiten/Web_AVRG/entwicklung/schriften"
LOGO = (HIER / "sv-logo.svg").read_text()
ROT, SCHWARZ, TEXT, GRAU, LINIE, RASTER = "#EE0000", "#000000", "#444444", "#666666", "#E3E3E3", "#E9E9E9"
FARBEN = ["#9B348E", "#2C57D2", "#00ACD3"]   # wie Abteilungsbesprechung: Digitalisierung, USP Mensch, Sichtbarkeit & Außenwirkung
BEGLEITEND = GRAU                             # Steuerung & Strategie
ORDNER = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else Path.home() / (
    "nextcloud_EMP/empiria GmbH - Intern/claude/Ausarbeitungen/01 Projekte/empiria – SV Akademie/Strategieklausur 12-2026")
HEUTE = dt.date.today()
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def e(t):
    return html.escape(str(t or ""))


def d(s):
    return dt.date.fromisoformat(str(s)[:10]) if s else None


def datum(s):
    return d(s).strftime("%d.%m.%Y")


straenge = sql.ausfuehren(f"select id, titel, eltern_id, reihenfolge, verantwortlich from projekt_straenge where projekt_id={P} order by reihenfolge")
pakete = sql.ausfuehren(f"select id, titel, ziel, strang_id, beginnt_am, faellig_am, ohne_name, reihenfolge from projekt_pakete where projekt_id={P}")
gates = sql.ausfuehren(f"select id, titel, faellig_am, beschreibung from aufgaben where projekt_id={P} and art='projektgate' order by faellig_am")


def name(s):
    return s["titel"].split(" ", 1)[1] if s["titel"][:2].isdigit() else s["titel"]


def kurz(s):
    w = [x for x in re.sub(r"&|\bund\b", " ", name(s)).split() if x]
    return (w[0][0] + w[1][0]).upper() if len(w) > 1 else w[0][:2].upper()


def reihe(liste):
    return sorted(liste, key=lambda s: (s["reihenfolge"] or 0, s["id"]))


# Stoßrichtungen in der Reihenfolge des Fahrplans: die drei unter „Vision & Strategie umsetzen“, dann Steuerung & Strategie
oben = []
for top in reihe([s for s in straenge if s["eltern_id"] is None]):
    if "vision" in top["titel"].lower():      # Gruppe: ihre Kinder sind die Stoßrichtungen
        oben += reihe([s for s in straenge if s["eltern_id"] == top["id"]])
    else:
        oben.append(top)
for i, s in enumerate(oben):
    s["_farbe"] = FARBEN[i] if i < len(FARBEN) else BEGLEITEND
    s["_linien"] = reihe([k for k in straenge if k["eltern_id"] == s["id"]]) or [s]
STRANG = {}
for s in oben:
    for k in s["_linien"]:
        STRANG[k["id"]] = (s, k)


def kicker_paket(p):
    s, k = STRANG[p["strang_id"]]
    return name(s) if k is s else f"{name(s)} · {name(k)}"


def zeitraum(p):
    if p["beginnt_am"] and p["faellig_am"]:
        return f"{datum(p['beginnt_am'])} – {datum(p['faellig_am'])}"
    return f"bis {datum(p['faellig_am'])}" if p["faellig_am"] else ""


def absaetze(t):
    """Zeilen mit „•“ werden zur Liste, übrige zu Absätzen – wie im Fenster des Dashboards."""
    h, liste = "", []
    for z in [z.strip() for z in str(t or "").split("\n") if z.strip()]:
        if z[0] in "•-–":
            liste.append(z.lstrip("•-– ").strip()); continue
        if liste:
            h += "<ul>" + "".join(f"<li>{e(x)}</li>" for x in liste) + "</ul>"; liste = []
        h += f"<p>{e(z)}</p>"
    if liste:
        h += "<ul>" + "".join(f"<li>{e(x)}</li>" for x in liste) + "</ul>"
    return h


# ---------- Arbeitsblatt A3 quer im empiria-Look (Daniel, 07.12.2026: SV-Rot nur für SV-interne Kommunikation) ----------
# Vorbild: ALH-Fahrplan bis Ende 2027 (Repo alh, werkzeuge/onepager_fahrplan.py). Schriftsystem:
#   Lora 600 – Hauptüberschrift (eine Größe, gelber Marker auf dem Jahr)
#   Poppins – Text 10 pt Light (Lead); Kicker Medium, normal geschrieben, Grau; im Raster Stoßrichtung SemiBold,
#             Stränge, Monate und Verantwortung Regular in Grau; Fuß 7 pt Regular Grau
#   Farben: Tinte #1a1817, Grau #6b6762, Gelb #fff400 nur als Marker; Stoßrichtungen in den Farben des Dashboard-Fahrplans
E_TINTE, E_GRAU, E_GELB, E_LINIE, E_RASTER = "#1a1817", "#6b6762", "#fff400", "#e8e5e0", "#ece9e4"
E_FARBEN = ["#C51F5D", "#8613A1", "#0B9FBD", "#B08D57"]   # wie UB_FARBEN im Dashboard (projekte-crm.js)
E_FONTS = HIER.parent / "entwicklung-empiria/assets/fonts"


def e_farbe(s):
    return E_FARBEN[oben.index(s) % len(E_FARBEN)]


def raster(jahr, vorspalte):
    W, H = 376, 214                    # Fläche in mm
    LINKS = 74                         # Spalte der Stoßrichtungen und Stränge
    ERST = 26 if vorspalte else 0      # Spalte „bis Dez. 2026“
    MW = (W - LINKS - ERST) / 12
    KOPF = 12
    KS = 13                            # Kopfzeile je Stoßrichtung (Kennung, Name, Verantwortung)
    zeilen = sum(len(s["_linien"]) for s in oben)
    ZH = (H - KOPF - sum(KS for s_ in oben if s_["_linien"] != [s_]) - 4) / zeilen
    o = []
    xs = ([LINKS] if vorspalte else []) + [LINKS + ERST + i * MW for i in range(13)]
    namen = ([vorspalte] if vorspalte else []) + MONATE
    for i, x in enumerate(xs):
        o.append(f'<line x1="{x:.2f}" y1="{KOPF - 2:.2f}" x2="{x:.2f}" y2="{H:.2f}" stroke="{E_RASTER}" stroke-width="0.35"/>')
        if i < len(namen):
            o.append(f'<text x="{x + 2:.2f}" y="{KOPF - 5:.2f}" class="monat">{e(namen[i])}</text>')
    o.append(f'<text x="{LINKS + ERST + 2:.2f}" y="{KOPF - 9.6:.2f}" class="jahr">{jahr}</text>')
    y = KOPF + 2
    for s in oben:
        wer = " & ".join(s["verantwortlich"] or [])
        allein = s["_linien"] == [s]       # ohne eigene Stränge: Name auf Höhe der Linie
        if allein:
            y += ZH / 2 - KS / 2 + 0.9
        o.append(f'<rect x="0" y="{y + 3.2:.2f}" width="5.8" height="4.8" rx="1.1" fill="{e_farbe(s)}"/>'
                 f'<text x="2.9" y="{y + 6.6:.2f}" class="badge" text-anchor="middle">{kurz(s)}</text>'
                 f'<text x="8" y="{y + 6.7:.2f}" class="sname">{e(name(s))}</text>'
                 + (f'<text x="8" y="{y + 10.9:.2f}" class="wer">{e(wer)}</text>' if wer else ""))
        y += KS if not allein else KS / 2 - 0.9 - ZH / 2
        for k in s["_linien"]:
            ly = y + ZH / 2
            if k is not s:
                o.append(f'<text x="{LINKS - 4:.2f}" y="{ly + 1:.2f}" class="lname" text-anchor="end">{e(name(k))}</text>')
            o.append(f'<line x1="{LINKS:.2f}" y1="{ly:.2f}" x2="{W:.2f}" y2="{ly:.2f}" stroke="{E_LINIE}" stroke-width="1.3" stroke-linecap="round"/>')
            y += ZH
    return f'<svg class="flaeche" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">{"".join(o)}</svg>'


def logo_empiria():
    return "data:image/svg+xml;base64," + base64.b64encode((HIER.parent / "entwicklung-empiria/assets/empiria-logo.svg").read_bytes()).decode()


def seite_empiria(kicker, h1, lead, inhalt):
    return (f'<section class="eblatt"><header class="ekopf"><img class="elogo" src="{logo_empiria()}" alt="empiria">'
            f'<p class="ek">{e(kicker)}</p><h1 class="eh1">{h1}</h1><p class="elead">{e(lead)}</p></header>{inhalt}'
            f'<footer class="efuss"><span>SV Akademie &middot; Strategieklausur 12/2026 &middot; Stand {HEUTE:%d.%m.%Y}</span>'
            f'<span>www.empiria.de</span></footer></section>')


def arbeitsblatt():
    return (seite_empiria("SV Akademie · Projektplan · Arbeitsblatt", 'Projektplan <span class="hl">2027</span>',
                          "2027 planen wir konkret: Je Strang eine Linie, je Monat eine Spalte – Platz für die Arbeitspakete mit Beginn und Ende.",
                          raster(2027, "bis Dez. 2026"))
            + seite_empiria("SV Akademie · Projektplan · Arbeitsblatt", 'Ausblick bis Ende <span class="hl">2028</span>',
                            "Dieselben Linien für 2028: Was nach 2027 folgt, bis die SV Akademie Ende 2028 ihr Zielbild auf das nächste Level hebt.",
                            raster(2028, None)))


def e_schrift(datei):
    return "data:font/woff2;base64," + base64.b64encode((E_FONTS / datei).read_bytes()).decode()


def css_empiria():
    ff = ""
    for fam, w in [("Lora", 600), ("Poppins", 300), ("Poppins", 400), ("Poppins", 500), ("Poppins", 600)]:
        for teil, bereich in [("latin", "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+2000-206F, U+20AC, U+2122, U+2212"),
                              ("latin-ext", "U+0100-02BA, U+1E00-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113")]:
            ff += (f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;"
                   f"src:url({e_schrift(f'{fam.lower()}-{w}-normal-{teil}.woff2')}) format('woff2');unicode-range:{bereich}}}\n")
    return ff + f"""
.eblatt {{ page: a3; width: 420mm; height: 297mm; position: relative; display: flex; flex-direction: column;
  padding: 15mm 22mm 10mm; break-after: page; overflow: hidden; font-family: 'Poppins', sans-serif; color: {E_TINTE}; }}
.elogo {{ position: absolute; right: 22mm; top: 15mm; height: 6.5mm; }}
.ek {{ margin: 0 0 3.5mm; font: 500 9pt/1.3 'Poppins', sans-serif; color: {E_GRAU}; }}
.eh1 {{ margin: 0; font: 600 28pt/1.25 'Lora', Georgia, serif; letter-spacing: -.02em; }}
.hl {{ background: {E_GELB}; padding: 0 .12em .07em; border-radius: .14em; white-space: nowrap; }}
.elead {{ margin: 3mm 0 0; max-width: 250mm; font: 300 10pt/1.5 'Poppins', sans-serif; color: #3d3a37; }}
.eblatt .flaeche {{ display: block; width: 376mm; height: 214mm; margin-top: 8mm; overflow: visible; }}
.eblatt .flaeche text {{ font-family: 'Poppins', sans-serif; fill: {E_TINTE}; }}
.eblatt .flaeche .badge {{ font-size: 2.5px; font-weight: 600; fill: #fff; }}
.eblatt .flaeche .sname {{ font-size: 3.4px; font-weight: 600; }}
.eblatt .flaeche .wer, .eblatt .flaeche .lname, .eblatt .flaeche .monat {{ font-size: 2.9px; font-weight: 400; fill: {E_GRAU}; }}
.eblatt .flaeche .jahr {{ font-size: 2.9px; font-weight: 600; fill: {E_TINTE}; }}
.efuss {{ display: flex; justify-content: space-between; margin-top: auto; font: 400 7pt/1 'Poppins', sans-serif; color: {E_GRAU}; }}
"""


def schrift(datei):
    return "data:font/ttf;base64," + base64.b64encode((SCHRIFTEN / datei).read_bytes()).decode()


def logo_weiss():
    return "data:image/svg+xml;base64," + base64.b64encode(re.sub(r'fill="#[0-9A-Fa-f]{6}"', 'fill="#FFFFFF"', LOGO).encode()).decode()


def seite_a3(h1, lead, inhalt):
    return (f'<section class="blatt"><header class="svk"><h1>{e(h1)}</h1><img src="{logo_weiss()}" alt="SV SparkassenVersicherung"></header>'
            f'<p class="lead">{e(lead)}</p>{inhalt}'
            f'<footer class="fuss"><span>www.sparkassenversicherung.de</span></footer></section>')


# ---------- Karten A4 hoch ----------
def karte(farbe, kicker, titel, unter="", text_="", art="paket"):
    leiste = f'<span class="leiste" style="background:{farbe}"></span>' if farbe else '<span class="leiste ms"></span>' if art == "ms" else ""
    return (f'<div class="karte {art}">{leiste}<div class="inhalt">'
            + (f'<p class="kicker">{e(kicker)}</p>' if kicker else "")
            + f'<p class="titel">{e(titel)}</p>'
            + (f'<p class="zeit">{e(unter)}</p>' if unter else "")
            + (f'<div class="text">{text_}</div>' if text_ else "") + "</div></div>")


def blaetter(karten, je):
    o = []
    for i in range(0, len(karten), je):
        o.append(f'<section class="a4 je{je}">' + "".join(karten[i:i + je]) + "</section>")
    return o


def kartenbogen():
    seiten = []
    # 1 Kopfzeile: „bis Dezember 2026“ und die Monate 2027
    monate = [karte(None, "", "bis Dezember 2026", art="monat")] + [karte(None, "2027", m, art="monat") for m in MONATE]
    seiten += blaetter(monate, 3)
    # 2 Stoßrichtungen und Stränge, in der Reihenfolge des Plans
    links = []
    for s in oben:
        wer = " & ".join(s["verantwortlich"] or [])
        links.append(karte(s["_farbe"], "Stoßrichtung" + (f" · {wer}" if wer else ""), name(s), art="kopf"))
        for k in s["_linien"]:
            if k is not s:
                links.append(karte(s["_farbe"], f"Strang in {name(s)}", name(k), art="kopf"))
    seiten += blaetter(links, 3)
    # 3 Meilensteine (Ergebnisstufen)
    ms = [karte(None, f"Level {i + 1} · {datum(g['faellig_am'])}", g["titel"], text_=absaetze(g["beschreibung"]), art="ms")
          for i, g in enumerate(gates)]
    seiten += blaetter(ms, 2)
    # 4 Arbeitspakete, je Stoßrichtung und Strang in zeitlicher Folge
    pk = []
    for s in oben:
        for k in s["_linien"]:
            for p in sorted([p for p in pakete if p["strang_id"] == k["id"] and not p["ohne_name"]],
                            key=lambda p: (p["beginnt_am"] or p["faellig_am"] or "9999", p["reihenfolge"] or 0)):
                pk.append(karte(s["_farbe"], kicker_paket(p), p["titel"], zeitraum(p), absaetze(p["ziel"])))
    seiten += blaetter(pk, 2)
    # 5 Statustermine als Kreise (Steuerung & Strategie)
    kreise = []
    for p in sorted([p for p in pakete if p["ohne_name"]], key=lambda p: p["faellig_am"]):
        s, _ = STRANG[p["strang_id"]]
        kreise.append(f'<div class="kreis" style="border-color:{s["_farbe"]}"><p class="k-t">{e(p["titel"])}</p>'
                      f'<p class="k-d">{datum(p["faellig_am"])}</p></div>')
    for i in range(0, len(kreise), 12):
        seiten.append('<section class="a4 kreise">' + "".join(kreise[i:i + 12]) + "</section>")
    # 6 leere Karten für neue Arbeitspakete
    leer = ('<div class="karte paket leer"><span class="leiste" style="background:' + RASTER + '"></span><div class="inhalt">'
            '<p class="kicker">Stoßrichtung · Strang</p><p class="feld"></p><p class="kicker zw">Arbeitspaket</p><p class="feld"></p>'
            '<p class="feld"></p><p class="kicker zw">Zeitraum</p><p class="feld"></p></div></div>')
    seiten += blaetter([leer] * 4, 2)
    return seiten


def css():
    return f"""
@font-face{{font-family:'SV Head';src:url({schrift('SparkasseHead_Rg.ttf')});font-weight:100 900}}
@font-face{{font-family:'SV Text';src:url({schrift('SparLt.ttf')});font-weight:100 499}}
@font-face{{font-family:'SV Text';src:url({schrift('SparRg.ttf')});font-weight:500 900}}
* {{ box-sizing: border-box; font-synthesis: none; letter-spacing: normal !important; }}
html, body {{ margin: 0; background: #fff; }}
body {{ font-family: 'SV Text', Arial, sans-serif; color: {SCHWARZ}; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
/* A3 quer – Arbeitsblatt */
@page a3 {{ size: 420mm 297mm; margin: 0; }}
.blatt {{ page: a3; width: 420mm; height: 297mm; position: relative; display: flex; flex-direction: column;
  padding: 0 22mm 10mm; break-after: page; overflow: hidden; }}
.svk {{ margin: 0 -22mm; padding: 11mm 22mm; background: {ROT}; display: flex; align-items: center; justify-content: space-between; gap: 20mm; }}
.svk h1 {{ margin: 0; font: 400 30pt/1.1 'SV Head', Arial, sans-serif; color: #fff; }}
.svk img {{ height: 13mm; width: auto; flex: none; }}
.lead {{ margin: 9mm 0 0; max-width: 240mm; font: 400 10.5pt/1.5 'SV Text', Arial, sans-serif; color: {TEXT}; }}
.flaeche {{ display: block; width: 376mm; height: 222mm; margin-top: 6mm; overflow: visible; }}
.flaeche text {{ font-family: 'SV Text', Arial, sans-serif; fill: {SCHWARZ}; }}
.flaeche .badge {{ font-size: 2.5px; font-weight: 700; fill: #fff; }}
.flaeche .sname {{ font-size: 3.4px; font-weight: 700; }}
.flaeche .wer {{ font-size: 2.9px; fill: {GRAU}; }}
.flaeche .lname {{ font-size: 2.9px; fill: {GRAU}; }}
.flaeche .monat {{ font-size: 2.9px; fill: {GRAU}; }}
.flaeche .jahr {{ font-size: 2.9px; font-weight: 700; fill: {SCHWARZ}; }}
.fuss {{ display: flex; justify-content: flex-end; margin-top: auto; font: 400 7pt/1 'SV Text', Arial, sans-serif; color: {GRAU}; }}
/* A4 hoch – Karten zum Ausschneiden; Schnittlinien fein gestrichelt */
@page a4 {{ size: 210mm 297mm; margin: 0; }}
.a4 {{ page: a4; width: 210mm; height: 297mm; display: flex; flex-direction: column; break-after: page; overflow: hidden; }}
.a4 > .karte {{ flex: none; border-bottom: 0.3mm dashed #cfcfcf; }}
.je2 > .karte {{ height: 148.5mm; }}
.je3 > .karte {{ height: 99mm; }}
.a4 > .karte:last-child {{ border-bottom: 0; }}
.karte {{ position: relative; display: flex; padding: 14mm 16mm 12mm 14mm; gap: 8mm; min-height: 0; }}
.leiste {{ flex: none; width: 5mm; border-radius: 2.5mm; }}
.leiste.ms {{ width: 6mm; background: #fff; border: 1.2mm solid {SCHWARZ}; border-radius: 3mm; }}
.inhalt {{ flex: 1; min-width: 0; display: flex; flex-direction: column; }}
.kicker {{ margin: 0 0 3mm; font: 500 12pt/1.3 'SV Text', Arial, sans-serif; color: {GRAU}; }}
.titel {{ margin: 0; font: 400 34pt/1.12 'SV Head', Arial, sans-serif; color: {SCHWARZ}; text-wrap: balance; }}
.zeit {{ margin: 3mm 0 0; font: 500 12pt/1.3 'SV Text', Arial, sans-serif; color: {GRAU}; }}
.text {{ margin-top: 6mm; font: 400 11pt/1.45 'SV Text', Arial, sans-serif; color: {TEXT}; }}
.text p {{ margin: 0 0 1.6mm; }}
.text ul {{ margin: 0 0 1.6mm; padding: 0; list-style: none; }}
.text li {{ position: relative; padding-left: 4.2mm; }}
.text li::before {{ content: "•"; position: absolute; left: 0; color: {SCHWARZ}; }}
.monat .inhalt, .kopf .inhalt {{ justify-content: center; }}
.monat {{ padding-left: 16mm; }}
.leer .feld {{ margin: 0 0 7mm; height: 9mm; border-bottom: 0.3mm solid #cfcfcf; }}
.leer .zw {{ margin-top: 2mm; }}
.kreise {{ display: grid; grid-template-columns: repeat(3, 60mm); grid-auto-rows: 60mm; gap: 8mm 9mm;
  justify-content: center; align-content: center; }}
.kreis {{ border: 1.6mm solid; border-radius: 50%; display: flex; flex-direction: column; align-items: center; justify-content: center; }}
.k-t {{ margin: 0; font: 400 20pt/1.15 'SV Head', Arial, sans-serif; }}
.k-d {{ margin: 2mm 0 0; font: 500 12pt/1.3 'SV Text', Arial, sans-serif; color: {GRAU}; }}
"""


def drucken(teile, titel, ziel):
    html_ = (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>{e(titel)}</title>'
             f'<style>{css()}{css_empiria()}</style></head><body>' + "".join(teile) + "</body></html>")
    tmp = Path(tempfile.mkdtemp())
    (tmp / "seite.html").write_text(html_, encoding="utf-8")
    pdf = tmp / "roh.pdf"
    subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--no-pdf-header-footer",
                    "--virtual-time-budget=5000", f"--print-to-pdf={pdf}", (tmp / "seite.html").as_uri()], capture_output=True)
    dok = fitz.open(pdf); dok.set_metadata({"title": titel})
    dok.save(str(ziel), garbage=3, deflate=True)
    print(f"{ziel.name}: {len(dok)} Seiten · Schriften:", sorted({x[3].split("+")[-1] for p in dok for x in p.get_fonts()}))


if __name__ == "__main__":
    tag = f"{HEUTE:%Y-%m-%d}"
    drucken([arbeitsblatt()], "SV Akademie – Arbeitsblatt Projektplan", ORDNER / f"{tag} SV Akademie Strategieklausur – Arbeitsblatt Projektplan 2027 und 2028 (A3 quer, 2 Seiten).pdf")
    if "--karten" in sys.argv:
        drucken(kartenbogen(), "SV Akademie – Karten Projektplan", ORDNER / f"{tag} SV Akademie Strategieworkshop – Karten zum Anpinnen (A4 hoch) – SV.pdf")
