"""Rankenornament für den freien Platz um die Vogeltafel.

Füllt die Bänder über/unter (oder neben) der Tafel mit einer symmetrischen Wellenranke
wie in Buchschmuck des 19. Jahrhunderts: Stiel, eingerollte Seitentriebe, Blätter, Blüten.
Größe und Zahl der Einrollungen richten sich nach dem freien Platz, die Farben kommen aus
der Tafel selbst (Blattgrün, Akzent, Stielton), die Kräftigkeit nach deren Farbigkeit.
"""
import colorsys
import math
import random

from PIL import Image, ImageDraw, ImageOps

SS = 3            # Überabtastung für glatte Linien
MIN_BAND = 40     # schmalere Bänder bleiben leer


def mische(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def farben_aus_tafel(platte, papier, sepia):
    """Blatt-, Akzent- und Stielfarbe aus den häufigsten Tönen der Tafel ableiten."""
    klein = platte.resize((120, max(1, round(120 * platte.height / platte.width))))
    q = klein.quantize(16, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:48]
    toene = []
    gesamt = klein.width * klein.height
    for anzahl, idx in q.getcolors():
        rgb = tuple(pal[idx * 3:idx * 3 + 3])
        if sum(abs(rgb[i] - papier[i]) for i in range(3)) < 60:
            continue  # Papier
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        toene.append({"rgb": rgb, "h": h * 360, "s": s, "v": v, "anteil": anzahl / gesamt})
    if not toene:
        return {"blatt": mische(sepia, papier, 0.45), "blatt2": mische(sepia, papier, 0.6),
                "akzent": sepia, "stiel": sepia, "kraft": 0.3}

    gruen = [t for t in toene if 50 <= t["h"] <= 175 and t["s"] > 0.18 and 0.25 < t["v"] < 0.9]
    if gruen:
        blatt = max(gruen, key=lambda t: t["anteil"] * (0.5 + t["s"]))
    else:  # keine Grüntöne in der Tafel: gedecktes Oliv, zum wärmsten Ton der Tafel gezogen
        warm = max(toene, key=lambda t: t["anteil"] * t["s"])
        blatt = {"rgb": mische((122, 128, 84), warm["rgb"], 0.3), "h": 75}

    def abstand(h1, h2):
        return min(abs(h1 - h2), 360 - abs(h1 - h2))

    bunt = [t for t in toene if t["s"] > 0.35 and t["v"] > 0.3 and t["anteil"] > 0.008
            and abstand(t["h"], blatt["h"]) > 45]
    akzent = max(bunt, key=lambda t: t["s"] ** 2 * t["v"] * (0.05 + t["anteil"]))["rgb"] if bunt \
        else mische(sepia, (170, 80, 50), 0.5)
    dunkel = min(toene, key=lambda t: t["v"])["rgb"]
    kraft = sum(t["s"] * t["anteil"] for t in toene) / sum(t["anteil"] for t in toene)
    return {
        "blatt": mische(blatt["rgb"], papier, 0.18),
        "blatt2": mische(mische(blatt["rgb"], dunkel, 0.35), papier, 0.15),
        "akzent": mische(akzent, papier, 0.1),
        "stiel": mische(mische(dunkel, sepia, 0.6), papier, 0.1),
        "kraft": max(0.25, min(1.0, kraft * 2.2)),  # blasse Stiche → zartes Ornament
    }


# ------------------------------------------------------------------ Bausteine

def _blatt(d, p, winkel, laenge, farbe, rand, kraft, kruemmung=0.25):
    """Mandelförmiges, leicht geschwungenes Blatt ab Punkt p in Richtung winkel."""
    breite = laenge * 0.36
    c, s = math.cos(winkel), math.sin(winkel)
    n = 9
    oben, unten = [], []
    for i in range(n + 1):
        t = i / n
        mitte = laenge * t
        biegung = kruemmung * laenge * math.sin(math.pi * t) * 0.5
        w = breite * math.sin(math.pi * t ** 0.8) * 0.5
        for seite, liste in ((1, oben), (-1, unten)):
            q = biegung + seite * w
            liste.append((p[0] + c * mitte - s * q, p[1] + s * mitte + c * q))
    kontur = oben + unten[::-1]
    alpha = round(255 * (0.35 + 0.65 * kraft))
    d.polygon(kontur, fill=farbe + (alpha,))
    d.line(kontur + [kontur[0]], fill=rand + (230,), width=max(1, round(SS * 0.55)))
    ader = [((oben[i][0] + unten[i][0]) / 2, (oben[i][1] + unten[i][1]) / 2)
            for i in range(n)]
    d.line(ader, fill=rand + (150,), width=max(1, round(SS * 0.4)))


def _linie(d, punkte, farbe, w0, w1):
    """Polylinie mit von w0 nach w1 auslaufender Stärke."""
    n = len(punkte)
    for i in range(n - 1):
        w = w0 + (w1 - w0) * i / max(1, n - 2)
        d.line([punkte[i], punkte[i + 1]], fill=farbe + (255,), width=max(1, round(w)))
        r = w / 2
        x, y = punkte[i + 1]
        d.ellipse((x - r, y - r, x + r, y + r), fill=farbe + (255,))


def _bluete(d, p, r, farbe, rand, kraft, rng):
    """Kleine fünfblättrige Blüte mit dunkler Mitte."""
    alpha = round(255 * (0.45 + 0.55 * kraft))
    start = rng.uniform(0, math.tau)
    for i in range(5):
        a = start + i * math.tau / 5
        cx, cy = p[0] + math.cos(a) * r * 0.62, p[1] + math.sin(a) * r * 0.62
        rr = r * 0.52
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=farbe + (alpha,),
                  outline=rand + (210,), width=max(1, round(SS * 0.5)))
    rr = r * 0.3
    d.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), fill=rand + (255,))


def _beeren(d, p, winkel, r, farbe, rand, kraft):
    alpha = round(255 * (0.45 + 0.55 * kraft))
    for dw, dist in ((0, 1.5), (0.9, 1.25), (-0.9, 1.25)):
        cx = p[0] + math.cos(winkel + dw) * r * dist
        cy = p[1] + math.sin(winkel + dw) * r * dist
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=farbe + (alpha,),
                  outline=rand + (210,), width=max(1, round(SS * 0.5)))


def _spirale(start, zentrum, drehsinn, windungen, n=70):
    """Punkte einer zum Zentrum hin enger werdenden Einrollung."""
    dx, dy = start[0] - zentrum[0], start[1] - zentrum[1]
    r0, a0 = math.hypot(dx, dy), math.atan2(dy, dx)
    pts = []
    for i in range(n + 1):
        t = i / n
        r = r0 * (1 - t) ** 0.85 * (1 - 0.12 * t) + r0 * 0.06 * (1 - t)
        a = a0 + drehsinn * t * windungen * math.tau
        pts.append((zentrum[0] + r * math.cos(a), zentrum[1] + r * math.sin(a)))
    return pts


def _entlang(pts, abstand, start=0.0):
    """Punkte samt Tangentenwinkel in gleichmäßigen Abständen entlang einer Polylinie."""
    weg, ziel, erg = 0.0, start, []
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        while seg > 0 and weg + seg >= ziel:
            t = (ziel - weg) / seg
            p = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                 pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
            a = math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
            erg.append((p, a, ziel))
            ziel += abstand
        weg += seg
    return erg, weg


# ------------------------------------------------------------------ ein Band

def _bezier(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append(tuple(u ** 3 * p0[j] + 3 * u * u * t * p1[j] + 3 * u * t * t * p2[j]
                         + t ** 3 * p3[j] for j in range(2)))
    return pts


def _einrollung(abzweig, zentrum, r, s, windungen):
    """Seitentrieb: löst sich am Abzweig vom Stiel, läuft außen um den Kreis (zentrum, r)
    und rollt sich nach innen ein. s = Seite (+1/-1), auf der der Stielbogen liegt."""
    w = math.radians(215 if s > 0 else 145)          # Eintritt unten-vorn am Kreis
    q = (zentrum[0] + r * math.cos(w), zentrum[1] + r * math.sin(w))
    dreh = -1 if s > 0 else 1
    tq = (-math.sin(w) * dreh, math.cos(w) * dreh)   # Laufrichtung am Eintritt
    k = math.dist(abzweig, q) * 0.45
    pts = _bezier(abzweig, (abzweig[0] + k * 0.8, abzweig[1] - s * k * 0.45),
                  (q[0] - tq[0] * k, q[1] - tq[1] * k), q)
    n = 80
    for i in range(1, n + 1):
        t = i / n
        rr = r * (1 - 0.93 * t ** 1.45)
        a = w + dreh * t * windungen * math.tau
        pts.append((zentrum[0] + rr * math.cos(a), zentrum[1] + rr * math.sin(a)))
    return pts, dreh


def _welle(bild, d, W, H, rand, nutz, f, rng):
    """Schmales Band: gewellter Stiel mit wechselständigen Blättern und Beeren."""
    ymid, halb = H / 2, W / 2 - rand
    amp = nutz * 0.2
    n = max(2, round(halb / (nutz * 1.15)))
    lh = halb / n
    blatt_l = min(nutz * 0.52, lh * 0.5)
    stiel_w = max(1.1 * SS, nutz / 26)
    s0 = rng.choice((-1, 1))
    stiel = [(W / 2 + x, ymid + s0 * amp * math.sin(math.pi * x / lh))
             for x in [i * halb / 200 for i in range(201)]]
    marken, _ = _entlang(stiel, lh / 3, start=lh / 6)
    for j, (p, a, _) in enumerate(marken):
        seite = 1 if (j // 3) % 2 == 0 else -1     # Blätter stehen außen am jeweiligen Bogen
        seite *= s0
        if j % 3 == 1:
            _beeren(d, (p[0], p[1] - seite * nutz * 0.3), -seite * math.pi / 2,
                    max(1.6 * SS, nutz * 0.055), f["akzent"], f["stiel"], f["kraft"])
            d.line([p, (p[0], p[1] - seite * nutz * 0.22)], fill=f["stiel"] + (255,),
                   width=max(1, round(stiel_w * 0.5)))
        _blatt(d, p, a + seite * 0.9, blatt_l, f["blatt"] if j % 2 else f["blatt2"],
               f["stiel"], f["kraft"], 0.28 * seite)
    _linie(d, stiel, f["stiel"], stiel_w, stiel_w * 0.7)
    bild = Image.alpha_composite(bild, ImageOps.mirror(bild))
    d = ImageDraw.Draw(bild)
    _bluete(d, (W / 2, ymid), max(3.5 * SS, nutz * 0.2), f["akzent"], f["stiel"], f["kraft"], rng)
    return bild.resize((W // SS, H // SS), Image.LANCZOS)


def _band(w, h, f, rng):
    """Wellenranke in einem liegenden Band (w×h Pixel). Gezeichnet wird die rechte Hälfte
    ab der Mitte, die linke entsteht durch Spiegeln."""
    W, H = w * SS, h * SS
    bild = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    rand = 8 * SS
    nutz = H - 2 * rand
    ymid = H / 2
    halb = W / 2 - rand
    # Platzaufteilung: Der Stielbogen baucht um amp aus, darunter sitzt die Einrollung
    amp = nutz * 0.2
    r = (nutz / 2 + amp) / 2 - 3 * SS
    n = max(1, round(halb / (r * 2.2)))    # Einrollungen je Seite
    lh = halb / n                          # Länge einer Halbwelle
    if r > lh * 0.47:                      # schmal und hoch: Kreise passen nicht nebeneinander
        r = lh * 0.47
        amp = min(nutz * 0.3, max(nutz * 0.12, nutz / 2 - r * 1.2))
    if r < 26 * SS:                        # zu wenig Platz für Einrollungen: schlichte Blattwelle
        return _welle(bild, d, W, H, rand, nutz, f, rng)
    blatt_l = min(34 * SS, max(5 * SS, r * 0.56))
    stiel_w = max(1.2 * SS, min(2.6 * SS, r / 28))
    kraft = f["kraft"]
    s0 = rng.choice((-1, 1))

    def stiel_p(x):
        return (W / 2 + x, ymid + s0 * amp * math.sin(math.pi * x / lh))

    def stiel_a(x):
        return math.atan2(s0 * amp * math.pi / lh * math.cos(math.pi * x / lh), 1)

    stiel = [stiel_p(i * halb / 200) for i in range(201)]
    blaetter, triebe, blueten, beeren = [], [], [], []

    for k in range(n):
        s = s0 if k % 2 == 0 else -s0      # Seite, zu der der Stiel in dieser Halbwelle ausbaucht
        x_a = k * lh
        zentrum = (W / 2 + x_a + lh * 0.5, ymid - s * (nutz / 2 - r))
        trieb, dreh = _einrollung(stiel_p(x_a), zentrum, r, s, rng.uniform(1.6, 1.85))
        triebe.append((trieb, stiel_w * 0.9))
        blueten.append((trieb[-1], max(3.5 * SS, r * 0.13)))
        # Blätter außen an der Einrollung, zur Spitze hin kleiner; innen kleine Gegenblätter
        marken, laenge = _entlang(trieb, blatt_l * 0.58, start=blatt_l * 1.5)
        for j, (p, a, weg) in enumerate(marken):
            t = weg / laenge
            if t > 0.86:
                break
            l = blatt_l * (1 - 0.62 * t) * rng.uniform(0.88, 1.08)
            blaetter.append((p, a - dreh * rng.uniform(0.8, 1.1), l,
                             f["blatt"] if j % 3 else f["blatt2"], -0.3 * dreh))
            if j % 2 == 0 and 0.12 < t < 0.6:
                blaetter.append((p, a + dreh * rng.uniform(0.75, 1.0), l * 0.62,
                                 f["blatt2"], 0.3 * dreh))
        # Großes Ornament: kleiner Gegentrieb im Inneren der Einrollung
        if r > 40 * SS:
            p, a, _ = marken[len(marken) // 4]
            z = (zentrum[0] + (p[0] - zentrum[0]) * 0.42, zentrum[1] + (p[1] - zentrum[1]) * 0.42)
            innen = _spirale(p, z, -dreh, 1.1, n=40)
            triebe.append((innen, stiel_w * 0.55))
            beeren.append((innen[-1], max(1.8 * SS, r * 0.035)))
            for q, b, _ in _entlang(innen, blatt_l * 0.5, start=blatt_l * 0.4)[0][:3]:
                blaetter.append((q, b + dreh * 0.95, blatt_l * 0.5, f["blatt"], 0.3 * dreh))
        # Blätter auf dem Rücken des Stielbogens
        for u in (0.22, 0.4, 0.6, 0.8):
            x = x_a + lh * u
            blaetter.append((stiel_p(x), stiel_a(x) + s * rng.uniform(0.8, 1.05),
                             blatt_l * rng.uniform(0.75, 0.95), f["blatt"], 0.28 * s))
        # Zweig mit Beeren im Zwickel zwischen zwei Bögen (außen, am Übergang)
        x = x_a + lh
        frei = nutz / 2 - 2 * SS
        if frei > 14 * SS and (k < n - 1 or True):
            p = stiel_p(x_a + lh * 0.93)
            ziel = (min(W / 2 + x + lh * 0.02, W / 2 + halb - blatt_l * 0.45),
                    ymid + s * frei * 0.78)
            zweig = _bezier(p, (p[0] + lh * 0.1, p[1] + s * frei * 0.2),
                            (ziel[0] + lh * 0.08, ziel[1] - s * frei * 0.35), ziel, n=16)
            if True:
                triebe.append((zweig, stiel_w * 0.5))
                beeren.append((zweig[-1], max(1.8 * SS, r * 0.04)))
                for q, b, _ in _entlang(zweig, blatt_l * 0.55, start=blatt_l * 0.45)[0][:3]:
                    for seite in (1, -1):
                        blaetter.append((q, b + seite * 0.85, blatt_l * 0.55, f["blatt2"],
                                         0.25 * seite))

    for p, a, l, farbe, kr in blaetter:
        _blatt(d, p, a, l, farbe, f["stiel"], kraft, kr)
    for pts, breite in triebe:
        _linie(d, pts, f["stiel"], breite, SS * 0.5)
    _linie(d, stiel, f["stiel"], stiel_w, stiel_w * 0.6)
    for p, rr in beeren:
        _beeren(d, p, rng.uniform(0, math.tau), rr, f["akzent"], f["stiel"], kraft)
    for p, rr in blueten:
        _bluete(d, p, rr, f["akzent"], f["stiel"], kraft, rng)

    bild = Image.alpha_composite(bild, ImageOps.mirror(bild))
    d = ImageDraw.Draw(bild)   # Mittelstück: Blüte, die beide Hälften verbindet
    _bluete(d, (W / 2, ymid), max(4.5 * SS, r * 0.16), f["akzent"], f["stiel"], kraft, rng)
    return bild.resize((w, h), Image.LANCZOS)


def zeichne(img, baender, platte, papier, sepia, saat):
    """Ornament in die freien Bänder setzen. baender: Liste (x0, y0, x1, y1, lage) mit lage
    'oben' | 'unten' | 'links' | 'rechts' (wo das Band relativ zur Tafel liegt)."""
    f = farben_aus_tafel(platte, papier, sepia)
    for x0, y0, x1, y1, lage in baender:
        w, h = x1 - x0, y1 - y0
        liegend = lage in ("oben", "unten")
        if (h if liegend else w) < MIN_BAND or (w if liegend else h) < 120:
            continue
        rng = random.Random(f"{saat}-{'s' if liegend else 'w'}")  # Gegenstücke gleich
        band = _band(w, h, f, rng) if liegend else _band(h, w, f, rng)
        if lage == "unten":
            band = ImageOps.flip(band)
        elif lage == "links":
            band = band.rotate(90, expand=True)
        elif lage == "rechts":
            band = ImageOps.mirror(band.rotate(90, expand=True))
        img.paste(band, (x0, y0), band)
