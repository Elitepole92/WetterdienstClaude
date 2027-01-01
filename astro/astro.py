#!/usr/bin/env python3
"""Abendbild fürs E-Ink-Display: zwei Astronomie-Aufnahmen übereinander (480×800, dunkel).

Quellen (alle ohne Schlüssel, Bilder frei verwendbar mit Quellenangabe):
  - ESA/Webb, ESA/Hubble, ESO, NOIRLab: Bild-Feeds derselben Technik (RSS, das Bild steckt
    als 1280-px-JPEG in der Anlage), Lizenz CC BY 4.0
  - NASA „Astronomy Picture of the Day“ über die neue Schnittstelle auf science.nasa.gov –
    nur Tage ohne Copyright-Vermerk (viele APOD-Bilder gehören Astrofotografen)
  - Reserve: zufälliges Hubble-„Picture of the Week“ aus dem Archiv 2011–2025

Auswahl: oben das neueste noch nicht gezeigte Bild, unten ein zweites aus einer anderen
Quelle. Gezeigte Bilder merkt sich astro.json, damit sich wochenlang nichts wiederholt.
Ergebnis: astro/astro.png und – damit das Display nichts umstellen muss – vogel/vogel.png.

Aufruf: python3 astro/astro.py
"""
import io
import json
import random
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
FONTS = WURZEL / "vogel" / "fonts"
INFO = HIER / "astro.json"
TZ = ZoneInfo("Europe/Berlin")
UA = "VogelLexikon/1.0 (https://github.com/Elitepole92/WetterdienstClaude)"

BREITE, HOEHE = 480, 800
BILD = (436, 310)                     # Größe eines Bildfelds
# Papiergrund wie beim Vogelbild: ohne Beleuchtung deutlich kontrastreicher als Schwarz
PAPIER, TINTE, SEPIA = (244, 234, 211), (28, 22, 16), (92, 64, 40)
GAMMA = 0.62                          # Mitteltöne der Aufnahmen anheben (E-Ink zeigt Dunkles zu dunkel)
MIN_HELL = 0.15                       # so viel Bildfläche muss mindestens leuchten
VERLAUF_LAENGE = 120                  # so viele gezeigte Bilder merken (2 pro Tag)

FEEDS = [
    # (Kürzel, Quellenangabe, Feed-URL) – kuratierte Reihen zuerst, sie zeigen fast nur
    # sehenswerte Himmelsaufnahmen; die allgemeinen Feeds enthalten auch Grafiken
    ("webb", "ESA/Webb", "https://esawebb.org/images/potm/feed/"),
    ("webb", "ESA/Webb", "https://esawebb.org/images/feed/"),
    ("hubble", "ESA/Hubble", "https://esahubble.org/images/feed/"),
]
# Aus den allgemeinen Feeds nur Hauptbilder: Bild des Monats/der Woche und das jeweils erste
# Bild einer Pressemitteilung (…a); die weiteren (…b, …c) sind meist Diagramme und Karten
HAUPTBILD = re.compile(r":(potm\d+a?|potw\d+a?|[a-z]+\d{4}a)$")
APOD = "https://science.nasa.gov/wp-json/wp/v2/apod-basic?per_page=8"
HUBBLE_ARCHIV = "https://cdn.esahubble.org/archives/images/screen/{id}.jpg"
# Motive, die keine Himmelsaufnahme sind (Gebäude, Personen, Grafiken) – grob am Titel erkannt
KEIN_HIMMEL = re.compile(r"\b(telescope|observatory|dome|antenna|staff|team|visit|ceremony|"
                         r"artist|illustration|impression|logo|infographic|poster|mirror|"
                         r"construction|launch|spectrum|diagram|annotated|sunset|sunrise|"
                         r"context|constellation|chart|compass|labell?ed|graph|comparison|"
                         r"location|zoom|scale|field|cover|calendar|crop)\b", re.I)


def hole(url, versuche=3, grenze=40_000_000):
    """Lädt eine URL; wiederholt bei 429/5xx mit Pause."""
    for i in range(versuche):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                daten = r.read(grenze + 1)
                if len(daten) > grenze:
                    raise ValueError("Datei zu groß")
                return daten
        except Exception as e:
            code = getattr(e, "code", None)
            print(f"  {url[:90]} → {e}", file=sys.stderr)
            if code not in (429, 500, 502, 503, 504, None) or i == versuche - 1:
                raise
            time.sleep(6 * (i + 1))


def text(s):
    s = str(s or "")
    m = re.fullmatch(r"b(['\"])(.*)\1", s, re.S)        # manche Archiv-Titel kommen als b'…'
    if m:
        try:
            s = m.group(2).encode("latin-1", "backslashreplace").decode("unicode_escape") \
                 .encode("latin-1").decode("utf-8")
        except Exception:
            s = m.group(2)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def aus_feed(kuerzel, quelle, url):
    """Einträge eines Bild-Feeds: Titel, Datum, Bild-URL (Anlage), Kennung."""
    wurzel = ET.fromstring(hole(url))
    eintraege = []
    for item in wurzel.iter("item"):
        anlage = item.find("enclosure")
        bild = anlage.get("url") if anlage is not None else None
        titel = text(item.findtext("title"))
        if not bild or not re.search(r"\.(jpe?g|png)(\?|$)", bild, re.I):
            continue
        try:
            datum = parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
        except Exception:
            datum = ""
        kennung = f"{kuerzel}:{bild.rsplit('/', 1)[-1].rsplit('.', 1)[0]}"
        eintraege.append({"id": kennung, "titel": titel, "datum": datum, "bild": bild,
                          "quelle": quelle, "herkunft": kuerzel})
    return eintraege


def aus_apod():
    """Neueste NASA-Bilder des Tages – nur Fotos ohne Copyright-Vermerk."""
    eintraege = []
    alle = json.loads(hole(APOD))
    print(f"apod: {len(alle)} Tage gelesen, davon "
          f"{sum(1 for e in alle if text(e.get('copyright')))} mit Copyright-Vermerk")
    for e in alle:
        if e.get("media_type") != "image" or text(e.get("copyright")) or not e.get("hdurl"):
            continue
        bild = re.sub(r"([?&])w=\d+", r"\g<1>w=1400", e["hdurl"])
        bild = re.sub(r"([?&])h=\d+", r"\g<1>h=1400", bild)
        eintraege.append({"id": f"apod:{e.get('date')}", "titel": text(e.get("title")),
                          "datum": str(e.get("date", "")), "bild": bild,
                          "quelle": "NASA APOD", "herkunft": "apod"})
    return eintraege


def aus_archiv(rng, anzahl=6):
    """Zufällige Hubble-Bilder der Woche (Archiv 2011–2025) als Reserve."""
    eintraege = []
    for _ in range(anzahl):
        kennung = f"potw{rng.randint(11, 25):02d}{rng.randint(1, 52):02d}a"
        eintraege.append({"id": f"hubble:{kennung}", "titel": "", "datum": "",
                          "bild": HUBBLE_ARCHIV.format(id=kennung),
                          "quelle": "ESA/Hubble", "herkunft": "hubble",
                          "json": f"https://esahubble.org/images/{kennung}/api/json/"})
    return eintraege


def lade_bild(eintrag):
    bild = Image.open(io.BytesIO(hole(eintrag["bild"]))).convert("RGB")
    if eintrag.get("json") and not eintrag["titel"]:
        try:
            eintrag["titel"] = text(json.loads(hole(eintrag["json"], versuche=1)).get("Title"))
        except Exception:
            eintrag["titel"] = "Hubble: Bild der Woche"
    return bild


def eignung(bild, warum=None):
    """Grobe Bewertung fürs E-Ink: genug leuchtende Fläche, farbig, passendes Format.
    -1 = ungeeignet; der Grund landet in der Liste `warum`."""
    def nein(grund):
        if warum is not None:
            warum.append(grund)
        return -1
    b, h = bild.size
    if b < 700 or h < 500:
        return nein("zu klein")
    klein = bild.resize((96, 70)).convert("RGB")
    px = list(klein.getdata())
    dunkel = sum(1 for r, g, bl in px if max(r, g, bl) < 28) / len(px)
    weiss = sum(1 for r, g, bl in px if min(r, g, bl) > 225) / len(px)
    if weiss > 0.12:                       # weiße Flächen = Grafik oder Karte
        return nein(f"Grafik ({weiss:.0%} weiß)")
    # leuchtende Fläche: was nach dem Aufhellen (GAMMA) deutlich über dem Himmel liegt
    hell = sum(1 for r, g, bl in px if max(r, g, bl) > 64) / len(px)
    if hell < MIN_HELL:                    # säuft auf dem E-Ink ab
        return nein(f"zu dunkel ({hell:.0%} leuchtend)")
    # Farbigkeit nach Hasler/Süsstrunk
    rg = [r - g for r, g, bl in px]
    yb = [0.5 * (r + g) - bl for r, g, bl in px]
    def streu(v):
        m = sum(v) / len(v)
        return (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5, m
    (s1, m1), (s2, m2) = streu(rg), streu(yb)
    farbe = (s1 ** 2 + s2 ** 2) ** 0.5 + 0.3 * (m1 ** 2 + m2 ** 2) ** 0.5
    format_ = 1 - min(1, abs(b / h - BILD[0] / BILD[1]) / 1.2)   # nah am Bildfeld = wenig Beschnitt
    return farbe / 60 + format_ + min(1.0, hell * 1.5)


def aufbereiten(bild):
    """Auf das Bildfeld zuschneiden; Himmel auf echtes Schwarz ziehen, Mitteltöne aufhellen,
    Farben kräftigen."""
    b = ImageOps.fit(bild, BILD, Image.LANCZOS, centering=(0.5, 0.5))
    b = b.point(lambda v: 0 if v < 14 else min(255, int((v - 14) * 255 / 232)))
    b = b.point(lambda v: int(255 * (v / 255) ** GAMMA))
    return ImageEnhance.Color(b).enhance(1.3)


def schrift(art, groesse):
    datei = {"n": "IMFeENrm28P.ttf", "k": "IMFeENit28P.ttf"}[art]
    return ImageFont.truetype(str(FONTS / datei), groesse)


BINDEWOERTER = {"in", "of", "the", "a", "an", "and", "or", "at", "on", "to", "for", "with",
                "from", "by", "as", "its", "their", "into", "around", "near", "within", "amid",
                "among", "behind", "beyond", "through", "over", "under", "between"}


def kuerze(d, s, font, breite):
    """Quellenangabe: notfalls hart kürzen."""
    if d.textlength(s, font=font) <= breite:
        return s
    while s and d.textlength(s + "…", font=font) > breite:
        s = s[:-1].rstrip(" ,:;–-")
    return s + "…"


def _umbruch(d, woerter, font, breite):
    """Wörter auf höchstens zwei Zeilen verteilen; None, wenn es nicht passt. Die erste
    Zeile endet möglichst nicht auf einem Bindewort."""
    for n in range(len(woerter) - 1, 0, -1):
        z1, z2 = " ".join(woerter[:n]), " ".join(woerter[n:])
        if d.textlength(z1, font=font) <= breite and d.textlength(z2, font=font) <= breite:
            if woerter[n - 1].lower() in BINDEWOERTER and n > 1:
                a1, a2 = " ".join(woerter[:n - 1]), " ".join(woerter[n - 1:])
                if d.textlength(a2, font=font) <= breite:
                    return [a1, a2]
            return [z1, z2]
    return None


def titel_passend(d, titel, breite):
    """Titel so setzen, dass er ganz lesbar bleibt: erst Klammerzusätze weg, dann kleinere
    Schrift, dann zwei Zeilen. Reicht auch das nicht, endet er an einer Sinngrenze (vor
    „of“, „in“, „and“ …, nach Doppelpunkt oder Komma) – nie mitten im Wort.
    Rückgabe: (Zeilen, Schrift)."""
    t = re.sub(r"\s*\([^)]*\)", "", titel).strip() or titel
    for groesse in (24, 22):
        f = schrift("n", groesse)
        if d.textlength(t, font=f) <= breite:
            return [t], f
    f = schrift("n", 19)
    woerter = t.split()
    zeilen = _umbruch(d, woerter, f, breite)
    if zeilen:
        return zeilen, f
    # zu lang für zwei Zeilen: an Sinngrenzen kürzen, bis es passt
    for n in range(len(woerter) - 1, 1, -1):
        if woerter[n].lower().strip(",") in BINDEWOERTER or woerter[n - 1][-1] in ",:;–—":
            teil = woerter[:n]
            while teil and teil[-1].lower().strip(",") in BINDEWOERTER:
                teil.pop()
            teil[-1] = teil[-1].rstrip(",:;–—")
            zeilen = _umbruch(d, teil, f, breite) if len(teil) > 1 else None
            if zeilen:
                return zeilen, f
    while len(woerter) > 2 and not _umbruch(d, woerter, f, breite):
        woerter.pop()
    return _umbruch(d, woerter, f, breite) or [woerter[0]], f


def seite(paar):
    """Zwei Bilder übereinander auf Papiergrund, darunter jeweils Titel und Quelle."""
    img = Image.new("RGB", (BREITE, HOEHE), PAPIER)
    d = ImageDraw.Draw(img)
    d.rectangle((4, 4, BREITE - 5, HOEHE - 5), outline=TINTE, width=3)
    d.rectangle((10, 10, BREITE - 11, HOEHE - 11), outline=TINTE, width=1)
    x0, x1, y = 22, BREITE - 22, 22
    f_quelle = schrift("k", 17)
    for i, (eintrag, bild) in enumerate(paar):
        img.paste(aufbereiten(bild), (x0, y))
        d.rectangle((x0 - 1, y - 1, x1, y + BILD[1]), outline=SEPIA, width=1)
        grund = y + BILD[1] + 30
        quelle = kuerze(d, eintrag["quelle"], f_quelle, 120)
        b_quelle = d.textlength(quelle, font=f_quelle)
        zeilen, f_t = titel_passend(d, eintrag["titel"] or "Ohne Titel", x1 - x0 - b_quelle - 14)
        if len(zeilen) == 1:
            d.text((x0, grund), zeilen[0], font=f_t, fill=TINTE, anchor="ls")
        else:
            d.text((x0, grund - 9), zeilen[0], font=f_t, fill=TINTE, anchor="ls")
            d.text((x0, grund + 12), zeilen[1], font=f_t, fill=TINTE, anchor="ls")
        d.text((x1, grund), quelle, font=f_quelle, fill=SEPIA, anchor="rs")
        y += BILD[1] + 54
        if i == 0:                         # Zierlinie mit kleinem Stern zwischen den Bildern
            xm, ym = BREITE // 2, y + 5
            d.line((150, ym, xm - 12, ym), fill=SEPIA, width=1)
            d.line((xm + 12, ym, 330, ym), fill=SEPIA, width=1)
            r = 6
            d.polygon([(xm, ym - r), (xm + r * .28, ym - r * .28), (xm + r, ym),
                       (xm + r * .28, ym + r * .28), (xm, ym + r), (xm - r * .28, ym + r * .28),
                       (xm - r, ym), (xm - r * .28, ym - r * .28)], fill=SEPIA)
            y += 14
    return img


def main():
    jetzt = datetime.now(TZ)
    info = json.loads(INFO.read_text("utf-8")) if INFO.exists() else {}
    verlauf = info.get("verlauf", [])
    rng = random.Random()

    kandidaten = []
    for kuerzel, quelle, url in FEEDS:
        try:
            neu = aus_feed(kuerzel, quelle, url)
            print(f"{kuerzel}: {len(neu)} Einträge")
            kandidaten += neu
        except Exception as e:
            print(f"{kuerzel}: Feed nicht lesbar ({e})", file=sys.stderr)
    try:
        neu = aus_apod()
        print(f"apod: {len(neu)} freie Einträge")
        kandidaten += neu
    except Exception as e:
        print(f"apod: nicht lesbar ({e})", file=sys.stderr)

    gesehen, frisch = set(), []
    for k in kandidaten:
        if k["id"] in verlauf or k["id"] in gesehen or KEIN_HIMMEL.search(k["titel"]):
            continue
        if k["herkunft"] != "apod" and not HAUPTBILD.search(k["id"]):
            continue
        gesehen.add(k["id"])
        frisch.append(k)
    frisch.sort(key=lambda k: k["datum"], reverse=True)   # Neueste zuerst
    # Reserve ans Ende: Archivbilder, falls die Feeds nichts Neues (oder gar nichts) liefern
    frisch += [k for k in aus_archiv(rng, 10) if k["id"] not in verlauf]

    # Je Bildfeld bis zu drei Kandidaten laden und den geeignetsten (hell, farbig) nehmen
    paar, rest = [], list(frisch)
    while len(paar) < 2 and rest:
        auswahl = []
        while rest and len(auswahl) < 3:
            k = rest.pop(0)
            if paar and k["herkunft"] == paar[0][0]["herkunft"] and \
                    any(x["herkunft"] != k["herkunft"] for x in rest):
                continue                   # zweites Bild möglichst aus anderer Quelle
            try:
                bild = lade_bild(k)
            except Exception as e:
                print(f"  übersprungen: {k['id']} ({e})", file=sys.stderr)
                continue
            warum = []
            wert = eignung(bild, warum)
            print(f"  {k['id']}: Eignung {wert:.2f} {' '.join(warum)} – {k['titel'][:60]}")
            if wert >= 0.6:
                auswahl.append((wert, k, bild))
        if auswahl:
            wert, k, bild = max(auswahl, key=lambda a: a[0])
            paar.append((k, bild))
            # die nicht gewählten bleiben für das nächste Feld bzw. die nächsten Tage im Rennen
            rest = [x for _, x, _ in auswahl if x is not k] + rest
    if len(paar) < 2:
        sys.exit("Keine zwei geeigneten Bilder gefunden – altes Bild bleibt stehen.")

    bild = seite(paar)
    bild.save(HIER / "astro.png", optimize=True)
    bild.save(WURZEL / "vogel" / "vogel.png", optimize=True)   # dieselbe Adresse wie morgens der Vogel
    info = {
        "bilder": [{k: e[k] for k in ("id", "titel", "datum", "quelle", "bild")} for e, _ in paar],
        "stand": jetzt.strftime("%d.%m. %H:%M Uhr"),
        "astro_am": jetzt.date().isoformat(),
        "verlauf": ([e["id"] for e, _ in paar] + verlauf)[:VERLAUF_LAENGE],
    }
    INFO.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(info["bilder"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
