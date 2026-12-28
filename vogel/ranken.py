"""Organisches Rankenwerk für den freien Platz um die Vogeltafel.

Statt eines gespiegelten Ornaments wachsen Triebe wie Pflanzen: Jeder Trieb entspringt
am Motiv (bevorzugt dort, wo die Tafel selbst Gras, Zweige oder Boden zeigt), an einem
älteren Trieb oder kommt vom Seitenrand herein, und steuert in die größte noch freie Fläche.
Die Richtung ändert sich nur allmählich (Trägheit + langsames Rauschen), dadurch entstehen
S-Schwünge statt Kreisbögen. Alles verjüngt sich zur Spitze: Stielbreite, Blattgröße,
Blattabstand. Wie viel wächst, ergibt sich aus dem freien Platz.

Grundlagen (siehe Recherche): Steuer-Läufer nach Art des Ivy Generators (Trägheit, Zufall,
Zug in den freien Raum), Füllsteuerung über den größten leeren Kreis (Wong/Zongker/Salesin),
Gestaltungsregeln nach Jones/Crane/Morris (alles wächst aus einem Stamm, Abzweige tangential,
Gleichgewicht statt Spiegelung, bewusst leere Flächen).
"""
import colorsys
import math
import random

from PIL import Image, ImageDraw, ImageFilter

SS = 3        # Überabtastung beim Zeichnen
ZELLE = 4     # Rasterweite der Belegungskarte in Pixeln
MIN_FREI = 30  # Triebe wachsen, solange irgendwo ein Kreis mit diesem Radius (px) frei ist
MAX_TRIEBE = 18


def mische(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _hsv(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return h * 360, s, v


def _pflanzlich(rgb):
    """Grün, Oliv, Braun, Erdtöne – Farben, aus denen in der Tafel etwas wachsen kann."""
    h, s, v = _hsv(rgb)
    return (45 <= h <= 175 and s > 0.16 and 0.2 < v < 0.92) or (h < 45 and 0.15 < s < 0.65 and v < 0.78)


def farben_aus_tafel(platte, papier, sepia):
    """Blatt-, Akzent- und Stielfarbe aus den häufigsten Tönen der Tafel. Für das E-Ink
    bewusst kräftig und deutlich dunkler als das Papier – blasse Töne zerfallen dort."""
    klein = platte.resize((120, max(1, round(120 * platte.height / platte.width))))
    q = klein.quantize(16, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:48]
    gesamt = klein.width * klein.height
    toene = []
    for anzahl, idx in q.getcolors():
        rgb = tuple(pal[idx * 3:idx * 3 + 3])
        if sum(abs(rgb[i] - papier[i]) for i in range(3)) < 60:
            continue
        h, s, v = _hsv(rgb)
        toene.append({"rgb": rgb, "h": h, "s": s, "v": v, "anteil": anzahl / gesamt})
    if not toene:
        toene = [{"rgb": sepia, "h": 30, "s": 0.5, "v": 0.4, "anteil": 1}]
    gruen = [t for t in toene if 50 <= t["h"] <= 175 and t["s"] > 0.18 and 0.25 < t["v"] < 0.9]
    if gruen:
        blatt = max(gruen, key=lambda t: t["anteil"] * (0.5 + t["s"]))
        blatt_rgb, blatt_h = blatt["rgb"], blatt["h"]
    else:  # keine Grüntöne: gedecktes Oliv, zum wärmsten Ton der Tafel gezogen
        warm = max(toene, key=lambda t: t["anteil"] * t["s"])
        blatt_rgb, blatt_h = mische((110, 122, 70), warm["rgb"], 0.3), 75

    def abstand(h1, h2):
        return min(abs(h1 - h2), 360 - abs(h1 - h2))

    bunt = [t for t in toene if t["s"] > 0.35 and t["v"] > 0.3 and t["anteil"] > 0.008
            and abstand(t["h"], blatt_h) > 45]
    akzent = max(bunt, key=lambda t: t["s"] ** 2 * t["v"] * (0.05 + t["anteil"]))["rgb"] \
        if bunt else mische(sepia, (170, 70, 45), 0.6)
    dunkel = min(toene, key=lambda t: t["v"])["rgb"]

    def kraeftig(rgb, v_max):
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        r, g, b = colorsys.hsv_to_rgb(h, min(1, max(s, 0.45) * 1.1), max(v_max - 0.16, min(v, v_max)))
        return (round(r * 255), round(g * 255), round(b * 255))

    return {
        "blatt": kraeftig(blatt_rgb, 0.7),
        "blatt2": kraeftig(mische(blatt_rgb, dunkel, 0.3), 0.54),
        "akzent": kraeftig(akzent, 0.72),
        "stiel": mische(mische(dunkel, sepia, 0.55), (40, 46, 28), 0.3),
    }


# ------------------------------------------------------------------ Belegung und Abstände

def _abstandskarte(belegt):
    """3-4-Chamfer-Distanz jeder Zelle zur nächsten belegten Zelle (in Zellen)."""
    h, w = len(belegt), len(belegt[0])
    gross = 10 ** 6
    d = [[0 if belegt[y][x] else gross for x in range(w)] for y in range(h)]
    for y in range(h):
        zeile = d[y]
        oben = d[y - 1] if y else None
        for x in range(w):
            v = zeile[x]
            if not v:
                continue
            if x and zeile[x - 1] + 3 < v:
                v = zeile[x - 1] + 3
            if oben:
                if oben[x] + 3 < v:
                    v = oben[x] + 3
                if x and oben[x - 1] + 4 < v:
                    v = oben[x - 1] + 4
                if x < w - 1 and oben[x + 1] + 4 < v:
                    v = oben[x + 1] + 4
            zeile[x] = v
    for y in range(h - 1, -1, -1):
        zeile = d[y]
        unten = d[y + 1] if y < h - 1 else None
        for x in range(w - 1, -1, -1):
            v = zeile[x]
            if not v:
                continue
            if x < w - 1 and zeile[x + 1] + 3 < v:
                v = zeile[x + 1] + 3
            if unten:
                if unten[x] + 3 < v:
                    v = unten[x] + 3
                if x and unten[x - 1] + 4 < v:
                    v = unten[x - 1] + 4
                if x < w - 1 and unten[x + 1] + 4 < v:
                    v = unten[x + 1] + 4
            zeile[x] = v
    return [[v / 3 for v in zeile] for zeile in d]


class _Karte:
    """Belegung auf einem groben Raster: hart = Motiv und Seitenränder, weich = zusätzlich
    schon gewachsene Triebe. Aus der weichen Karte kommt die Abstandskarte."""

    def __init__(self, motiv, flaeche):
        self.w, self.h = motiv.width // ZELLE, motiv.height // ZELLE
        klein = motiv.resize((self.w, self.h), Image.BOX).load()
        x0, y0, x1, y1 = (v / ZELLE for v in flaeche)
        self.hart = [[klein[x, y] > 70 or not (x0 <= x < x1 and y0 <= y < y1)
                      for x in range(self.w)] for y in range(self.h)]
        self.motiv = [[klein[x, y] > 70 for x in range(self.w)] for y in range(self.h)]
        self.weich = [zeile[:] for zeile in self.hart]
        self.flaeche = flaeche
        self.rechne()

    def rechne(self):
        self.dist = _abstandskarte(self.weich)

    def zelle(self, p):
        return min(self.w - 1, max(0, int(p[0] / ZELLE))), min(self.h - 1, max(0, int(p[1] / ZELLE)))

    def ist_hart(self, p):
        x, y = self.zelle(p)
        return self.hart[y][x]

    def frei(self, p):
        """Abstand zur nächsten Belegung in Pixeln."""
        x, y = self.zelle(p)
        return self.dist[y][x] * ZELLE

    def zug(self, p):
        """Richtung, in der der freie Raum zunimmt (Gradient der Abstandskarte)."""
        x, y = self.zelle(p)
        d = self.dist
        gx = d[y][min(self.w - 1, x + 2)] - d[y][max(0, x - 2)]
        gy = d[min(self.h - 1, y + 2)][x] - d[max(0, y - 2)][x]
        n = math.hypot(gx, gy)
        return (gx / n, gy / n) if n > 1e-6 else (0.0, 0.0)

    def belege(self, punkte, radius):
        r = max(1, round(radius / ZELLE))
        for p in punkte:
            cx, cy = self.zelle(p)
            for y in range(max(0, cy - r), min(self.h, cy + r + 1)):
                for x in range(max(0, cx - r), min(self.w, cx + r + 1)):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                        self.weich[y][x] = True

    def groesste_luecke(self, rng):
        """Mittelpunkt und Radius (px) des größten leeren Kreises, leicht verwürfelt."""
        bester, wert = None, 0
        for y in range(self.h):
            zeile = self.dist[y]
            for x in range(self.w):
                v = zeile[x] * (0.9 + 0.2 * rng.random())
                if v > wert:
                    wert, bester = v, (x, y)
        if not bester:
            return None, 0
        x, y = bester
        return ((x + 0.5) * ZELLE, (y + 0.5) * ZELLE), self.dist[y][x] * ZELLE

    def sicht(self, a, b):
        """Liegt zwischen a und b kein Motiv und kein Rand?"""
        n = max(2, int(math.dist(a, b) / ZELLE))
        return not any(self.ist_hart((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n))
                       for i in range(2, n))


# ------------------------------------------------------------------ Wachstum

def _startpunkte(karte, seite_rgb, rng):
    """Mögliche Ursprünge am Motiv: Randzellen samt Richtung nach außen und der Farbe, die
    die Tafel dort hat. Pflanzliche Stellen in der unteren Motivhälfte sind die natürlichen."""
    ys = [y for y in range(karte.h) for x in range(karte.w) if karte.motiv[y][x]]
    if not ys:
        return []
    mitte_y = (min(ys) + max(ys)) / 2
    px = seite_rgb.load()
    punkte = []
    for y in range(1, karte.h - 1):
        for x in range(1, karte.w - 1):
            if not karte.motiv[y][x]:
                continue
            nx = sum(1 for dx in (-2, -1, 1, 2) if 0 <= x + dx < karte.w and not karte.motiv[y][x + dx]
                     ) and (sum(dx for dx in (-2, -1, 1, 2)
                                if 0 <= x + dx < karte.w and not karte.motiv[y][x + dx]))
            ny = sum(dy for dy in (-2, -1, 1, 2)
                     if 0 <= y + dy < karte.h and not karte.motiv[y + dy][x])
            if not (karte.motiv[y][x - 1] and karte.motiv[y][x + 1]
                    and karte.motiv[y - 1][x] and karte.motiv[y + 1][x]):
                n = math.hypot(nx, ny)
                if n < 1e-6:
                    continue
                p = ((x + 0.5) * ZELLE, (y + 0.5) * ZELLE)
                farbe = px[min(seite_rgb.width - 1, int(p[0])), min(seite_rgb.height - 1, int(p[1]))]
                punkte.append({"p": p, "r": (nx / n, ny / n), "farbe": farbe,
                               "gruen": _pflanzlich(farbe), "unten": y >= mitte_y})
    rng.shuffle(punkte)
    return punkte


def _lauf(karte, start, richtung, ziel, rng, max_schritte, schritt=3.0):
    """Ein Trieb als Punktfolge: träge Richtungsänderung, Zug zum Ziel und in den freien Raum,
    langsames Rauschen für den Schwung. Endet am Ziel, an einem Hindernis oder nach max_schritte."""
    p = start
    winkel = math.atan2(richtung[1], richtung[0])
    # zwei überlagerte langsame Schwingungen als Krümmungsrauschen (Wellenlänge 70–200 px)
    f1, f2 = rng.uniform(0.03, 0.055), rng.uniform(0.07, 0.1)
    ph1, ph2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    staerke = rng.uniform(0.02, 0.04)
    pts = [p]
    for i in range(max_schritte):
        zx, zy = ziel[0] - p[0], ziel[1] - p[1]
        entf = math.hypot(zx, zy)
        if entf < 9:
            break
        gx, gy = karte.zug(p)
        nah = max(0.0, 1 - karte.frei(p) / 30)       # je enger, desto stärker weicht er aus
        wx = zx / entf + gx * (0.35 + 1.4 * nah)
        wy = zy / entf + gy * (0.35 + 1.4 * nah)
        wunsch = math.atan2(wy, wx)
        diff = (wunsch - winkel + math.pi) % math.tau - math.pi
        dreh = max(-0.1, min(0.1, diff * 0.14))
        dreh += staerke * (0.65 * math.sin(i * f1 * schritt / 3 + ph1) + 0.35 * math.sin(i * f2 * schritt / 3 + ph2))
        winkel += dreh
        q = (p[0] + math.cos(winkel) * schritt, p[1] + math.sin(winkel) * schritt)
        if i > 4 and karte.ist_hart(q):
            # ausweichen: die Seite nehmen, auf der mehr Platz ist
            for d in (0.5, -0.5, 1.0, -1.0):
                q2 = (p[0] + math.cos(winkel + d) * schritt, p[1] + math.sin(winkel + d) * schritt)
                if not karte.ist_hart(q2):
                    winkel += d
                    q = q2
                    break
            else:
                break
        p = q
        pts.append(p)
    return pts, winkel


def _kringel(p, winkel, rng, groesse):
    """Wickelranke an der Triebspitze: enger werdende Spirale."""
    sinn = rng.choice((-1, 1))
    pts, kr = [], 0.1
    for i in range(int(groesse)):
        kr *= 1.085
        winkel += sinn * min(kr, 0.75)
        p = (p[0] + math.cos(winkel) * 2.2, p[1] + math.sin(winkel) * 2.2)
        pts.append(p)
    return pts


def _plane(karte, startpunkte, f, rng):
    """Triebe planen, bis keine große Lücke mehr frei ist."""
    triebe = []      # dicts: pts, breite0, farbe, generation
    knoten = []      # (punkt, winkel, breite, farbe, generation) – mögliche Abzweige
    x0, y0, x1, y1 = karte.flaeche
    for _ in range(MAX_TRIEBE):
        ziel, radius = karte.groesste_luecke(rng)
        if not ziel or radius < MIN_FREI:
            break
        # Ursprung wählen: ein älterer Trieb, eine pflanzliche Stelle am Motiv oder der Seitenrand
        kandidaten = []
        for k in rng.sample(knoten, min(len(knoten), 60)):
            kandidaten.append((math.dist(k[0], ziel) * 0.8, "ast", k))
        for s in startpunkte[:220]:
            gewicht = 0.75 if (s["gruen"] and s["unten"]) else 1.0 if s["gruen"] else 1.5 if s["unten"] else 3.5
            kandidaten.append((math.dist(s["p"], ziel) * gewicht, "motiv", s))
        for _ in range(10):
            t = rng.random()
            links = rng.random() < 0.5
            p = (x0 + 1 if links else x1 - 1, y0 + (y1 - y0) * t)
            kandidaten.append((math.dist(p, ziel) * 1.25 + 20, "rand", (p, (1 if links else -1, rng.uniform(-0.5, 0.2)))))
        kandidaten = [k for k in kandidaten if k[0] > 0]
        kandidaten.sort(key=lambda k: k[0] * (1.0 if karte.sicht(_ort(k), ziel) else 2.6))
        if not kandidaten:
            break
        _, art, k = kandidaten[0]
        if art == "ast":
            start, w, breite, farbe, gen = k
            zw = math.atan2(ziel[1] - start[1], ziel[0] - start[0])
            diff = (zw - w + math.pi) % math.tau - math.pi
            w += max(-0.9, min(0.9, diff)) * 0.75           # tangentialer Abzweig, dann weg
            richtung, breite, gen = (math.cos(w), math.sin(w)), breite * 0.72, gen + 1
        elif art == "motiv":
            start = (k["p"][0] - k["r"][0] * 5, k["p"][1] - k["r"][1] * 5)   # knapp im Motiv beginnen
            richtung = k["r"]
            farbe = mische(k["farbe"], f["stiel"], 0.55) if k["gruen"] else f["stiel"]
            breite, gen = rng.uniform(2.6, 3.3), 0
        else:
            start, richtung = k
            farbe, breite, gen = f["stiel"], rng.uniform(2.6, 3.2), 0
        weg = math.dist(start, ziel)
        pts, w_ende = _lauf(karte, start, richtung, ziel, rng, int(weg / 3 * 1.5) + 30)
        # Haupttriebe wandern weiter in die nächste freie Fläche: lange Schwünge statt Stummel
        for _ in range(3 if gen == 0 else 1):
            if len(pts) < 8 or math.dist(pts[-1], ziel) > 14:
                break
            karte.belege(pts[::2], 22)
            karte.rechne()
            ziel2, radius2 = karte.groesste_luecke(rng)
            if not ziel2 or radius2 < MIN_FREI or math.dist(pts[-1], ziel2) > 300 \
                    or not karte.sicht(pts[-1], ziel2):
                break
            ziel = ziel2
            mehr, w_ende = _lauf(karte, pts[-1], (math.cos(w_ende), math.sin(w_ende)), ziel, rng,
                                 int(math.dist(pts[-1], ziel) / 3 * 1.5) + 30)
            pts += mehr[1:]
        if len(pts) < 8:
            karte.belege([ziel], radius * 0.5)   # unerreichbare Lücke nicht wieder anpeilen
            karte.rechne()
            continue
        if karte.frei(pts[-1]) > 14 and rng.random() < 0.3:
            pts += _kringel(pts[-1], w_ende, rng, rng.uniform(12, 17))
            ende = "kringel"
        else:
            ende = rng.choice(("blatt", "beeren", "bluete"))
        trieb = {"pts": pts, "breite": breite, "farbe": farbe, "gen": gen, "ende": ende}
        triebe.append(trieb)
        n = len(pts)
        for i in range(8, n - 6, 5):
            t = i / n
            w = math.atan2(pts[i + 1][1] - pts[i - 1][1], pts[i + 1][0] - pts[i - 1][0])
            if gen < 2:
                knoten.append((pts[i], w, breite * (1 - 0.6 * t), farbe, gen))
        karte.belege(pts[::2], 20 + 6 * (gen == 0))
        karte.rechne()
    return triebe


def _ort(kandidat):
    _, art, k = kandidat
    return k[0] if art in ("ast", "rand") else k["p"]


# ------------------------------------------------------------------ Zeichnen

def _blatt(d, p, winkel, laenge, farbe, rand, rng, schlank=0.36):
    """Blatt mit geschwungener Mittelrippe und ungleichen Hälften (wirkt gedreht)."""
    breite = laenge * schlank * rng.uniform(0.85, 1.15)
    kruemm = rng.uniform(-0.3, 0.3)
    schief = rng.uniform(0.7, 1.3)
    bauch = rng.uniform(0.38, 0.5)            # Lage der breitesten Stelle
    c, s = math.cos(winkel), math.sin(winkel)
    n = 10
    oben, unten, rippe = [], [], []
    for i in range(n + 1):
        t = i / n
        mitte = laenge * t
        biegung = kruemm * laenge * math.sin(math.pi * t) * 0.5
        form = math.sin(math.pi * t ** (math.log(0.5) / math.log(bauch))) ** 0.75 if 0 < t < 1 else 0
        for seite, liste, faktor in ((1, oben, schief), (-1, unten, 2 - schief)):
            q = biegung + seite * breite * 0.5 * form * faktor
            liste.append((p[0] + c * mitte - s * q, p[1] + s * mitte + c * q))
        rippe.append((p[0] + c * mitte - s * biegung, p[1] + s * mitte + c * biegung))
    kontur = oben + unten[::-1]
    d.polygon(kontur, fill=farbe + (255,))
    d.polygon(oben + rippe[::-1], fill=mische(farbe, rand, 0.28) + (255,))   # Schattenhälfte
    d.line(kontur + [kontur[0]], fill=rand + (255,), width=max(2, round(SS * 0.6)), joint="curve")
    d.line(rippe[:-2], fill=rand + (255,), width=max(1, round(SS * 0.45)))


def _strich(d, pts, farbe, w0, w1):
    n = len(pts)
    for i in range(n - 1):
        w = (w0 + (w1 - w0) * i / max(1, n - 2)) * SS
        a, b = pts[i], pts[i + 1]
        d.line([(a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS)], fill=farbe + (255,),
               width=max(2, round(w)))
        r = w / 2
        d.ellipse((b[0] * SS - r, b[1] * SS - r, b[0] * SS + r, b[1] * SS + r), fill=farbe + (255,))


def _beeren(d, p, winkel, r, farbe, rand, rng):
    for _ in range(rng.choice((2, 3, 3, 4))):
        a = winkel + rng.uniform(-1.1, 1.1)
        dist = r * rng.uniform(1.1, 2.4)
        cx, cy = p[0] + math.cos(a) * dist, p[1] + math.sin(a) * dist
        d.line([p, (cx, cy)], fill=rand + (255,), width=max(2, round(SS * 0.6)))
        rr = r * rng.uniform(0.8, 1.15)
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=farbe + (255,), outline=rand + (255,),
                  width=max(2, round(SS * 0.6)))


def _bluete(d, p, r, farbe, rand, rng):
    start = rng.uniform(0, math.tau)
    for i in range(5):
        a = start + i * math.tau / 5 + rng.uniform(-0.15, 0.15)
        rr = r * rng.uniform(0.45, 0.58)
        cx, cy = p[0] + math.cos(a) * r * 0.62, p[1] + math.sin(a) * r * 0.62
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=farbe + (255,), outline=rand + (255,),
                  width=max(2, round(SS * 0.55)))
    rr = r * 0.3
    d.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), fill=rand + (255,))


def _zeichne(triebe, groesse, karte, f, rng):
    ebene = Image.new("RGBA", (groesse[0] * SS, groesse[1] * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ebene)
    schlank = rng.uniform(0.4, 0.54)         # Blattform je Tafel: schmal bis rundlich
    for tr in triebe:
        pts, n = tr["pts"], len(tr["pts"])
        gross = (38 if tr["gen"] == 0 else 31 if tr["gen"] == 1 else 25) * rng.uniform(0.9, 1.1)
        laenge_weg = 0.0
        naechstes = rng.uniform(10, 18)
        seite = rng.choice((-1, 1))
        ende_blaetter = n - (18 if tr["ende"] == "kringel" else 2)
        blaetter = []
        for i in range(1, n - 1):
            laenge_weg += math.dist(pts[i - 1], pts[i])
            if laenge_weg < naechstes or i > ende_blaetter:
                continue
            t = i / n
            l = gross * (1 - 0.5 * t) * rng.uniform(0.75, 1.2)
            naechstes = laenge_weg + l * rng.uniform(0.36, 0.6)
            if rng.random() < 0.1:
                continue                              # hin und wieder fehlt ein Blatt
            w = math.atan2(pts[i + 1][1] - pts[i - 1][1], pts[i + 1][0] - pts[i - 1][0])
            a = w + seite * rng.uniform(0.6, 1.05)
            seite = -seite
            spitze = (pts[i][0] + math.cos(a) * l, pts[i][1] + math.sin(a) * l)
            if karte.ist_hart(spitze):
                continue                              # nicht ins Motiv oder über den Rand
            blaetter.append((pts[i], a, l))
        for p, a, l in blaetter:
            farbe = f["blatt"] if rng.random() < 0.65 else f["blatt2"]
            _blatt(d, (p[0] * SS, p[1] * SS), a, l * SS, farbe, f["stiel"], rng, schlank)
    for tr in triebe:   # Stiele über den Blattansätzen
        _strich(d, tr["pts"], tr["farbe"], tr["breite"], 1.5)
        p = tr["pts"][-1]
        q = tr["pts"][-3]
        w = math.atan2(p[1] - q[1], p[0] - q[0])
        P = (p[0] * SS, p[1] * SS)
        if tr["ende"] == "blatt":
            _blatt(d, P, w, 20 * SS, f["blatt"], f["stiel"], rng, schlank)
        elif tr["ende"] == "beeren":
            _beeren(d, P, w, 3.2 * SS, f["akzent"], f["stiel"], rng)
        elif tr["ende"] == "bluete":
            _bluete(d, P, 6.5 * SS, f["akzent"], f["stiel"], rng)
    return ebene.resize(groesse, Image.LANCZOS)


def wachse(img, motiv, flaeche, platte, papier, sepia, saat):
    """Rankenwerk auf die Seite setzen.

    img      – Seite mit bereits eingesetzter Tafel
    motiv    – "L"-Maske in Seitengröße: wo die Tafel Motiv zeigt (255) und wo Papier (0)
    flaeche  – (x0, y0, x1, y1): innerhalb dieses Rechtecks darf etwas wachsen
    """
    rng = random.Random(str(saat))
    f = farben_aus_tafel(platte, papier, sepia)
    karte = _Karte(motiv, flaeche)
    ziel, radius = karte.groesste_luecke(rng)
    if radius < MIN_FREI:
        return 0
    triebe = _plane(karte, _startpunkte(karte, img, rng), f, rng)
    if not triebe:
        return 0
    ebene = _zeichne(triebe, img.size, karte, f, rng)
    # Die Triebe kommen hinter dem Motiv hervor: wo die Tafel deckt, bleibt sie oben
    kern = motiv.point(lambda v: 255 if v > 150 else 0).filter(ImageFilter.GaussianBlur(1.2))
    alpha = ebene.getchannel("A")
    from PIL import ImageChops
    ebene.putalpha(ImageChops.multiply(alpha, kern.point(lambda v: 255 - v)))
    img.paste(ebene, (0, 0), ebene)
    return len(triebe)
