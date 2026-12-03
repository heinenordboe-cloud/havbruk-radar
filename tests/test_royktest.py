"""Røyktesten etter publisering — mot en byggemappe og en attrapp-henter.

Prøvene her når ikke nettet. Det som prøves er at forventningene leses
av BYGGET (CSP-en fra `_headers`, uka, hvilke sider som har kart), og at
hver av de fire prøvene faktisk feller det den skal.
"""

from pathlib import Path

import pytest

import nettsted
import royktest

CSP = "default-src 'self'; object-src 'none'"
UKE = "2026-41"
ADRESSE = "kontakt@kystloggen.no"
# Bunnteksten står på hver side, kart eller ikke.
BUNN = f'<p><a href="mailto:{ADRESSE}">{ADRESSE}</a></p>'


def _bygg(rot: Path) -> Path:
    (rot / "endringer" / UKE).mkdir(parents=True)
    (rot / "_headers").write_text(
        f"# kommentar\n\n/*\n  Content-Security-Policy: {CSP}\n"
        f"  X-Content-Type-Options: nosniff\n\n/*.xml\n"
        f"  Content-Security-Policy: noe annet\n", encoding="utf-8")
    kart = f"<footer>{royktest.KARTVERKET}{BUNN}</footer>"
    (rot / "index.html").write_text(
        f'<title>Kystloggen</title><a href="/endringer/{UKE}/">uke</a>{kart}',
        encoding="utf-8")
    (rot / "endringer" / UKE / "index.html").write_text(
        f"<title>Endringer i uke 41, 2026 — Kystloggen</title>{BUNN}",
        encoding="utf-8")
    for nr, med_kart in (("9", True), ("10", False), ("100", True),
                         ("11", True)):
        (rot / "lokalitet" / nr).mkdir(parents=True)
        (rot / "lokalitet" / nr / "index.html").write_text(
            kart if med_kart else f"<p>ingen posisjon</p>{BUNN}",
            encoding="utf-8")
    for nr in ("2", "13"):
        (rot / "produksjonsomrade" / nr).mkdir(parents=True)
        (rot / "produksjonsomrade" / nr / "index.html").write_text(
            kart, encoding="utf-8")
    return rot


def _levende(mappe: Path, csp: str = CSP, overstyr: dict | None = None):
    """En henter som svarer med byggets filer — som et nettsted som er
    akkurat det bygget sier — med enkeltsider overstyrt."""
    overstyr = overstyr or {}

    def henter(url):
        sti = url.split("://", 1)[1].split("/", 1)[1]
        if sti in overstyr:
            return overstyr[sti]
        fil = mappe / sti / "index.html"
        if not fil.exists():
            return (404, {}, "", url)
        return (200, {"content-security-policy": csp},
                fil.read_text(encoding="utf-8"), url)
    return henter


def test_kartverket_er_den_samme_setningen_som_bygget_skriver():
    assert royktest.KARTVERKET == nettsted.KARTVERKET


def test_nedtatt_er_den_samme_lista_som_porten_bruker():
    import publiseringsvakt
    assert royktest.NEDTATT == publiseringsvakt.NEDTATT


@pytest.mark.parametrize("status", [200, 503])
def test_nedtatt_side_som_ikke_svarer_404_er_rod(tmp_path, status):
    """10.10.2026: /analyse/unntaksvekst/ var borte fra bygget, men et
    menneske så den på kystloggen.no. 200 er siden eller Pages' reserve
    uten 404.html; 503 sier ingenting om hva som ligger der."""
    m = _bygg(tmp_path)
    sti = royktest.NEDTATT[0]
    henter = _levende(m, overstyr={f"{sti}/": (status, {}, "x", "")})
    feil = royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=henter)
    assert feil == [f"/{sti}/: status {status}, ikke 404 — siden er tatt "
                    f"ned, men svarer fortsatt"]


def test_nedtatt_side_som_svarer_404_er_ren(tmp_path):
    m = _bygg(tmp_path)
    assert royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m)) == []


def test_csp_leses_fra_alle_siders_blokk(tmp_path):
    assert royktest.csp(_bygg(tmp_path)) == CSP


def test_utvalget_er_fem_sider_fra_bygget(tmp_path):
    sider = royktest.utvalg(_bygg(tmp_path), UKE)
    assert [s.sti for s in sider] == [
        "/", f"/endringer/{UKE}/",
        "/lokalitet/9/", "/lokalitet/100/",     # numerisk, bare med kart
        "/produksjonsomrade/2/"]
    assert sider[1].tittel == "Endringer i uke 41, 2026 — Kystloggen"
    assert sider[0].lenke == f"/endringer/{UKE}/"
    assert [s.kart for s in sider] == [True, False, True, True, True]


def test_uke_bygget_ikke_har_kan_ikke_proves(tmp_path):
    with pytest.raises(ValueError, match="2026-42"):
        royktest.utvalg(_bygg(tmp_path), "2026-42")


def test_et_nettsted_som_er_bygget_er_rent(tmp_path):
    m = _bygg(tmp_path)
    assert royktest.kontakt(m) == ADRESSE
    assert royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m),
                         adresse=ADRESSE) == []


# Slik Cloudflare skrev om forsiden, MÅLT 07.10.2026.
OBFUSKERT = ('<a href="/cdn-cgi/l/email-protection#6e0501001a0f051a2e05171d'
             '1a020109090b00400001">[email&#160;protected]</a>'
             '<script src="/cdn-cgi/scripts/5c5dd728/cloudflare-static/'
             'email-decode.min.js"></script>')


def test_obfuskert_adresse_er_rod(tmp_path):
    """Heine har slått av Email Address Obfuscation. Står den på igjen,
    skal røyktesten si det — og si hvor den slås av."""
    m = _bygg(tmp_path)
    forside = (m / "index.html").read_text(encoding="utf-8")
    levende = forside.replace(BUNN, f"<p>{OBFUSKERT}</p>")
    feil = royktest.kjor(
        "https://x.test", royktest.utvalg(m, UKE), CSP, forsok=1, pause=0,
        henter=_levende(m, overstyr={"": (
            200, {"content-security-policy": CSP}, levende,
            "https://x.test/")}), adresse=ADRESSE)
    assert any("står ikke som klartekst" in f for f in feil), feil
    assert any("Email Address Obfuscation" in f for f in feil), feil
    assert all(f.startswith("/:") for f in feil), feil


def test_en_annen_adresse_enn_bygget_er_rod(tmp_path):
    m = _bygg(tmp_path)
    feil = royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m),
                         adresse="noen@eksempel.no")
    assert len(feil) == 5, feil                 # alle fem sidene


def test_main_er_rod_naar_bygget_ikke_har_en_adresse(tmp_path, capsys):
    m = _bygg(tmp_path / "m")
    forside = m / "index.html"
    forside.write_text(forside.read_text(encoding="utf-8").replace(BUNN, ""),
                       encoding="utf-8")
    k = tmp_path / "k.json"
    k.write_text(f'{{"uke": "{UKE}"}}', encoding="utf-8")
    assert royktest.main(["--mappe", str(m), "--kvittering", str(k),
                          "--forsok", "1", "--pause", "0"]) == 1
    assert "ingen mailto:-lenke" in capsys.readouterr().out


@pytest.mark.parametrize("hva,overstyr,csp,ventet", [
    ("status", {"lokalitet/9/": (404, {}, "", "")}, CSP, "status 404"),
    ("csp mangler", {}, "", "ingen Content-Security-Policy"),
    ("csp annen", {}, "default-src *", "ikke den _headers oppgir"),
    ("kart", {"produksjonsomrade/2/": (
        200, {"content-security-policy": CSP}, "<p>uten</p>",
        "https://x.test/produksjonsomrade/2/")}, CSP, "kartattribusjonen"),
    ("gammel forside", {"": (
        200, {"content-security-policy": CSP},
        f'<a href="/endringer/2026-40/">x</a>{royktest.KARTVERKET}',
        "https://x.test/")}, CSP, "lenker ikke til nyeste uke"),
    ("gammel ukeside", {f"endringer/{UKE}/": (
        200, {"content-security-policy": CSP},
        "<title>Endringer i uke 40, 2026 — Kystloggen</title>",
        f"https://x.test/endringer/{UKE}/")}, CSP, "tittelen er"),
])
def test_hver_proeve_feller_det_den_skal(tmp_path, hva, overstyr, csp,
                                         ventet):
    m = _bygg(tmp_path)
    feil = royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0,
                         henter=_levende(m, csp=csp, overstyr=overstyr))
    assert any(ventet in f for f in feil), feil


def test_siste_forsok_teller(tmp_path):
    """Utrullingen bruker noen sekunder. Et forsøk som feiler før den er
    framme skal ikke felle jobben når neste svarer."""
    m = _bygg(tmp_path)
    riktig = _levende(m)
    kall = {"n": 0}

    def treg(url):
        kall["n"] += 1
        if kall["n"] <= 5:                      # hele første runde
            return (503, {}, "", url)
        return riktig(url)

    assert royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=2, pause=0, henter=treg) == []


def test_main_er_rod_naar_utvalget_ikke_kan_settes_sammen(tmp_path, capsys):
    m = _bygg(tmp_path / "m")
    k = tmp_path / "k.json"
    k.write_text('{"uke": "2026-42"}', encoding="utf-8")
    assert royktest.main(["--mappe", str(m), "--kvittering", str(k),
                          "--forsok", "1", "--pause", "0"]) == 1
    assert "::error::Røyktesten kunne ikke settes opp" in capsys.readouterr().out


# ---- www → apex ---------------------------------------------------------

def _www(svar: dict):
    """En henter for www-verten: sti → (status, location)."""
    def henter(url):
        sti = "/" + url.split("://", 1)[1].split("/", 1)[1]
        status, location = svar.get(sti, (301, "https://x.test" + sti))
        return (status, {"location": location} if location else {}, "", url)
    return henter


def test_www_stiene_er_roten_og_en_dyp_sti(tmp_path):
    sider = royktest.utvalg(_bygg(tmp_path), UKE)
    assert royktest.www_stier(sider) == ["/", "/lokalitet/9/"]


def test_www_med_301_til_samme_sti_er_rent(tmp_path):
    m = _bygg(tmp_path)
    assert royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m),
                         adresse=ADRESSE, www="https://www.x.test",
                         www_henter=_www({})) == []


@pytest.mark.parametrize("svar,ventet", [
    ({"/": (200, "")}, "www.x.test/: status 200, ikke 301"),
    ({"/": (308, "https://x.test/")}, "status 308"),
    ({"/": (302, "https://x.test/")}, "status 302"),
    # Alt til forsiden: svarer, men mister stien.
    ({"/lokalitet/9/": (301, "https://x.test/")},
     "www.x.test/lokalitet/9/: 301 til «https://x.test/»"),
    ({"/": (301, "https://www.x.test/")}, "301 til «https://www.x.test/»"),
])
def test_www_som_ikke_videresender_riktig_er_rod(tmp_path, svar, ventet):
    m = _bygg(tmp_path)
    feil = royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m),
                         adresse=ADRESSE, www="https://www.x.test",
                         www_henter=_www(svar))
    assert len(feil) == 1 and ventet in feil[0], feil


def test_www_sjekkes_bare_for_produksjonsadressen(monkeypatch, tmp_path):
    """En annen --base (en forhåndsvisning) har ingen www-vert."""
    m = _bygg(tmp_path / "m")
    k = tmp_path / "k.json"
    k.write_text(f'{{"uke": "{UKE}"}}', encoding="utf-8")
    sett = {}

    def kjor(*a, **kw):
        sett.update(kw)
        return []
    monkeypatch.setattr(royktest, "kjor", kjor)
    royktest.main(["--mappe", str(m), "--kvittering", str(k)])
    assert sett["www"] == royktest.WWW
    royktest.main(["--mappe", str(m), "--kvittering", str(k),
                   "--base", "https://forhandsvisning.kystloggen.pages.dev"])
    assert sett["www"] == ""


def test_uke_kan_oppgis_uten_kvittering(monkeypatch, tmp_path):
    """publiser.py har ingen kvitteringsfil, bare uka."""
    m = _bygg(tmp_path / "m")
    monkeypatch.setattr(royktest, "kjor", lambda *a, **kw: [])
    assert royktest.main(["--mappe", str(m), "--uke", UKE]) == 0


def test_kvittering_og_uke_utelukker_hverandre(tmp_path):
    with pytest.raises(SystemExit):
        royktest.main(["--mappe", str(tmp_path), "--uke", UKE,
                       "--kvittering", str(tmp_path / "k.json")])


# 12.10.2026: Cloudflare la inn Web Analytics-skriptet. CSP-en stoppet
# det, og det er slått av; det skal ikke kunne komme tilbake usett.
BEACON = ("<script defer src='https://static.cloudflareinsights.com/beacon.min.js'"
          " data-cf-beacon='{\"token\": \"x\"}'></script>")


def test_skript_fra_et_annet_domene_paa_forsiden_er_rodt(tmp_path):
    m = _bygg(tmp_path)
    forside = (m / "index.html").read_text(encoding="utf-8")
    feil = royktest.kjor(
        "https://x.test", royktest.utvalg(m, UKE), CSP, forsok=1, pause=0,
        henter=_levende(m, overstyr={"": (
            200, {"content-security-policy": CSP}, forside + BEACON,
            "https://x.test/")}), adresse=ADRESSE)
    assert len(feil) == 1, feil
    assert feil[0].startswith("/: skript fra et annet domene")
    assert "static.cloudflareinsights.com" in feil[0]


def test_egne_skript_er_ikke_fremmede():
    kropp = ('<script src="/kystloggen.js" defer></script>'
             '<script src="sok.js" type="module"></script>'
             '<script src="https://x.test/a.js"></script>'
             '<script type="application/ld+json">{}</script>')
    assert royktest.fremmede_skript(kropp, "https://x.test") == []
    assert royktest.fremmede_skript(
        '<script src="//cdn.example.com/a.js"></script>', "https://x.test") == [
        "//cdn.example.com/a.js"]


# ---- etter en tilbakerulling: utrullingen er fasiten -------------------

def _utrulling(sider: dict[str, tuple[int, str]], csp_: str = "default-src 'self'"):
    """En henter som svarer som `<id>.kystloggen.pages.dev`."""
    def henter(url):
        sti = "/" + url.split("://", 1)[1].split("/", 1)[1]
        status, kropp = sider.get(sti, (404, ""))
        return status, {"content-security-policy": csp_}, kropp, url
    return henter


def _kart(tittel: str) -> str:
    return f"<title>{tittel}</title><p>{royktest.KARTVERKET}</p>"


def test_forventningen_leses_av_utrullingens_egen_adresse():
    lok = "".join(f"<url><loc>https://kystloggen.no/lokalitet/{n}/</loc></url>"
                  for n in (300, 20, 1000, 7))
    po = "<url><loc>https://kystloggen.no/produksjonsomrade/2/</loc></url>"
    henter = _utrulling({
        "/": (200, '<title>Kystloggen</title><a href="/endringer/2026-42/">'
                   '</a><a href="mailto:k@x.no">k</a>'),
        "/endringer/2026-42/": (200, "<title>Uke 42</title>"),
        "/sitemap.xml": (200, f"<urlset>{lok}{po}</urlset>"),
        "/lokalitet/7/": (200, "<title>uten kart</title>"),
        "/lokalitet/20/": (200, _kart("20")),
        "/lokalitet/1000/": (200, _kart("1000")),
        "/produksjonsomrade/2/": (200, _kart("PO 2")),
    })
    csp_, adresse, uke, sider = royktest.forventning_fra_utrulling(
        "https://6c147962.kystloggen.pages.dev", henter=henter)
    assert (csp_, adresse, uke) == ("default-src 'self'", "k@x.no", "2026-42")
    assert [s.sti for s in sider] == ["/", "/endringer/2026-42/",
                                      "/lokalitet/20/", "/lokalitet/1000/",
                                      "/produksjonsomrade/2/"]
    # Titlene er utrullingens: det er dem kystloggen.no skal svare med.
    assert (sider[0].tittel, sider[1].tittel) == ("Kystloggen", "Uke 42")
    assert sider[0].lenke == "/endringer/2026-42/"


def test_utrulling_uten_uke_kan_ikke_settes_opp():
    henter = _utrulling({"/": (200, "<title>x</title>")})
    with pytest.raises(ValueError, match="lenker ikke til noen uke"):
        royktest.forventning_fra_utrulling("https://x.pages.dev", henter=henter)


# ---- de forseglede filene lastes ned urørt ------------------------------
#
# Fra 16.11.2026: anslagene under /fasiten/ er kopier av filene som ble
# forseglet. Røyktesten henter dem som byte og holder summen mot bygget.

REGNEARKMAL = "application/vnd.oasis.opendocument.spreadsheet-template"


def _bygg_med_fasit(rot: Path) -> Path:
    m = _bygg(rot)
    nettsted.skriv_forseglede(m)
    nettsted.skriv_vertsfiler(m)
    return m


def _filtjener(mappe: Path, overstyr: dict | None = None):
    """En bytehenter som svarer med byggets filer og typen `_headers`
    oppgir, og ellers det Cloudflare ga en .md uten regel 16.11.2026."""
    overstyr = overstyr or {}

    def henter(url):
        sti = "/" + url.split("://", 1)[1].split("/", 1)[1]
        if sti in overstyr:
            return overstyr[sti]
        fil = mappe / sti.lstrip("/")
        if not fil.is_file():
            return (404, {}, b"")
        type_ = royktest.innholdstype(mappe, sti) or "text/markdown; charset=utf-8"
        return (200, {"content-type": type_}, fil.read_bytes())
    return henter


def test_fasitmappa_er_den_samme_som_bygget_bruker():
    assert royktest.FASIT_STI == nettsted.FASIT_STI


def test_et_bygg_uten_fasiten_har_ingen_forseglede_filer(tmp_path):
    assert royktest.forseglede(_bygg(tmp_path)) == []


def test_de_forseglede_filene_leses_av_bygget(tmp_path):
    """Fila og stempelet per forsegling, med summen av fila i bygget.
    Begge har en Content-Type i `_headers`: stempelet er byte, og fila er
    tekst som åpnes i nettleseren (R1c, 03.12.2026)."""
    import hashlib
    import havbruksfond
    m = _bygg_med_fasit(tmp_path)
    filer = royktest.forseglede(m)
    assert [f.sti for f in filer] == sorted(
        "/" + k["sti"] for k in havbruksfond.forseglede_kopier())
    for f in filer:
        assert f.sha256 == hashlib.sha256((m / f.sti.lstrip("/")).read_bytes()).hexdigest()
        assert f.innholdstype == ("application/octet-stream"
                                  if f.sti.endswith(".ots")
                                  else "text/plain; charset=utf-8")


def test_forseglede_filer_som_svarer_som_bygget_er_rene(tmp_path):
    m = _bygg_med_fasit(tmp_path)
    filer = tuple(royktest.forseglede(m))
    maalt = {}
    assert royktest.kjor("https://x.test", royktest.utvalg(m, UKE), CSP,
                         forsok=1, pause=0, henter=_levende(m), adresse=ADRESSE,
                         forseglet=filer, bytehenter=_filtjener(m),
                         maalt=maalt) == []
    # Typen for hver fil står igjen, også der den ikke prøves.
    assert sorted(set(maalt.values())) == ["application/octet-stream",
                                           "text/plain; charset=utf-8"]
    assert len(maalt) == 4


def test_en_fil_som_er_endret_paa_veien_ut_er_rod(tmp_path):
    """Én byte, og stempelet verifiserer ikke det leseren laster ned."""
    m = _bygg_med_fasit(tmp_path)
    filer = tuple(royktest.forseglede(m))
    offer = filer[0]
    kropp = (m / offer.sti.lstrip("/")).read_bytes() + b"\n"
    feil = royktest.kjor(
        "https://x.test", royktest.utvalg(m, UKE), CSP, forsok=1, pause=0,
        henter=_levende(m), adresse=ADRESSE, forseglet=filer,
        bytehenter=_filtjener(m, {offer.sti: (
            200, {"content-type": "text/markdown; charset=utf-8"}, kropp)}))
    assert len(feil) == 1, feil
    assert feil[0].startswith(f"{offer.sti}: sha256 ")
    assert "endret på veien ut" in feil[0]


def test_et_stempel_servert_som_regneark_er_en_advarsel_ikke_rodt(tmp_path):
    """Virker ikke regelen i `_headers`, gjetter verten på endelsen. Fila
    er likevel urørt og lar seg laste ned, så runden er grønn: en rød
    røyktest ruller en automatisk publisering tilbake. Avviket står for
    seg, som en advarsel."""
    m = _bygg_med_fasit(tmp_path)
    filer = tuple(royktest.forseglede(m))
    stempel = next(f for f in filer if f.sti.endswith(".ots"))
    data = (m / stempel.sti.lstrip("/")).read_bytes()
    maalt = {}
    feil = royktest.kjor(
        "https://x.test", royktest.utvalg(m, UKE), CSP, forsok=1, pause=0,
        henter=_levende(m), adresse=ADRESSE, forseglet=filer,
        bytehenter=_filtjener(m, {stempel.sti: (
            200, {"content-type": REGNEARKMAL}, data)}), maalt=maalt)
    assert feil == []
    assert royktest.innholdstypeavvik(filer, maalt) == [
        f"{stempel.sti}: Content-Type er «{REGNEARKMAL}», bygget oppgir "
        f"«application/octet-stream»"]
    # Svarer nettstedet som bygget sier, er det ingen avvik.
    maalt = {}
    for f in filer:
        royktest.sjekk_forseglet("https://x.test", f, _filtjener(m), maalt)
    assert royktest.innholdstypeavvik(filer, maalt) == []


def test_en_fil_servert_som_markdown_er_en_advarsel_ikke_rodt(tmp_path):
    """Fila har en regel i `_headers` fra 03.12.2026 (R1c): text/plain, så
    «Les anslaget» åpnes i nettleseren. Følger ikke verten regelen, svarer
    den text/markdown som før, og nettleseren laster fila ned. Fila er
    urørt, så det er en advarsel og ikke rødt; svarer verten som regelen
    sier, er det ingen avvik."""
    m = _bygg_med_fasit(tmp_path)
    fil = next(f for f in royktest.forseglede(m) if f.sti.endswith(".md"))
    assert fil.innholdstype == "text/plain; charset=utf-8"
    data = (m / fil.sti.lstrip("/")).read_bytes()
    maalt = {}
    henter = _filtjener(m, {fil.sti: (
        200, {"content-type": "text/markdown; charset=utf-8"}, data)})
    assert royktest.sjekk_forseglet("https://x.test", fil, henter, maalt) == []
    assert maalt == {fil.sti: "text/markdown; charset=utf-8"}
    assert royktest.innholdstypeavvik([fil], maalt) == [
        f"{fil.sti}: Content-Type er «text/markdown; charset=utf-8», bygget "
        f"oppgir «text/plain; charset=utf-8»"]
    maalt = {}
    assert royktest.sjekk_forseglet("https://x.test", fil, _filtjener(m), maalt) == []
    assert maalt == {fil.sti: "text/plain; charset=utf-8"}
    assert royktest.innholdstypeavvik([fil], maalt) == []


@pytest.mark.parametrize("status", [404, 503])
def test_en_forseglet_fil_som_ikke_svarer_er_rod(tmp_path, status):
    m = _bygg_med_fasit(tmp_path)
    fil = royktest.forseglede(m)[1]
    henter = _filtjener(m, {fil.sti: (status, {}, b"")})
    assert royktest.sjekk_forseglet("https://x.test", fil, henter) == [
        f"{fil.sti}: status {status}"]


def test_typen_leses_bare_naar_noeyaktig_en_regel_treffer(tmp_path):
    (tmp_path / "_headers").write_text(
        "/*\n  X-Content-Type-Options: nosniff\n\n"
        "/fasiten/*.ots\n  Content-Type: application/octet-stream\n\n"
        "/*.txt\n  Content-Type: text/plain; charset=utf-8\n", encoding="utf-8")
    assert royktest.innholdstype(tmp_path, "/fasiten/a/b.md.ots") == \
        "application/octet-stream"
    assert royktest.innholdstype(tmp_path, "/fasiten/a/b.md") == ""
    assert royktest.innholdstype(tmp_path, "/robots.txt") == \
        "text/plain; charset=utf-8"
    with open(tmp_path / "_headers", "a", encoding="utf-8") as f:
        f.write("\n/*.ots\n  Content-Type: text/plain\n")
    assert royktest.innholdstype(tmp_path, "/fasiten/a/b.md.ots") == ""


def test_etter_en_tilbakerulling_leses_filene_av_utrullingen():
    """Sidene under /fasiten/ står i utrullingens sitemap.xml, og filene
    er de sidene lenker til. Summen og typen er utrullingens egne."""
    import hashlib
    side = "/fasiten/havbruksfondet-2026/"
    henter = _utrulling({
        "/sitemap.xml": (200, "<urlset><url><loc>https://kystloggen.no/fasiten/</loc></url>"
                              f"<url><loc>https://kystloggen.no{side}</loc></url>"
                              "<url><loc>https://kystloggen.no/lokalitet/7/</loc></url></urlset>"),
        "/fasiten/": (200, f'<a href="{side}">Havbruksfondet 2026</a>'),
        side: (200, '<a href="a.md" download>Anslaget</a> <a href="a.md.ots" '
                    'download>Stempelet</a> <a href="/kommune/">Kommunene</a>'
                    '<a href="https://opentimestamps.org/">ots</a>'),
    })
    filer = {side + "a.md": (200, {"content-type": "text/markdown; charset=utf-8"}, b"fil"),
             side + "a.md.ots": (200, {"content-type": "application/octet-stream"}, b"\x00ots")}

    def bytehenter(url):
        return filer.get("/" + url.split("://", 1)[1].split("/", 1)[1], (404, {}, b""))
    ut = royktest.forseglede_fra_utrulling("https://abc.kystloggen.pages.dev",
                                           henter=henter, bytehenter=bytehenter)
    assert ut == [
        royktest.Forseglet(side + "a.md", hashlib.sha256(b"fil").hexdigest(),
                           "text/markdown; charset=utf-8"),
        royktest.Forseglet(side + "a.md.ots", hashlib.sha256(b"\x00ots").hexdigest(),
                           "application/octet-stream")]

    # En fil siden lenker til, men som utrullingen ikke har.
    del filer[side + "a.md.ots"]
    with pytest.raises(ValueError, match="svarer 404 på /fasiten/havbruksfondet-2026/a.md.ots"):
        royktest.forseglede_fra_utrulling("https://abc.kystloggen.pages.dev",
                                          henter=henter, bytehenter=bytehenter)


def test_en_utrulling_fra_foer_fasiten_har_ingen_forseglede_filer():
    henter = _utrulling({"/sitemap.xml": (
        200, "<urlset><url><loc>https://kystloggen.no/lokalitet/7/</loc></url></urlset>")})
    assert royktest.forseglede_fra_utrulling(
        "https://gammel.kystloggen.pages.dev", henter=henter,
        bytehenter=lambda url: (404, {}, b"")) == []


def test_main_sender_de_forseglede_filene_til_runden(monkeypatch, tmp_path, capsys):
    """Og skriver typen hver fil svarte med. Et avvik fra regelen er en
    advarsel i loggen, og røyktesten er fortsatt grønn."""
    m = _bygg_med_fasit(tmp_path / "m")
    filer = royktest.forseglede(m)
    stempel = next(f for f in filer if f.sti.endswith(".ots"))
    sett = {}

    def kjor(*a, **kw):
        sett.update(kw)
        for f in kw["forseglet"]:
            kw["maalt"][f.sti] = f.innholdstype or "text/markdown; charset=utf-8"
        kw["maalt"][stempel.sti] = REGNEARKMAL
        return []
    monkeypatch.setattr(royktest, "kjor", kjor)
    assert royktest.main(["--mappe", str(m), "--uke", UKE]) == 0
    assert [f.sti for f in sett["forseglet"]] == [f.sti for f in filer]
    assert len(sett["forseglet"]) == 4
    ut = capsys.readouterr().out
    assert f"  {stempel.sti}: Content-Type {REGNEARKMAL}" in ut
    assert ut.count("::warning::Røyktest:") == 1
    assert f"::warning::Røyktest: {stempel.sti}: Content-Type er «{REGNEARKMAL}»" in ut
    assert "::error::" not in ut
    # Tabellen i kjøringens sammendrag sier det samme, på fila sin rad.
    sammendrag = tmp_path / "sammendrag.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(sammendrag))
    assert royktest.main(["--mappe", str(m), "--uke", UKE]) == 0
    rader = sammendrag.read_text("utf-8").splitlines()
    assert (f"| `{stempel.sti}` | urørt, {REGNEARKMAL} (bygget oppgir "
            f"application/octet-stream) |") in rader
    assert sum("urørt, text/plain; charset=utf-8 |" in r for r in rader) == 2
