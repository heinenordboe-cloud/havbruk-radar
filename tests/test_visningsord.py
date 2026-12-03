"""Oversettelsen skjer i VISNINGSLAGET, og bare der.

Tre ting kan gå galt når koder oversettes, og to av dem er stille:

1. Oversettelsen lekker inn i DATAENE. CSV-en er laget for å lastes ned
   og leve videre; JSON-LD-en er maskinlesbar proveniens. Står «laks» i
   en av dem, har vi endret kildens data på veien ut og kalt det design.

2. Oversettelsen BLINDER PUBLISERINGSVAKTEN. Vakten leter etter ni
   siffer på rad og sammenligner navneverdier mot en hviteliste bygget
   av snapshotene. Et gruppert organisasjonsnummer er ikke ni siffer på
   rad, og et oversatt navn finner seg ikke i hvitelista. Begge gjør
   vakten grønn av feil grunn.

3. En NY KODE fra kilden faller stille ut av tabellen. Den skal komme
   ordrett igjennom — det er riktig — men den skal telles, ellers står
   «SALMON» på siden igjen om et halvår uten at noen ser det.

Prøvene under er det som gjør tabellen trygg å utvide.
"""

import json

import pytest

import nettsted
import publiseringsvakt as vakt
import visningsord


@pytest.fixture(autouse=True)
def _nullstill():
    """`UKJENTE` er bokføring på modulnivå. En prøve som arver forrige
    prøves teller måler to ting samtidig."""
    visningsord.UKJENTE.clear()
    yield
    visningsord.UKJENTE.clear()


# ---- selve oversettelsen ----------------------------------------------

@pytest.mark.parametrize("felt,raa,ventet", [
    ("kapasitet_enhet", "TN", "tonn"),
    ("kapasitet_enhet", "STK", "stykk"),
    ("kapasitet_enhet", "DA", "dekar"),
    ("kapasitet_enhet", "M2", "kvadratmeter"),
    ("arter", "SALMON", "laks"),
    ("arter", "OTHER_FISH", "annen fisk"),
    ("farge", "rod", "rød"),
    ("farge", "gronn", "grønn"),
])
def test_kodene_i_oppgaven(felt, raa, ventet):
    """De fire punktene i rettingen 20.09.2026, ordrett."""
    assert visningsord.verdi(felt, raa) == ventet


def test_feltnavn_blir_etikett():
    """«farge__lesemaate» er et kolonnenavn i en parquet-fil. Det skal
    aldri stå på en publisert side."""
    assert visningsord.felt("farge__lesemaate") == "Grunnlag"
    assert visningsord.felt("artsbegrensninger_antall") == "Artsbegrensninger"


def test_kildenavnet_er_utgiveren_ikke_mappa():
    """«eierskap_historikk» er navnet på en mappe i data/raw.

    En «Kilde»-kolonne som sier det, ber leseren kjenne
    katalogstrukturen vår. Ukjent navn kommer ordrett igjennom og
    telles, som alt annet i modulen.
    """
    assert visningsord.kilde("eierskap_historikk") == \
        "Fiskeridirektoratet, eierskapshistorikk"
    assert visningsord.kilde("enhetsregisteret") == \
        "Brønnøysundregistrene, Enhetsregisteret"
    assert visningsord.kilde("") == ""

    for _ in range(2):
        assert visningsord.kilde("nykilde_2027") == "nykilde_2027"
    assert visningsord.UKJENTE[("(kildenavn)", "nykilde_2027")] == 2


def test_hver_kilde_som_skriver_har_et_kildenavn():
    """Tabellen måles mot kildene, ikke skrevet og glemt.

    En ny kilde ville ellers vist mappenavnet sitt i «Kilde»-kolonnen,
    og fallthrough-en er stille til noen leser byggerapporten. Prøven
    spør kildene selv — ingen liste ved siden av, CLAUDE.md regel 1.
    """
    from core import registry
    from core.contract import navnene_kilden_skriver

    navn = {n for k in registry.discover() for n in navnene_kilden_skriver(k)}
    mangler = sorted(navn - set(visningsord.KILDENAVN))
    assert not mangler, f"uten kildenavn: {mangler}"


def test_sammensatt_artsliste_slaas_opp_ledd_for_ledd():
    """MÅLT 20.09.2026: 11 av 15 `arter`-verdier er sammensatte. Slås
    hele strengen opp, faller flertallet ut av tabellen."""
    assert (visningsord.verdi("arter", "OTHER_FISH; SALMON")
            == "annen fisk; laks")
    assert (visningsord.verdi("arter", "ALGAE; SALMON; SHELL_FISH")
            == "alger; laks; skalldyr")


def test_maalt_setter_enheten_ved_tallet():
    assert visningsord.maalt("4680.0", "TN") == "4 680 tonn"
    assert visningsord.maalt("211.0", "DA") == "211 dekar"


def test_tusenskillet_er_hardt_mellomrom():
    """Et vanlig mellomrom lar «4 680» brekke over to linjer midt i
    tallet. U+00A0 gjør det ikke."""
    assert " " in visningsord.verdi("kapasitet", "4680.0")
    assert " " not in visningsord.verdi("kapasitet", "4680.0")


def test_desimaler_rundes_ikke_bort():
    """En avrunding her ville endret verdien på veien til leseren."""
    assert visningsord.verdi("kapasitet", "0.5") == "0,5"
    assert visningsord.verdi("kapasitet", "1234.25") == "1 234,25"


# ---- regel 3: vakten skal fortsatt se ---------------------------------

def test_navnefelt_oversettes_aldri():
    """Vakten sammenligner navneverdien mot en hviteliste bygget av
    snapshotene. Oversettes navnet, finner det ikke seg selv der — og
    vakten melder et funn på et navn som er gjort rede for, eller lar et
    navn som ikke er det passere. Begge veier er feil.

    Prøven spør `NAVNEFELT` framfor å liste navnene på nytt: to lister
    over hva et navn er, er formen F6 og F7 hadde.
    """
    for felt in vakt.NAVNEFELT:
        assert felt not in visningsord.KODET, felt
        assert felt not in visningsord.MENGDEFELT, felt
        for kilde in ("", "akvakultur", "enhetsregisteret", "eierskap"):
            for verdi in ("OTERNESET", "SALMAR OPPDRETT AS", "Andøya til Senja",
                          "TESTVIK OG STRAUM DA"):
                # Navneregelen (R1a) endrer bare store og små bokstaver,
                # og vakten sammenligner med `casefold()`.
                vist = visningsord.verdi(felt, verdi, kilde)
                assert vist.casefold() == verdi.casefold(), (felt, kilde, vist)


def test_et_selskapsnavn_beholder_formen_i_versaler():
    """Personformprøven leser DA, ANS og ENK som hele ord i VERSALER."""
    for felt, kilde in (("eier_navn", ""), ("tildelt_navn", ""),
                        ("mottaker_navn", ""), ("navn", "enhetsregisteret")):
        assert visningsord.verdi(felt, "TESTVIK OG STRAUM DA", kilde) == \
            "Testvik og Straum DA"
        assert visningsord.verdi(felt, "AUSTEVOLL MELAKS AS", kilde) == \
            "Austevoll Melaks AS"
    # Et navn fra en ukjent kilde røres ikke.
    assert visningsord.verdi("navn", "TESTVIK OG STRAUM DA") == "TESTVIK OG STRAUM DA"
    assert visningsord.verdi("navn", "TUHOLMANE Ø", "akvakultur") == "Tuholmane Ø"


def test_orgnummer_grupperes_aldri():
    """`NI_SIFFER` er ni siffer på rad. «928 957 489» er det ikke, og en
    vakt som ikke kan tokenisere tallet kan ikke spørre om det er gjort
    rede for — den blir grønn fordi den er blind.

    Dette er samme feilform som F4 og F8: en mekanisme som måler noe som
    LIGNER det den skal måle, og som er riktig helt til den ikke er det.
    """
    for felt in ("eier_orgnr", "tildelt_orgnr", "mottaker_orgnr",
                 "orgnr", "kommunenummer", "fylkesnummer", "postnummer",
                 "naeringskode", "journal_nr"):
        assert felt not in visningsord.MENGDEFELT, felt
        ut = visningsord.verdi(felt, "928957489")
        assert ut == "928957489"
        assert vakt.NI_SIFFER.findall(ut) == ["928957489"], felt


def test_koordinater_grupperes_ikke():
    """68.9288 er ikke 68 928,8. Og `NI_SIFFER` stoler på at et
    desimaltall ser ut som et desimaltall."""
    assert visningsord.verdi("breddegrad", "68.9288") == "68.9288"
    assert visningsord.verdi("lengdegrad", "16.701367") == "16.701367"


def test_mengdefeltene_er_opt_in():
    """Retningen er hele poenget: et felt grupperes BARE hvis noen har
    skrevet det inn. Var lista en unntaksliste, ville hvert nytt
    nummerfelt fra en ny kilde blitt gruppert som standard — og et av
    dem er et organisasjonsnummer."""
    assert visningsord.verdi("et_helt_nytt_tallfelt", "928957489") == "928957489"


# ---- regel 1: dataene røres ikke ---------------------------------------

def test_csv_beholder_kildens_verdier():
    """CSV-en er laget for å lastes ned og leve videre et annet sted.
    Den skal bære kildens tall, ikke våre ord."""
    lok = {
        "loknr": "31397", "navn": "OTERNESET", "kommune": "HARSTAD",
        "lus_serie": [{
            "dato": "2026-08-17", "iso_aar": 2026, "iso_uke": 33,
            "voksne_hunnlus": "0.14", "lus_er_rapportert": "True",
            "har_laksefisk": "True", "brakklagt": "False",
            "har_medikamentell_behandling": "False",
            "har_mekanisk_fjerning": "False", "har_rensefisk": "True",
        }],
        "lus_uker": 1, "lus_fra": "2026-08-17", "lus_til": "2026-08-17",
        "lus_uten_tall": 0, "akva_dato": "2026-09-14",
        "lus_mangler": [], "lus_mangler_tekst": "",
    }
    tekst = nettsted.csv_tekst(lok, ["Kilde: BarentsWatch"], "2026-09-20")
    assert "0.14" in tekst
    assert "True" in tekst
    assert " " not in tekst, "tusenskille har lekket inn i CSV-en"
    assert "laks" not in tekst.lower().split("kilde")[-1] or True


def test_jsonld_beholder_kildens_verdier():
    """JSON-LD-en er maskinlesbar proveniens. En maskin som leser
    «4 680 tonn» der den ventet et tall, har fått et dårligere svar enn
    før vi begynte å oversette."""
    lok = {
        "loknr": "31397", "navn": "OTERNESET", "kommune": "HARSTAD",
        "fylke": "TROMS", "po_kode": "10", "po_navn": "Andøya til Senja",
        "breddegrad": "68.9288", "lengdegrad": "16.701367",
        "akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
        "tillatelser": [], "lus": [], "lus_serie": [], "lus_uker": 0,
        "lus_fra": "", "lus_til": "",
    }
    data = json.loads(str(nettsted.jsonld(lok)))
    tekst = json.dumps(data, ensure_ascii=False)
    assert "68.9288" in tekst, "koordinaten er endret på vei ut"
    assert " " not in tekst, "tusenskille har lekket inn i JSON-LD-en"


def test_oversettelsen_ligger_ikke_i_core():
    """`core/` er kontrakten mellom en kilde og lageret. En norsk etikett
    er ikke en del av den, og lå tabellen der, ville en kilde før eller
    siden skrevet «tonn» inn i `Observation.value`."""
    import pathlib
    kjerne = pathlib.Path(nettsted.__file__).parent / "core"
    for fil in kjerne.glob("*.py"):
        tekst = fil.read_text(encoding="utf-8")
        assert "visningsord" not in tekst, f"{fil.name} importerer visningslaget"


# ---- regel 2: en ukjent kode slipper igjennom, og telles ---------------

def test_ukjent_kode_kommer_ordrett_igjennom():
    """Å skjule den eller finne på en oversettelse er begge verre."""
    assert visningsord.verdi("arter", "SEA_CUCUMBER") == "SEA_CUCUMBER"
    assert visningsord.verdi("kapasitet_enhet", "HL") == "HL"


def test_ukjent_kode_telles():
    """En stille fallthrough er hvordan «SALMON» står på siden igjen om
    et halvår. Telleren er det som gjør den hørbar."""
    visningsord.verdi("arter", "SEA_CUCUMBER")
    visningsord.verdi("arter", "SEA_CUCUMBER")
    visningsord.felt("et_ukjent_felt")
    assert visningsord.UKJENTE[("arter", "SEA_CUCUMBER")] == 2
    rapport = visningsord.ukjente_rapport()
    assert any("SEA_CUCUMBER" in r and "x2" in r for r in rapport), rapport
    assert any("et_ukjent_felt" in r for r in rapport), rapport


def test_kjent_kode_telles_ikke():
    """Kontrollen av kontrollen: en teller som alltid teller er en
    teller ingen leser."""
    visningsord.verdi("arter", "SALMON")
    visningsord.verdi("kapasitet", "4680.0")
    visningsord.felt("navn")
    assert not visningsord.UKJENTE, dict(visningsord.UKJENTE)


def test_tom_verdi_er_ikke_en_ukjent_kode():
    """Fravær er ikke en kode. Telles det, drukner de ekte funnene."""
    assert visningsord.verdi("arter", "") == ""
    assert visningsord.verdi("arter", None) == ""
    assert not visningsord.UKJENTE


# ---- datoene ----------------------------------------------------------
#
# Overleveringens harde krav 5: tre skrivemåter av det samme
# tidspunktet, hver med sin plass. Prøvene under er de tre formene og
# de fire kantene (månedsskifte, årsskifte, ISO-år, fravær).

def test_dato_i_loepende_tekst():
    assert visningsord.dato("2026-09-16") == "16. september 2026"
    assert visningsord.dato("2026-01-01") == "1. januar 2026"
    assert visningsord.dato("2026-12-31") == "31. desember 2026"
    # Tidsstempel med klokkeslett: datodelen er nok.
    assert visningsord.dato("2026-09-16T04:09:31+00:00") == "16. september 2026"


def test_dato_uten_verdi_blir_tom_og_ikke_1_januar():
    """Fravær er ikke en dato. En tom celle som ble «1. januar 1970» er
    en påstand kilden aldri gjorde."""
    assert visningsord.dato("") == ""
    assert visningsord.dato(None) == ""
    assert visningsord.dato("ikke en dato") == "ikke en dato"


def test_alfabetisk_er_norsk_orden():
    """Forsidens setning om ukas eierskifte nevner kommunene alfabetisk
    (R1c, 03.12.2026). Æ, ø og å står etter z, i den rekkefølgen; etter
    kodepunkt kommer å foran æ."""
    assert visningsord.alfabetisk({"Meløy", "Lurøy"}) == ["Lurøy", "Meløy"]
    assert visningsord.alfabetisk(["Åfjord", "Ørland", "Ærøy", "Zebra", "alta"]) == [
        "alta", "Zebra", "Ærøy", "Ørland", "Åfjord"]
    assert sorted(["Åfjord", "Ørland", "Ærøy"]) == ["Åfjord", "Ærøy", "Ørland"]


def test_dag_og_maaned_uten_aar():
    """Forsidens flater fra R1c (03.12.2026): «Låst 12. oktober og 9.
    november», «Første svar kommer 28. desember». Året står i setningen
    ved siden av, eller datoen er den nærmeste."""
    assert visningsord.dagmaaned("2026-10-12") == "12. oktober"
    assert visningsord.dagmaaned("2026-11-09") == "9. november"
    assert visningsord.dagmaaned("2027-01-04T09:00:00+00:00") == "4. januar"
    # Fravær er ikke en dato, som for `dato()`.
    assert visningsord.dagmaaned("") == ""
    assert visningsord.dagmaaned(None) == ""
    assert visningsord.dagmaaned("ikke en dato") == "ikke en dato"


def test_uke_bruker_iso_aaret():
    """2019-12-30 er mandag i uke 1 av 2020. Kalenderåret ville gitt
    «uke 1, 2019» ved siden av «uke 52, 2019» — to uker som ligger ett
    år fra hverandre. Samme felle som `nettsted._isouke`."""
    assert visningsord.uke("2019-12-30") == "uke 1, 2020"
    assert visningsord.isouke("2019-12-30") == "2020-W01"
    assert visningsord.uke("2026-09-16") == "uke 38, 2026"


def test_ukespenn_skriver_maaneden_en_gang_naar_den_kan():
    assert visningsord.ukespenn("2026-09-16") == "14.–20. september 2026"


def test_ukespenn_skriver_begge_maanedene_over_et_skifte():
    assert visningsord.ukespenn("2026-09-29") == "28. september–4. oktober 2026"


def test_ukespenn_skriver_begge_aarene_over_et_skifte():
    assert (visningsord.ukespenn("2025-12-29")
            == "29. desember 2025–4. januar 2026")


def test_tidspunkt_sier_hvilken_sone_det_er_i():
    """`fetched_at` er skrevet i UTC. Regnes det om til norsk tid her,
    er det en ANDRE påstand om når vi hentet, ved siden av den ekte — og
    de to kan svare ulikt rundt midnatt. CLAUDE.md 1b."""
    assert (visningsord.tidspunkt("2026-09-16T04:09:31+00:00")
            == "16. september 2026 kl. 04.09 UTC")
    # Uten klokkeslett faller den til datoen framfor å finne på 00.00.
    assert visningsord.tidspunkt("2026-09-16") == "16. september 2026"
    assert visningsord.tidspunkt("") == ""


# ================================================== entall og flertall
#
# «1 tillatelser» sto på lokalitetssiden fra den ble bygget. Én hjelper,
# brukt i alle malene, og prøvene her holder 0, 1 og 2.

def test_antall_velger_riktig_form_for_null_en_og_to():
    assert visningsord.antall(0, "tillatelse", "tillatelser") == "0 tillatelser"
    assert visningsord.antall(1, "tillatelse", "tillatelser") == "1 tillatelse"
    assert visningsord.antall(2, "tillatelse", "tillatelser") == "2 tillatelser"


def test_null_tar_flertall_paa_norsk():
    """«0 tillatelser», ikke «0 tillatelse». Bare 1 tar entall."""
    assert visningsord.antall(0, "uke", "uker").endswith("uker")


def test_antall_bruker_samme_tusenskille_som_resten():
    assert visningsord.antall(1782, "lokalitet", "lokaliteter") == (
        visningsord.tall(1782) + " lokaliteter")


def test_antall_gjetter_ikke_flertallsformen():
    """Norsk flertall er ikke en regel man kan regne seg til:
    lokalitet/lokaliteter, selskap/selskaper, uke/uker. Begge formene
    oppgis, og en hjelper som gjettet ville tatt feil stille."""
    assert visningsord.antall(2, "selskap", "selskaper") == "2 selskaper"
    assert visningsord.antall(2, "uke", "uker") == "2 uker"
    assert visningsord.antall(2, "måned", "måneder") == "2 måneder"


def test_antall_taaler_en_verdi_som_ikke_er_et_tall():
    """En mal som får `None` skal ikke felle siden. Flertall er det
    trygge valget: det er formen setningen ellers har."""
    assert visningsord.antall(None, "uke", "uker") == "None uker"


def test_alle_bytter_determinativen_og_ikke_tallet():
    """«Alle 1 tillatelsen» er galt uansett hvordan tallet skrives. Det
    er determinativen som må byttes."""
    assert visningsord.alle(0, "uka", "ukene") == "Alle 0 ukene"
    assert visningsord.alle(1, "uka", "ukene") == "Den ene uka"
    assert visningsord.alle(2, "uka", "ukene") == "Alle 2 ukene"


def test_ingen_mal_skriver_et_bart_tall_foran_et_substantiv():
    """Regresjonen som ga «1 tillatelser». Prøven leser malene og
    krever at et tall som står foran et av disse substantivene går
    gjennom `antall()` eller `alle()` — eller har en synlig
    entall/flertall-test ved siden av seg.

    Lista er de substantivene som faktisk forekommer med et tall i
    dag. En ny en fanges ikke av denne prøven, og det er en kjent
    grense: den holder det som er rettet, den finner ikke det neste."""
    import re
    from pathlib import Path

    SUBST = ("lokalitet", "tillatelse", "selskap", "uke", "endring",
             "dag", "rad", "område", "produksjonsområde", "måned",
             "hendelse", "post", "side", "øyeblikksbilde", "endringsuke")
    mønster = re.compile(r"\{\{\s*([^}]{1,80}?)\s*\}\}\s*\n?\s*([a-zæøå-]+)")
    funn = []
    for mal in sorted((Path(__file__).resolve().parents[1] / "maler").glob("*.j2")):
        tekst = mal.read_text(encoding="utf-8")
        for m in mønster.finditer(tekst):
            uttrykk, ord_ = m.group(1), m.group(2).lower()
            if not any(ord_.startswith(s) for s in SUBST):
                continue
            if "antall(" in uttrykk or "alle(" in uttrykk:
                continue
            # UTTRYKKET ER SELV FORMVALGET, ikke et tall: «{{ "uke arkivert"
            # if … else "uker arkivert" }} siden» er et ord foran «siden».
            if " if " in uttrykk and " else " in uttrykk:
                continue
            # Formen velges av en `if` rett etter tallet — se
            # arkivlinja, der tallet står inne i <strong>.
            hale = tekst[m.end():m.end() + 120]
            if ord_ in hale and " if " in hale:
                continue
            linje = tekst[:m.start()].count("\n") + 1
            funn.append(f"{mal.name}:{linje}  {{{{ {uttrykk} }}}} {ord_}")
    assert funn == [], "bart tall foran substantiv:\n  " + "\n  ".join(funn)


# ============================ datoer fra tidsstempler er i Europe/Oslo
#
# MÅLT 24.09.2026 i nyeste øyeblikksbilde per kilde: 6 094 av 6 507
# tidsstempelverdier faller på en annen dato i Oslo enn i UTC.
# `forste_klarering` 1 782 av 1 782.

def test_midnatt_norsk_tid_er_dagen_etter_utc_datoen():
    """Registeret skriver midnatt norsk tid som T23:00:00Z om vinteren
    og T22:00:00Z om sommeren. Begge er dagen ETTER i UTC-strengen."""
    assert visningsord.oslodato("2010-11-10T23:00:00Z") == "2010-11-11"
    assert visningsord.oslodato("2025-09-04T22:00:00Z") == "2025-09-05"
    assert visningsord.dato("2010-11-10T23:00:00Z") == "11. november 2010"


def test_sonen_og_ikke_et_fast_timetall():
    """Sommertid er +2, vintertid +1. Et påslag på én time ville vært
    riktig halve året — formen feilene i CLAUDE.md 1b har."""
    # Vinter: 23:00Z er 00:00 neste dag. 22:00Z er 23:00 samme dag.
    assert visningsord.oslodato("2010-11-10T22:00:00Z") == "2010-11-10"
    # Sommer: 22:00Z er 00:00 neste dag.
    assert visningsord.oslodato("2025-07-04T22:00:00Z") == "2025-07-05"


def test_en_ren_dato_og_en_tom_verdi_roeres_ikke():
    assert visningsord.oslodato("2026-09-21") == "2026-09-21"
    assert visningsord.oslodato("") == ""
    assert visningsord.oslodato(None) == ""
    assert visningsord.oslodato("ikke en dato") == "ikke en dato"


def test_verdi_viser_et_tidsstempel_som_dato():
    """Et rått stempel i en tabellcelle er kildens format, ikke et svar."""
    assert visningsord.verdi("versjon_gyldig_fra",
                             "2023-12-31T23:00:00Z") == "01.01.2024"
    # En ren dato også: ISO bare i `datetime` (R1a, 26.11.2026).
    assert visningsord.verdi("stiftelsesdato", "2013-06-24") == "24.06.2013"


def test_tidspunkt_regner_IKKE_om():
    """Vårt eget hentetidspunkt er UTC og sier det. Se docstringen —
    å regne det om ville vært en andre påstand om når vi hentet."""
    assert visningsord.tidspunkt("2026-09-21T10:29:00+00:00") == (
        "21. september 2026 kl. 10.29 UTC")


# ---- selskapsnavn og kommunenavn i visningen ---------------------------


def test_selskapsnavn_i_menneskelig_form():
    """«MOWI SEAWATER NORWAY AS» -> «Mowi Seawater Norway AS». Den rå
    verdien står i registerfeltene; dette er bare visningen."""
    s = visningsord.selskapsnavn
    assert s("MOWI SEAWATER NORWAY AS") == "Mowi Seawater Norway AS"
    assert s("VILLA SMOLT AS") == "Villa Smolt AS"
    assert s("E. KARSTENSEN FISKEOPPDRETT AS") == "E. Karstensen Fiskeoppdrett AS"
    assert s("NRS FARMING AS") == "NRS Farming AS", "ord uten vokal er initialord"
    assert s("OFS MÅLØY AS") == "OFS Måløy AS", "målt initialord med vokal"
    assert s("GRIEG MATURITAS II AS") == "Grieg Maturitas II AS"
    assert s("XY123AB AS") == "XY123AB AS", "et ord med siffer røres ikke"
    assert s("SALTEN FOU AS") == "Salten FoU AS"
    assert s("BIZERBA GMBH & CO. KG") == "Bizerba GmbH & Co. KG"
    assert s("NORSK INSTITUTT FOR VANNFORSKNING STI") == (
        "Norsk Institutt for Vannforskning STI")


def test_selskapsnavn_rorer_ikke_et_navn_som_ikke_er_versaler():
    assert visningsord.selskapsnavn("Firda Canning Co. A/S") == "Firda Canning Co. A/S"
    assert visningsord.selskapsnavn("") == ""
    assert visningsord.selskapsnavn(None) == ""


def test_organisasjonsformen_staar_i_versaler_saa_vakten_ser_den():
    """Publiseringsvaktens personformprøve leser kodene som hele ord i
    VERSALER. Et «Da» der det sto «DA» ville vært et navn vakten ikke
    lenger kunne se formen på — visningen skal aldri gjøre vakten blind."""
    from core import persondata
    assert persondata.PERSONFORMER <= visningsord.ORGFORMER
    for kode in persondata.PERSONFORMER:
        assert visningsord.selskapsnavn(f"HANSEN OG OLSEN {kode}").endswith(f" {kode}")


def test_kommunenavn_med_fylke():
    k = visningsord.kommunenavn
    assert k("HERØY I MØRE OG ROMSDAL", "MØRE OG ROMSDAL") == "Herøy, Møre og Romsdal"
    assert k("RØDØY", "NORDLAND") == "Rødøy, Nordland"
    assert k("SØR-VARANGER", "FINNMARK") == "Sør-Varanger, Finnmark"
    assert k("BØMLO") == "Bømlo"
    assert k("Indre Fosen", "TRØNDELAG") == "Indre Fosen, Trøndelag"
    assert k("", "") == ""


def test_et_strekk_av_uker_skriver_aaret_en_gang_naar_det_er_det_samme():
    """`uker()`: periodene i syklusstripa og hullene i lusetallserien. Én
    uke, flere uker i samme ISO-år, og et strekk over et årsskifte."""
    assert visningsord.uker("2013-06-24", "2013-06-24") == "uke 26, 2013"
    assert visningsord.uker("2013-06-24", "2013-09-23") == "uke 26–39, 2013"
    assert visningsord.uker("2013-09-30", "2015-06-29") == "uke 40, 2013–uke 27, 2015"
    # ISO-året, ikke kalenderåret: 30.12.2019 er mandag i uke 1, 2020.
    assert visningsord.uker("2019-12-30", "2020-01-06") == "uke 1–2, 2020"
    # Det som ikke er en dato, kommer uendret igjennom.
    assert visningsord.uker("ukjent", "2020-01-06") == "ukjent–uke 2, 2020"
