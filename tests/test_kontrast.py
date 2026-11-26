"""Kontrasten på de fargeparene som FAKTISK brukes. WCAG 2.2 AA.

En palett er en tredjeparts verdier satt sammen på vår måte, og begge
halvdeler kan endre seg: Digdir kan justere `neutral-text-subtle` i en
ny tagg, og vi kan bytte hvilken flate en dempet tekst står på. Ingen
av de to endringene ser ut som noe i en diff. Derfor måles forholdet
her framfor å antas.

Prøven KJØRER regnestykket framfor å sjekke tall noen har skrevet ned.
`kontrast()` er WCAG-formelen, verifisert mot to kjente fasiter i
`test_formelen_stemmer`; en prøve som sammenlignet med en tabell av
forhåndsregnede verdier ville bare målt at noen hadde kopiert riktig.

## Hva som måles, og hva som ikke kan måles her

Fargene leses ut av `maler/stil.css` — kilden, ikke en kopi. (Fram til
22.09.2026 leste den også `maler/tokens.css`; den fila finnes ikke
lenger, se stilarkets egen innledning.) Parene under er skrevet ned, og
det er grensa: prøven vet
hvilke par som finnes fordi et menneske har fortalt den det, ikke fordi
den har rendret siden. Settes en dempet tekst på en ny flate uten at
lista utvides, er prøven grønn og blind der.

Det er samme slaget grense som markupkontrakten har (den ser `{{ }}` i
malen, ikke verdier i utputtet), og den er skrevet ned av samme grunn.
`test_hvert_navn_i_lista_finnes_i_css` fanger den motsatte driften: et
par som viser til en variabel som er slettet.

## Terskler

    4.5:1   vanlig tekst              WCAG 1.4.3 AA
    3:1     stor tekst (>=24px)       WCAG 1.4.3 AA
    3:1     grafikk og kanter         WCAG 1.4.11 AA
"""

import re
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parent.parent
STIL = ROT / "maler" / "stil.css"

AA_TEKST = 4.5
AA_STOR = 3.0
AA_GRAFIKK = 3.0


# ---- formelen ---------------------------------------------------------

def _kanal(c: int) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(hex_: str) -> tuple[int, int, int]:
    h = hex_.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminans(hex_: str) -> float:
    r, g, b = (_kanal(c) for c in rgb(hex_))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast(a: str, b: str) -> float:
    la, lb = luminans(a), luminans(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def over(forgrunn: str, bakgrunn: str, alfa: float) -> str:
    """Forgrunnen lagt over bakgrunnen med gjennomsiktighet.

    Kartpunktene har `fill-opacity: 0.6`. Kontrasten gjelder det ØYET
    ser, altså blandingen — måles fyllfargen alene, måler vi en farge
    som ikke står noe sted på siden."""
    f, b = rgb(forgrunn), rgb(bakgrunn)
    return "#" + "".join(f"{round(alfa * f[i] + (1 - alfa) * b[i]):02x}"
                         for i in range(3))


# ---- fargene, lest ut av CSS-en ---------------------------------------

def test_det_finnes_bare_en_palett():
    """Bare lys modus, fra 08.10.2026 — docs/design/BRIEF.md.

    En `prefers-color-scheme: dark`-blokk ville vært en palett denne
    prøven ikke måler, og mørk modus var nettopp der feilene sto uten at
    noen så dem (h1 på 1,34:1, båndet på 1,04:1)."""
    css = STIL.read_text(encoding="utf-8")
    assert "prefers-color-scheme" not in css
    assert re.search(r"color-scheme:\s*light;", css)
    base = (ROT / "maler" / "base.html.j2").read_text(encoding="utf-8")
    assert '<meta name="color-scheme" content="light">' in base


def _deklarasjoner(tekst: str) -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", tekst))


def palett() -> dict[str, str]:
    """Hvert variabelnavn løst helt ned til en hex-verdi.

    Følger `var()`-kjeden: `--farge-tekst` peker på `--ink`, som peker
    på en hex. Løses den ikke opp, måler prøven på strengen «var(--…)»
    og er grønn uansett."""
    ut: dict[str, str] = {}
    ut.update(_deklarasjoner(STIL.read_text(encoding="utf-8")))

    def los(navn: str, dybde: int = 0) -> str:
        verdi = ut[navn].strip()
        m = re.fullmatch(r"var\((--[a-z0-9-]+)\)", verdi)
        if m:
            assert dybde < 10, f"var()-løkke på {navn}"
            return los(m.group(1), dybde + 1)
        return verdi

    return {navn: los(navn) for navn in ut
            if re.fullmatch(r"(var\(--[a-z0-9-]+\)|#[0-9a-f]{6})",
                            ut[navn].strip())}


# ---- parene som faktisk brukes ----------------------------------------
#
# (forgrunn, bakgrunn, terskel, hvor det står). Alfa der forgrunnen er
# gjennomsiktig.

PAR = [
    # ---- PAPIR ----
    # Det er ikke lenger et hvitt ark under innholdet (se stilarkets
    # avsnitt 2). Innholdet står på papiret, og den innfelte flata
    # `--papir2` er siteringsboksen, arkivlinja og skjemafeltene.
    ("--farge-tekst", "--papir", AA_TEKST, "brødtekst på papir", 1.0),
    ("--farge-tekst", "--papir2", AA_TEKST, "brødtekst i innfelt boks", 1.0),

    # Dempet tekst er de mest utsatte parene på hele siden, og den er
    # en HEKSVERDI og ikke en alfa nettopp derfor — se AVVIK 1.
    ("--farge-tekst-svak", "--papir", AA_TEKST, "dempet på papir", 1.0),
    ("--farge-tekst-svak", "--papir2", AA_TEKST, "dempet i innfelt boks", 1.0),

    # Lenker, i alle tre tilstandene og på begge papirflater.
    ("--farge-lenke", "--papir", AA_TEKST, "lenke på papir", 1.0),
    ("--farge-lenke", "--papir2", AA_TEKST, "lenke i innfelt boks", 1.0),
    # «besøkt lenke» STO HER med `--farge-lenke-besokt`. Tokenet er
    # borte fra 27.09.2026 — en besøkt lenke har samme farge som en
    # ubesøkt, og paret over dekker den.
    ("--farge-lenke-aktiv", "--papir", AA_TEKST, "lenke under peker", 1.0),

    # Grafikk og kanter: 3:1. Ringen rundt trafikklysruta står på to
    # flater, og det er den som bærer at en GUL rute er synlig — gul
    # kan ikke nå 3:1 mot L*88-papir og slutte å være gul (AVVIK 3).
    ("--farge-kant", "--papir", AA_GRAFIKK, "ring rundt fargerute", 1.0),
    ("--farge-kant", "--papir2", AA_GRAFIKK, "ring, innfelt boks", 1.0),
    ("--farge-kant-sterk", "--papir", AA_GRAFIKK, "streken under tabellhodet", 1.0),
    ("--farge-fokus", "--papir", AA_GRAFIKK, "fokusmarkør", 1.0),

    # Kartet og grafene, med fyllet de faktisk har.
    ("--farge-kart-punkt", "--papir", AA_GRAFIKK, "kartpunkt (60 % fyll)", 0.6),
    ("--kart-gitter", "--papir", AA_GRAFIKK, "gradnettets linjer", 1.0),
    ("--kart-kyst", "--kart-land", AA_GRAFIKK, "kystlinja mot landflata", 1.0),
    ("--farge-tekst-svak", "--papir", AA_TEKST, "gradnettets etiketter", 1.0),
    ("--graf-linje", "--papir", AA_GRAFIKK, "lusekurven", 1.0),
    ("--graf-linje", "--graf-brakk", AA_GRAFIKK, "kurven over et brakkbånd", 1.0),
    ("--hav5", "--papir", AA_GRAFIKK, "søyler i lus- og biomassegrafen", 1.0),
    # Ukestripa på lokalitetssiden fyller ruta med søylefargen og setter
    # tekst oppå. `--hav5` er MØRK i lys modus og LYS i mørk, så teksten
    # må snu med den — samme felle som knappeteksten gikk i.
    ("--soyle-tekst", "--hav5", AA_TEKST, "tekst i en fylt ukerute", 1.0),

    # SYKLUSSTRIPA (16c). Hvert tegn bærer en tilstand og skal synes mot
    # arket, 3:1 (WCAG 1.4.11). Formen skiller dem fra hverandre, ikke
    # fargen: flate, ring, skravur, strek og prikker. Ringen rundt
    # «brakklagt» er brakkgrått, `--ink-dempet` (tillegg 5).
    ("--hav5", "--papir", AA_GRAFIKK, "stripa: i drift", 1.0),
    ("--ink-dempet", "--papir", AA_GRAFIKK, "stripa: ringen rundt brakklagt", 1.0),
    ("--ink-dempet", "--papir", AA_GRAFIKK, "stripa: behandling", 1.0),
    ("--rust", "--papir", AA_GRAFIKK, "stripa: lus over grensa", 1.0),
    ("--ink", "--papir", AA_GRAFIKK, "stripa: skravuren (55 % blekk)", 0.55),
    ("--ink-ring", "--papir", AA_GRAFIKK, "stripa: linja under behandling", 1.0),
    ("--hav9", "--papir", AA_GRAFIKK, "stripa: sykdom (tegnet, ikke vist)", 1.0),
    ("--ink-dempet", "--papir", AA_TEKST, "stripa: årstallene", 1.0),

    # ---- MØRK FLATE ----
    # Heroen, headeren på undersidene, kystseksjonen og bunnteksten.
    # `--hav-tittel` og ikke `--farge-tekst`: på hav er blekk 1,2:1.
    ("--hav-tittel", "--hav9", AA_STOR, "H1 og nøkkeltall på mørk flate", 1.0),
    ("--hav-tegn", "--hav9", AA_TEKST, "brødtekst på mørk flate", 1.0),
    ("--hav-sekundaer", "--hav9", AA_TEKST, "sekundærtekst på mørk flate", 1.0),
    ("--hav3", "--hav9", AA_TEKST, "brødsmule og etikett på mørk flate", 1.0),
    ("--rust-lys", "--hav9", AA_TEKST, "lenke og etikett på mørk flate", 1.0),
    ("--rust-lys", "--hav9", AA_GRAFIKK, "ordmerkets linjal på mørk flate", 1.0),

    # Knappen. Teksten i den er `--knapp-tekst` og ikke `--papir`:
    # knappen er mørk i BEGGE moduser, papiret er det ikke.
    ("--knapp-tekst", "--knapp-flate", AA_TEKST, "tekst i primærknapp", 1.0),
    ("--knapp-tekst", "--knapp-flate-pa", AA_TEKST, "tekst i knapp under peker", 1.0),
]

# BÅNDET MOT SIDEN RUNDT. Ikke et WCAG-krav — en flate som er utydelig
# er ikke utilgjengelig — men den bærer hele identiteten, og i mørk
# modus var den 1,04:1 og dermed ikke en flate i det hele tatt. Tallet
# står her framfor i en kommentar, fordi et tall ingen måler er et tall
# som driver.
BAND_MOT_SIDE = 1.25

# Trafikklysrutene måles for seg. De har INGEN terskel som tekst, fordi
# de ikke er tekst: ordet «gul» står i cellen i vanlig tekstfarge, og
# ruta er en `::before` som bare finnes i CSS-en. Tallene står her fordi
# et tall man ikke ser normalverdien til er et tall ingen kan vurdere —
# ikke fordi en av dem skal passere 4,5.
RUTER = ["--lys-rod", "--lys-gul", "--lys-gronn"]

# Digdirs egne status-farger. IKKE variabler noe sted, og fra
# 22.09.2026 ikke i noen fil i repoet heller — `tokens.css` er borte.
# De står som literaler HER, som målestokken trafikklyset måles mot:
# hvor langt en datafarge ligger fra en varselfarge.
DS_STATUS = {"--lys-rod": "#c01b1b", "--lys-gul": "#ea9b1b",
            "--lys-gronn": "#068718"}


# ---- prøvene ----------------------------------------------------------

def test_formelen_stemmer():
    """Kontrollen av kontrollen. Feiler denne, er hvert tall under feil
    på samme måte, og alle prøvene er grønne likevel."""
    assert round(kontrast("#000000", "#ffffff"), 2) == 21.0
    assert round(kontrast("#777777", "#ffffff"), 2) == 4.48
    assert round(kontrast("#ffffff", "#ffffff"), 2) == 1.0


def test_blandingen_stemmer():
    assert over("#000000", "#ffffff", 0.5) == "#808080"
    assert over("#000000", "#ffffff", 1.0) == "#000000"
    assert over("#123456", "#ffffff", 0.0) == "#ffffff"


def test_hvert_navn_i_lista_finnes_i_css():
    """Driftvakten. Et par som viser til en variabel som er slettet,
    skal felle — ikke hoppes stille over."""
    p = palett()
    for navn in {n for par in PAR for n in par[:2]} | set(RUTER):
        assert navn in p, f"{navn} finnes ikke i CSS-en lenger"


def test_aa_paa_hvert_par():
    p = palett()
    feil = []
    for fg, bg, krav, hvor, alfa in PAR:
        farge = over(p[fg], p[bg], alfa) if alfa < 1 else p[fg]
        k = kontrast(farge, p[bg])
        if k < krav:
            feil.append(f"{hvor}: {p[fg]} på {p[bg]} = {k:.2f}:1, krever {krav}")
    assert not feil, "\n".join(feil)


# Tegnene i syklusstripa: klassen i stilarket, egenskapen som bærer
# fargen, og tokenet `PAR` over måler. Holdt sammen her, så paret ikke
# måler en farge stripa har sluttet å bruke.
STRIPETEGN = {
    ".ss-drift": ("fill", "--hav5"),
    ".ss-brakk": ("stroke", "--ink-dempet"),
    ".ss-behandling": ("fill", "--ink-dempet"),
    ".ss-over": ("fill", "--rust"),
    ".ss-skr": ("fill", "--ink"),
    ".ss-linje": ("stroke", "--ink-ring"),
    ".ss-sykdom": ("fill", "--hav9"),
}


def test_stripas_tegn_bruker_fargene_som_er_maalt():
    """Hvert tegn i syklusstripa henter fargen fra tokenet kontrastparet
    måler, og skravuren har 55 % dekning, som paret regner med. Brakkgrått
    er `--ink-dempet`, #566266 (16c, tillegg 5)."""
    css = STIL.read_text(encoding="utf-8")
    maalt = {fg for fg, _bg, _krav, hvor, _a in PAR if hvor.startswith("stripa:")}
    for klasse, (egenskap, token) in STRIPETEGN.items():
        regel = re.search(rf"{re.escape(klasse)}\s*\{{([^}}]*)\}}", css)
        assert regel, f"{klasse} finnes ikke i stilarket"
        assert re.search(rf"\b{egenskap}:\s*var\({token}\)", regel.group(1)), (
            klasse, regel.group(1))
        assert token in maalt, f"{token} ({klasse}) står ikke blant parene"
    assert re.search(r"\.ss-skr\s*\{[^}]*fill-opacity:\s*0\.55", css)
    assert re.search(r"\.ss-brakk\s*\{[^}]*fill:\s*none", css), "ringen er ikke en flate"
    assert palett()["--ink-dempet"] == "#566266"


def test_baandet_er_en_flate():
    """Hero-båndet er den eneste mettede flaten på nettstedet, og en
    flate ingen ser er ingen flate. Havet er mørkere enn papiret, og
    forholdet måles. (Mørk modus, der retningen måtte snus, er fjernet
    08.10.2026.)"""
    p = palett()
    k = kontrast(p["--hav9"], p["--papir"])
    assert k >= BAND_MOT_SIDE, (
        f"båndet {p['--hav9']} mot siden {p['--papir']} = {k:.2f}:1")


def test_rutene_skilles_fra_hverandre_i_lyshet():
    """Rød og grønn er den klassiske forvekslingen. Ordet står i cellen
    og bærer betydningen uansett — men to ruter som er like LYSE er to
    ruter ingen kan skille i gråtone heller. Luminansen skal skille."""
    p = palett()
    lys = sorted(luminans(p[r]) for r in RUTER)
    for a, b in zip(lys, lys[1:]):
        forhold = (b + 0.05) / (a + 0.05)
        assert forhold >= 1.5, f"to ruter ligger {forhold:.2f}:1 fra hverandre"


def test_rapport(capsys):
    """Ikke en terskel — en måling som skrives hver kjøring.

        pytest tests/test_kontrast.py -k rapport -s
    """
    linjer = []
    for p in (palett(),):
        linjer.append("\n=== PALETTEN ===")
        linjer.append(f"{'par':34} {'forgrunn':9} {'bakgrunn':9} {'målt':>7}  krav")
        for fg, bg, krav, hvor, alfa in PAR:
            farge = over(p[fg], p[bg], alfa) if alfa < 1 else p[fg]
            k = kontrast(farge, p[bg])
            merke = "ok " if k >= krav else "FEIL"
            linjer.append(f"{hvor:34} {farge:9} {p[bg]:9} {k:6.2f}:1  "
                          f"{krav} {merke}")
        linjer.append(f"\n{'trafikklysrute':34} {'verdi':9} {'mot ark':>9} "
                      f"{'L':>7}  avstand til Digdirs status")
        for r in RUTER:
            linjer.append(
                f"{r:34} {p[r]:9} {kontrast(p[r], p['--farge-ark']):6.2f}:1 "
                f"{luminans(p[r]):7.3f}  "
                f"{kontrast(p[r], DS_STATUS[r]):.2f}:1 mot "
                f"{DS_STATUS[r]}")
    print("\n".join(linjer))
    assert capsys.readouterr().out


# ==================================== heroen over et fotografi
#
# Flata under teksten i heroen er et FOTO, ikke en farge, og et foto kan
# ikke leses av `palett()`. Toningen i `.hero-slor` er derfor ikke
# stemning — den er det eneste som gjør teksten lesbar.
#
# GULVET REGNES MOT HVITT, ikke mot fila som ligger der nå. Bildet kan
# byttes — det er byttet to ganger på fem dager — og en prøve som var
# kalibrert mot akkurat disse pikslene ville vært grønn og blind dagen
# etter. Hvitt er det verst tenkelige bildet, og en toning som holder
# mot hvitt holder mot alt.
#
# DEN EKTE MÅLINGEN skjer på rendret side i
# `tests/test_smalskjerm.py::test_heroteksten_har_nok_kontrast`, mot
# bildets egne piksler under hver tekstblokk, i begge bredder og begge
# moduser. Denne er gulvet i stilarket; den er billig og kjører hver
# gang.

HERO_TONING = re.compile(r"\.hero-slor\s*\{([^}]*)\}", re.S)
MENY_TONING = re.compile(r"\.hero-menyflate\s*\{([^}]*)\}", re.S)
RGBA = re.compile(r"rgba\(\s*6,\s*22,\s*29,\s*([\d.]+)\s*\)")


def test_toningens_tetteste_stopp_holder_45_mot_hvitt():
    """Gulvet i stilarket, og GRENSA DEN HAR STÅR HER.

    Toningen er en gradient, og hvilken alfa som gjelder for en
    tekstblokk avhenger av hvor på heroen blokken lander. Det vet bare
    en rendret side — `test_smalskjerm.test_heroteksten_har_nok_kontrast`
    måler hver blokk mot bildets egne piksler, i to bredder og to
    moduser, og det er DEN prøven som holder heroen lesbar.

    Denne prøven er billig og kjører uten nettleser, og den vokter det
    to tingene som kan avgjøres av stilarket alene:

    1. **Det tetteste stoppet holder 4,5:1 mot hvitt.** Det er stoppet
       nederst, der bildeteksten står — den minste skriften på flata.
       Hvitt er det verst tenkelige bildet, så en toning som holder der,
       holder for et hvilket som helst fotografi. Bildet er byttet to
       ganger på fem dager; en prøve kalibrert mot akkurat disse
       pikslene ville vært grønn og blind dagen etter.

    2. **Det finnes et stopp under 0,35.** Uten et vindu ligger toningen
       over hele flata, og da er fotografiet en grå plate — 331 kB vi
       ikke har noen grunn til å sende. Mellom menyen og mottoet står
       det ingen tekst, og der skal bildet stå åpent.
    """
    css = STIL.read_text(encoding="utf-8")
    blokk = HERO_TONING.search(css)
    assert blokk, "fant ikke `.hero-slor` — toningen er heroens lesbarhet"

    alfaer = [float(a) for a in RGBA.findall(blokk.group(1))]
    assert len(alfaer) >= 3, "en toning med under tre stopp er en flate"

    tettest = over("#06161d", "#ffffff", max(alfaer))
    k = kontrast(farge(css, "--hav-sekundaer"), tettest)
    assert k >= 4.5, (
        f"tetteste stopp {max(alfaer)} gir {k:.2f}:1 mot hvitt — "
        f"bildeteksten står der")

    assert min(alfaer) < 0.35, (
        f"tynneste stopp er {min(alfaer)}: toningen dekker hele "
        f"fotografiet, og da er det ingen grunn til å sende det")


def test_menyflata_holder_45_mot_hvitt():
    """Menyen har sin EGEN flate, og den må stå for seg.

    Toningen i `.hero-slor` måles i prosent av heroen. Menyen er 67 px
    høy på 1440 og 124 på 390, der den brytes i to linjer — en
    prosentandel som dekket begge, ville dekket en tredjedel av bildet
    på den brede skjermen.

    MÅLT 27.09.2026 med menyen dekket herfra: **1,60:1 på den andre
    menylinja på 390.** Den lå under 14 %-stoppet, i vinduet, og
    prøven fanget det bare fordi den fra samme dag måler UNIONEN av
    alle lenkene og ikke den første.
    """
    css = STIL.read_text(encoding="utf-8")
    blokk = MENY_TONING.search(css)
    assert blokk, "fant ikke `.hero-menyflate` — menyen står da på bildet"
    alfaer = [float(a) for a in RGBA.findall(blokk.group(1))]
    assert alfaer, "ingen rgba-stopp i menyflata"
    # UTFASINGEN NEDERST TELLER IKKE. Den ligger under menyen, ikke bak
    # den; det er stoppene over utfasingen som bærer lenkene.
    baerende = [a for a in alfaer if a > 0]
    assert baerende, "bare utfasing: menyen har ingen flate"
    for alfa in baerende:
        flate = over("#06161d", "#ffffff", alfa)
        k = kontrast(farge(css, "--hav-sekundaer"), flate)
        assert k >= 4.5, f"alfa {alfa} gir {k:.2f}:1 mot hvitt"


def test_heroteksten_bruker_tokener_som_er_lyse():
    """Heroen er mørk uansett modus, og tokenene må si det.

    FEILEN SOM BLE FUNNET 27.09.2026: heroteksten sto i `var(--papir)`,
    altså PAPIRFARGEN, som i mørk modus snur fra #e7dbd0 til #121a1d.
    Målt på bygget side ga det **1,34:1** for h1 i mørk modus, i alle
    tre breddene — mot 13,54:1 i lys. Feilen var eldre enn fotografiet;
    den fantes også over kartet, og over det forrige fotografiet.

    Flata under teksten her BLIR ALDRI PAPIR: den er et bilde med en
    literal `rgba(6, 22, 29, a)` over, og den literalen snur ikke med
    modus. Teksten må derfor bruke tokenene som betyr «tekst på mørk
    flate» — `--hav-tittel`, `--hav-tegn`, `--hav-sekundaer` — som er
    lyse i begge.

    Prøven leser BEGGE verdiene av hvert token og krever at begge
    holder mot toningens mørkeste punkt. `--papir` ville falt på den
    andre.
    """
    css = STIL.read_text(encoding="utf-8")
    # Toningens tetteste stopp: den mørkeste flata teksten står på.
    flate = over("#06161d", "#ffffff", max(
        float(a) for a in RGBA.findall(HERO_TONING.search(css).group(1))))
    for token, terskel, hva in (("--hav-tittel", 4.5, "h1 og lenkehover"),
                                ("--hav-tegn", 4.5, "bildetekstens lenke"),
                                ("--hav-sekundaer", 4.5,
                                 "taglinen og bildeteksten")):
        m = re.search(rf"{token}:\s*(#[0-9a-fA-F]{{3,8}})", css)
        assert m, f"{token} mangler"
        k = kontrast(m.group(1), flate)
        assert k >= terskel, (
            f"{hva} ({token}): {k:.2f}:1 mot heroflata")


def farge(css: str, token: str) -> str:
    """Tokenets verdi i LYS modus — den første forekomsten."""
    import re
    m = re.search(rf"{token}:\s*(#[0-9a-fA-F]{{3,8}})", css)
    assert m, f"fant ikke {token}"
    return m.group(1)


def test_soekefeltet_har_egen_ugjennomsiktig_bunn():
    """Feltet er ikke tekst på et foto — det er en lys boks med mørk
    tekst. Ble bunnen gjennomsiktig, ville bildet skint gjennom, og da
    er det toningen som måtte båret den også."""
    css = STIL.read_text(encoding="utf-8")
    blokk = re.search(r"\n\.sok \{([^}]*)\}", css).group(1)
    assert "background: var(--papir)" in blokk
    assert "rgba" not in blokk, "en gjennomsiktig bunn slipper bildet gjennom"
