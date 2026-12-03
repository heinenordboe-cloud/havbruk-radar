#!/usr/bin/env python3
"""Røyktest av kystloggen.no etter en publisering. Bare lesing.

    python royktest.py --mappe NETTSTED --kvittering K [--base URL] [--www URL]
    python royktest.py --mappe NETTSTED --uke 2026-41
    python royktest.py --utrulling https://<id>.kystloggen.pages.dev [--uke U]

Kjøres til slutt i `publiser.yml`, og i `publiser.py` steg 7 etter en
produksjonspublisering. Lokalt finnes ingen kvitteringsfil; da oppgis
uka direkte, og det er det eneste røyktesten leser av kvitteringen. Fem sider hentes fra den levende
adressen og sammenlignes med byggemappa som nettopp ble lagt ut:

    forsiden                  /
    nyeste uke                /endringer/<uke>/
    to lokaliteter            /lokalitet/<nr>/, den første og den siste
                              med kart
    ett produksjonsområde     /produksjonsomrade/<nr>/, det første med kart

For hver: status 200, `Content-Security-Policy` LIK den `_headers` i
bygget oppgir, `© Kartverket` der siden har kart, og kontaktadressen fra
bygget som klartekst i en `mailto:`-lenke. Forsiden skal lenke
til nyeste uke, og ukesiden skal ha tittelen bygget ga den — det er det
som sier at det er DETTE bygget som svarer, og ikke det forrige.

## Hvorfor forventningen leses av bygget

Ikke av en liste i denne fila. Hvilke lokaliteter som har kart, hva uka
heter og hvilken CSP som gjelder, er alle ting bygget avgjør. En prøve
med egne kopier av dem ville målt om nettstedet er slik det VAR da
prøven ble skrevet.

## Sider som er tatt ned svarer 404

Hver sti i `NEDTATT` hentes fra den levende adressen og skal svare
404. Porten (`publiseringsvakt.nedtattfunn()`) sier at siden ikke er i
BYGGET; dette sier at den ikke er på NETTSTEDET — to ulike påstander,
og bare den andre er den leseren møter. En utrulling hos Cloudflare
Pages er hele bygget og ingenting annet, så de to skal falle sammen.
Prøven er der for dagen de ikke gjør det: en publisering fra kode som
er eldre enn nedtakingen (10.10.2026, kl. 19:07 UTC: kode 0cd058f, ni
minutter før 180386b), en mellomlagring, eller et Pages-oppsett uten
`404.html`, der en ukjent sti svarer 200 med forsiden.

Statusen må være NØYAKTIG 404. En 200 er siden eller en reserve, og
begge er feil; en 5xx sier ingenting om hva som ligger der.

## www videresender til samme sti

Fra 07.10.2026 svarer `www.kystloggen.no` med 301 til `kystloggen.no`
og samme sti (en Redirect Rule hos Cloudflare). Før det svarte begge
vertene 200 med samme side, og bare `<link rel="canonical">` sa hvilken
som var den riktige. Røyktesten henter forsiden og den første
lokaliteten fra `www`-verten UTEN å følge videresendingen, og krever
status 301 og `Location` lik adressen på apex. Ikke 302 eller 308: en
midlertidig videresending sier noe annet til den som lenker.

Den måler bare `https://`. Over `http://www` er det to hopp — først til
`https://www`, så til apex (MÅLT 07.10.2026) — og det første eies av
Cloudflares «Always Use HTTPS», ikke av regelen.

## Hva den IKKE sammenligner: bytene

MÅLT 07.10.2026: Cloudflare skriver om HTML-en på veien ut.
E-postlenken i bunnteksten blir til `/cdn-cgi/l/email-protection#…`, og
et skript fra `/cdn-cgi/scripts/` legges til (Scrape Shield, «Email
Address Obfuscation»). Den levende forsiden er derfor ikke byte-lik den
som ble lastet opp, og en sha256-sammenligning ville feilet hver gang.

## Adressen skal stå i klartekst

Fra 07.10.2026 er omskrivingen over en FEIL, ikke en egenskap. Heine
slår av Email Address Obfuscation for kystloggen.no, og røyktesten
krever at adressen bygget skrev står som `mailto:<adresse>` i HTML-en
som svarer, og at `/cdn-cgi/l/email-protection` ikke gjør det. Uten
JavaScript viser den omskrevne lenken «[email protected]», og skriptet
som dekoder den er kode porten aldri har sett.

Bytene sammenlignes fortsatt ikke. At obfuskeringen er av, betyr ikke
at Cloudflare ikke endrer noe annet — det er ikke målt.

## Ingen skript fra andre domener

Fra 12.10.2026. Samme dag la Cloudflare inn Web Analytics-skriptet
(`static.cloudflareinsights.com/beacon.min.js`) i sidene på veien ut.
CSP-en blokkerte det, og Heine har slått det av, men en innstilling i et
dashbord kan slås på igjen uten at noe i repoet endrer seg. Hver side
røyktesten henter, skal derfor bare ha `<script src>` uten vert eller med
samme vert som `--base`. Et skript fra et annet domene er rødt selv om
CSP-en stopper det: det betyr at noen andre enn bygget skriver i sidene,
og CSP-en er det eneste som står mellom det og leseren.

Skript fra `/cdn-cgi/` på samme vert er Cloudflares egne og fanges ikke
her; e-postobfuskeringen over er den vi har sett.

## Etter en tilbakerulling: utrullingen er fasiten

Fra 20.10.2026 ruller `publiser.yml` tilbake via Cloudflare Pages, og da
finnes ingen byggemappe — GitHub-bygget er som regel utløpt, og det er
grunnen til at tilbakerullingen går via Cloudflare. `--utrulling` leser
forventningen av utrullingens EGEN adresse (`<id>.kystloggen.pages.dev`),
som svarer med akkurat de filene og hodene den ble lastet opp med (MÅLT
20.10.2026 for tre av dem, også den eldste fra 24.09):

    CSP                hodet utrullingen selv svarer med på /
    kontaktadressen    mailto: på utrullingens forside
    uka                `--uke`, ellers første /endringer/<uke>/ forsiden
                       lenker til
    sidene             forsiden og ukesiden med titlene utrullingen har,
                       og de første/siste lokalitetene og det første
                       produksjonsområdet MED kart, i sitemap.xml-rekkefølge

Så hentes de samme sidene fra kystloggen.no og holdes mot det, som før.
At Cloudflare sier at utrullingen er ute (`canonical_deployment`), spør
`publiser_ci.py i-produksjon --krev` om i samme steg; dette svarer på om
det er DEN som svarer.

## De forseglede filene lastes ned urørt

Fra 16.11.2026. Under /fasiten/ ligger anslagene som kopier av filene som
ble forseglet, med OpenTimestamps-stempelet ved siden av, og siden lover
at summen av fila leseren laster ned, er den som ble forseglet. Porten
(`publiseringsvakt.forseglingsfunn()`) holder BYGGET mot seglet. Dette
holder NETTSTEDET mot bygget: hver fil og hvert stempel hentes som byte,
og sha256 av svaret skal være sha256 av fila i byggemappa.

Her sammenlignes bytene, til forskjell fra sidene over. En HTML-side
skriver Cloudflare om på veien ut; en fil som ikke lenger er byte-lik, er
et stempel som ikke lenger verifiserer.

`Content-Type` MÅLES, og feller ikke. Typen hver fil svarte med, står i
loggen og i tabellen. Stemplene har en regel i `_headers`: `.ots` er også
OpenDocuments regnearkmal, og hva verten ville gjettet, er ikke målt.
Svarer nettstedet med noe annet enn regelen, er det en advarsel
(`::warning::`), ikke rødt. En rød røyktest ruller en automatisk
publisering tilbake, og en fil som er urørt og lar seg laste ned, er ikke
grunn til det. Fila har en regel fra 03.12.2026 (R1c): `text/plain;
charset=utf-8`, så «Les anslaget» åpnes i nettleseren. Uten regel svarte
Cloudflare `text/markdown; charset=utf-8` (MÅLT 16.11.2026), og fila ble
lastet ned. Forventningen leses av byggets `_headers` (`innholdstype()`),
så den følger regelen.

Etter en tilbakerulling finnes ingen byggemappe. Da leses filene av
utrullingens egen adresse, som resten: sidene under /fasiten/ står i
utrullingens sitemap.xml, og filene er de sidene lenker til. En
utrulling fra før 16.11.2026 har ingen, og da prøves ingenting.

## Nye forsøk

En utrulling hos Cloudflare Pages er atomisk, men det tar noen sekunder
før produksjonsadressen peker på den. Feiler noe, prøves hele runden på
nytt etter en pause, inntil `--forsok` ganger. Bare det siste forsøket
teller.
"""
from __future__ import annotations

import argparse
import hashlib
import html.parser
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROT = Path(__file__).resolve().parent

BASE = "https://kystloggen.no"
WWW = "https://www.kystloggen.no"

# Setningen bunnteksten skriver der siden har kart. Samme verdi som
# `nettsted.KARTVERKET`, prøvd i tests/test_royktest.py — her som kopi
# fordi denne fila ikke skal trenge polars for å hente fem sider.
KARTVERKET = "© Kartverket"

# Det Cloudflare skriver e-postlenker om til. Står den i en side, er
# adressen ikke lenger lesbar uten skriptet som dekoder den.
OBFUSKERT = "/cdn-cgi/l/email-protection"

# SIDENE SOM ER TATT NED. Samme verdi som `publiseringsvakt.NEDTATT`,
# prøvd i tests/test_royktest.py — her som kopi av samme grunn som
# KARTVERKET: vakten trenger polars, og publiser.yml installerer det ikke.
NEDTATT = ("analyse/unntaksvekst",)

UA = "kystloggen-royktest (+https://github.com/heinenordboe-cloud/havbruk-radar)"


@dataclass(frozen=True)
class Side:
    sti: str              # f.eks. "/lokalitet/10029/"
    kart: bool            # skal ha kartattribusjon
    tittel: str = ""      # <title> slik bygget skrev den; tom = sjekkes ikke
    lenke: str = ""       # en href forsiden skal ha; tom = sjekkes ikke


def _tittel(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    return m.group(1).strip() if m else ""


def _har_kart(fil: Path) -> bool:
    return KARTVERKET in fil.read_text(encoding="utf-8", errors="replace")


def csp(mappe: Path) -> str:
    """CSP-en `_headers` gir alle sider (`/*`)."""
    blokk = ""
    for linje in (mappe / "_headers").read_text(encoding="utf-8").splitlines():
        if linje and not linje[0].isspace():
            blokk = linje.strip()
        elif blokk == "/*" and linje.strip().lower().startswith(
                "content-security-policy:"):
            return linje.split(":", 1)[1].strip()
    return ""


def kontakt(mappe: Path) -> str:
    """Adressen bygget skrev i bunnteksten på forsiden. Tom når ingen."""
    m = re.search(r'href="mailto:([^"]+)"',
                  (mappe / "index.html").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def utvalg(mappe: Path, uke: str) -> list[Side]:
    """De fem sidene, med det bygget sier at de skal inneholde.

    `ValueError` når bygget ikke har dem — da er det utvalget som ikke
    kan settes sammen, og det skal ikke se ut som en feil på nettstedet.
    """
    def nummerert(katalog: str) -> list[Path]:
        filer = [p / "index.html" for p in (mappe / katalog).iterdir()
                 if p.name.isdigit() and (p / "index.html").exists()]
        return sorted(filer, key=lambda p: int(p.parent.name))

    uke_fil = mappe / "endringer" / uke / "index.html"
    if not uke or not uke_fil.exists():
        raise ValueError(f"bygget har ingen side for uke «{uke}»")
    lok = [p for p in nummerert("lokalitet") if _har_kart(p)]
    po = [p for p in nummerert("produksjonsomrade") if _har_kart(p)]
    if len(lok) < 2 or not po:
        raise ValueError(f"bygget har {len(lok)} lokaliteter og {len(po)} "
                         f"produksjonsområder med kart; trenger 2 og 1")
    return [
        Side("/", kart=True, lenke=f"/endringer/{uke}/"),
        Side(f"/endringer/{uke}/", kart=False,
             tittel=_tittel(uke_fil.read_text(encoding="utf-8"))),
        Side(f"/lokalitet/{lok[0].parent.name}/", kart=True),
        Side(f"/lokalitet/{lok[-1].parent.name}/", kart=True),
        Side(f"/produksjonsomrade/{po[0].parent.name}/", kart=True),
    ]


# Hvor mange sider fra hver ende av sitemap.xml som prøves før utvalget gir
# opp å finne en med kart. MÅLT 20.10.2026: den første lokaliteten i
# sitemapen har kart; taket er for den dagen det endrer seg.
MAKS_KANDIDATER = 25


def forventning_fra_utrulling(url: str, uke: str = "", henter=None
                              ) -> tuple[str, str, str, list[Side]]:
    """(csp, adresse, uke, sider) lest av utrullingens egen adresse.

    `ValueError` når utrullingen ikke gir det som trengs — da er det
    utvalget som ikke kan settes sammen, ikke nettstedet som svarer feil.
    """
    henter = henter or hent
    rot = url.rstrip("/")
    status, hoder, forside, _ = henter(rot + "/")
    if status != 200:
        raise ValueError(f"utrullingen svarer {status} på {rot}/")
    forventet_csp = hoder.get("content-security-policy", "")
    m = re.search(r'href="mailto:([^"]+)"', forside)
    adresse = m.group(1) if m else ""
    if not uke:
        m = re.search(r'href="/endringer/(\d{4}-\d{2})/"', forside)
        uke = m.group(1) if m else ""
    if not uke:
        raise ValueError("forsiden i utrullingen lenker ikke til noen uke")
    status, _, ukeside, _ = henter(f"{rot}/endringer/{uke}/")
    if status != 200:
        raise ValueError(f"utrullingen svarer {status} på /endringer/{uke}/")
    status, _, kart, _ = henter(rot + "/sitemap.xml")
    if status != 200:
        raise ValueError(f"utrullingen svarer {status} på /sitemap.xml")
    stier = re.findall(
        r"<loc>[^<]*?(/(?:lokalitet|produksjonsomrade)/\d+/)</loc>", kart)

    def nummerert(katalog: str) -> list[str]:
        return sorted((s for s in stier if s.startswith(f"/{katalog}/")),
                      key=lambda s: int(s.split("/")[2]))

    def med_kart(kandidater: list[str]) -> str:
        for sti in kandidater[:MAKS_KANDIDATER]:
            st, _, kropp, _ = henter(rot + sti)
            if st == 200 and KARTVERKET in kropp:
                return sti
        return ""

    lok, po = nummerert("lokalitet"), nummerert("produksjonsomrade")
    forste, siste = med_kart(lok), med_kart(lok[::-1])
    po_kart = med_kart(po)
    if not (forste and siste and po_kart) or forste == siste:
        raise ValueError(f"fant ikke to lokaliteter og ett produksjonsområde "
                         f"med kart i utrullingens sitemap.xml ({len(lok)} "
                         f"lokaliteter, {len(po)} produksjonsområder)")
    return forventet_csp, adresse, uke, [
        Side("/", kart=True, lenke=f"/endringer/{uke}/",
             tittel=_tittel(forside)),
        Side(f"/endringer/{uke}/", kart=False, tittel=_tittel(ukeside)),
        Side(forste, kart=True),
        Side(siste, kart=True),
        Side(po_kart, kart=True),
    ]


def _tls() -> ssl.SSLContext:
    """Sertifikatene fra certifi når den finnes, ellers systemets.

    MÅLT 10.10.2026: Python fra python.org på macOS har ingen
    rotsertifikater før «Install Certificates.command» er kjørt, og
    hver side svarte CERTIFICATE_VERIFY_FAILED — en røyktest som er rød
    av en grunn som ikke handler om nettstedet. certifi ligger i
    .venv. I publiser.yml er den ikke installert, og Ubuntus egne
    sertifikater brukes som før.
    """
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def hent(url: str) -> tuple[int, dict[str, str], str, str]:
    """(status, hoder, kropp, endelig adresse). Kaster ikke på 4xx/5xx."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_tls()) as r:
            return (r.status, {k.lower(): v for k, v in r.headers.items()},
                    r.read().decode("utf-8", errors="replace"), r.geturl())
    except urllib.error.HTTPError as e:
        return (e.code, {k.lower(): v for k, v in e.headers.items()},
                "", url)


class _IkkeFolg(urllib.request.HTTPRedirectHandler):
    """Lar en 3xx bli stående som svar i stedet for å følge den."""

    def redirect_request(self, *args, **kwargs):
        return None


def hent_uten_videresending(url: str) -> tuple[int, dict[str, str], str, str]:
    """Som `hent()`, men en 301 er svaret, ikke et mellomsteg."""
    req = urllib.request.Request(url, method="HEAD",
                                 headers={"User-Agent": UA})
    try:
        with urllib.request.build_opener(
                _IkkeFolg, urllib.request.HTTPSHandler(context=_tls())
                ).open(req, timeout=30) as r:
            return (r.status, {k.lower(): v for k, v in r.headers.items()},
                    "", r.geturl())
    except urllib.error.HTTPError as e:
        return (e.code, {k.lower(): v for k, v in e.headers.items()},
                "", url)


def sjekk_www(www: str, base: str, sti: str,
              henter=hent_uten_videresending) -> list[str]:
    """Feilene for én sti på www-verten. Tom liste når den gir 301 til
    samme sti på `base`."""
    url = www.rstrip("/") + sti
    navn = www.split("://", 1)[-1].rstrip("/") + sti
    try:
        status, hoder, _, _ = henter(url)
    except (urllib.error.URLError, OSError) as e:
        return [f"{navn}: kunne ikke hentes ({e})"]
    maal = base.rstrip("/") + sti
    if status != 301:
        return [f"{navn}: status {status}, ikke 301 til {maal}"]
    if hoder.get("location", "") != maal:
        return [f"{navn}: 301 til «{hoder.get('location', '')}», ikke "
                f"til {maal}"]
    return []


class _Skript(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.src: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            src = dict(attrs).get("src")
            if src:
                self.src.append(src.strip())


def fremmede_skript(kropp: str, base: str) -> list[str]:
    """`<script src>` som peker til en annen vert enn `base`."""
    leser = _Skript()
    leser.feed(kropp)
    egen = urllib.parse.urlsplit(base).hostname or ""
    ut = []
    for src in leser.src:
        vert = urllib.parse.urlsplit(urllib.parse.urljoin(base + "/", src)).hostname
        if vert and vert.lower() != egen.lower():
            ut.append(src)
    return ut


def sjekk(base: str, side: Side, forventet_csp: str, henter=hent,
          adresse: str = "") -> list[str]:
    """Feilene for én side. Tom liste når den er som bygget sier."""
    url = base.rstrip("/") + side.sti
    try:
        status, hoder, kropp, endelig = henter(url)
    except (urllib.error.URLError, OSError) as e:
        return [f"{side.sti}: kunne ikke hentes ({e})"]
    if status != 200:
        return [f"{side.sti}: status {status}"]
    feil = []
    if endelig.rstrip("/") != url.rstrip("/"):
        feil.append(f"{side.sti}: videresendt til {endelig}")
    naa = hoder.get("content-security-policy", "")
    if not naa:
        feil.append(f"{side.sti}: ingen Content-Security-Policy")
    elif naa != forventet_csp:
        feil.append(f"{side.sti}: Content-Security-Policy er ikke den "
                    f"_headers oppgir: «{naa}»")
    if side.kart and KARTVERKET not in kropp:
        feil.append(f"{side.sti}: kartattribusjonen «{KARTVERKET}» mangler")
    if side.lenke and f'href="{side.lenke}"' not in kropp:
        feil.append(f"{side.sti}: lenker ikke til nyeste uke {side.lenke} — "
                    f"svarer et eldre bygg?")
    if adresse and f'href="mailto:{adresse}"' not in kropp:
        feil.append(f"{side.sti}: kontaktadressen {adresse} står ikke som "
                    f"klartekst i en mailto:-lenke")
    if OBFUSKERT in kropp:
        feil.append(f"{side.sti}: e-postadressen er skrevet om til "
                    f"{OBFUSKERT} — Email Address Obfuscation er på hos "
                    f"Cloudflare")
    for src in fremmede_skript(kropp, base):
        feil.append(f"{side.sti}: skript fra et annet domene: {src} — "
                    f"noe utenfor bygget skriver i siden (Cloudflare Web "
                    f"Analytics?)")
    if side.tittel and _tittel(kropp) != side.tittel:
        feil.append(f"{side.sti}: tittelen er «{_tittel(kropp)}», bygget "
                    f"skrev «{side.tittel}»")
    return feil


def sjekk_nedtatt(base: str, sti: str, henter=hent) -> list[str]:
    """Feilene for én nedtatt sti. Tom liste når den svarer 404."""
    side = f"/{sti}/"
    try:
        status, _, _, _ = henter(base.rstrip("/") + side)
    except (urllib.error.URLError, OSError) as e:
        return [f"{side}: kunne ikke hentes ({e})"]
    if status != 404:
        return [f"{side}: status {status}, ikke 404 — siden er tatt ned, "
                f"men svarer fortsatt"]
    return []


# ---------------------------------------------- de forseglede filene

# Mappa anslagene ligger under. Samme verdi som `nettsted.FASIT_STI`,
# prøvd i tests/test_royktest.py — her som kopi av samme grunn som
# KARTVERKET.
FASIT_STI = "fasiten"

# En forseglet fil og stempelet dens: `<navn>.md` og `<navn>.md.ots`, og
# fra 23.11.2026 (16b) ukefilene for maskinanslagene: `<år>-<uke>.yml`,
# `.yml.ots` og `.yml.komplett.ots`. Ukefilene ligger i /fasiten/ selv, og
# typesidene lenker dit med hele stien.
_FORSEGLET_FIL = re.compile(r"\.(?:md|yml)(?:(?:\.komplett)?\.ots)?$")
_FORSEGLET_LENKE = re.compile(
    rf'href="((?:/{FASIT_STI}/)?[^"/:?#]+\.(?:md|yml)(?:(?:\.komplett)?\.ots)?)"')


@dataclass(frozen=True)
class Forseglet:
    sti: str              # f.eks. "/fasiten/havbruksfondet-2026/x.md.ots"
    sha256: str           # summen av fila slik bygget skrev den
    innholdstype: str     # Content-Type bygget oppgir; tom = ingen regel


def innholdstype(mappe: Path, sti: str) -> str:
    """Content-Type-en `_headers` gir `sti`. Tom streng når ingen regel
    med Content-Type treffer; da velger verten selv."""
    monster, typer = "", []
    for linje in (mappe / "_headers").read_text(encoding="utf-8").splitlines():
        if not linje.strip() or linje.lstrip().startswith("#"):
            continue
        if not linje[0].isspace():
            monster = linje.strip()
        elif linje.strip().lower().startswith("content-type:") and re.fullmatch(
                re.escape(monster).replace(r"\*", ".*"), sti):
            typer.append(linje.split(":", 1)[1].strip())
    return typer[0] if len(typer) == 1 else ""


def forseglede(mappe: Path) -> list[Forseglet]:
    """Hver forseglet fil og hvert stempel under /fasiten/ i bygget."""
    rot = mappe / FASIT_STI
    if not rot.is_dir():
        return []
    ut = []
    for fil in sorted(p for p in rot.rglob("*") if p.is_file()):
        if _FORSEGLET_FIL.search(fil.name):
            sti = "/" + fil.relative_to(mappe).as_posix()
            ut.append(Forseglet(sti, hashlib.sha256(fil.read_bytes()).hexdigest(),
                                innholdstype(mappe, sti)))
    return ut


def hent_byte(url: str) -> tuple[int, dict[str, str], bytes]:
    """(status, hoder, kroppen som byte). Kaster ikke på 4xx/5xx.

    Uten `Accept-Encoding`: svaret skal være fila, ikke en pakket utgave
    av den, så summen kan regnes av det som kom."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_tls()) as r:
            return (r.status, {k.lower(): v for k, v in r.headers.items()},
                    r.read())
    except urllib.error.HTTPError as e:
        return (e.code, {k.lower(): v for k, v in e.headers.items()}, b"")


def forseglede_fra_utrulling(url: str, henter=None, bytehenter=None
                             ) -> list[Forseglet]:
    """De forseglede filene slik utrullingen selv svarer med dem: summen
    og typen på utrullingens egen adresse. Tom liste når utrullingen ikke
    har sider under /fasiten/ (den er fra før 16.11.2026).

    `ValueError` når en fil en side lenker til, ikke kan hentes fra
    utrullingen: da kan forventningen ikke settes opp."""
    henter, bytehenter = henter or hent, bytehenter or hent_byte
    rot = url.rstrip("/")
    status, _, kart, _ = henter(rot + "/sitemap.xml")
    if status != 200:
        raise ValueError(f"utrullingen svarer {status} på /sitemap.xml")
    ut: dict[str, Forseglet] = {}
    for side in sorted(set(re.findall(
            rf"<loc>[^<]*?(/{FASIT_STI}/[^<]+/)</loc>", kart))):
        status, _, kropp, _ = henter(rot + side)
        if status != 200:
            raise ValueError(f"utrullingen svarer {status} på {side}")
        for navn in _FORSEGLET_LENKE.findall(kropp):
            sti = navn if navn.startswith("/") else side + navn
            st, hoder, data = bytehenter(rot + sti)
            if st != 200:
                raise ValueError(f"utrullingen svarer {st} på {sti}")
            ut[sti] = Forseglet(sti, hashlib.sha256(data).hexdigest(),
                                hoder.get("content-type", ""))
    return [ut[sti] for sti in sorted(ut)]


def sjekk_forseglet(base: str, fil: Forseglet, henter=hent_byte,
                    maalt: dict[str, str] | None = None) -> list[str]:
    """Feilene for én forseglet fil. Tom liste når den lastes ned urørt.

    Summen er det som prøves. `maalt` får typen nettstedet svarte med; den
    holdes mot bygget i `innholdstypeavvik()`, som en advarsel."""
    try:
        status, hoder, kropp = henter(base.rstrip("/") + fil.sti)
    except (urllib.error.URLError, OSError) as e:
        return [f"{fil.sti}: kunne ikke hentes ({e})"]
    if status != 200:
        return [f"{fil.sti}: status {status}"]
    naa = hoder.get("content-type", "")
    if maalt is not None:
        maalt[fil.sti] = naa
    feil = []
    sum_ = hashlib.sha256(kropp).hexdigest()
    if sum_ != fil.sha256:
        feil.append(f"{fil.sti}: sha256 {sum_[:16]}… er ikke byggets "
                    f"{fil.sha256[:16]}… — fila er endret på veien ut, og "
                    f"stempelet verifiserer ikke det leseren laster ned")
    return feil


def innholdstypeavvik(forseglet, maalt: dict[str, str]) -> list[str]:
    """Filene som svarte med en annen Content-Type enn bygget oppgir.

    IKKE EN FEIL. Fila er urørt og lar seg laste ned; det som ikke virker,
    er regelen i `_headers`. Det skal noen få vite, men det skal ikke rulle
    en publisering tilbake. En fil uten regel har ingenting å avvike fra.
    """
    return [f"{f.sti}: Content-Type er «{maalt[f.sti]}», bygget oppgir "
            f"«{f.innholdstype}»"
            for f in forseglet
            if f.innholdstype and f.sti in maalt and maalt[f.sti] != f.innholdstype]


def www_stier(sider: list[Side]) -> list[str]:
    """Forsiden og den første lokaliteten: roten og en dyp sti."""
    return [sider[0].sti, next(s.sti for s in sider
                               if s.sti.startswith("/lokalitet/"))]


def kjor(base: str, sider: list[Side], forventet_csp: str,
         forsok: int, pause: float, henter=hent,
         adresse: str = "", www: str = "",
         www_henter=hent_uten_videresending,
         nedtatt: tuple[str, ...] = NEDTATT,
         forseglet: tuple[Forseglet, ...] = (), bytehenter=hent_byte,
         maalt: dict[str, str] | None = None) -> list[str]:
    """Feilene fra siste forsøk. Tom liste når alt svarer.

    `www` tom: videresendingen sjekkes ikke (en annen `--base` enn
    produksjon har ingen www-vert å sjekke). `maalt` får Content-Type-en
    hver forseglet fil svarte med i siste forsøk."""
    feil: list[str] = []
    for n in range(1, forsok + 1):
        feil = [f for s in sider
                for f in sjekk(base, s, forventet_csp, henter, adresse)]
        feil += [f for sti in nedtatt
                 for f in sjekk_nedtatt(base, sti, henter)]
        feil += [f for fil in forseglet
                 for f in sjekk_forseglet(base, fil, bytehenter, maalt)]
        if www:
            feil += [f for sti in www_stier(sider)
                     for f in sjekk_www(www, base, sti, www_henter)]
        if not feil:
            return []
        print(f"  forsøk {n}/{forsok}: {len(feil)} feil")
        if n < forsok:
            time.sleep(pause)
    return feil


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    fasit = ap.add_mutually_exclusive_group(required=True)
    fasit.add_argument("--mappe", type=Path,
                       help="byggemappa som ble lagt ut")
    fasit.add_argument("--utrulling",
                       help="utrullingens egen adresse hos Cloudflare, etter "
                            "en tilbakerulling (ingen byggemappe)")
    kilde = ap.add_mutually_exclusive_group()
    kilde.add_argument("--kvittering", type=Path)
    kilde.add_argument("--uke", help="uka bygget gjelder, når det ikke "
                                     "finnes en kvittering (publiser.py)")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--www", default=None,
                    help=f"www-verten som skal gi 301 til --base. Standard "
                         f"{WWW} når --base er {BASE}, ellers ingen")
    ap.add_argument("--forsok", type=int, default=4)
    ap.add_argument("--pause", type=float, default=20.0)
    a = ap.parse_args(argv)
    www = a.www if a.www is not None else (WWW if a.base == BASE else "")

    if a.mappe and a.uke is None and a.kvittering is None:
        ap.error("--mappe krever --kvittering eller --uke")
    uke = (a.uke if a.uke is not None else
           json.loads(a.kvittering.read_text(encoding="utf-8")).get("uke", "")
           if a.kvittering else "")
    try:
        if a.utrulling:
            forventet_csp, adresse, uke, sider = forventning_fra_utrulling(
                a.utrulling, uke)
            forseglet = forseglede_fra_utrulling(a.utrulling)
            hvor = f"utrullingen {a.utrulling}"
        else:
            forventet_csp = csp(a.mappe)
            adresse = kontakt(a.mappe)
            sider = utvalg(a.mappe, uke)
            forseglet = forseglede(a.mappe)
            hvor = "bygget"
        if not forventet_csp:
            raise ValueError(f"{hvor} oppgir ingen Content-Security-Policy "
                             f"for /")
        if not adresse:
            raise ValueError(f"forsiden i {hvor} har ingen mailto:-lenke — "
                             f"står nettsted.kontakt i config.yml?")
    except (OSError, ValueError) as e:
        print(f"::error::Røyktesten kunne ikke settes opp: {e}")
        return 1

    print(f"Røyktest av {a.base}, uke {uke}, kontakt {adresse}"
          + (f", mot {a.utrulling}" if a.utrulling else "") + ":")
    for s in sider:
        print(f"  {s.sti}")
    if www:
        for sti in www_stier(sider):
            print(f"  {www}{sti} → 301")
    for sti in NEDTATT:
        print(f"  /{sti}/ → 404")
    for fil in forseglet:
        print(f"  {fil.sti} → sha256 {fil.sha256[:16]}…")
    maalt: dict[str, str] = {}
    feil = kjor(a.base, sider, forventet_csp, a.forsok, a.pause,
                adresse=adresse, www=www, forseglet=tuple(forseglet),
                maalt=maalt)
    # TYPEN NETTSTEDET SVARTE MED, for hver fil: det er den eneste
    # målingen av hva verten gir en fil uten regel. Et avvik fra regelen
    # er en advarsel, se `innholdstypeavvik()`.
    for fil in forseglet:
        if fil.sti in maalt:
            print(f"  {fil.sti}: Content-Type {maalt[fil.sti] or '(ingen)'}")
    avvik = innholdstypeavvik(forseglet, maalt)
    for linje in avvik:
        print(f"::warning::Røyktest: {linje}")

    rader = ["## Røyktest", "", f"{a.base}, uke {uke}", "",
             "| side | |", "|---|---|"]
    for s in sider:
        egne = [f for f in feil if f.startswith(f"{s.sti}:")]
        rader.append(f"| `{s.sti}` | {'; '.join(egne) or 'ok'} |")
    for fil in forseglet:
        egne = [f for f in feil if f.startswith(f"{fil.sti}:")]
        type_ = maalt.get(fil.sti, "")
        if any(linje.startswith(f"{fil.sti}:") for linje in avvik):
            type_ += f" (bygget oppgir {fil.innholdstype})"
        rader.append(f"| `{fil.sti}` | {'; '.join(egne) or 'urørt'}"
                     f"{', ' + type_ if type_ else ''} |")
    if www:
        vert = www.split("://", 1)[-1].rstrip("/")
        egne = [f for f in feil if f.startswith(f"{vert}/")]
        rader.append(f"| `{vert}` → 301 | {'; '.join(egne) or 'ok'} |")
    for sti in NEDTATT:
        egne = [f for f in feil if f.startswith(f"/{sti}/:")]
        rader.append(f"| `/{sti}/` → 404 | {'; '.join(egne) or 'ok'} |")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a",
                  encoding="utf-8") as f:
            f.write("\n".join(rader) + "\n")

    if feil:
        for f in feil:
            print(f"::error::Røyktest: {f}")
        return 1
    print("  alle sider svarer som bygget sier")
    return 0


if __name__ == "__main__":
    sys.exit(main())
