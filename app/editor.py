"""Fragen in der App direkt bearbeiten (Titel, Text, Antworten, Punkte) — reine Logik ohne Streamlit.

`streamlit_app.frage_bearbeiten()` zeigt die Felder, dieses Modul liest sie aus einer Frage (`felder`),
schreibt sie zurück (`anwenden`) und prüft vorher, ob die Frage noch baubar ist (`probleme`).
Die Frage bleibt ein ganz normales Dict des Fragensatzes; unbekannte Felder (Bilder, Medien, `quelle` …)
bleiben unangetastet.
"""
from __future__ import annotations

import math
import re

ALIAS = {"einfachauswahl": "sc", "mehrfachauswahl": "mc", "matrix": "match", "dragdrop": "matchdraganddrop",
         "richtigfalsch": "matchtruefalse", "lueckentext": "fib", "numerisch": "numerical",
         "dropdown": "inlinechoice", "gemischt": "gapmixed", "reihenfolge": "order", "freitext": "essay",
         "zeichnen": "drawing"}
TEXT_TYPEN = {"fib", "numerical", "inlinechoice", "gapmixed", "hottext"}
AUSWAHL = {"sc", "mc"}
AUSSAGEN = {"kprim", "matchtruefalse"}
MATRIX = {"match", "matchdraganddrop"}
BEARBEITBAR = AUSWAHL | AUSSAGEN | MATRIX | TEXT_TYPEN | {"order", "essay", "upload", "drawing"}

TEXT_HILFE = {
    "fib": "Lücke mit `{{Lösung}}`, mehrere richtige Varianten mit `|`: `{{Bern|Berne}}`.",
    "numerical": "Zahl mit `{{#100}}`, mit Toleranz `{{#100±0.5}}`.",
    "inlinechoice": "Dropdown mit `{{*richtig|falsch|falsch}}` — das `*` markiert die richtige Option.",
    "gapmixed": "Lücken: Text `{{Lösung}}`, Zahl `{{#100±0.5}}`, Dropdown `{{*richtig|falsch}}`.",
    "hottext": "Anklickbare Wörter in `[[Wort]]`, die richtigen als `[[*Wort]]`.",
}
GEWICHTE = ("punkte_dropdown", "punkte_text", "punkte_zahl")


def art(f: dict) -> str:
    t = str(f.get("typ") or "")
    return ALIAS.get(t, t)


def _s(v) -> str:
    """Zellenwert aus dem Tabelleneditor als Text (leere Zellen kommen als None oder NaN)."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return str(v).strip()


def _zahl(v, standard: float = 0.0) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return standard
    return standard if math.isnan(x) else x


def _punkte(x: float):
    return int(x) if float(x).is_integer() else round(float(x), 2)


def bearbeitbar(f: dict) -> tuple[bool, str]:
    t = art(f)
    if t not in BEARBEITBAR:
        return False, f"Der Fragetyp «{f.get('typ')}» lässt sich hier nicht bearbeiten — bitte im YAML unten ändern."
    if t in AUSWAHL | AUSSAGEN:
        liste = f.get("antworten" if t in AUSWAHL else "aussagen") or []
        if not all(isinstance(a, (str, dict)) for a in liste):
            return False, "Die Antworten haben einen unerwarteten Aufbau — bitte im YAML unten ändern."
    if t in MATRIX:
        if not all(isinstance(z, str) for z in (f.get("zeilen") or []) + (f.get("spalten") or [])):
            return False, "Zeilen oder Spalten haben einen unerwarteten Aufbau — bitte im YAML unten ändern."
    if t == "order" and not all(isinstance(e, str) for e in f.get("elemente") or []):
        return False, "Die Elemente haben einen unerwarteten Aufbau — bitte im YAML unten ändern."
    return True, ""


# ---------------------------------------------------------------- lesen
def antwort_zeilen(liste: list, richtig_feld: bool = True) -> list[dict]:
    zeilen = []
    for a in liste or []:
        if isinstance(a, dict):
            zeilen.append({"Text": str(a.get("text", "")), "Richtig": bool(a.get("richtig"))})
        else:
            zeilen.append({"Text": str(a), "Richtig": False})
    return zeilen


def loesung_dict(f: dict) -> dict[str, list[str]]:
    """loesung als {Zeile: [Spalten]} — das YAML erlaubt ein Dict (Wert Text oder Liste) oder Paare."""
    roh = f.get("loesung") or {}
    paare = roh.items() if isinstance(roh, dict) else roh
    aus: dict[str, list[str]] = {}
    for z, s in paare:
        aus.setdefault(str(z), []).extend(str(x) for x in (s if isinstance(s, list) else [s]))
    return aus


def matrix_zeilen(f: dict) -> list[dict]:
    l = loesung_dict(f)
    zeilen = [*(f.get("zeilen") or [])]
    zeilen += [z for z in l if z not in zeilen]
    return [{"Zeile": z, "Lösung": " | ".join(l.get(z, []))} for z in zeilen]


def felder(f: dict) -> dict:
    """Was die Maske zeigt: alles, was zu diesem Fragetyp gehört, mit den heutigen Werten."""
    t = art(f)
    gew = {k: f[k] for k in GEWICHTE if f.get(k) is not None}
    d = {"typ": t, "titel": str(f.get("titel") or ""), "punkte": _zahl(f.get("punkte"), 1.0), "gewichte": gew,
         "frage": f.get("frage") if (f.get("frage") is not None or t not in TEXT_TYPEN) else None}
    if t in AUSWAHL:
        d["antworten"] = antwort_zeilen(f.get("antworten"))
    elif t in AUSSAGEN:
        d["aussagen"] = antwort_zeilen(f.get("aussagen"))
    elif t in MATRIX:
        d["matrix"] = matrix_zeilen(f)
        d["spalten"] = "\n".join(f.get("spalten") or [])
    elif t == "order":
        d["elemente"] = "\n".join(f.get("elemente") or [])
    elif t in TEXT_TYPEN:
        d["text"] = str(f.get("text") or "")
    elif t == "essay":
        d["musterloesung"] = str(f.get("musterloesung") or "")
    return d


# ---------------------------------------------------------------- schreiben
def _antworten_zurueck(alt: list, zeilen: list[dict]) -> list[dict]:
    """Neue Antwortliste; Zusatzfelder einer Option (z. B. Rückmeldung) bleiben, wenn der Text gleich bleibt."""
    nach_text = {str(a.get("text")): a for a in alt or [] if isinstance(a, dict)}
    neu = []
    for z in zeilen:
        text = _s(z.get("Text"))
        if not text:
            continue
        basis = dict(nach_text.get(text, {}))
        basis["text"] = text
        basis["richtig"] = bool(z.get("Richtig"))
        neu.append(basis)
    return neu


def _zeilen_text(t: str) -> list[str]:
    return [z.strip() for z in (t or "").splitlines() if z.strip()]


def anwenden(f: dict, e: dict) -> None:
    """Schreibt die Eingaben `e` (gleiche Schlüssel wie `felder`) in die Frage `f`."""
    t = art(f)
    if _s(e.get("titel")):
        f["titel"] = _s(e["titel"])
    if e.get("gewichte"):
        for k, v in e["gewichte"].items():
            f[k] = _punkte(_zahl(v))
        f.pop("punkte", None)  # mit Gewichten je Lückenart ist `punkte` die Summe und würde stören
    elif "punkte" in e:
        f["punkte"] = _punkte(_zahl(e["punkte"], 1.0))
    if e.get("frage") is not None:
        if str(e["frage"]).strip() or "frage" in f:
            f["frage"] = str(e["frage"]).strip()
    if t in AUSWAHL:
        f["antworten"] = _antworten_zurueck(f.get("antworten"), e["antworten"])
    elif t in AUSSAGEN:
        f["aussagen"] = _antworten_zurueck(f.get("aussagen"), e["aussagen"])
    elif t in MATRIX:
        zeilen, loesung = [], {}
        for z in e["matrix"]:
            name = _s(z.get("Zeile"))
            if not name:
                continue
            zeilen.append(name)
            teile = [x.strip() for x in _s(z.get("Lösung")).split("|") if x.strip()]
            if teile:
                loesung[name] = teile[0] if len(teile) == 1 else teile
        f["zeilen"], f["spalten"], f["loesung"] = zeilen, _zeilen_text(e["spalten"]), loesung
    elif t == "order":
        f["elemente"] = _zeilen_text(e["elemente"])
    elif t in TEXT_TYPEN:
        f["text"] = str(e["text"]).strip()
    elif t == "essay":
        f["musterloesung"] = str(e.get("musterloesung") or "").strip()
        if not f["musterloesung"]:
            f.pop("musterloesung")


def probleme(f: dict) -> list[str]:
    """Was an der (bearbeiteten) Frage nicht baubar wäre — leer heisst in Ordnung."""
    t, p = art(f), []
    if not str(f.get("titel") or "").strip():
        p.append("Der Titel fehlt.")
    if t in AUSWAHL:
        a = f.get("antworten") or []
        r = sum(1 for x in a if isinstance(x, dict) and x.get("richtig"))
        if len(a) < 2:
            p.append("Es braucht mindestens zwei Antworten.")
        if t == "sc" and r != 1:
            p.append(f"Bei Single Choice ist genau eine Antwort richtig (jetzt: {r}).")
        if t == "mc" and r < 1:
            p.append("Bei Multiple Choice ist mindestens eine Antwort richtig.")
    elif t == "kprim":
        n = len(f.get("aussagen") or [])
        if n != 4:
            p.append(f"Kprim braucht genau 4 Aussagen (jetzt: {n}).")
    elif t == "matchtruefalse":
        if not f.get("aussagen"):
            p.append("Es braucht mindestens eine Aussage.")
    elif t in MATRIX:
        l, zeilen, spalten = loesung_dict(f), f.get("zeilen") or [], f.get("spalten") or []
        if len(zeilen) < 1 or len(spalten) < 2:
            p.append("Es braucht mindestens eine Zeile und zwei Spalten.")
        for z in zeilen:
            if z not in l:
                p.append(f"Zeile «{z}» hat keine Lösung.")
            for s in l.get(z, []):
                if s not in spalten:
                    p.append(f"Lösung «{s}» (Zeile «{z}») ist keine der Spalten.")
    elif t == "order":
        if len(f.get("elemente") or []) < 2:
            p.append("Eine Reihenfolge braucht mindestens zwei Elemente.")
    elif t in TEXT_TYPEN:
        text = str(f.get("text") or "")
        muster = {"fib": r"\{\{[^#*].*?\}\}", "numerical": r"\{\{#.+?\}\}", "inlinechoice": r"\{\{\*.+?\}\}",
                  "hottext": r"\[\[\*.+?\]\]", "gapmixed": r"\{\{.+?\}\}"}[t]
        if not re.search(muster, text):
            p.append("Im Text fehlt eine Lösung in der passenden Schreibweise (siehe Hinweis unter dem Feld).")
    if not any(f.get(k) is not None for k in ("punkte", *GEWICHTE)):
        p.append("Die Punkte fehlen.")
    elif f.get("punkte") is not None and _zahl(f["punkte"], -1) < 0:
        p.append("Die Punkte dürfen nicht negativ sein.")
    return p


def entfernen(satz_fragen: list, f: dict) -> bool:
    """Löscht die Frage `f` (gleiches Objekt) aus der Liste — an Ort und Stelle."""
    for i, x in enumerate(satz_fragen):
        if x is f:
            del satz_fragen[i]
            return True
    return False
