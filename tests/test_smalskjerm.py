"""Det som bare kan måles på en RENDRET side, i en ekte nettleser.

390 piksler: ingen vannrett rulling i body, og ingen celle kuttet.
Brikkene: minst 44 piksler høye, i begge bredder.

## Hvorfor denne prøven ikke går i den vanlige runden

Den trenger et FERDIG BYGGET nettsted og en nettleser. Bygget tar ~45
sekunder og Chromium starter i ett til; den vanlige runden er på sju.
En prøve som gjorde hver kjøring et minutt lengre, er en prøve noen
slår av.

Den kjøres derfor mot en bygd mappe, oppgitt i miljøet:

    python nettsted.py --alle --ut /tmp/ut
    HAVBRUK_NETTSTED=/tmp/ut python -m pytest tests/test_smalskjerm.py

Uten variabelen hoppes den over, og den sier hvorfor.

## Hva som måles, og hva som ikke kan måles her

MÅLT PÅ RENDRET SIDE, ikke i CSS-en. Om en tabell «blir et kort» er et
resultat av `data-label`, `display: block`, målebånd, ordbrytning og
skriftmetrikk sammen — og hvert av de fem leddene kan være riktig mens
resultatet er en celle som er bredere enn skjermen. Det samme
argumentet som kontrastprøven bruker for å regne framfor å lese.

To ting måles:

  1. `documentElement.scrollWidth` mot vindusbredden. Ruller siden
     vannrett på en telefon, er noe bredere enn skjermen — og det er den
     feilen kortene finnes for å fjerne.
  2. Hver celle i en korttabell: `scrollWidth` mot `clientWidth`. En
     celle som er bredere enn sin egen boks har innhold utenfor kanten,
     også når siden ikke ruller.

Tabellen som IKKE blir kort — krysstabellen på /endringer/ — står i sin
egen `overflow-x: auto`-ramme, og at den ruller er meningen. Prøven
måler derfor sida og kortcellene, ikke rammene.
"""

import os
import re
import socketserver
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import pytest

BREDDE = 390

# Én side per sidetype. Lokalitetssiden har den bredeste tabellen på
# nettstedet (ni kolonner lusetall), og /endringer/ har unntaket.
SIDER = (
    "/",
    "/lokalitet/",
    "/lokalitet/31397/",
    "/produksjonsomrade/4/",
    "/selskap/",
    "/endringer/",
    "/endringer/2026-39/",
    "/om/",
    "/sok/",
    # Kommunene og fondet, fra 09.11.2026: oversikten og Haram, som har
    # både lokaliteter som flyttet andelen og en delt lokalitet.
    "/kommune/",
    "/kommune/1580/",
    # Fasiten, fra 16.11.2026: oversikten og siden med de forseglede
    # anslagene, som har en tabell med en hel setning i hver rad og en sum
    # på 64 tegn uten mellomrom.
    "/fasiten/",
    "/fasiten/havbruksfondet-2026/",
    # Maskinanslagene, fra 23.11.2026 (16b): siden for K2, med en tabell
    # per uke og kommandoene i «Slik sjekker du oss».
    "/fasiten/brakklegging/",
)

ROT = os.environ.get("HAVBRUK_NETTSTED", "")

pytestmark = pytest.mark.skipif(
    not ROT,
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted — "
           "bygg med `python nettsted.py --alle --ut <mappe>` først")


@pytest.fixture(scope="module")
def tjener():
    """Sidene bruker ABSOLUTTE adresser og må serveres, ikke åpnes.

    `file://` ville gitt brutte bilder, brutt navigasjon og — verst for
    denne prøven — et stilark som ikke kom fram, altså en side uten
    kortlayout som prøven ville målt som om den var siden vår.
    """
    class Tyst(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    class Gjenbruk(socketserver.TCPServer):
        allow_reuse_address = True

    t = Gjenbruk(("127.0.0.1", 0), partial(Tyst, directory=str(Path(ROT))))
    threading.Thread(target=t.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{t.server_address[1]}"
    t.shutdown()


@pytest.fixture(scope="module")
def side(tjener):
    playwright = pytest.importorskip(
        "playwright.sync_api",
        reason="playwright og chromium installeres for hånd (requirements-verktoy.md), "
               "ikke fra requirements-dev.txt")
    with playwright.sync_playwright() as p:
        nettleser = p.chromium.launch()
        s = nettleser.new_page(viewport={"width": BREDDE, "height": 844})
        yield s
        nettleser.close()


@pytest.mark.parametrize("sti", SIDER)
def test_ingen_vannrett_rulling_paa_390(side, tjener, sti):
    side.goto(tjener + sti, wait_until="load")
    bredde = side.evaluate(
        "() => [document.documentElement.scrollWidth, window.innerWidth]")
    dokument, vindu = bredde
    assert dokument <= vindu, (
        f"{sti}: dokumentet er {dokument}px bredt i et {vindu}px vindu")


@pytest.mark.parametrize("bredde", (1000, 1200, 1440))
@pytest.mark.parametrize("sti", SIDER)
def test_ingen_vannrett_rulling_paa_bred_skjerm(side, tjener, sti, bredde):
    """Over 62rem slutter `.tabellramme` å rulle, med vilje — og da kan en
    tabell som er bredere enn spalten dra SIDEN ut i stedet.

    MÅLT 06.10.2026: /om/ var 1 477 px bred på 1440 og 1 403 på 1000.
    Kildetabellen hadde 1 033 px innhold i en spalte på 760. Prøven over
    målte bare 390, der ramma ruller, og så det derfor ikke.
    """
    side.set_viewport_size({"width": bredde, "height": 900})
    try:
        side.goto(tjener + sti, wait_until="load")
        dokument, vindu = side.evaluate(
            "() => [document.documentElement.scrollWidth, window.innerWidth]")
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert dokument <= vindu, (
        f"{sti} @ {bredde}: dokumentet er {dokument}px bredt i et "
        f"{vindu}px vindu")


def _ledetall(tekst: str) -> int:
    """Første tall i en tekst, med tusenskille av mellomrom eller nbsp."""
    m = re.search(r"\d[\d\u00a0\u202f ]*", tekst)
    assert m, f"ingen tall i: {tekst[:120]}"
    return int(re.sub(r"\D", "", m.group()))


def test_metabeskrivelsen_har_samme_tall_som_overskriften():
    """Hver ukeside og hver typeside, lest som fil — ingen nettleser.

    Metabeskrivelsen sa radene i FILA, og uke 41 sto i søkeresultatet som
    «158 endringer» over en side som sa «90 endringer». MÅLT 06.10.2026.
    Prøven går gjennom ALLE sidene i bygget, ikke ett eksempel: tallet
    skal være likt på hver eneste én.
    """
    import html as _html

    sider = sorted(Path(ROT, "endringer").glob("*/**/index.html"))
    assert sider, "fant ingen ukesider i bygget"
    avvik = []
    for f in sider:
        kilde = f.read_text(encoding="utf-8")
        meta = re.search(r'<meta name="description" content="([^"]*)"', kilde)
        sammendrag = re.search(
            r'class="uke-sammendrag[^"]*">\s*<p>(.*?)</p>', kilde, re.S)
        if not (meta and sammendrag):
            avvik.append(f"{f}: mangler meta eller sammendrag")
            continue
        overskrift = re.sub(r"<[^>]+>", "", sammendrag.group(1))
        a = _ledetall(_html.unescape(meta.group(1)))
        b = _ledetall(_html.unescape(overskrift))
        if a != b:
            avvik.append(f"{f.relative_to(ROT)}: meta {a}, overskrift {b}")
    assert not avvik, "\n".join(avvik[:20])


def test_uke_35_sier_hva_trinnet_i_artsbegrensningene_var():
    """Tallene fra målingen 25.09.2026 (KILDE-AKVAKULTUR.md 4.5), regnet
    av radene i bygget — og bare på uke 35."""
    import html as _html
    def tekst(uke):
        f = Path(ROT, "endringer", uke, "index.html")
        return " ".join(_html.unescape(re.sub(r"<[^>]+>", " ",
                                              f.read_text(encoding="utf-8"))).split())
    t = tekst("2026-35")
    # To avsnitt og «Hentet <dato>:» fra 9834a57 (21.10.2026): korte
    # avsnitt, og «øyeblikksbilde» bare i siteringsformatet. Tallene er de
    # samme.
    assert ("Fiskeridirektoratet hadde endret artsbegrensningene for "
            "118 lokaliteter. 76 mistet alle, og 42 fikk sine første.") in t
    assert "endret artsbegrensningene for" not in tekst("2026-38")
    # RETT UNDER OVERSKRIFTEN, ikke i den lukkede delen med de tekniske.
    rå = Path(ROT, "endringer", "2026-35", "index.html").read_text(encoding="utf-8")
    assert re.search(r'</h1>\s*<p class="uke-ingress">\s*Hentet <time datetime="2026-08-24">', rå)
    detaljer = rå.split('<details class="tallboks tekniske-endringer">', 1)[1]
    assert "endret artsbegrensningene" not in detaljer.split("</details>", 1)[0]


# ---- brikkene ---------------------------------------------------------
#
# 44 PIKSLER. WCAG 2.2 AA 2.5.8 setter 24x24 som minstemål; 44 er det
# som gjør en brikke til et treffsikkert mål med en tommel. Brikkene
# står side om side med 10 piksler mellom seg, så et lite mål her er et
# feilklikk, ikke bare en unøyaktighet.
#
# MÅLT I BEGGE BREDDER: høyden kommer av `min-block-size` og av hvor
# mange linjer teksten brekker til, og et navn som brekker på 390 og
# ikke på 1440 gir to ulike høyder.

MINSTE_TREFF = 44


@pytest.mark.parametrize("bredde", (390, 1440))
@pytest.mark.parametrize("sti", ("/", "/endringer/2026-39/"))
def test_brikkene_er_minst_44_piksler_hoye(side, tjener, sti, bredde):
    side.set_viewport_size({"width": bredde, "height": 844})
    side.goto(tjener + sti, wait_until="load")
    smaa = side.evaluate("""(minste) => {
      const ut = [];
      for (const b of document.querySelectorAll(".typemerke")) {
        const h = b.getBoundingClientRect().height;
        if (h < minste) {
          ut.push(b.textContent.trim().slice(0, 30) + " (" + Math.round(h) + "px)");
        }
      }
      return ut.slice(0, 5);
    }""", MINSTE_TREFF)
    side.set_viewport_size({"width": BREDDE, "height": 844})
    assert not smaa, f"{sti} @ {bredde}: brikker under {MINSTE_TREFF}px: {smaa}"


@pytest.mark.parametrize("sti", ("/endringer/2026-39/", "/endringer/2026-49/",
                                 "/endringer/2026-49/trafikklys/"))
def test_hver_brikke_er_en_lenke_med_et_tall(side, tjener, sti):
    """En type uten endringer i uka har ingen brikke (R1c, 03.12.2026).

    Til da sto den dempet, uten flate og med `aria-disabled`, og prøven
    målte at den ikke var en lenke. Nå måles det motsatte på rendret
    side: hver brikke er et `<a>` som fører et sted, og ingen viser 0.
    Den siste stien er typesiden for en type uten endringer i uka: den
    bygges fortsatt, og har ingen brikke for seg selv.
    `test_ingen_brikke_viser_null` i test_ukas_tall leser hver ukeside.
    """
    side.goto(tjener + sti, wait_until="load")
    m = side.evaluate(r"""() => {
      const brikker = [...document.querySelectorAll(".typemerker .typemerke")];
      const tall = b => (b.querySelector(".typemerke-tall") || b).textContent.replace(/\D/g, "");
      return {
        antall: brikker.length,
        punkter: document.querySelectorAll(".typemerker > li").length,
        ikke_lenke: brikker.filter(b => b.tagName !== "A" || !b.getAttribute("href"))
                           .map(b => b.textContent.trim()),
        uten_tall: brikker.filter(b => !(Number(tall(b)) > 0)).map(b => b.textContent.trim()),
        dempet: document.querySelectorAll(".typemerke--tom, .typemerker [aria-disabled]").length,
      };
    }""")
    assert m["antall"] >= 2 and m["antall"] == m["punkter"], f"{sti}: {m}"
    assert not m["ikke_lenke"] and not m["uten_tall"] and not m["dempet"], f"{sti}: {m}"


# ---- heroen over fotografiet ------------------------------------------
#
# FLATA UNDER TEKSTEN ER ET FOTO, ikke en farge, og et foto kan ikke
# leses av stilarket. `tests/test_kontrast.py` måler gulvet i CSS-en —
# at toningen er sterk nok mot HVITT, altså mot det verst tenkelige
# bildet. DETTE måler det som faktisk havner på skjermen: bildets egne
# piksler under hver tekstblokk, med toningen oppå.
#
# METODEN: skjul teksten, fotografer nøyaktig det rektangelet teksten
# sto i, og finn den LYSESTE pikselen der. Kontrasten mot elementets
# egen tekstfarge regnes med WCAG-formelen. Lyseste og ikke
# gjennomsnittet: en tekst er uleselig der den er uleselig, ikke i
# snitt.

# `PAPIR = (0xE7, 0xDB, 0xD0)` STO HER som heroens tekstfarge. Den er
# borte: fargen leses nå av den rendrede sida, fordi konstanten var
# usann i mørk modus og prøven ikke kunne se det. Se
# `test_heroteksten_har_nok_kontrast`.
AA_TEKST = 4.5
AA_STOR = 3.0                   # >= 24 px, WCAG 1.4.3


def _png_piksler(data: bytes):
    """(bredde, høyde, rader med (r,g,b)) fra en PNG.

    Bare det Chromium skriver: 8 bit per kanal, RGB eller RGBA, ingen
    interlacing. Hvilken av de to den velger avhenger av om utsnittet
    har gjennomsiktige piksler, og den velger begge — derfor leses
    kanaltallet av `IHDR` og ikke antas.

    Skrevet ut her framfor hentet. Et bildebibliotek for å lese fem
    skjermbilder er en avhengighet til i en prøve som allerede krever
    en nettleser.
    """
    import struct
    import zlib

    assert data[:8] == b"\x89PNG\r\n\x1a\n", "ikke en PNG"
    i, idat, bredde, hoyde, dybde, farge = 8, b"", 0, 0, 0, 0
    while i < len(data):
        lengde, merke = struct.unpack(">I4s", data[i:i + 8])
        kropp = data[i + 8:i + 8 + lengde]
        if merke == b"IHDR":
            bredde, hoyde, dybde, farge = struct.unpack(">IIBB", kropp[:10])
        elif merke == b"IDAT":
            idat += kropp
        elif merke == b"IEND":
            break
        i += 12 + lengde
    assert dybde == 8 and farge in (2, 6), \
        f"uventet PNG: dybde {dybde}, fargetype {farge}"

    raa = zlib.decompress(idat)
    kanaler = 3 if farge == 2 else 4
    linje = bredde * kanaler
    ut, forrige = [], bytearray(linje)
    p = 0
    for _ in range(hoyde):
        filter_ = raa[p]
        rad = bytearray(raa[p + 1:p + 1 + linje])
        p += 1 + linje
        for x in range(linje):
            a = rad[x - kanaler] if x >= kanaler else 0
            b = forrige[x]
            c = forrige[x - kanaler] if x >= kanaler else 0
            if filter_ == 1:
                rad[x] = (rad[x] + a) & 0xFF
            elif filter_ == 2:
                rad[x] = (rad[x] + b) & 0xFF
            elif filter_ == 3:
                rad[x] = (rad[x] + (a + b) // 2) & 0xFF
            elif filter_ == 4:
                p_ = a + b - c
                pa, pb, pc = abs(p_ - a), abs(p_ - b), abs(p_ - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                rad[x] = (rad[x] + pred) & 0xFF
        ut.append([(rad[x], rad[x + 1], rad[x + 2])
                   for x in range(0, linje, kanaler)])
        forrige = rad
    return bredde, hoyde, ut


def _lum(farge) -> float:
    def kanal(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (kanal(x) for x in farge)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _kontrast(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    lys, morkt = max(la, lb), min(la, lb)
    return (lys + 0.05) / (morkt + 0.05)


@pytest.mark.parametrize("velger,terskel,hva", [
    (".hero-losen", AA_STOR, "mottoet, 32-62 px"),
    (".hero-tagline", AA_TEKST, "beskrivelsen"),
    (".hero-bildetekst", AA_TEKST, "bildeteksten"),
    (".hovedmeny a", AA_TEKST, "menyen, alle sju lenkene"),
])
@pytest.mark.parametrize("modus", ("light", "dark"))
@pytest.mark.parametrize("bredde,hoyde", ((390, 900), (1440, 900),
                                          (390, 844), (1280, 720)))
def test_heroteksten_har_nok_kontrast(side, tjener, velger, terskel, hva,
                                      bredde, hoyde, modus):
    """Kontrasten måles på den RENDREDE sida, ikke på tokener.

    Heroen har vært et foto, et kart og et foto igjen på fem dager.
    Denne prøven er den eneste som kan si om toningen er sterk nok der
    teksten FAKTISK står, over de pikslene som FAKTISK ligger der.

    ## TO TING BLE LAGT TIL 27.09.2026, og begge fordi prøven bommet

    **MODUS.** Prøven kjørte bare i lys. Heroteksten sto i
    `var(--papir)`, som snur til #121a1d i mørk modus, og h1 målte
    **1,34:1** der — i alle tre breddene. Prøven var grønn hele tiden,
    fordi den aldri spurte. Feilen var eldre enn fotografiet.

    **TEKSTFARGEN LESES, den antas ikke.** Fram til da var den hardkodet
    til papirfargen. Det er stedfortrederen fra CLAUDE.md 1b-2: konstanten
    var lik den ekte fargen helt til den ikke var det, og da målte
    prøven kontrasten til en farge som ikke sto på sida. Nå leses
    `getComputedStyle(el).color` — det ØYET ser, som resten av prøven.

    ## HØYDEN BLE LAGT TIL 03.12.2026 (R1c), av samme grunn

    Prøven målte to bredder, begge 900 px høye. Toningen sto i prosent av
    heroen, heroen er 56 % av skjermhøyden, og teksten står i piksler fra
    bunnen: på en lavere skjerm sto teksten over en svakere del av
    toningen, og prøven spurte aldri. MÅLT med denne prøven på bygget av
    9a13033, før heroteksten ble lengre: overskriften 1,43:1 og
    beskrivelsen 3,03:1 på 1280 x 720, beskrivelsen 4,00:1 på 390 x 844.
    Toningen følger tekstblokka fra samme dag (`.hero-slor`), og de to
    størrelsene står i prøven.

    Teksten skjules, rektangelet den sto i fotograferes, og den LYSESTE
    pikselen der måles mot elementets egen farge.
    """
    side.emulate_media(color_scheme=modus)
    side.set_viewport_size({"width": bredde, "height": hoyde})
    side.goto(tjener + "/", wait_until="load")
    side.wait_for_timeout(250)

    # ALLE ELEMENTENE VELGEREN TREFFER, ikke det første.
    #
    # `querySelector(".hovedmeny a")` gir «Lokaliteter» alene. Da
    # menyen brøt til to linjer på 390, lå den andre — «Endringer»,
    # «Om», «Følg med» — lenger ned, over en lysere del av himmelen, og
    # ble aldri målt: 1,60:1. Menyen står på ÉN linje fra 27.09.2026,
    # men unionen blir stående. Den er det som gjør prøven riktig
    # uansett hvor mange linjer menyen tar, og hvor mange punkter den
    # har.
    boks = side.evaluate(r"""(v) => {
      const alle = [...document.querySelectorAll(v)];
      if (!alle.length) return null;
      const r = alle.map(e => e.getBoundingClientRect());
      const x = Math.min(...r.map(q => q.left));
      const y = Math.min(...r.map(q => q.top));
      const c = getComputedStyle(alle[0]).color
          .replace(/^rgba?\(/, "").replace(/\)$/, "").split(",");
      return {x, y, antall: alle.length,
              width: Math.max(...r.map(q => q.right)) - x,
              height: Math.max(...r.map(q => q.bottom)) - y,
              farge: [+c[0], +c[1], +c[2]]};
    }""", velger)
    assert boks and boks["width"] > 4 and boks["height"] > 4, \
        f"{hva}: fant ikke {velger}"

    # ALL TEKST I HEROEN BORT, ikke bare den vi måler.
    #
    # Første utkast skjulte bare velgerens egne elementer, og da var den
    # lyseste pikselen i taglinens rektangel nøyaktig `--papir`: H1-ens
    # underlengder henger ned i boksen under, og søkefeltet er en
    # papirflate. Målingen leste altså tekst som bakgrunn.
    side.evaluate("""() => {
      const hero = document.querySelector(".hero");
      for (const el of hero.querySelectorAll(
              "h1, p, a, form, label, input, button, .merke")) {
        el.style.visibility = "hidden";
      }
    }""")
    side.wait_for_timeout(80)
    klipp = {"x": max(boks["x"], 0), "y": max(boks["y"], 0),
             "width": boks["width"], "height": boks["height"]}
    bilde = side.screenshot(clip=klipp)
    # SIDA ER MODULSCOPET. Både bredden og modusen settes tilbake, ellers
    # arver neste prøve i fila en mørk 1440-skjerm uten å be om den.
    side.set_viewport_size({"width": BREDDE, "height": 844})
    side.emulate_media(color_scheme="light")

    _b, _h, rader = _png_piksler(bilde)
    lysest = max((p for rad in rader for p in rad), key=_lum)
    k = _kontrast(tuple(boks["farge"]), lysest)
    assert k >= terskel, (
        f"{hva} @ {bredde}x{hoyde}, {modus} ({boks['antall']} element): "
        f"{k:.2f}:1 — teksten er "
        f"{tuple(boks['farge'])}, lyseste piksel under den {lysest}, "
        f"terskelen {terskel}")


@pytest.mark.parametrize("bredde", (360, 390, 1440))
def test_menyflata_naar_heroens_kant(side, tjener, bredde):
    """Båndet bak menyen skal nå skjermkanten i alle bredder.

    Under 48rem har `.hero` sin egen `padding-inline` — luft fra den
    gang heroen var et bånd med en kant — og et barn av den arver
    innrykket. MÅLT 27.09.2026 på 390: flata sto x=16 med bredde 358,
    altså et mørkt rektangel med fotografi rundt tre av fire sider.

    Prøven måler flata mot HEROEN og ikke mot vindusbredden: det er
    heroens kant båndet skal nå, og de to er ikke alltid det samme.
    """
    side.set_viewport_size({"width": bredde, "height": 844})
    side.goto(tjener + "/", wait_until="load")
    side.wait_for_timeout(150)
    maal = side.evaluate("""() => {
      const f = document.querySelector('.hero-menyflate').getBoundingClientRect();
      const h = document.querySelector('.hero').getBoundingClientRect();
      return {fx: f.x, fh: f.right, fy: f.y,
              hx: h.x, hh: h.right, hy: h.y};
    }""")
    side.set_viewport_size({"width": BREDDE, "height": 844})
    assert abs(maal["fx"] - maal["hx"]) < 1, f"venstre kant: {maal}"
    assert abs(maal["fh"] - maal["hh"]) < 1, f"høyre kant: {maal}"
    assert abs(maal["fy"] - maal["hy"]) < 1, f"overkant: {maal}"


@pytest.mark.parametrize("bredde,hoyde", ((360, 740), (390, 844),
                                          (1280, 720), (1440, 900)))
def test_toningen_foelger_tekstblokka(side, tjener, bredde, hoyde):
    """Toningen under heroteksten måles fra TEKSTBLOKKA, ikke fra heroen.

    Til 03.12.2026 (R1c) sto stoppene i prosent av heroens høyde. Teksten
    står i piksler fra heroens bunn, så prosentene traff bare på skjermene
    de var målt på — se `test_heroteksten_har_nok_kontrast`. Her måles
    geometrien kontrastprøven hviler på:

      * flata når heroens sidekanter og går til eller forbi bunnen,
      * den begynner 48 px over overskriften, der stoppet på 0,52 ligger
        (`.hero-slor` i stilarket),
      * og det er minst 16 px mellom menyen og overskriften, også der
        teksten fyller hele heroen (1280 x 720 og lavere).
    """
    side.set_viewport_size({"width": bredde, "height": hoyde})
    side.goto(tjener + "/", wait_until="load")
    side.wait_for_timeout(150)
    m = side.evaluate("""() => {
      const r = s => document.querySelector(s).getBoundingClientRect();
      const t = r('.hero-slor'), h = r('.hero'), o = r('.hero-losen'),
            meny = r('.hero-meny');
      return {tx: t.x, th: t.right, ty: t.y, tb: t.bottom,
              hx: h.x, hh: h.right, hb: h.bottom, oy: o.y, mb: meny.bottom};
    }""")
    side.set_viewport_size({"width": BREDDE, "height": 844})
    assert abs(m["tx"] - m["hx"]) < 1, f"venstre kant: {m}"
    assert abs(m["th"] - m["hh"]) < 1, f"høyre kant: {m}"
    assert m["tb"] >= m["hb"], f"toningen slutter over heroens bunn: {m}"
    assert abs((m["oy"] - m["ty"]) - 48) < 1, f"utfasingen over overskriften: {m}"
    assert m["oy"] - m["mb"] >= 15, f"overskriften står inntil menyen: {m}"


# ---- hovedmenyen ------------------------------------------------------


MENYSIDER = ("/", "/lokalitet/31397/", "/sok/")


@pytest.mark.parametrize("sti", MENYSIDER)
@pytest.mark.parametrize("bredde", (360, 390, 639, 640, 1440))
def test_menypunktene_staar_paa_hoeyst_to_linjer(side, tjener, sti, bredde):
    """Sju punkter fra 23.11.2026 (16b): én linje på 1440, høyst to på 390
    og smalere — og ordmerket over eller ved siden av.

    Fram til 27.09.2026 brøt menyen til to linjer under 640 px, og den
    andre linja havnet over en lysere del av herofotografiet
    (`test_heroteksten_har_nok_kontrast` fant 1,60:1). Fra 27.09 rullet
    lista vannrett i stedet. Med sju punkter ville to stått utenfor
    skjermen på 390, så lista brytes igjen, mellom punktene; menyflata
    vokser med den, og kontrastprøven måler alle lenkene.

    LØSNINGEN ER IKKE EN HAMBURGER. Alle punktene er der, i samme
    rekkefølge, for øyet og for tabulatoren.
    """
    side.set_viewport_size({"width": bredde, "height": 844})
    side.goto(tjener + sti, wait_until="load")
    side.wait_for_timeout(120)
    m = side.evaluate("""() => {
      const nav = document.querySelector('.hovedmeny');
      const punkter = [...nav.querySelectorAll('ul a')];
      const merke = nav.querySelector('.merke').getBoundingClientRect();
      return {
        antall: punkter.length,
        topper: [...new Set(punkter.map(
            e => Math.round(e.getBoundingClientRect().top)))],
        merkeTopp: Math.round(merke.top),
        merkeHoyre: Math.round(merke.right),
        punktTopp: Math.round(punkter[0].getBoundingClientRect().top),
        punktVenstre: Math.round(Math.min(
            ...punkter.map(e => e.getBoundingClientRect().left))),
      };
    }""")
    side.set_viewport_size({"width": BREDDE, "height": 844})
    assert m["antall"] == 7, f"{sti}: {m['antall']} punkter"
    hoyst = 1 if bredde == 1440 else 2
    assert len(m["topper"]) <= hoyst, (
        f"{sti} @ {bredde}: punktene står på {len(m['topper'])} linjer "
        f"({m['topper']})")
    if bredde >= 640:
        # VED SIDEN AV. På én linje står de på samme topp; brytes
        # punktene i to ved siden av ordmerket (640 px), står det midt
        # på de to linjene.
        assert m["merkeHoyre"] <= m["punktVenstre"], "ordmerket skal stå ved siden av"
        if len(m["topper"]) == 1:
            assert m["merkeTopp"] == m["punktTopp"], "ordmerket skal stå på linja"
    else:
        assert m["merkeTopp"] < m["punktTopp"], "ordmerket skal stå over"


@pytest.mark.parametrize("bredde", (360, 390))
def test_menyen_brytes_mellom_punktene_og_drar_ikke_sida_ut(side, tjener, bredde):
    """Lista brytes MELLOM punktene, aldri inni dem, og ruller ikke: hvert
    punkt er én linje høyt, hele punktet står innenfor skjermen, og sida
    ruller ikke vannrett. Erstatter `test_menyen_ruller_framfor_aa_bryte`
    (27.09–23.11.2026)."""
    side.set_viewport_size({"width": bredde, "height": 844})
    side.goto(tjener + "/", wait_until="load")
    side.wait_for_timeout(120)
    m = side.evaluate("""() => {
      const ul = document.querySelector('.hovedmeny ul');
      const cs = getComputedStyle(ul);
      const punkter = [...ul.querySelectorAll('a')].map(a => {
        const r = a.getBoundingClientRect();
        return {h: r.height, l: r.left, r: r.right,
                lh: parseFloat(getComputedStyle(a).lineHeight)};
      });
      return {wrap: cs.flexWrap, ruller: ul.scrollWidth > ul.clientWidth,
              punkter, bredde: window.innerWidth,
              sideRuller: document.documentElement.scrollWidth > window.innerWidth};
    }""")
    side.set_viewport_size({"width": BREDDE, "height": 844})
    assert m["wrap"] == "wrap", "lista brytes ikke mellom punktene"
    assert not m["ruller"], "lista ruller fortsatt"
    for p in m["punkter"]:
        assert p["h"] <= p["lh"] + 1, f"et punkt er brutt inni seg: {p}"
        assert p["l"] >= 0 and p["r"] <= m["bredde"], f"et punkt står utenfor: {p}"
    assert not m["sideRuller"], "menyen dro SIDA ut i bredden"


@pytest.mark.parametrize("bredde", (360, 390))
def test_forsidens_meny_har_samme_kanter_som_resten(side, tjener, bredde):
    """Forsiden fikk 16 px ekstra sideluft fra `.hero`, oppå `.ark`s egen.

    MÅLT 06.10.2026 på 390: menylista sto x=32–350 på forsiden og
    x=16–366 på undersidene. Den fikk 318 px til 341 px innhold, og
    «Søk» ble kappet til «S» — nåbart ved å rulle, men ikke synlig.
    """
    side.set_viewport_size({"width": bredde, "height": 844})
    kanter = {}
    try:
        for sti in ("/", "/lokalitet/31397/"):
            side.goto(tjener + sti, wait_until="load")
            kanter[sti] = side.evaluate("""() => {
              const ul = document.querySelector('.hovedmeny ul');
              const r = ul.getBoundingClientRect();
              const m = document.querySelector('.hovedmeny .merke')
                                .getBoundingClientRect();
              return {ul: [Math.round(r.left), Math.round(r.right)],
                      merke: Math.round(m.left),
                      ruller: ul.scrollWidth > ul.clientWidth};
            }""")
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    forside, underside = kanter["/"], kanter["/lokalitet/31397/"]
    assert forside["ul"] == underside["ul"], kanter
    assert forside["merke"] == underside["merke"], kanter
    if bredde == 390:
        assert not forside["ruller"], "alle punktene skal synes på 390"


LOKALITETER = ("/lokalitet/45140/", "/lokalitet/12325/", "/lokalitet/31397/")


@pytest.mark.parametrize("bredde", (1440, 390))
@pytest.mark.parametrize("sti", LOKALITETER)
def test_lokalitetssiden_har_ingen_egen_loddrett_rulling(side, tjener, sti, bredde):
    """Ingen element har `overflow-y` `auto` eller `scroll`, bortsett fra
    tabellrammene som ruller vannrett på telefon.

    Til 06.10.2026 hadde høyrespalta et høydetak og egen rulling, for at
    fisk til stede og siteringen nederst i den skulle nås. Det var en
    rullboks inni en rullende side. Unntaket måles på `overflow-x`: en
    ramme som ruller vannrett får `overflow-y: auto` beregnet av
    nettleseren, og det er den ene formen som er meningen.
    """
    side.set_viewport_size({"width": bredde, "height": 900})
    try:
        side.goto(tjener + sti, wait_until="load")
        ruller = side.evaluate("""() => [...document.querySelectorAll("*")]
          .filter(e => {
            const s = getComputedStyle(e);
            if (!["auto", "scroll"].includes(s.overflowY)) return false;
            return !(e.classList.contains("tabellramme")
                     && ["auto", "scroll"].includes(s.overflowX));
          })
          .map(e => e.tagName.toLowerCase() + "." + e.className)""")
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert not ruller, f"{sti} på {bredde}: {ruller}"


@pytest.mark.parametrize("sti", LOKALITETER)
def test_hoyrespalta_har_bare_tilstanden_og_kartet(side, tjener, sti):
    """Fisk til stede og siteringen står i hovedflyten under tidslinja,
    over hele bredden — ikke i høyrespalta."""
    side.set_viewport_size({"width": 1440, "height": 900})
    try:
        side.goto(tjener + sti, wait_until="load")
        m = side.evaluate("""() => {
          const t = document.querySelector(".lok-tilstand");
          const l = document.querySelector(".lok-tidslinje");
          const fisk = document.querySelector("#fisk-tittel").closest("section");
          const siter = document.querySelector("#siter");
          const etter = (a, b) => !!(a.compareDocumentPosition(b)
                                     & Node.DOCUMENT_POSITION_FOLLOWING);
          return {
            i_spalta: [...t.querySelectorAll("h2")].map(h => h.id),
            kart: !!t.querySelector(".posisjonskart, .posisjon-mangler"),
            fisk_etter: etter(l, fisk), siter_etter: etter(l, siter),
            fisk_bredde: fisk.getBoundingClientRect().width,
            siter_bredde: siter.getBoundingClientRect().width,
            // FULL BREDDE er lakselusblokka sin, som står over hele siden.
            full: document.querySelector("#lus-tittel").closest("section")
                          .getBoundingClientRect().width,
            hoyde: t.getBoundingClientRect().height,
            vindu: window.innerHeight};
        }""")
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert m["i_spalta"] == ["tilstand-tittel"], m
    assert m["kart"], m
    assert m["fisk_etter"] and m["siter_etter"], m
    assert abs(m["fisk_bredde"] - m["full"]) <= 1, m
    assert abs(m["siter_bredde"] - m["full"]) <= 1, m
    # Uten tak må innholdet få plass, ellers henger bunnen av den
    # klebrige spalta under skjermkanten.
    assert m["hoyde"] <= m["vindu"], m


# ---- brikka «Alle N endringer» ----------------------------------------


@pytest.mark.parametrize("uke", ("2026-36", "2026-37", "2026-39", "2026-41"))
def test_alle_brikka_teller_det_samme_som_overskriften(side, tjener, uke):
    """«Alle N endringer» er overskriftens N, uten selskapsdata.

    Til 25.09.2026 telte brikka changelogg-radene, og fram til 06.10
    radene på siden — med selskapsdataene, som har sin egen del og sin
    egen brikke. Uke 41 sa «Alle 134 rader» under «75 endringer».
    """
    side.goto(f"{tjener}/endringer/{uke}/", wait_until="load")
    tall = side.evaluate(r"""() => {
      const brikke = document.querySelector(".typemerke--valgt .typemerke-tall");
      const p = document.querySelector(".uke-sammendrag p");
      return {brikke: brikke ? brikke.textContent.replace(/\D/g, "") : null,
              overskrift: p ? p.textContent.trim().split(" ")[0].replace(/\D/g, "") : null};
    }""")
    assert tall["brikke"] is not None, "fant ikke den valgte brikka"
    assert tall["brikke"] == tall["overskrift"], (
        f"uke {uke}: brikka sier {tall['brikke']}, overskriften {tall['overskrift']}")


# ---- søket -----------------------------------------------------------
#
# MÅLT MOT DEN EKTE INDEKSEN. Pagefind bygges av en binær over den
# ferdige HTML-en, og rangeringen er dens — ikke vår. Om vekting,
# `data-pagefind-ignore` og metafeltene virker sammen kan bare avgjøres
# ved å spørre indeksen.


def _sok(side, tjener, q, filter_=None):
    side.goto(tjener + "/sok/", wait_until="load")
    return side.evaluate("""async ({q, f}) => {
      const pf = await import("/pagefind/pagefind.js");
      await pf.init();
      const r = await pf.search(q, f ? {filters: {type: f}} : undefined);
      const d = await Promise.all(r.results.slice(0, 10).map(x => x.data()));
      return d.map(x => ({url: x.url, meta: x.meta}));
    }""", {"q": q, "f": filter_})


def test_et_kommunenavn_gir_lokalitetene_i_kommunen_forst(side, tjener):
    """«Bremanger» er en kommune med lokaliteter, og et ord som står i
    en kolonne på mange andre sider.

    Vektingen av tittel og kommune er det som avgjør: uten den vant
    sider som bare NEVNER Bremanger i en tabellrad.

    KOMMUNESIDEN FØRST, fra 09.11.2026 (økt 9). Siden handler om
    kommunen, og den er inngangen kommunen manglet (R3). Finnes den i
    bygget, står den øverst; de fem neste er lokaliteter i kommunen.
    """
    treff = _sok(side, tjener, "Bremanger")
    assert treff, "ingen treff på Bremanger"
    if (Path(ROT) / "kommune" / "4648" / "index.html").exists():
        assert treff[0]["url"] == "/kommune/4648/", treff[0]["url"]
        assert treff[0]["meta"]["sidetype"] == "Kommune"
        treff = treff[1:]
    forste = treff[0]
    assert forste["meta"]["sidetype"] == "Lokalitet", forste["url"]
    assert "BREMANGER" in forste["meta"]["undertittel"].upper()
    # De fem øverste er alle lokaliteter i kommunen.
    for t in treff[:5]:
        assert t["meta"]["sidetype"] == "Lokalitet", t["url"]
        assert "BREMANGER" in t["meta"]["undertittel"].upper(), t["url"]


def test_et_lokalitetsnavn_gir_lokaliteten_forst(side, tjener):
    treff = _sok(side, tjener, "Oterneset")
    assert treff, "ingen treff på Oterneset"
    assert treff[0]["url"] == "/lokalitet/31397/", treff[0]["url"]


def test_hver_side_bærer_sidetype_undertittel_og_beskrivelse(side, tjener):
    """Metafeltene er det trefflista viser. Mangler ett av dem, faller
    lista tilbake på en URL og et klipp fra et vilkårlig sted på sida.
    """
    for q, ventet in (("Oterneset", "Lokalitet"),
                      ("Nordhordland til Stadt", "Produksjonsområde")):
        [forste, *_] = _sok(side, tjener, q)
        for felt in ("sidetype", "undertittel", "beskrivelse"):
            assert forste["meta"].get(felt), f"{q}: {felt} mangler"
        assert forste["meta"]["sidetype"] == ventet, q


def test_filteret_begrenser_til_en_sidetype(side, tjener):
    treff = _sok(side, tjener, "Bremanger", "Selskap")
    assert treff, "ingen selskaper med Bremanger"
    for t in treff:
        assert t["meta"]["sidetype"] == "Selskap", t["url"]


# ---- søketeksten: for søket, ikke for skjermleseren --------------------
#
# Hver side med en sidetype har en skjult blokk først i `main`, med
# søkemetadataene og ordene som skal veie tungt (`soketekst`).
# `.visuelt-skjult` skjuler den for øyet, ikke for en skjermleser: til
# 16.11.2026 sto «havbruksfondet kommune kommuner fordelingsnøkkel» først
# i tilgjengelighetstreet på /kommune/, foran overskriften. Blokka har nå
# `aria-hidden`. Prøvene holder begge sider av det: en skjermleser får den
# ikke, og Pagefind får den som før.

SOKETEKSTSIDER = ("/kommune/", "/kommune/5501/", "/lokalitet/31397/",
                  "/produksjonsomrade/4/", "/fasiten/")
_SOKETEKST = re.compile(r'<span data-pagefind-weight="10">(.*?)</span>', re.S)


@pytest.mark.parametrize("sti", SOKETEKSTSIDER)
def test_soketeksten_staar_ikke_i_tilgjengelighetstreet(side, tjener, sti):
    import html as html_
    fil = Path(ROT) / sti.strip("/") / "index.html"
    if not fil.exists():
        pytest.skip(f"{sti} finnes ikke i dette bygget")
    m = _SOKETEKST.search(fil.read_text("utf-8"))
    assert m, f"{sti} har ingen søketekst, så prøven ser ingenting"
    kilde = fil.read_text("utf-8")
    soketekst = html_.unescape(m.group(1))
    side.goto(tjener + sti, wait_until="load")
    tre = side.locator("main").aria_snapshot()
    assert tre.count("\n") > 3, f"{sti}: tilgjengelighetstreet er tomt"
    # FØR sto blokka som løs tekst først i `main`, foran overskriften.
    forste = tre.splitlines()[1].strip()
    assert not forste.startswith("- text:"), f"{sti}: main begynner med «{forste}»"
    # Står ordene ingen andre steder på siden, står de ikke i treet. På
    # en områdeside er søketeksten navnet, som også er overskriften.
    resten = html_.unescape(re.sub(r"<[^>]+>", " ", _SOKETEKST.sub("", kilde.split("<body", 1)[1])))
    if soketekst not in " ".join(resten.split()):
        assert soketekst not in tre, f"{sti}: «{soketekst}» leses opp"
    # Og blokka er der fortsatt, for søket.
    assert side.evaluate(
        "() => document.querySelector('main > [aria-hidden=true] "
        "[data-pagefind-weight]').textContent") == soketekst


def test_et_ord_som_bare_staar_i_soketeksten_finner_siden(side, tjener):
    """«fordelingsnøkkel» står på /kommune/ bare i søketeksten. Finner
    søket siden på det ordet, leser Pagefind blokka også når den er skjult
    for skjermlesere."""
    fil = Path(ROT) / "kommune" / "index.html"
    if not fil.exists():
        pytest.skip("bygget har ingen kommunesider")
    kilde = fil.read_text("utf-8")
    assert "fordelingsnøkkel" in _SOKETEKST.search(kilde).group(1)
    assert "fordelingsnøkkel" not in _SOKETEKST.sub("", kilde.split("<body", 1)[1])
    treff = _sok(side, tjener, "fordelingsnøkkel")
    assert treff and treff[0]["url"] == "/kommune/", [t["url"] for t in treff]


def test_havbruksfondet_gir_kommunesidene_forst(side, tjener):
    """De ti første treffene på «havbruksfondet» er kommunesider, som før
    søketeksten ble skjult og før /fasiten/ kom (MÅLT 16.11.2026 i bygget
    fra 3d4222f: 144 treff, de tolv første kommunesider). Siden med de
    forseglede anslagene har ordet i tittelen, og skal ikke gå foran dem."""
    if not (Path(ROT) / "kommune" / "index.html").exists():
        pytest.skip("bygget har ingen kommunesider")
    treff = _sok(side, tjener, "havbruksfondet")
    assert len(treff) == 10
    assert [t["url"] for t in treff if t["meta"]["sidetype"] != "Kommune"] == []
    assert all(re.fullmatch(r"/kommune/\d{4}/", t["url"]) for t in treff)


# ---- lokalitetssidens to spalter --------------------------------------


def test_tilstanden_staar_foer_tidslinja_i_markupen(side, tjener):
    """Rekkefølgen i DOM-en er den en telefon og en skjermleser får.

    Under 1024px er det én spalte, og da skal «hva er dette stedet nå»
    komme før «hva har skjedd her». På brede skjermer bytter `order`
    dem om — men markupen er det som gjelder når CSS-en ikke gjør det.
    """
    side.goto(tjener + "/lokalitet/31397/", wait_until="load")
    rekkefolge = side.evaluate("""() => {
      const t = document.querySelector(".lok-tilstand");
      const l = document.querySelector(".lok-tidslinje");
      if (!t || !l) return "mangler";
      return (t.compareDocumentPosition(l) & Node.DOCUMENT_POSITION_FOLLOWING)
             ? "tilstand først" : "tidslinje først";
    }""")
    assert rekkefolge == "tilstand først"


@pytest.mark.parametrize("bredde,ventet", ((390, "under"), (1440, "ved siden")))
def test_spaltene_faller_sammen_under_1024(side, tjener, bredde, ventet):
    """Over 1024: tidslinja til VENSTRE, tilstanden til høyre. Under:
    én spalte.

    Målt på plasseringen, ikke på mediespørringen: `order`, `grid` og
    målebåndet virker sammen, og hver av dem kan være riktig mens
    resultatet er to spalter på en telefon.
    """
    side.set_viewport_size({"width": bredde, "height": 900})
    side.goto(tjener + "/lokalitet/31397/", wait_until="load")
    boks = side.evaluate("""() => {
      const r = (s) => document.querySelector(s).getBoundingClientRect();
      const t = r(".lok-tilstand"), l = r(".lok-tidslinje");
      return {tv: t.left, tb: t.bottom, lv: l.left, lt: l.top,
              klebrig: getComputedStyle(document.querySelector(".lok-tilstand"))
                         .position};
    }""")
    side.set_viewport_size({"width": BREDDE, "height": 844})
    if ventet == "under":
        assert boks["tb"] <= boks["lt"] + 1, "tilstanden ligger ikke over"
        assert boks["tv"] == boks["lv"], "spaltene er ikke sammenfalt"
    else:
        assert boks["lv"] < boks["tv"], "tidslinja står ikke til venstre"
        assert boks["klebrig"] == "sticky", "høyrespalta er ikke klebrig"


@pytest.mark.parametrize("sti", SIDER)
def test_ingen_celle_er_kuttet_paa_390(side, tjener, sti):
    side.goto(tjener + sti, wait_until="load")
    kuttet = side.evaluate("""() => {
      const ut = [];
      /* BARE `<tbody>`. Hoderadene er visuelt skjult (1px) og dermed
         «kuttet» per definisjon — de er ikke noe en leser ser. */
      for (const c of document.querySelectorAll(".tabell--kort tbody td, "
                                                + ".tabell--kort tbody th")) {
        if (c.scrollWidth > c.clientWidth + 1) {
          ut.push((c.dataset.label || c.textContent).trim().slice(0, 40)
                  + " (" + c.scrollWidth + " > " + c.clientWidth + ")");
        }
      }
      return ut.slice(0, 5);
    }""")
    assert not kuttet, f"{sti}: celler utenfor egen kant: {kuttet}"


def _flyttsider() -> list[str]:
    mappe = Path(ROT or "/finnes-ikke", "kommune")
    return sorted(p.parent.name for p in mappe.glob("*/index.html")
                  if 'id="flytt-liste"' in p.read_text("utf-8"))


def test_grunnen_synes_uten_rulling_paa_390(side, tjener):
    """«Hva som flyttet andelen» på HVER kommuneside som har tabellen:
    den er ikke bredere enn ramma, og hver grunn står innenfor kanten.

    Sett av Heine 09.11.2026 på Haram og Skjervøy: «Hvorfor» var kuttet.
    MÅLT samme dag mot bygget av 3a23286: ramma rullet på alle 38, og på
    37 sto grunnen utenfor kanten. Fra- og til-kolonnene skjules under
    40rem (stil.css), og endringen og grunnen står."""
    sider = _flyttsider()
    if not sider:
        pytest.skip("bygget har ingen kommunesider med flytt-tabell")
    kuttet = []
    for nr in sider:
        side.goto(f"{tjener}/kommune/{nr}/", wait_until="load")
        m = side.evaluate("""() => {
          const t = document.getElementById("flytt-liste");
          const ramme = t.closest(".tabellramme");
          const r = ramme.getBoundingClientRect();
          const g = [...t.querySelectorAll('td[data-felt="grunn"]')]
            .map(c => c.getBoundingClientRect());
          return {innhold: ramme.scrollWidth, ramme: ramme.clientWidth,
                  utenfor: g.filter(b => b.width === 0 || b.right > r.right + 1).length};
        }""")
        if m["innhold"] > m["ramme"] + 1 or m["utenfor"]:
            kuttet.append((nr, m))
    assert not kuttet, f"{len(kuttet)} av {len(sider)}: {kuttet[:5]}"


def test_fra_og_til_staar_paa_bred_skjerm(side, tjener):
    """Skjulingen gjelder bare smal skjerm."""
    sider = _flyttsider()
    if not sider:
        pytest.skip("bygget har ingen kommunesider med flytt-tabell")
    side.set_viewport_size({"width": 1440, "height": 900})
    try:
        side.goto(f"{tjener}/kommune/{sider[0]}/", wait_until="load")
        bredder = side.evaluate("""() => [...document.querySelectorAll(
          '#flytt-liste td:is([data-felt="mtb_2025"], [data-felt="mtb_2026"])')]
          .map(c => c.getBoundingClientRect().width)""")
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert bredder and min(bredder) > 0, bredder


# ---- ukesidenes hentetidspunkt -----------------------------------------

def _proveniens(uke: str) -> str:
    import html as _html
    raa = Path(ROT, "endringer", uke, "index.html").read_text(encoding="utf-8")
    m = re.search(r'<div class="ark bunn-proveniens">\s*<p>(.*?)</p>', raa, re.S)
    assert m, f"ingen proveniens på {uke}"
    return " ".join(_html.unescape(m.group(1)).split())


def test_uke_35_og_uke_41_oppgir_hver_sin_henting():
    """MÅLT 07.10.2026: begge sa «hentet 5. oktober 2026 kl. 12.07 UTC»,
    det nyeste snapshotets tidspunkt. Uke 35 ble hentet 24. august.

    Tidspunktene er datarepoets (fetched_at i snapshotene for 2026-08-24
    og 2026-10-05), lest 08.10.2026."""
    u35, u41 = _proveniens("2026-35"), _proveniens("2026-41")
    assert "hentet 24. august 2026 kl. 19.48 UTC" in u35, u35
    assert "hentet 5. oktober 2026 kl. 12.07 UTC" in u41, u41
    hentet = lambda t: t.split("hentet ", 1)[1].split(".", 1)[0]
    assert hentet(u35) != hentet(u41)


def test_ingen_ukeside_er_hentet_foer_sin_egen_uke():
    """For hver ukeside i bygget: hentingen er ikke eldre enn uka den
    sier den er bygget fra. Fanger at en uke låner et annet snapshots
    tidspunkt i begge retninger, så langt dato-delen kan si det."""
    import datetime as dt
    maaneder = ["januar", "februar", "mars", "april", "mai", "juni", "juli",
                "august", "september", "oktober", "november", "desember"]
    tider = {}
    for mappe in sorted(Path(ROT, "endringer").glob("20??-??")):
        t = _proveniens(mappe.name)
        m = re.search(r"hentet (\d+)\. (\w+) (\d{4})", t)
        assert m, t
        d = dt.date(int(m[3]), maaneder.index(m[2]) + 1, int(m[1]))
        aar, uke, _ = d.isocalendar()
        assert (aar, uke) >= tuple(int(x) for x in mappe.name.split("-")), t
        tider[mappe.name] = d
    assert len(set(tider.values())) == len(tider), tider


def test_moerk_modus_i_systemet_gir_den_samme_lyse_siden(side, tjener):
    """Bare lys modus — docs/design/BRIEF.md. En leser med mørk modus i
    systemet skal få nøyaktig den samme paletten, ikke en halvveis
    oversatt side."""
    farger = {}
    for modus in ("light", "dark"):
        side.emulate_media(color_scheme=modus)
        side.goto(tjener + "/lokalitet/31397/", wait_until="load")
        farger[modus] = side.evaluate(
            "[getComputedStyle(document.body).backgroundColor,"
            " getComputedStyle(document.body).color]")
    side.emulate_media(color_scheme="light")
    assert farger["dark"] == farger["light"]


# ---- verktøytipset på kart og grafer ----------------------------------
#
# Tegnet av `maler/kystloggen.js`. Prøvene måler det leseren klaget på
# 08.10.2026 — tipset la seg over bildeteksten — og det regelen krever:
# alt som kan holdes over med mus, kan nås med tastatur.

def _boks(side, velger):
    return side.evaluate(
        "v => { const b = document.querySelector(v).getBoundingClientRect();"
        " return [b.left, b.top, b.right, b.bottom]; }", velger)


def _innenfor(indre, ytre, slakk=1):
    return (indre[0] >= ytre[0] - slakk and indre[1] >= ytre[1] - slakk
            and indre[2] <= ytre[2] + slakk and indre[3] <= ytre[3] + slakk)


def _overlapper(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


KARTPUNKT = (
    ("/lokalitet/31397/", "svg.posisjonskart", ".kart-naboer a"),
    ("/produksjonsomrade/4/", "svg.omraadekart", ".kart-naboer a"),
    ("/", "svg.kystkart", ".kart-omraader a"),
)


@pytest.mark.parametrize("bredde", (BREDDE, 1440))
@pytest.mark.parametrize("sti,kart,punkt", KARTPUNKT)
def test_tipset_staar_i_kartet_og_aldri_over_bildeteksten(
        side, tjener, sti, kart, punkt, bredde):
    side.set_viewport_size({"width": bredde, "height": 844})
    side.goto(tjener + sti, wait_until="load")
    lenker = side.locator(f"{kart} {punkt}")
    assert lenker.count() > 0, f"{sti}: ingen punkter i {kart}"
    # NETTLESERENS EGET TIPS ER BORTE, NAVNET ER IKKE: `<title>` er
    # flyttet til `aria-label` på lenka.
    assert side.locator(f"{kart} {punkt} > title").count() == 0
    navn = lenker.first.get_attribute("aria-label")
    assert navn
    # Midt i det midterste punktet: et område kan være en ring, og
    # midten av boksen ligger da utenfor den.
    lenker.nth(lenker.count() // 2).hover()
    tips = side.locator(".verktoytips:visible")
    assert tips.count() == 1, f"{sti}: tipset vises ikke under pekeren"
    tb = _boks(side, ".verktoytips:not([hidden])")
    assert _innenfor(tb, _boks(side, kart)), f"{sti}: tipset er utenfor kartet"
    ramme = side.locator(kart).locator("xpath=ancestor::figure[1]")
    if ramme.locator("figcaption").count():
        fb = ramme.locator("figcaption").first.bounding_box()
        assert not _overlapper(tb, [fb["x"], fb["y"], fb["x"] + fb["width"],
                                    fb["y"] + fb["height"]]), (
            f"{sti}: tipset dekker bildeteksten")
    side.mouse.move(0, 0)
    assert side.locator(".verktoytips:visible").count() == 0
    side.set_viewport_size({"width": BREDDE, "height": 844})


@pytest.mark.parametrize("sti,kart,punkt", KARTPUNKT)
def test_kartpunktet_gir_tipset_ogsaa_med_tastaturet(side, tjener, sti, kart, punkt):
    side.goto(tjener + sti, wait_until="load")
    lenke = side.locator(f"{kart} {punkt}").first
    lenke.focus()
    tips = side.locator(".verktoytips:visible")
    assert tips.count() == 1, f"{sti}: fokus gir ikke tips"
    assert tips.inner_text() == lenke.get_attribute("aria-label")
    side.evaluate("document.activeElement.blur()")
    assert side.locator(".verktoytips:visible").count() == 0


@pytest.mark.parametrize("sti", ("/lokalitet/31397/", "/produksjonsomrade/4/"))
def test_grafen_kan_leses_soyle_for_soyle_med_piltastene(side, tjener, sti):
    """Søylene er ikke tabulatorstopp — 765 av dem ville vært en felle.
    Grafen er ett stopp, og piltastene går gjennom søylene. Verdien står
    i en statuslinje som en skjermleser leser."""
    side.goto(tjener + sti, wait_until="load")
    graf = side.locator("svg.lusegraf").first
    assert graf.get_attribute("tabindex") == "0"
    graf.focus()
    aktiv = side.locator("svg.lusegraf rect.aktiv")
    assert aktiv.count() == 1
    siste = aktiv.get_attribute("data-tips")
    status = graf.locator("xpath=ancestor::figure[1]").locator('[role="status"]')
    assert status.inner_text() == siste
    side.keyboard.press("ArrowLeft")
    assert aktiv.count() == 1
    forrige = aktiv.get_attribute("data-tips")
    assert forrige != siste and status.inner_text() == forrige
    assert side.locator(".verktoytips:visible").inner_text() == forrige
    side.keyboard.press("End")
    assert aktiv.get_attribute("data-tips") == siste


# ---- syklusstripa og lusegrafen: to tegninger, én vises (16c) ------------
#
# Stripa og grafen står i markupen i to tegninger hver, og beholderen
# `.syklus` velger etter sin egen bredde. Prøvene måler det nettleseren
# viser: hvilke tegninger som er synlige, hvor store etikettene er, og at
# den brede stripa står på grafens akse.

_SYKLUS_JS = """() => {
  const boks = e => { const b = e.getBoundingClientRect();
    return {v: Math.round(b.left * 10) / 10, b: Math.round(b.width * 10) / 10,
            topp: Math.round(b.top + scrollY), bunn: Math.round(b.bottom + scrollY)}; };
  const synlige = sel => [...document.querySelectorAll(sel)]
    .filter(e => e.getBoundingClientRect().width > 0);
  const tegning = s => ({klasse: s.getAttribute("class"), ...boks(s),
    enhet: s.getBoundingClientRect().width / s.viewBox.baseVal.width,
    skrift: [...s.querySelectorAll("text")].map(t =>
      parseFloat(getComputedStyle(t).fontSize) * s.getBoundingClientRect().width
      / s.viewBox.baseVal.width),
    // Hvor langt etikettene står innenfor tegneflatas venstre og høyre
    // kant. Negativt er en etikett som stikker ut og blir klipt.
    kant: [...s.querySelectorAll("text")].map(t => { const r = t.getBoundingClientRect(),
      b = s.getBoundingClientRect(); return Math.min(r.left - b.left, b.right - r.right); })});
  return {stripe: synlige("#lakselus svg.syklusstripe").map(tegning),
          graf: synlige("#lakselus svg.lusegraf").map(tegning),
          spalte: boks(document.querySelector("#lakselus")).b,
          i_hovedspalta: !!document.querySelector(".lok-tidslinje .syklus"),
          i_hoyrespalta: !!document.querySelector(".lok-tilstand .syklus"),
          dokument: document.documentElement.scrollWidth, vindu: innerWidth};
}"""


def _syklus(side, tjener, bredde: int, sti: str = "/lokalitet/31397/") -> dict:
    side.set_viewport_size({"width": bredde, "height": 900})
    try:
        side.goto(tjener + sti, wait_until="load")
        side.evaluate("document.fonts.ready")
        return side.evaluate(_SYKLUS_JS)
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})


def test_paa_390_er_stripa_og_grafen_tegnet_for_smal_skjerm(side, tjener):
    """16c, tillegg 1 og 3. Den lange grafen var 358×88 px på 390, med
    akseetiketter på 4,4 px (MÅLT 26.11.2026 på bygget av 75d71d9). Nå
    vises tegningene som er laget for bredden: stripa med én rad per år,
    og lus mot grensa for de siste 104 ukene. Én enhet er én piksel, og
    ingen etikett er under 12 px."""
    m = _syklus(side, tjener, 390)
    assert [s["klasse"] for s in m["stripe"]] == ["syklusstripe kun-smal"], m["stripe"]
    assert [g["klasse"] for g in m["graf"]] == ["lusegraf lusegraf--kort"], m["graf"]
    stripe, graf = m["stripe"][0], m["graf"][0]
    assert m["spalte"] == 358 and stripe["b"] == graf["b"] == 358
    assert abs(stripe["enhet"] - 1) < 0.01 and abs(graf["enhet"] - 1) < 0.01
    assert stripe["skrift"] and min(stripe["skrift"]) >= 12, stripe["skrift"]
    assert graf["skrift"] and min(graf["skrift"]) >= 12, graf["skrift"]
    assert m["dokument"] <= m["vindu"]
    # Stripa står i hovedspalta, etter tilstanden, og ikke i den klebrige.
    assert m["i_hovedspalta"] and not m["i_hoyrespalta"]
    assert stripe["bunn"] <= graf["topp"], "grafen står ikke under stripa"


def _side_med_lang_y_etikett() -> str | None:
    """Første lokalitetsside der den korte grafen har fire tegn i en
    y-etikett («0,25»): det lengste trinnene gir for lusetall."""
    kort = re.compile(r'<svg class="lusegraf lusegraf--kort".*?</svg>', re.S)
    for fil in sorted(Path(os.environ["HAVBRUK_NETTSTED"]).glob("lokalitet/*/index.html")):
        m = kort.search(fil.read_text(encoding="utf-8"))
        if m and re.search(r'text-anchor="end">[^<]{4,}</text>', m.group(0)):
            return f"/lokalitet/{fil.parent.name}/"
    return None


@pytest.mark.parametrize("bredde", (360, 375, 390))
def test_etikettene_i_de_smale_tegningene_er_minst_12_px_ned_til_360(side, tjener, bredde):
    """16c, tillegg 1: etiketter på minst 12 px, også der tegningen
    krymper med spalta. MÅLT 26.11.2026 på bygget av 9a374f5: 12,0 px i
    grafen på 390, 11,5 på 375 og 11,0 på 360; stripas årstall 11,9 på 360.

    Og ingen etikett utenfor tegneflata: «0,25» sto 0,9 px utenfor
    venstrekanten på 390, på 60 av 926 sider."""
    sti = _side_med_lang_y_etikett()
    assert sti, "ingen side med fire tegn i en y-etikett: sjekk prøven"
    m = _syklus(side, tjener, bredde, sti)
    stripe, graf = m["stripe"][0], m["graf"][0]
    assert (stripe["klasse"], graf["klasse"]) == ("syklusstripe kun-smal",
                                                  "lusegraf lusegraf--kort")
    for tegning in (stripe, graf):
        assert min(tegning["skrift"]) >= 12, (bredde, tegning["klasse"], min(tegning["skrift"]))
        assert min(tegning["kant"]) >= 0, (bredde, tegning["klasse"], min(tegning["kant"]))
    assert m["dokument"] <= m["vindu"]


def test_paa_1440_staar_stripa_rett_over_den_lange_grafen_paa_samme_akse(side, tjener):
    """16c, tillegg 3. Den brede stripa og den lange grafen har samme
    tegneflate (900 enheter) og samme venstrekant og bredde på skjermen,
    så en periode i stripa står over søylene for de samme ukene. Stripa
    står tett på grafen, uten annet imellom."""
    m = _syklus(side, tjener, 1440)
    assert [s["klasse"] for s in m["stripe"]] == ["syklusstripe kun-bred"], m["stripe"]
    assert [g["klasse"] for g in m["graf"]] == ["lusegraf"], m["graf"]
    stripe, graf = m["stripe"][0], m["graf"][0]
    assert (stripe["v"], stripe["b"]) == (graf["v"], graf["b"])
    assert abs(stripe["enhet"] - graf["enhet"]) < 1e-6
    assert 0 <= graf["topp"] - stripe["bunn"] <= 16, (stripe, graf)
    assert m["i_hovedspalta"] and not m["i_hoyrespalta"]


@pytest.mark.parametrize("bredde, ventet", [(768, "smal"), (1024, "smal"), (1280, "bred")])
def test_beholderen_velger_tegning_etter_spaltas_bredde(side, tjener, bredde, ventet):
    """Valget følger SPALTA, ikke vinduet. På 1024 er vinduet bredt og
    spalta 517 px (to spalter): den lange grafen ville hatt etiketter på
    6,3 px der. Grensa er 45rem, 720 px."""
    m = _syklus(side, tjener, bredde)
    klasser = [s["klasse"] for s in m["stripe"]] + [g["klasse"] for g in m["graf"]]
    if ventet == "smal":
        assert m["spalte"] < 720 and klasser == [
            "syklusstripe kun-smal", "lusegraf lusegraf--kort"], (m["spalte"], klasser)
    else:
        assert m["spalte"] >= 720 and klasser == [
            "syklusstripe kun-bred", "lusegraf"], (m["spalte"], klasser)
    assert m["dokument"] <= m["vindu"]


# ---- lenkeradene på 390 -------------------------------------------------

_LINJER_I = """sel => [...document.querySelectorAll(sel)].map(e => {
  const topp = [];
  const tw = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
  for (let t = tw.nextNode(); t; t = tw.nextNode()) {
    if (!t.textContent.trim()) continue;
    const r = document.createRange(); r.selectNodeContents(t);
    for (const x of r.getClientRects()) if (x.width > 1) topp.push(x.top);
  }
  topp.sort((a, b) => a - b);
  const terskel = parseFloat(getComputedStyle(e).fontSize) * 0.8;
  let linjer = topp.length ? 1 : 0;
  for (let i = 1; i < topp.length; i++) if (topp[i] - topp[i - 1] > terskel) linjer++;
  const b = e.getBoundingClientRect();
  return [e.textContent.trim().replace(/\\s+/g, ' '), linjer, b.right <= innerWidth + 0.5];
})"""


@pytest.mark.parametrize("sti", ("/lokalitet/45140/", "/selskap/921668236/",
                                 "/produksjonsomrade/4/", "/endringer/2026-41/",
                                 "/selskap/", "/lokalitet/"))
def test_lenkeradene_brytes_mellom_lenkene_ikke_inni_dem(side, tjener, sti):
    """Gjennomgangen 08.10.2026: på 390 skal en lenkerad brytes per lenke,
    ikke midt i en. Verktøylinja, hvert ytterpunkt i sidenavigasjonens
    spenn og hvert ledd i brødsmula er én linje, og ingen stikker ut av
    skjermen."""
    side.set_viewport_size({"width": BREDDE, "height": 844})
    side.goto(tjener + sti, wait_until="load")
    for velger in (".handling", ".sidenav-ende", ".sti li"):
        for tekst, linjer, innenfor in side.evaluate(_LINJER_I, velger):
            assert linjer == 1, f"{sti}: «{tekst}» er brutt over {linjer} linjer"
            assert innenfor, f"{sti}: «{tekst}» stikker ut av skjermen"


def test_filene_paa_lokalitetssiden_brytes_ned_sammen(side, tjener):
    """«Excel» og «Data» er én gruppe: står de ikke på linja med «Følg»,
    står de på neste linje sammen, ikke én og én."""
    side.set_viewport_size({"width": BREDDE, "height": 844})
    side.goto(tjener + "/lokalitet/45140/", wait_until="load")
    topper = side.evaluate("""() => [...document.querySelectorAll(
        '.handlinger .handling--last')].map(e => Math.round(e.getBoundingClientRect().top))""")
    assert len(topper) == 2 and topper[0] == topper[1], topper



def test_tilstanden_staar_ved_siden_av_navnet_paa_bred_skjerm(side, tjener):
    """Gjennomgangen 08.10.2026: på 1440 sto det et tomrom til høyre for
    navn og oppsummering, og tilstanden begynte først under. Nå står den
    i høyre spalte fra toppen. På telefon står den under tittelblokken."""
    def boks(velger):
        return side.locator(velger).first.bounding_box()
    side.set_viewport_size({"width": 1440, "height": 900})
    side.goto(tjener + "/lokalitet/45140/", wait_until="load")
    h1, tilstand = boks("h1"), boks(".lok-tilstand")
    assert tilstand["y"] < h1["y"] + h1["height"], (h1, tilstand)
    assert tilstand["x"] > h1["x"] + h1["width"], (h1, tilstand)
    side.set_viewport_size({"width": BREDDE, "height": 844})
    side.goto(tjener + "/lokalitet/45140/", wait_until="load")
    rad, tilstand = boks(".lok-hode .handlinger"), boks(".lok-tilstand")
    assert tilstand["y"] >= rad["y"] + rad["height"], (rad, tilstand)


def test_ukesidens_hovedsetning_staar_over_faktalista(side, tjener):
    side.set_viewport_size({"width": BREDDE, "height": 844})
    side.goto(tjener + "/endringer/2026-41/", wait_until="load")
    hoved = side.locator(".uke-sammendrag > p").first.bounding_box()
    fakta = side.locator(".uke-fakta").first.bounding_box()
    assert hoved["y"] + hoved["height"] <= fakta["y"], (hoved, fakta)


def test_forste_skjermbilde_paa_selskapssiden_svarer_paa_hva_som_har_skjedd(side, tjener):
    """BRIEF.md, «Lengde»: første skjermbilde på 390 svarer på hva som
    har skjedd her; lengden under er fri. Erstattet taket på 5 000 px
    09.10.2026 — Mowi og SalMar har over 100 lokaliteter, og en side som
    svarer øverst kan godt være lang under.

    «Svarer» er MÅLT som to ting innenfor 390×844, på HVER selskapsside:
    nøkkeltallene, der antallet vesentlige endringer står og lenker ned,
    og toppen av endringsseksjonen. 09.10.2026 var de lavest på 584 og
    767 px av 844, på alle 480 sider."""
    sider = sorted(p.parent.name for p in (Path(ROT) / "selskap").glob("*/index.html"))
    assert sider, "fant ingen selskapssider"
    for_lave = []
    for orgnr in sider:
        side.goto(f"{tjener}/selskap/{orgnr}/", wait_until="load")
        tall, seksjon = side.evaluate("""() => {
            const n = document.querySelector('dl.nokkeltall');
            const e = document.querySelector('#endringer-selskap');
            return [n ? n.getBoundingClientRect().bottom + scrollY : null,
                    e ? e.getBoundingClientRect().top + scrollY : null]; }""")
        if tall is None or tall > 844 or (seksjon is not None and seksjon >= 844):
            for_lave.append((orgnr, tall, seksjon))
    assert not for_lave, f"{len(for_lave)} sider svarer ikke øverst: {for_lave[:5]}"


@pytest.mark.parametrize("bredde", (1440, 390))
def test_delingen_staar_paa_hver_sin_linje_og_bryter_ikke_raden(side, tjener, bredde):
    """«2 bare egne» og «18 delt med andre» står på hver sin linje i samme
    nøkkeltall, og delingen gjør aldri at raden brytes.

    MÅLT 23.11.2026 på 1440, alle 480 selskapssider: med delingen på én
    linje (e842259) var første rute 186 px, og nøkkeltallene sto i to
    rader på alle 480. Uten delingen ville 154 av dem stått i én.
    Prøven skjuler delingen og teller radene på nytt: er det færre uten,
    er det delingen som bryter raden.

    Den krever ikke ÉN rad. En rute med kapasitet i flere enheter eller
    en lang dato bryter raden uten delingens hjelp (121 sider før punkt 2
    i 15a), og det er en annen sak.

    «Bare egne» og «delt med andre» står på én linje hver. Den tredje,
    «med tillatelse uten oppgitt innehaver», får brytes.
    """
    sider = sorted(p.parent.name for p in (Path(ROT) / "selskap").glob("*/index.html"))
    assert sider, "fant ingen selskapssider"
    side.set_viewport_size({"width": bredde, "height": 900})
    feil = []
    try:
        for orgnr in sider:
            side.goto(f"{tjener}/selskap/{orgnr}/", wait_until="load")
            m = side.evaluate("""() => {
              const dl = document.querySelector('dl.nokkeltall');
              const del = dl && dl.querySelector('.nokkeltall-del');
              if (!del) return null;
              const rader = () => new Set([...dl.children].map(
                  e => Math.round(e.getBoundingClientRect().top))).size;
              const ledd = [...del.querySelectorAll('.nokkeltall-linje')].map(s => {
                const r = s.getBoundingClientRect();
                return {tekst: s.textContent, topp: Math.round(r.top),
                        linjer: Math.round(r.height / parseFloat(getComputedStyle(s).lineHeight))};
              });
              const med = rader();
              del.style.display = 'none';
              const uten = rader();
              del.style.display = '';
              return {med, uten, ledd};
            }""")
            if m is None:
                continue
            if m["med"] > m["uten"]:
                feil.append((orgnr, "delingen bryter raden", m["med"], m["uten"]))
            topper = [x["topp"] for x in m["ledd"]]
            if len(m["ledd"]) < 2 or topper != sorted(set(topper)):
                feil.append((orgnr, "ikke hver sin linje", m["ledd"]))
            for x in m["ledd"][:2]:
                if x["linjer"] != 1:
                    feil.append((orgnr, "leddet er brutt", x))
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert not feil, f"{len(feil)} funn @ {bredde}: {feil[:5]}"


# ---- avsnittsgrensa ---------------------------------------------------
#
# PORTEN TELLER TEGN, NETTLESEREN TELLER LINJER. `publiseringsvakt`
# feller en blokk over AVSNITTSGRENSE tegn fordi den ikke har en
# nettleser; regelen er «ingen avsnitt over tre linjer på 390 px». Denne
# prøven holder de to sammen: hver blokk porten slipper gjennom, skal
# være høyst tre linjer når den faktisk rendres.
#
# BARE BLOKKER I FULL BREDDE (minst 300 av 358 px). Grensa er kalibrert
# for dem; en verdi i en faktaliste med to spalter brekker etter 16 tegn,
# og er en verdi, ikke et avsnitt. Lukkede <details> åpnes først, så
# også teksten bak et klikk måles.

AVSNITT_JS = """
(grense) => {
  for (const d of document.querySelectorAll('details')) d.open = true;
  const tagger = 'p, li, figcaption, summary, caption, blockquote';
  const ut = [];
  for (const el of document.querySelectorAll(tagger)) {
    if (el.querySelector(tagger)) continue;          // bare de innerste
    if (el.closest('.siterbar, [data-felt], nav, [hidden], .visuelt-skjult')) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 300 || r.height === 0) continue;
    const tekst = el.innerText.replace(/\\s+/g, ' ').trim();
    if (!tekst || tekst.length > grense) continue;
    const cs = getComputedStyle(el);
    let lh = parseFloat(cs.lineHeight);
    if (isNaN(lh)) lh = parseFloat(cs.fontSize) * 1.2;
    const indre = r.height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    const linjer = Math.round(indre / lh);
    if (linjer > 3) ut.push(`${linjer} linjer, ${tekst.length} tegn: ${tekst.slice(0, 70)}`);
  }
  return ut;
}
"""

AVSNITTSIDER = SIDER + ("/lokalitet/10204/", "/lokalitet/10300/",
                        "/selskap/974526441/", "/endringer/2026-43/annet/")


@pytest.mark.parametrize("sti", AVSNITTSIDER)
def test_avsnittsgrensen_holder_mot_nettleseren(side, tjener, sti):
    import publiseringsvakt
    if not (Path(ROT) / sti.strip("/") / "index.html").exists() and sti != "/":
        pytest.skip(f"{sti} finnes ikke i dette bygget")
    side.goto(tjener + sti, wait_until="load")
    side.evaluate("document.fonts.ready")
    for_lange = side.evaluate(AVSNITT_JS, publiseringsvakt.AVSNITTSGRENSE)
    assert not for_lange, f"{sti}: " + "; ".join(for_lange[:5])


def test_forsidens_flater_staar_over_bretten(side, tjener):
    """16b, 2b: de tre flatene står rett under heroen, over bretten på
    1440x900, sammen med søket. Bunnen av den lengste flata er målt."""
    side.set_viewport_size({"width": 1440, "height": 900})
    side.goto(tjener + "/", wait_until="load")
    side.evaluate("document.fonts.ready")
    flater = side.evaluate("""() => [...document.querySelectorAll('.flate')]
        .map(e => e.getBoundingClientRect().bottom + scrollY)""")
    sok = side.locator("form.sok").first.bounding_box()
    assert len(flater) >= 2, "fant ikke flatene"
    assert max(flater) <= 900, flater
    assert sok["y"] + sok["height"] <= min(flater), (sok, flater)


# ---- bred skjerm: /kommune/, kommunesidene og /fasiten/ (16b, 4) -------

# DEN TOMME BREDDEN OVER BRETTEN. Høyre kant av det som faktisk står der
# (tekst, tabeller, bilder og knapper, ikke streker og flater), målt mot
# innholdsbredden i `main`. Til 23.11.2026 sto kommunesidene og /fasiten/ i
# én spalte på venstre halvdel. MÅLT mot portens bygg fra 15a (48e19ed):
# fire sider over grensa, /kommune/ 41 %, /kommune/5501/ 45 %,
# /fasiten/havbruksfondet-2026/ 44 % og /fasiten/ 52 % tomt.
TOM_BREDDE_JS = r"""() => {
  const main = document.querySelector('main');
  const cs = getComputedStyle(main);
  const r = main.getBoundingClientRect();
  const venstre = r.left + parseFloat(cs.paddingLeft);
  const hoyre = r.right - parseFloat(cs.paddingRight);
  let maks = venstre;
  const synlig = q => q.width > 0 && q.top < innerHeight && q.bottom > 0;
  const tre = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  while (tre.nextNode()) {
    const n = tre.currentNode;
    const el = n.parentElement;
    if (!n.textContent.trim() || !el
        || el.closest('[hidden], .visuelt-skjult, script, style')) continue;
    const omr = document.createRange();
    omr.selectNodeContents(n);
    for (const q of omr.getClientRects()) if (synlig(q)) maks = Math.max(maks, q.right);
  }
  for (const el of main.querySelectorAll('img, svg, table, input, button')) {
    const q = el.getBoundingClientRect();
    if (synlig(q)) maks = Math.max(maks, q.right);
  }
  return {bredde: Math.round(hoyre - venstre), tom: Math.round(Math.max(0, hoyre - maks))};
}"""


def test_ingen_tredel_tom_bredde_over_bretten_paa_1440(side, tjener):
    """16b, 4: /kommune/, hver kommuneside og hver side under /fasiten/
    bruker hele arket. Ingen av dem har mer enn en tredel tom bredde over
    bretten på 1440x900."""
    rot = Path(ROT)
    sider = (["/kommune/"]
             + [f"/kommune/{p.parent.name}/" for p in sorted(rot.glob("kommune/*/index.html"))]
             + ["/" + p.parent.relative_to(rot).as_posix() + "/"
                for p in sorted(rot.glob("fasiten/**/index.html"))])
    assert len(sider) > 10, "fant ikke kommunesidene og fasitsidene"
    side.set_viewport_size({"width": 1440, "height": 900})
    for_tomme = []
    try:
        for sti in sider:
            side.goto(tjener + sti, wait_until="load")
            m = side.evaluate(TOM_BREDDE_JS)
            if m["tom"] * 3 > m["bredde"]:
                for_tomme.append((sti, m["tom"], m["bredde"]))
    finally:
        side.set_viewport_size({"width": BREDDE, "height": 844})
    assert not for_tomme, f"{len(for_tomme)} sider: {for_tomme[:8]}"
