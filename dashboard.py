#!/usr/bin/env python3
"""Stroomprijs-dashboard als PNG voor e-ink. Gebruik: python3 dashboard.py [--demo]"""
import json, math, sys, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

W, H = 1072, 1448   # schermresolutie van je Kindle
TZ = ZoneInfo("Europe/Amsterdam")

def haal_energy_charts():
    """Kwartierprijzen van vandaag: [(datetime, cent/kWh)]"""
    dag = datetime.now(TZ).date().isoformat()
    url = f"https://api.energy-charts.info/price?bzn=NL&start={dag}&end={dag}"
    d = open_json(url)
    return [(datetime.fromtimestamp(t, TZ), p / 10)
            for t, p in zip(d["unix_seconds"], d["price"]) if p is not None]

def haal_energyzero():
    """Reservebron: uurprijzen, omgezet naar kwartieren."""
    begin = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    eind = begin.replace(hour=23, minute=59, second=59)
    fmt = lambda t: t.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    url = ("https://api.energyzero.nl/v1/energyprices?interval=4&usageType=1&inclBtw=false"
           f"&fromDate={fmt(begin)}&tillDate={fmt(eind)}")
    uit = []
    for r in open_json(url)["Prices"]:
        t = datetime.fromisoformat(r["readingDate"].replace("Z", "+00:00")).timestamp()
        uit += [(datetime.fromtimestamp(t + k*900, TZ), r["price"] * 100) for k in range(4)]
    return uit

def open_json(url):
    vraag = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kindle-dashboard"})
    return json.load(urllib.request.urlopen(vraag, timeout=30))

def haal_prijzen():
    print("dashboard versie 3")
    for bron in (haal_energyzero, haal_energy_charts):
        try:
            data = bron()
            if data:
                return data
            print(bron.__name__, "gaf geen prijzen")
        except Exception as fout:
            print(bron.__name__, "mislukt:", fout)
    sys.exit("Geen prijzen opgehaald. Probeer het later nog eens.")

def demo_prijzen():
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    uit = []
    for i in range(96):
        u = i / 4
        p = 10 - 7*math.exp(-(u-13)**2/8) + 11*math.exp(-(u-18.5)**2/4) + 6*math.exp(-(u-8)**2/3)
        uit.append((datetime.fromtimestamp(start + i*900, TZ), p))
    return uit

def font(s, vet=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if vet else "DejaVuSans.ttf", s)
    except OSError:
        return ImageFont.load_default(s)

def nl(x):
    return f"{x:.1f}".replace(".", ",")

def teken(data, demo):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    nu = datetime.now(TZ)
    i = max((n for n, (t, _) in enumerate(data) if t <= nu), default=0)
    prijs = data[i][1]

    d.text((60, 50), "STROOMPRIJS NU", font=font(40, True), fill=0)
    d.text((W-60, 50), nu.strftime("%d-%m  %H:%M"), font=font(40), fill=0, anchor="ra")
    d.text((60, 120), nl(prijs), font=font(230, True), fill=0)
    d.text((65, 380), "cent/kWh · kale marktprijs", font=font(36), fill=80)

    # goedkoopste aaneengesloten 2 uur dat nog komt
    rest = data[i:]
    if len(rest) >= 8:
        k = min(range(len(rest)-7), key=lambda n: sum(p for _, p in rest[n:n+8]))
        van = rest[k][0]
        tot = datetime.fromtimestamp(rest[k+7][0].timestamp() + 900, TZ)
        tekst = f"Goedkoopste 2 uur: {van:%H:%M} – {tot:%H:%M}"
        d.rounded_rectangle((60, 450, W-60, 570), 20, fill=0)
        d.text((W//2, 510), tekst, font=font(46, True), fill=255, anchor="mm")

    # grafiek
    x0, x1, y0, y1 = 110, W-60, 660, 1230
    waarden = [p for _, p in data]
    lo, hi = min(0, min(waarden)), max(max(waarden), 1)
    y = lambda p: y1 - (p-lo)/(hi-lo)*(y1-y0)
    stap = max(1, math.ceil((hi-lo)/5))
    for v in range(math.ceil(lo/stap)*stap, int(hi)+1, stap):
        d.line((x0, y(v), x1, y(v)), fill=200, width=2)
        d.text((x0-15, y(v)), str(v), font=font(30), fill=0, anchor="rm")
    b = (x1-x0)/len(data)
    for n, (t, p) in enumerate(data):
        a, z = sorted((y(p), y(0)))
        d.rectangle((x0+n*b, a, x0+(n+1)*b-2, z), fill=0 if n == i else 150)
        if t.minute == 0 and t.hour % 6 == 0:
            d.text((x0+n*b, y1+15), f"{t:%H}u", font=font(30), fill=0, anchor="ma")
    d.polygon([(x0+(i+.5)*b, y(max(prijs, 0))-10), (x0+(i+.5)*b-14, y(max(prijs, 0))-36),
               (x0+(i+.5)*b+14, y(max(prijs, 0))-36)], fill=0)

    for x, label, v in ((60, "LAAGST", min(waarden)), (400, "GEMIDDELD", sum(waarden)/len(waarden)), (740, "HOOGST", max(waarden))):
        d.text((x, 1300), label, font=font(30), fill=80)
        d.text((x, 1340), nl(v), font=font(64, True), fill=0)
    if demo:
        d.text((W//2, 610), "VOORBEELDDATA", font=font(32, True), fill=0, anchor="mm")
    img.resize((600, 800), Image.LANCZOS).save("dash.png")  # Kindle 7

if __name__ == "__main__":
    demo = "--demo" in sys.argv
    teken(demo_prijzen() if demo else haal_prijzen(), demo)
