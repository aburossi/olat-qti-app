"""Klickt die Streamlit-App ohne Browser und ohne echten Login durch (streamlit.testing.AppTest).

Angemeldete Lehrperson wird in session_state gesetzt; keine echten Schlüssel, kein OpenAI-Aufruf.
Prüft: beide Tabs, Modellwahl mit Hinweis, und den Weg «YAML einfügen» bis zum Zip —
mit dem Beispiel aus dem Prompt, eingebettet in eine KI-Antwort mit Codeblock.

    app/.venv/Scripts/python tests/test_app.py
"""
import io
import re
import sys
import zipfile
from pathlib import Path

import yaml
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app"
sys.path[:0] = [str(APP), str(APP.parent)]
import umwandeln  # noqa: E402
FENCE = "`" * 3
PROBE_SCHLUESSEL = """
import streamlit as st
src = open(r"{app}/streamlit_app.py", encoding="utf-8").read()
exec(src[src.index("def openai_zugaenge"):src.index("def schluessel_problem")])
for m in ["lp@bms-w.ch", "LP@BMS-W.CH", "x@olat.ch", "lp@bbw.zh.ch", "lp@bbw.ch"]:
    st.write(m + "=" + ",".join(f"{{k}}/{{n}}" for k, n in openai_zugaenge(m)))
"""


def neu() -> AppTest:
    at = AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=30)
    at.secrets["app"] = {"url": "http://localhost:8501"}
    at.secrets["supabase"] = {"url": "https://example.supabase.co", "anon_key": "test"}
    at.secrets["openai"] = {"api_key": "test", "model": "gpt-5.6-luna"}
    at.session_state["nutzer"] = {"id": "1", "email": "lp@bbw.ch", "name": "Test LP", "rolle": "lp",
                                     "anmeldeart": "azure", "tenant": "b0f790dc-221f-409e-b4ec-a26a253fdbde"}
    return at


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    fehler = []
    at = neu().run()
    if at.exception:
        fehler.append(f"Absturz beim Start: {at.exception[0].value}")
    tabs = [t.label for t in at.tabs]
    if tabs != ["Aus PDF (OpenAI)", "YAML einfügen (eigene KI)"]:
        fehler.append(f"Tabs: {tabs}")
    if at.radio:
        fehler.append("Modellwahl sollte es nicht mehr geben (nur noch gpt-5.6-luna)")
    if not any("So formatieren Sie Ihr PDF" in e.label for e in at.expander) \
            or not any("Fragetyp in die Überschrift" in m.value for m in at.markdown):
        fehler.append("Tipps zum PDF fehlen")
    # Zugang (24.11.2026): Microsoft + Tenant der bbw + Lehrpersonen-Domain; E-Mail/Passwort nie ausser kt1 und
    # Gastkonten mit Rolle «gast»; Lernende nie. (email, rolle, anmeldeart, tenant, soll)
    T = "b0f790dc-221f-409e-b4ec-a26a253fdbde"
    FREMD = "11111111-2222-3333-4444-555555555555"
    for email, rolle, art, tenant, soll in [
            ("test@olat.ch", "gast", "email", "", True), ("test@olat.ch", "lp", "email", "", False),
            ("gast@bbw.ch", "gast", "email", "", False), ("x@lernende.bbw.ch", "lp", "azure", T, False),
            ("lp@bbw.ch", "lp", "azure", T, True), ("lp@bbw.zh.ch", "lp", "azure", T, True),
            ("lp@bms-w.ch", "lp", "azure", T, True), ("LP@BMS-W.CH", "lp", "azure", T, True),
            ("x@lernende.bbw.ch", "kt1", "azure", T, False), ("fremd@gmail.com", "lp", "azure", T, False),
            ("lehrer@bzu.ch", "lp", "azure", T, False),            # anderer Kanton-Zürich-Schule, gleicher Login
            ("lehrer@bzu.ch", "lp", "email", "", False),
            ("x@bms-w.ch", "lp", "email", "", False),              # selbst registriert, nie bestätigt
            ("x@bbw.ch", "lp", "email", "", False),
            ("x@bms-w.ch", "lp", "azure", FREMD, False),           # fremder Microsoft-Tenant, Adresse behauptet
            ("x@bms-w.ch", "lp", "azure", "", False),
            ("x@bms-w.ch", "lp", "", "", False),                   # Angaben fehlen: zu
            ("x@evilbms-w.ch", "lp", "azure", T, False),
            ("x@bms-w.ch.evil.com", "lp", "azure", T, False),
            ("admin@bbw-hko.ch", "kt1", "email", "", True)]:
        a = AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=30)
        a.secrets["zugang"] = {"gastkonten": ["test@olat.ch"]}
        a.session_state["nutzer"] = {"id": "1", "email": email, "name": "x", "rolle": rolle, "token": "",
                                     "anmeldeart": art, "tenant": tenant}
        a.run()
        if any("keinen Zugang" in e.value for e in a.error) == soll:
            fehler.append(f"Zugang {email} ({rolle}, {art}, {tenant[:4]}): {'gesperrt' if soll else 'zugelassen'}")
    # Schlüssel je Schule: ganze Domain oder einzelne Adresse, sonst bbw (23./24.11.2026)
    # Die Auswahl ist reine Logik über st.secrets; im AppTest-Skript prüfen statt das Modul zu importieren
    probe = AppTest.from_string(PROBE_SCHLUESSEL.format(app=str(APP)), default_timeout=30)
    probe.secrets["openai"] = {"api_key": "sk-bbw"}
    probe.secrets["schluessel"] = {"bms": {"name": "BMS", "api_key": "sk-bms", "domains": ["@bms-w.ch"],
                                           "konten": ["x@olat.ch"], "rueckfall": True}}
    probe.run()
    got = {m.value.split("=")[0]: m.value.split("=")[1] for m in probe.markdown}
    soll = {"lp@bms-w.ch": "sk-bms/BMS,sk-bbw/bbw", "LP@BMS-W.CH": "sk-bms/BMS,sk-bbw/bbw",
            "x@olat.ch": "sk-bms/BMS,sk-bbw/bbw", "lp@bbw.zh.ch": "sk-bbw/bbw", "lp@bbw.ch": "sk-bbw/bbw"}
    if probe.exception or got != soll:
        fehler.append(f"Schlüsselwahl: {got} / {[e.value for e in probe.exception]}")
    if not (APP.parent / "beispiele" / "Vorlage_Fragetypen_mit_Loesungen.pdf").is_file():
        fehler.append("Vorlage-PDF fehlt in beispiele/")
    seite = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    for stichwort in ("Autorenbereich", "Importieren", "Zip-Paket", "Bilder aus dem PDF", "nanoo.tv"):
        if stichwort not in seite:
            fehler.append(f"Erklärung ohne «{stichwort}»")
    if not any("Beispiel-PDF" in b.label for b in [*at.button, *at.download_button]):
        fehler.append("Beispiel-PDF wird nicht angeboten")

    # YAML-Weg: KI-Antwort mit Begleittext und Codeblock einfügen
    prompt = (APP / "prompt_extern.md").read_text(encoding="utf-8")
    beispiel = re.search(FENCE + r"yaml\n(.*?)" + FENCE, prompt, re.S)[1]
    beispielsatz = yaml.safe_load(beispiel)
    n_fragen = sum(len(s["fragen"]) for s in beispielsatz["sektionen"])
    n_sek = len(beispielsatz["sektionen"])
    antwort = f"Gerne, hier der Test:\n\n{FENCE}yaml\n{beispiel}{FENCE}\n\nSag Bescheid, wenn du Änderungen willst."
    feld = next(t for t in at.text_area if t.label == "Antwort der KI (YAML)")
    feld.input(antwort)
    next(b for b in at.button if b.key == "yaml_uebernehmen").click()
    at.run()
    if at.exception:
        fehler.append(f"Absturz nach Übernehmen: {at.exception[0].value}")
    if not any("olat-fragen" in m.value for m in at.markdown):
        fehler.append("keine Prüftabelle nach dem Einfügen")
    kopf = " ".join(h.value for h in at.subheader)
    if f"{n_fragen} Fragen in {n_sek} Sektionen" not in kopf:
        fehler.append(f"Kopfzeile: {kopf!r}")
    next(b for b in at.button if b.label == "Zip für OLAT bauen").click()
    at.run()
    erfolg = " ".join(s.value for s in at.success)
    if f"{n_fragen} Fragen" not in erfolg or "zip" not in at.session_state or at.session_state["pdf_name"] != "werkstoffe-lernkontrolle":
        fehler.append(f"kein Zip: {erfolg!r} / {[e.value for e in at.error]}")

    # Frage direkt bearbeiten (03.12.2026): Titel und Punkte ändern -> YAML neu, Zip verworfen, Tabelle aktuell
    at.selectbox(key="edit_wahl").set_value(0)
    at.run()
    if at.exception:
        fehler.append(f"Absturz beim Wählen einer Frage: {at.exception[0].value}")
    else:
        titel_neu = "Geänderter Titel XYZ"
        next(t for t in at.text_input if t.label == "Titel").set_value(titel_neu)
        punkte = next((n for n in at.number_input if n.label.startswith("Punkte (Summe")), None)
        if punkte is not None:
            punkte.set_value(7.5)
        next(b for b in at.button if b.label == "Änderung übernehmen").click()
        at.run()
        if at.exception:
            fehler.append(f"Absturz beim Übernehmen einer Änderung: {at.exception[0].value}")
        neu_satz = yaml.safe_load(at.session_state["yaml"])
        erste = neu_satz["sektionen"][0]["fragen"][0]
        if erste["titel"] != titel_neu or (punkte is not None and erste["punkte"] != 7.5):
            fehler.append(f"Änderung nicht im YAML: {erste.get('titel')!r} / {erste.get('punkte')!r}")
        if "zip" in at.session_state:
            fehler.append("Zip nach einer Änderung nicht verworfen")
        if not any("gespeichert" in x.value for x in at.success):
            fehler.append("keine Bestätigung nach dem Speichern")
        if titel_neu not in " ".join(m.value for m in at.markdown):
            fehler.append("Prüftabelle zeigt den neuen Titel nicht")
        for sp in ("Fr<", ">Fr "):
            pass

    # kaputtes YAML: verständliche Meldung statt Absturz
    at2 = neu().run()
    next(t for t in at2.text_area if t.label == "Antwort der KI (YAML)").input("titel: x\nfragen:\n  - typ: sc\n   falsch")
    next(b for b in at2.button if b.key == "yaml_uebernehmen").click()
    at2.run()
    if at2.exception or not any("kein gültiges YAML" in e.value for e in at2.error):
        fehler.append("kaputtes YAML ohne klare Meldung")

    # Veralteter Konverter im Speicher (so auf der Cloud nach dem Push vom 23.09.2026): die App lädt ihn
    # bei jedem Lauf neu von der Platte, statt still mit der alten Fassung Pakete zu bauen
    import olatqti
    del olatqti.bloecke
    at_alt = neu().run()
    if not hasattr(sys.modules["olatqti"], "bloecke") or any("veralteten" in e.value for e in at_alt.error):
        fehler.append("veralteter Konverter wird nicht neu geladen")

    # Preisrechner nach einer Umwandlung (Zahlen aus dem Gasgesetze-Lauf vom 22.09.2026)
    at3 = neu()
    at3.session_state["yaml"] = beispiel
    at3.session_state["pdf_name"] = "gas"
    at3.session_state["verbrauch"] = {"eingabe": 3807, "ausgabe": 3033, "modell": "gpt-5.6-luna"}
    at3.run()
    werte = {m.label: m.value for m in at3.metric}
    if werte.get("Kosten dieser Umwandlung") != "$0.0044" or werte.get("100 solche Umwandlungen") != "$0.44":
        fehler.append(f"Preisrechner: {werte}")
    if not any("$0.20 pro Million Eingabe-Tokens" in c.value for c in at3.caption):
        fehler.append("Preisangabe zum Modell fehlt")
    if at2.metric:
        fehler.append("Preisrechner erscheint auch ohne OpenAI-Umwandlung (YAML-Weg)")

    # Bewertung wählbar (23.09.2026): pro Antwort mit/ohne Abzug oder alles richtig — geprüft am gebauten Zip
    def mc_xml(wahl: str, mit_abzug: bool) -> str:
        at4 = neu()
        at4.session_state["yaml"] = beispiel
        at4.session_state["pdf_name"] = "test"
        at4.run()
        at4.radio(key="bewertung").set_value(wahl)
        at4.checkbox(key="abzug").set_value(mit_abzug)
        at4.run()
        next(b for b in at4.button if b.label == "Zip für OLAT bauen").click()
        at4.run()
        if "zip" not in at4.session_state:
            return ""
        with zipfile.ZipFile(io.BytesIO(at4.session_state["zip"])) as z:
            return next(d for n in z.namelist() if n.endswith(".xml")
                        and 'title="A2 Leichtmetalle"' in (d := z.read(n).decode("utf-8")))
    pro, ohne, alles = (mc_xml("Punkte pro richtige Antwort", True), mc_xml("Punkte pro richtige Antwort", False),
                        mc_xml("Punkte nur, wenn alles richtig ist", True))
    if 'mappedValue="1.0"' not in pro or 'mappedValue="-0.5"' not in pro:
        fehler.append("pro Antwort mit Abzug: Mapping fehlt")
    if 'mappedValue="1.0"' not in ohne or 'mappedValue="0.0"' not in ohne or "-0.5" in ohne:
        fehler.append("pro Antwort ohne Abzug: falsche Antworten ziehen trotzdem ab")
    if not alles or "mapping" in alles:
        fehler.append("alles richtig: trotzdem Teilpunkte")
    kopf = umwandeln.mit_bewertung("---\nbewertung: alles\nabzug: 1\ntitel: x\nfragen:\n  - abzug: 2\n", True, False)
    if kopf != "---\nbewertung: antwort\nabzug: 0\ntitel: x\nfragen:\n  - abzug: 2\n":
        fehler.append(f"mit_bewertung: {kopf!r}")

    # Testaufbau (27.09.2026): Standard = Sektionen, ein Teil, neutral, ohne Zeitlimit und Grenze
    def paket(einstellen=None) -> tuple[str, str, dict]:
        at5 = neu()
        at5.session_state["yaml"] = beispiel
        at5.session_state["pdf_name"] = "test"
        at5.run()
        if einstellen:
            einstellen(at5)
            at5.run()
        next(b for b in at5.button if b.label == "Zip für OLAT bauen").click()
        at5.run()
        if at5.exception or "zip" not in at5.session_state:
            return "", "", {"fehler": [e.value for e in at5.error] or at5.exception}
        with zipfile.ZipFile(io.BytesIO(at5.session_state["zip"])) as z:
            test = next(d for n in z.namelist() if n.startswith("test") and (d := z.read(n).decode("utf-8")))
            return test, z.read("QTI21PackageConfig.xml").decode("utf-8"), at5.session_state["zip_info"]
    test, konf, info = paket()
    if (info.get("teile"), info.get("sektionen"), info.get("konfig")) != (1, n_sek, "neutral") \
            or "timeLimits" in test or "PASS" in test or "passedType" in konf:
        fehler.append(f"Standard-Aufbau: {info}")

    def alles_an(a):
        a.checkbox(key="mehrere_teile").set_value(True)
        a.run()
        a.multiselect(key="teile_ab").set_value([a.multiselect(key="teile_ab").options[0]])
        a.selectbox(key="konfig").set_value("summativ")
        a.checkbox(key="mit_zeitlimit").set_value(True)
        a.checkbox(key="mit_bestehen").set_value(True)
        a.run()
        a.number_input(key="zeitlimit").set_value(30)
        a.number_input(key="bestehen").set_value(4.5)
    test, konf, info = paket(alles_an)
    if (info.get("teile"), info.get("konfig")) != (2, "summativ") or test.count("<testPart") != 2 \
            or 'maxTime="1800.0"' not in test or '<baseValue baseType="float">4.5' not in test \
            or "<maxAttempts>1</maxAttempts>" not in konf or "passedType" not in konf:
        fehler.append(f"Teile/Zeitlimit/Grenze/summativ: {info}")

    def eine(a):
        a.checkbox(key="mehrere_sektionen").set_value(False)
    test, _, info = paket(eine)
    if info.get("sektionen") != 1 or info.get("fragen") != n_fragen:
        fehler.append(f"eine Sektion: {info}")
    if umwandeln.mit_einstellungen("konfig: formativ\nzeitlimit: 9\ntitel: x\n", "neutral") != "konfig: neutral\ntitel: x\n":
        fehler.append("mit_einstellungen ersetzt alte Zeilen nicht")
    # Sektionseinleitung aus dem Modell (27.09.2026): Text, Medien, Bilder an der Sektion
    frage_roh = {k: None for k in umwandeln.FRAGE["properties"]} | {"typ": "essay", "titel": "1 X", "punkte": 2,
                                                                     "frage": "Warum?"}
    sek = umwandeln._sektion({"titel": "Teil A", "einleitung": "Fall: Lara <rot>x</rot>", "medien": ["https://y"],
                              "bilder": [{"datei": "s1_bild1.png", "alt": "a"}], "fragen": [frage_roh]})
    if sek.get("text") != "Fall: Lara x" or sek.get("medien") != ["https://y"] \
            or sek.get("bilder") != [{"datei": "bilder/s1_bild1.png", "alt": "a"}]:
        fehler.append(f"_sektion: {sek}")
    leer = umwandeln._sektion({"titel": "T", "einleitung": None, "medien": None, "bilder": None, "fragen": [frage_roh]})
    if set(leer) != {"titel", "fragen"}:
        fehler.append(f"_sektion ohne Einleitung: {leer}")
    # eine Sektion: die Einleitung wandert in die Fragen ihrer Sektion zurück, nicht über alle
    zwei = yaml.safe_dump({"titel": "x", "sektionen": [
        {"titel": "A", "text": "Fall A", "bilder": [{"datei": "bilder/a.png", "alt": ""}], "fragen": [{"typ": "essay", "frage": "a1"}]},
        {"titel": "B", "fragen": [{"typ": "essay", "frage": "b1"}]}]}, allow_unicode=True)
    eins = yaml.safe_load(umwandeln.mit_aufbau(zwei, eine_sektion=True))["sektionen"]
    if len(eins) != 1 or "text" in eins[0] or eins[0]["fragen"][0]["frage"] != "Fall A\n\na1" \
            or not eins[0]["fragen"][0].get("bilder") or eins[0]["fragen"][1]["frage"] != "b1":
        fehler.append(f"eine Sektion mit Einleitung: {eins}")
    # ein Medien-Link: jede Frage mit Verweis «Video» bekommt ihn, ausser ihre Sektion zeigt ihn schon
    v = "https://www.youtube.com/watch?v=q2LBfTE6LI0"
    satz_v = {"titel": "x", "sektionen": [
        {"titel": "A", "medien": [v], "fragen": [{"typ": "sc", "frage": "Laut Video?"}]},
        {"titel": "B", "fragen": [{"typ": "numerical", "frage": "Das Beispiel aus dem Video", "text": "{{#6}}"},
                                  {"typ": "numerical", "frage": "Rechnen Sie", "text": "{{#2}}"}]}]}
    n_v = umwandeln.medien_verteilen(satz_v)
    fb = satz_v["sektionen"][1]["fragen"]
    if n_v != 1 or fb[0].get("medien") != [v] or "medien" in fb[1] or "medien" in satz_v["sektionen"][0]["fragen"][0]:
        fehler.append(f"medien_verteilen: {satz_v}")
    satz_v["sektionen"][1]["fragen"][1]["medien"] = ["https://youtu.be/anders"]
    if umwandeln.medien_verteilen(satz_v) != 0:
        fehler.append("medien_verteilen verteilt trotz zwei verschiedener Links")
    # Punkte je Lückenart aus dem Modell (27.09.2026): Gewichte ins YAML, punkte rechnet olatqti als Summe
    roh_g = {k: None for k in umwandeln.FRAGE["properties"]} | {
        "typ": "gapmixed", "titel": "S6 X", "punkte": 3, "punkte_dropdown": 1, "punkte_text": 2, "laenge": 150,
        "text": "a) «A» → {{*Tatsache|Bewertung}} \\\nBegründung: {{Weil messbar.}}"}
    g = umwandeln._frage(roh_g)
    if (g.get("punkte_dropdown"), g.get("punkte_text"), g.get("laenge"), "punkte" in g) != (1, 2, 150, False) \
            or umwandeln.punkte_von(g) != 3:
        fehler.append(f"_frage mit Gewichten: {g}")
    # Gewicht für eine Art, die es nicht gibt, fällt weg; fehlt eins für eine vorhandene Art: gleichmässig
    g2 = umwandeln._frage(roh_g | {"punkte_text": None})
    if "punkte_dropdown" in g2 or g2.get("punkte") != 3:
        fehler.append(f"_frage mit unvollständigen Gewichten: {g2}")
    # Zeilenwechsel im Lückentext bleiben (das Modell lässt das \ weg), Absätze bleiben Absätze
    roh_z = roh_g | {"punkte_dropdown": None, "punkte_text": None,
                     "text": "a) A → {{*T|B}}\nBegründung: {{x}}\n\nb) B → {{T|*B}} \\\nBegründung: {{y}}\n  \n1. {{p}}\n2. {{q}}"}
    soll_z = "a) A → {{*T|B}} \\\nBegründung: {{x}}\n\nb) B → {{T|*B}} \\\nBegründung: {{y}}\n\n1. {{p}} \\\n2. {{q}}"
    if (ist_z := umwandeln._frage(roh_z)["text"]) != soll_z:
        fehler.append(f"Zeilen im Lückentext: {ist_z!r}")
    # Sätze aus dem PDF, die im Fragensatz fehlen (Lesetext für einzelne Aufgaben ging verloren)
    pdf_t = ("--- Seite 1 ---\n**Teil C – Kunststoffe**\nThermoplaste lassen sich beim Erwärmen wieder formen, "
             "Duroplaste dagegen nicht.\n**C1 (2 Punkte)**\nUnterstreichen Sie im folgenden Satz die zwei "
             "Kunststoffarten.\n☐ Eisen\nLösung: Thermoplaste und Duroplaste werden nach ihrem Verhalten "
             "beim Erwärmen unterschieden.\nDeutsch · 30 Minuten · Total 12 Punkte und noch mehr Wörter hier")
    satz_t = {"titel": "x", "fragen": [{"typ": "hottext", "frage": "Unterstreichen Sie im folgenden Satz die "
                                                                   "zwei Kunststoffarten.", "text": "[[*A]]"}]}
    if umwandeln.nicht_uebernommen(pdf_t, satz_t) != ["Thermoplaste lassen sich beim Erwärmen wieder formen, "
                                                      "Duroplaste dagegen nicht."]:
        fehler.append(f"nicht_uebernommen: {umwandeln.nicht_uebernommen(pdf_t, satz_t)}")
    # «Einfügen sperren» in der App → essay-nocopypaste im Zip
    at6 = neu()
    at6.session_state["yaml"] = beispiel
    at6.session_state["pdf_name"] = "test"
    at6.run()
    at6.checkbox(key="einfuegen_sperren").set_value(True)
    at6.run()
    next(b for b in at6.button if b.label == "Zip für OLAT bauen").click()
    at6.run()
    if "zip" not in at6.session_state:
        fehler.append(f"Einfügen sperren: kein Zip ({[e.value for e in at6.error]})")
    else:
        with zipfile.ZipFile(io.BytesIO(at6.session_state["zip"])) as z:
            essays = [d for n in z.namelist() if n.startswith("essay") and (d := z.read(n).decode("utf-8"))]
        if not essays or not all('class="essay-nocopypaste"' in d for d in essays):
            fehler.append("Einfügen sperren: Freitexte ohne essay-nocopypaste")
    if "Stoﬀ ﬁx".translate(umwandeln.LIGATUREN) != "Stoff fix":
        fehler.append("Ligaturen nicht aufgelöst")
    selbst = "titel: x\nteile:\n  - fragen: [{typ: essay, frage: a}]\n"
    if umwandeln.mit_aufbau(selbst, True, [1]) != selbst:
        fehler.append("mit_aufbau ändert einen Satz, der schon teile hat")

    for x in fehler:
        print("FEHLER", x)
    print(f"App-Test: {len(fehler)} Fehler")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
