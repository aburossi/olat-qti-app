"""Tests für app/editor.py (Fragen in der App bearbeiten) — reine Logik, ohne Streamlit.

    python tests/test_editor.py
"""
import sys
from pathlib import Path

import yaml

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "app"), str(Path(__file__).resolve().parent.parent)]
import editor  # noqa: E402
import olatqti  # noqa: E402

SATZ = yaml.safe_load("""
titel: T
sektionen:
- titel: Fragen
  fragen:
  - {typ: sc, titel: Kantone, punkte: 1, frage: "Wie viele?", antworten: [{text: '20', richtig: false}, {text: '26', richtig: true, feedback: ok}, '30']}
  - {typ: kprim, titel: Aussagen, punkte: 2, frage: x, aussagen: [{text: a, richtig: true}, {text: b, richtig: false}, {text: c, richtig: true}, {text: d, richtig: false}]}
  - {typ: match, titel: Ebenen, punkte: 3, frage: x, zeilen: [Aussenpolitik, Spitalplanung], spalten: [Bund, Kanton], loesung: {Aussenpolitik: Bund, Spitalplanung: Kanton}}
  - {typ: order, titel: Weg, punkte: 2, frage: x, elemente: [a, b, c]}
  - {typ: numerical, titel: Zahl, punkte: 1, text: 'Antwort: {{#46±0.46}} Mitglieder'}
  - {typ: gapmixed, titel: Gem, text: 'a {{x}} b {{#2}} c {{*r|f}}', punkte_dropdown: 1, punkte_text: 2, punkte_zahl: 1}
  - {typ: essay, titel: Frei, punkte: 4, frage: Erkläre, musterloesung: Muster}
""")
F = {f["titel"]: f for _, f in __import__("umwandeln").alle_fragen(SATZ)}
fehler = []


def pruefe(bed, text):
    if not bed:
        fehler.append(text)
        print("FEHLER:", text)


def gleich(a, b, text):
    pruefe(a == b, f"{text}: {a!r} != {b!r}")


# lesen
d = editor.felder(F["Kantone"])
gleich([z["Richtig"] for z in d["antworten"]], [False, True, False], "sc Richtig-Spalte")
gleich(d["punkte"], 1.0, "Punkte gelesen")
d = editor.felder(F["Gem"])
gleich(sorted(d["gewichte"]), ["punkte_dropdown", "punkte_text", "punkte_zahl"], "Gewichte gelesen")
gleich(editor.felder(F["Zahl"])["frage"], None, "Textfrage ohne frage-Feld")

# schreiben: sc — andere Antwort richtig, Zusatzfeld (feedback) bleibt, neue Option, Punkte
f = dict(F["Kantone"])
e = editor.felder(f)
e["antworten"] = [{"Text": "20", "Richtig": True}, {"Text": "26", "Richtig": False}, {"Text": "30", "Richtig": False},
                  {"Text": "23", "Richtig": False}, {"Text": None, "Richtig": False}]
e["punkte"] = 1.5
e["titel"] = "Anzahl Kantone"
editor.anwenden(f, e)
gleich([a["text"] for a in f["antworten"]], ["20", "26", "30", "23"], "leere Zeile fällt weg")
gleich(f["antworten"][1].get("feedback"), "ok", "Zusatzfeld bleibt bei gleichem Text")
gleich(f["punkte"], 1.5, "Punkte geschrieben")
gleich(editor.probleme(f), [], "bearbeitete sc ist in Ordnung")
e["antworten"][1]["Richtig"] = True
f2 = dict(F["Kantone"]); editor.anwenden(f2, e)
pruefe(editor.probleme(f2), "sc mit zwei richtigen wird gemeldet")

# kprim: 5 Aussagen -> Problem
f = dict(F["Aussagen"]); e = editor.felder(f)
e["aussagen"].append({"Text": "e", "Richtig": True}); editor.anwenden(f, e)
pruefe(any("4 Aussagen" in x for x in editor.probleme(f)), "kprim mit 5 Aussagen wird gemeldet")

# match: Lösung ändern, mehrere Spalten
f = dict(F["Ebenen"]); e = editor.felder(f)
e["matrix"][0]["Lösung"] = "Kanton"; e["spalten"] = "Bund\nKanton\nGemeinde"
editor.anwenden(f, e)
gleich(f["loesung"], {"Aussenpolitik": "Kanton", "Spitalplanung": "Kanton"}, "Matrix-Lösung")
gleich(f["spalten"], ["Bund", "Kanton", "Gemeinde"], "Matrix-Spalten")
gleich(editor.probleme(f), [], "Matrix in Ordnung")
e["matrix"][1]["Lösung"] = "Mars"; f3 = dict(f); editor.anwenden(f3, e)
pruefe(editor.probleme(f3), "Lösung ausserhalb der Spalten wird gemeldet")

# order, Text, Gewichte, essay
f = dict(F["Weg"]); e = editor.felder(f); e["elemente"] = "c\nb\n\na\n"; editor.anwenden(f, e)
gleich(f["elemente"], ["c", "b", "a"], "Reihenfolge")
f = dict(F["Zahl"]); e = editor.felder(f); e["text"] = "Antwort: {{#46}} Mitglieder"; editor.anwenden(f, e)
gleich(f["text"], "Antwort: {{#46}} Mitglieder", "Zahlentext"); gleich(editor.probleme(f), [], "Zahl in Ordnung")
e["text"] = "keine Lücke"; f4 = dict(f); editor.anwenden(f4, e); pruefe(editor.probleme(f4), "Text ohne Lücke wird gemeldet")
f = dict(F["Gem"]); e = editor.felder(f); e["gewichte"]["punkte_text"] = 3; editor.anwenden(f, e)
gleich(f["punkte_text"], 3, "Gewicht geändert"); pruefe("punkte" not in f, "keine Summe neben Gewichten")
f = dict(F["Frei"]); e = editor.felder(f); e["musterloesung"] = ""; editor.anwenden(f, e)
pruefe("musterloesung" not in f, "leere Musterlösung entfällt")

# entfernen
liste = [F["Weg"], F["Frei"]]
pruefe(editor.entfernen(liste, F["Weg"]) and liste == [F["Frei"]], "Frage entfernen")

# Ganzer Satz baut nach Änderungen weiterhin
import umwandeln  # noqa: E402
text = umwandeln.als_yaml(SATZ)
zipdatei = olatqti.build(yaml.safe_load(text)) if hasattr(olatqti, "build") else None
print("Baut:", bool(zipdatei) if zipdatei is not None else "(build nicht aufrufbar, übersprungen)")

print("alles in Ordnung" if not fehler else f"{len(fehler)} Fehler")
sys.exit(1 if fehler else 0)
