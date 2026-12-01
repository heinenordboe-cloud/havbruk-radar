"""Helsesjekk mellom kjøringer.

Det farligste feilmodus i dette systemet er ikke at noe krasjer.
Det er at én kilde slutter å levere, feilen isoleres pent, jobben
går grønt, og du oppdager i februar at du mangler ni uker med data.

Derfor: vi husker forrige kjøring, og så lenge en aktiv kilde feiler,
avsluttes jobben med feilkode. Hver uke, ikke bare den første. Da
sender GitHub deg e-post helt til det er fikset.

Det gjelder også en kilde som aldri har lykkes. Regelen het tidligere
"har fungert før, feiler nå", med den begrunnelsen at en nyskrevet
kilde er en du sitter og ser på. Den antakelsen falt i det øyeblikket
kilder kunne legges til uten at noen satt ved tastaturet når cron
fyrte: en kilde som aldri kom i drift feilet da i det uendelige med
exit 0. Meldingen skiller mellom de to, konsekvensen gjør ikke.

Alternativet — å varsle kun ved overgangen fungerte->feiler — gir
nøyaktig feilmodusen beskrevet over, bare forskjøvet én uke: mister
du den ene e-posten, er alt grønt igjen mens datatapet fortsetter.

Nedetid er ikke den eneste stille feilen. Endrer kilden et feltnavn,
finner parse() det ikke, og returnerer 20 % av observasjonene den
pleier — ingen exception, r.ok forblir True, jobben er grønn. Derfor
måler volumvakten nedenfor antall observasjoner mot et REFERANSENIVÅ,
og bruker samme "nede"-mekanisme til å be om tilsyn ved et stort fall.

Referansenivået er det siste volumet som ble godkjent som friskt, og
det lagres her i health.json — ikke i forrige snapshot. Grunnen er
avsnittet over: sammenlignet vakten mot forrige snapshot, ville det
ødelagte tallet blitt neste ukes normal, alarmen ville fyrt én uke og
så tiet mens datatapet fortsatte. Referansen står stille til noen
bevisst godtar et nytt nivå (se godta_volum), så alarmen fyrer hver
uke til nivået er tilbake eller kvittert ut.

Fra 31.08.2026 fyrer den som en ::warning:: og ikke som en rød jobb.
Grunnen er nettopp at den ikke nullstiller seg: en alarm som står til
noen kvitterer den ut, rødlyser hver uke uansett hva som skjedde DENNE
uka, og en status som alltid er rød leses ikke. Se
docs/beslutninger/2026-08-31-tilsyn-feiler-ikke-jobben.md.

Av samme grunn er referansen IKKE et rullende snitt. Et snitt lar en
gradvis degradering flytte referansen nedover med seg — samme feil i
sakte film, bare vanskeligere å få øye på.

Bevisst asymmetrisk: en ØKNING varsler ikke her. Den sletter ingen
historikk (det er tapet av historikk denne fila finnes for å hindre),
og er allerede synlig andre steder — diff.compare() flagger hver ny
entitet, og endringer.height havner i commit-tittelen du leser på
telefonen. En stille dobling fins ikke; en stille halvering gjør.

Referansen er derfor et HØYVANNSMERKE: et friskt volum over referansen
løfter den med seg, men et volum under den senker den aldri — heller
ikke når det er innenfor terskelen. Senket den seg, ville et fall på
8 % i uka passert hver gang, og kilden kunne drive til 43 % av
opprinnelig volum uten ett varsel. Eneste vei ned er godta_volum().

Tredje stille feil, og den dyreste så langt: feltvakten under teller
RADER per felt. Den fanger at et felt slutter å komme. Den fanger ikke
at feltet fortsetter å komme og slutter å si noe. `har_rensefisk`
leverte 1777 rader hver uke fra 2023-04-24 og var `False` i hver eneste
én — 171 uker, uten et pip. `har_medikamentell_behandling`: 89 uker.

Derfor _vurder_innhold() ved siden av _vurder_felter(). Den måler hvor
mange rader som IKKE har feltets vanligste verdi, mot en normal bygget
av hele historikken og lagret append-only utenfor denne fila. Se
core/feltnormal.py — også for hvorfor normalen IKKE kan bo her: en
referanse som skrives om hver kjøring var nettopp det som festet
dødsleiet til har_rensefisk som normaltilstand.
"""

from __future__ import annotations

import json
from datetime import date
from typing import TYPE_CHECKING

from core import config
from core import feltnormal
from core import snapshot
from core.paths import HEALTH_PATH  # noqa: F401

if TYPE_CHECKING:                       # pragma: no cover
    # Kun for typene. Importeres den på ekte, blir det importsyklus:
    # runner må lese health.json for å vite når en kilde sist lyktes
    # (se dager_siden_ok), og health importerte runner for ett
    # annoteringsnavn. `from __future__ import annotations` gjør
    # annoteringene til strenger, så navnet trengs aldri ved kjøring.
    from core.runner import Result

# Aksepter opptil 10 % fall fra referansenivået før jobben felles.
# Ikke utledet fra reell uke-til-uke-varians — vi har bare fem
# kjøringer fra samme dag, og de sier 0 % (ventet: registrene beveger
# seg ikke i løpet av noen timer). Tallet er en start, ikke en måling
# — juster når ekte ukesvarians er observert.
STANDARD_MIN_ANDEL = 0.90


class Varsel(str):
    """Et tilsynsvarsel som også vet hva det er et varsel OM.

    Tekst som før overalt der lista leses — run.py, Annotations, issuen,
    prøvene — men med kilden, feltet, prøven og den målte verdien ved
    siden av, så et kjent funn kan kjennes igjen uten å lese teksten på
    nytt (CLAUDE.md 1b-2: et mål som LIGNER det vi vil vite).

        prove   "gulv", "nullstrekk" eller "stille"
        felt    None for en prøve av hele kilden ("stille")
        verdi   det kvitteringen sammenlignes med: minoriteten for gulv,
                toppverdien for et tomt felt, raw_hash for stille
    """

    def __new__(cls, tekst: str, kilde: str, felt: str | None, prove: str,
                verdi) -> "Varsel":
        v = super().__new__(cls, tekst)
        v.kilde, v.felt, v.prove, v.verdi = kilde, felt, prove, verdi
        return v


def _min_andel(kilde: str) -> float:
    """Terskel per kilde fra config.yml, med STANDARD_MIN_ANDEL som fallback.

    Ingen kilde har i dag en egen verdi — akvakultur (48k) og
    enhetsregisteret (27k) kan ha ulik naturlig varians, men det
    finnes ingen data ennå til å begrunne ulike tall. Overstyr i
    config.yml (kilder.<navn>.min_observasjoner_andel) den dagen det
    faktisk viser seg nødvendig.
    """
    return config.get(f"kilder.{kilde}.min_observasjoner_andel", STANDARD_MIN_ANDEL)


def _vurder_volum(kilde: str, antall: int, gammel: dict) -> tuple[int, int, str | None]:
    """Returnerer (ny referanse, ny lav-strekk, varsel eller None).

    Referansen står stille så lenge volumet er for lavt. Det er hele
    poenget: da måles neste uke mot det samme friske nivået, og
    alarmen fyrer på nytt i stedet for å godta det ødelagte tallet
    som normal.
    """
    referanse = gammel.get("volum_referanse")
    strekk = gammel.get("volum_lavt_paa_rad", 0)

    # Første kjøring for kilden: etabler nivået, ikke varsle. Det finnes
    # ikke noe å sammenligne mot, og et varsel her ville bare vært støy
    # i den ene situasjonen du uansett sitter og ser på skjermen.
    #
    # MEN IKKE MED NULL. En tom første kjøring satte referansen til 0 fram
    # til 06.10.2026, og `not referanse` over er da sant for alltid: vakten
    # sammenlignet aldri igjen før kilden leverte noe. Referansen står
    # ukjent (None) til kilden har levert minst én rad.
    if not referanse:
        return (antall or None), 0, None

    andel = antall / referanse
    if andel < _min_andel(kilde):
        strekk += 1
        # «kjøring», ikke «uke». Strekket telles opp én gang per KJØRING
        # som ser et lavt volum, og det er ikke én kjøring per uke:
        # mandagens innsamling og tirsdagens gjenkjøring er to, og en
        # manuell kjøring er en tredje. «uke 3» om tre kjøringer samme uke
        # sier at bruddet har stått i tre uker, og den som leser varselet
        # gjør et helt annet anslag av hvor gammelt problemet er.
        #
        # Samme form som F4 og F8: en enhet som LIGNER den vi målte, og
        # som stemmer i akkurat de ukene der det bare ble kjørt én gang.
        return referanse, strekk, (
            f"{kilde} (volum {andel:.0%} av referanse {referanse}: "
            f"{antall} observasjoner, kjøring {strekk})"
        )

    # Friskt. Referansen er et HØYVANNSMERKE: den følger med opp, men
    # aldri ned. `max` er hele forskjellen på en vakt og et rullende
    # snitt.
    #
    # Uten max blir siste friske verdi den nye referansen, også når den
    # er lavere. Da måles neste uke mot et allerede senket nivå, og en
    # kilde som mister 8 % i uka passerer terskelen hver eneste gang:
    # målt over ti uker havnet den på 43 % av opprinnelig volum uten ett
    # varsel. Det er nøyaktig degraderingen i sakte film som docstringen
    # over sier vakten ikke skal tillate.
    #
    # Skal referansen ned, er det --godta-volum som gjør det. Det er
    # også den eneste veien ned, og det er meningen.
    return max(antall, referanse), 0, None


def ufullstendig(kilde: str, antall: int, tilstand: dict | None = None) -> str:
    """Merket snapshotet skal bære: «ja», «nei», eller tom streng.

    SAMME vurdering som volumvakten gjør i `oppdater()`, mot samme
    referanse — men spurt FØR snapshotet skrives, så merket kan stå på
    radene (snapshot.SCHEMA, `ufullstendig`). `oppdater()` kjører etter
    skrivingen og kan ikke merke noe; den varsler, og varselet står som
    før.

    Tom streng når volumvakten ikke kan svare: ingen referanse ennå, eller
    ingen rader (da skrives heller ikke noe snapshot). Fraværet av en dom
    er ikke en dom (CLAUDE.md 1b-7) — snapshotet leses da som før.

    MALING-DRIFT F3.1 er grunnen: en halv sjøtemperaturkropp ga 1 355 av
    2 733 rader, `ok=True`, og et snapshot som gjorde 532 lokaliteter
    «borte» og samme 532 «ny» uka etter.
    """
    gammel = (les() if tilstand is None else tilstand).get(kilde, {})
    if not antall or not gammel.get("volum_referanse"):
        return ""
    return "ja" if _vurder_volum(kilde, antall, gammel)[2] else "nei"


def _vurder_felter(
    kilde: str, felt_naa: dict[str, int], gammel: dict
) -> tuple[dict, str | None]:
    """Returnerer (ny feltreferanse, varsel eller None).

    Volumvakten måler totalen per kilde, og det er for grovt til å se et
    enkelt felt forsvinne. Målt på akvakultur 17.08.2026: 29 felter,
    største enkeltfelt 1779 av 48236 rader = 3,7 %. Terskelen er 10 %, så
    INGEN enkeltfelt kan utløse volumvakten — et felt kan slutte å komme
    hver uke i det uendelige mens jobben er grønn. Det er SCHEMA-buggen i
    mindre skala, og SCHEMA-buggen er grunnen til at vakten finnes.

    Bevisst smal: varsler kun når et felt som FANTES i referansen har null
    rader nå. Ingen prosentterskel per felt — det finnes ingen ukesvarians
    å kalibrere mot ennå, og felt varierer legitimt (prodomraade_* finnes
    for 970 av 1779 lokaliteter).

    Referansen er et høyvannsmerke, som volumreferansen: den stiger med
    nye og voksende felter, men et felt som forsvinner beholder tallet
    sitt. Derfor fyrer varselet på nytt hver uke til feltet er tilbake
    eller kvittert med godta_felt().
    """
    referanse = dict(gammel.get("felt_referanse") or {})

    # Ingen observasjoner denne kjøringen: ikke rør referansen. Kilden er
    # enten nede eller tom, og begge deler er volumvaktens bord. Uten
    # dette ville hvert eneste felt blitt meldt borte samtidig.
    if not felt_naa:
        return referanse, None

    borte = sorted(
        felt for felt, antall in referanse.items()
        if antall > 0 and felt_naa.get(felt, 0) == 0
    )

    for felt, antall in felt_naa.items():
        referanse[felt] = max(antall, referanse.get(felt, 0))

    if borte:
        return referanse, (
            f"{kilde} (felt borte: {', '.join(borte)} — fantes forrige "
            f"kjøring, null rader nå)"
        )
    return referanse, None


def _gulv_margin(kilde: str) -> float | None:
    """Erklært margin for en kilde med for tynt grunnlag. None = ingen.

    Dette er den ene terskelen i repoet som IKKE er målt, og det står
    her fordi den ikke kan måles: en kilde med to observasjoner har per
    definisjon ikke levert data å utlede en margin av.

    Forsøket er gjort. Målt over lusetall og sjotemperatur, som har 761
    uker: for vinduer på to observasjoner er medianfallet under gulvet
    de neste 52 ukene 11 %, p90 er 79 %. En margin som absorberer det
    ville sluppet gjennom et hvilket som helst realistisk innholdstap.
    Og de to unge kildene ligner ikke på hverandre engang: akvakultur
    var helt uendret i 27 av 28 feltoverganger på en uke, mens
    enhetsregisteret svingte 35 % i median og 261 % på det meste.

    Å velge et tall som får de tre prøvene i verifiseringen til å gå
    opp ville vært å utlede terskelen av testen den skal bestå —
    nøyaktig fella CLAUDE.md 1b-4 navngir. Derfor er standarden ingen
    margin, og gulvet forblir None til historikken finnes.

    Setter eieren `kilder.<navn>.gulv_margin` likevel, er det en
    erklært vurdering med et navn på: «jeg vet at denne kilden er
    stabil, og et fall over X er unormalt». Den påstanden kan et
    menneske stå inne for. En måling kan den ikke.
    """
    verdi = config.get(f"kilder.{kilde}.gulv_margin", None)
    return float(verdi) if verdi is not None else None


def _vurder_innhold(
    kilde: str, innhold_naa: dict[str, dict], gammel: dict, normal: dict,
    observed_at: str = "", historikk=None, samme_kropp: bool = False,
) -> tuple[dict, list[str]]:
    """Returnerer (nye nullstrekk, varsler). Ser INNHOLD, ikke levering.

    `_vurder_felter` over spør «kom feltet». Denne spør «sa det noe».
    De to er ikke samme spørsmål, og forskjellen kostet 171 uker:
    `har_rensefisk` leverte 1777 rader hver uke fra 2023-04-24 og var
    `False` i hver eneste én. Radetellingen så en full kolonne.

    Målet er `minoritet` — rader som ikke har feltets vanligste verdi.
    Se core/feltnormal.py for hvorfor det og ikke «antall True».

    To uavhengige prøver, og de fanger ulike ting:

    * **Under gulvet.** Feltet bærer mindre innhold enn det noen gang
      har gjort i historikken normalen ble bygget av. Fyrer straks.
    * **Nullstrekk.** Feltet har vært helt tomt i flere kjøringer på rad
      enn terskelen. Nødvendig fordi null er en HELT normal uke for et
      lite felt — `har_ila` har 22 nulluker i historikken, `har_pd` 33.
      Det er strekket, ikke uka, som skiller en stille uke fra et dødt
      felt.

      Grensa er flat og bruker IKKE feltets eget `normalt_nullstrekk`
      som unntak, selv om tallet lagres. Grunnen er målt: hvert eneste
      nullstrekk over 13 uker i 761 uker historikk er enten en oppstart
      (har_pd 33 uker i 2012, har_ila 22 uker i 2012–13) eller et
      dødsfall. Ingen av dem er «normalt». Verre: `har_medikamentell_
      behandling` har et 45-ukers strekk i historikken som ER dødsfallet,
      og et unntak utledet av det ville gjort vakten blind for nettopp
      den feilen den finnes for. Tallet står i normalen som kontekst til
      den som leser alarmen, ikke som fribillett.

    Et felt med `dodt_fra` i normalen er MÅLT dødt utenfra. Det prøves
    omvendt: strekket føres, men varsler ikke, og feltet varsler når det
    får innhold igjen. Det er ikke en fribillett etter forrige avsnitt:
    unntaket kommer fra en måling mot en annen kilde, ikke fra strekket,
    og det fanger nettopp det strekket ikke kan fange etter et dødsfall.

    Uten en etablert normal gjøres ingenting. En alarm på et grunnlag vi
    ikke har er støy, og støy er det som får folk til å slutte å lese
    alarmer. `--bygg-feltnormal` etablerer grunnlaget.

    Det gjelder også per FELT: er `gulv` None, hviler normalen på for få
    observasjoner til at «laveste noensinne» betyr noe, og gulvprøven
    hoppes over. Strekkprøven går som før — den trenger ikke spredning,
    bare tid. Se feltnormal.MIN_DATOER_FOR_GULV.

    Strekket telles i DATOER, ikke i kjøringer. Kjøres run.py to ganger
    samme dag — en rekjøring etter en feil, en manuell kontroll — er det
    fortsatt én innsamling, og feltet har ikke vært tomt to ganger. Uten
    det ville en kilde som kjøres om igjen nådd grensa på en brøkdel av
    tida, og «13» betydd noe forskjellig for hver kilde.

    ÉN VERDI FRA FØRSTE SNAPSHOT, fra 09.11.2026 (#17). Når strekket når
    grensa, spørres historikken før varselet går: har feltet hatt én og
    samme verdi i hvert snapshot fra det første, har det aldri skilt rader
    og har ikke sluttet å si noe. Da varsler det bare når verdien endres
    — hele kolonnen til en annen verdi, eller noen rader. Et felt som har
    hatt flere verdier og blir konstant, varsler som før. Se
    `feltnormal.konstante()`.

    Hullet, sagt rett ut: et felt som er dødt fra sin første kjøring,
    kan ikke skilles fra et som er konstant av natur, og varsler ikke.

    `historikk` er en funksjon som gir (dato, ramme) for kilden, eldst
    først; bare datoer FØR `observed_at` brukes. Den kalles bare når et
    varsel avhenger av svaret, så en kilde med 761 uker leses ikke hver
    kjøring. None = ingen historikk, og regelen er den gamle.

    ÉN KROPP ER ÉN OBSERVASJON, fra 01.12.2026 (økt T1). `samme_kropp`
    er sant når kjøringen fikk byte for byte samme råsvar (`raw_hash`) som
    sist vakten talte kilden. Da er det ingen ny observasjon, og strekket
    står stille som ved en rekjøring samme dag. `romming` leverte samme
    kropp, 42e2edf5…, i alle 14 snapshots fra 03.09 til 30.11, og tre
    felter nådde «tomt 13 kjøringer på rad» av én eneste observasjon
    talt 13 ganger. Strekket teller hvor lenge feltet har vært tomt i
    VERDEN, og en uendret kropp sier ingenting nytt om det. At kilden
    selv står stille, er et annet spørsmål, med egen prøve:
    `_vurder_stille`.

    Sammenlignet med kroppen vakten sist TALTE (`innhold_raw_hash` i
    health.json), ikke med snapshotet på forrige dato. For `romming` er
    forrige dato før 07.09 årsfila 2025-12-31 fra backfillen 03.09, med
    samme kropp — men backfillen rører ikke health.json (`historisk`), så
    vakten hadde aldri talt den. Sammenlignet med datoen ville kroppen
    aldri blitt talt i det hele tatt. Ukjent hash (tom streng) teller som
    ny kropp: en kjøring vi ikke kan skille fra forrige, telles som før.
    """
    strekk = dict(gammel.get("innhold_nullstrekk") or {})
    if not innhold_naa:
        return strekk, []            # kilden er nede: volumvaktens bord

    konstant: dict[str, str | None] | None = None

    def fast_verdi(felt: str) -> str | None:
        nonlocal konstant
        if konstant is None:
            tidligere = [(d, r) for d, r in (historikk() if historikk else [])
                         if not observed_at or d < observed_at]
            konstant = feltnormal.konstante(tidligere)
        return konstant.get(felt)

    # Har vi allerede talt denne datoen? Da er dette en rekjøring, og
    # strekket står stille — men prøvene under kjøres likevel, så en
    # rekjøring fortsatt rapporterer det som er galt.
    talt_for = bool(observed_at) and gammel.get("innhold_strekk_dato") == observed_at
    # Samme kropp som sist: heller ingen ny observasjon. Se docstringen.
    talt_for = talt_for or samme_kropp

    felter = (normal.get("kilder") or {}).get(kilde) or {}

    # Et dødsfall MÅLT UTENFRA arves på nytt når en ny referanse tas i
    # bruk. Strekket i health.json er talt mot normalen som gjaldt da;
    # vet den nye at feltet døde tidligere — som at har_medikamentell_
    # behandling døde i januar 2024 og ikke i november — er det fila som
    # vet hvor lenge feltet har vært tomt, ikke tellingen vi gjorde uten
    # å vite det. Uten dette ville `dodt_fra` bare endret en fil ingen
    # vakt leste.
    #
    # Bare felter med `dodt_fra`. Målt 09.10.2026: en full arv ville også
    # løftet romming.antall_forbehold og gjenfangst_forbehold fra 5 til
    # 15, fordi historikken har datoer health.json aldri talte. Det kan
    # være riktig, men det er et annet spørsmål enn dødsdatoen, og en ny
    # referanse skal ikke stille det i forbifarten.
    #
    # Mangler stempelet, vet vi ikke hvilken normal strekket ble talt
    # mot, og et felt med `dodt_fra` arves også da. Det er tilfellet
    # 09.10.2026: referansen med dødsdatoen ble lagt inn før noen kjøring
    # hadde stemplet health.json, og uten arven ville første kjøring
    # stemplet den nye fila og telt videre fra 95.
    forrige_normal = gammel.get("innhold_normal")
    if normal.get("fil") and forrige_normal != normal["fil"]:
        for felt, n in felter.items():
            if n.get("dodt_fra"):
                strekk.pop(felt, None)

    grense = config.get(f"kilder.{kilde}.maks_nullstrekk",
                        normal.get("maks_nullstrekk",
                                   feltnormal.STANDARD_MAKS_NULLSTREKK))
    margin = _gulv_margin(kilde)

    varsler = []
    for felt, tall in sorted(innhold_naa.items()):
        n = felter.get(felt)
        minoritet = tall.get("minoritet", 0)

        # Strekket telles for ALLE felter, også de normalen ikke kjenner.
        # Da er tallet klart den dagen normalen bygges, i stedet for å
        # starte på null da.
        #
        # Første gang et felt telles, arves strekket fra normalens
        # `dodt_naa`. Uten det ville et felt som har vært tomt i 171 uker
        # begynt på null når vakten ble tatt i bruk, og trengt 13 nye uker
        # på å si fra om noe som har vart i tre år.
        forrige_strekk = strekk.get(felt, n.get("dodt_naa", 0) if n else 0)
        if talt_for:
            strekk[felt] = forrige_strekk if minoritet == 0 else 0
        else:
            strekk[felt] = forrige_strekk + 1 if minoritet == 0 else 0

        if n is None:
            continue                 # ingen normal for dette feltet ennå

        # ET DØDSFALL MÅLT UTENFRA VARSLER IKKE PÅ STREKKET. Fra
        # 12.10.2026, etter DELVIS-kjøringen samme dag: begge feltene i
        # `dodt_fra` var målt døde hos kilden (MALING-FUNN-OKTOBER F4.6,
        # MALING-MATTILSYNET-API punkt 4), og alarmen sa bare det vi
        # visste. `--godta-felt` nullstilte strekket, og etter 13 uker
        # ville den kommet tilbake med samme beskjed.
        #
        # Spørsmålet om et slikt felt er ikke lenger «har det vært tomt
        # for lenge», men «er det fortsatt dødt». Strekket telles og
        # føres i health.json som før; det som varsler, er at feltet
        # VÅKNER: en rad med en annen verdi, eller at hele kolonnen har
        # skiftet til en annen verdi enn den den døde på. Grensa for
        # strekket er urørt for alle andre felt.
        dod = n.get("dodt_fra")
        if dod:
            topp = tall.get("toppverdi")
            dod_verdi = n.get("dod_verdi")
            skiftet = (dod_verdi is not None and topp is not None
                       and str(topp) != str(dod_verdi))
            if minoritet > 0 or skiftet:
                hva = (f"{minoritet} av {tall['rader']} rader er ikke «{topp}»"
                       if minoritet > 0 else
                       f"alle {tall['rader']} rader er «{topp}», feltet døde "
                       f"på «{dod_verdi}»")
                varsler.append(
                    f"{kilde}.{felt} (regnet som dødt fra {dod} etter "
                    f"dodt_fra, men har innhold igjen: {hva} — feltet har "
                    f"våknet)")
            continue

        # Gulvet er None når normalen hviler på for få observasjoner til
        # at «laveste noensinne» betyr noe. Da hoppes gulvprøven over —
        # feltet er ikke uten tilsyn, for strekkprøven gjelder fortsatt.
        #
        # `gulv_margin` i config gjenåpner prøven for en slik kilde, mot
        # det som FAKTISK ble observert, med en margin eieren erklærer.
        # Den er en VURDERING og ikke en måling — se _gulv_margin() — og
        # skal derfor settes bevisst per kilde, aldri som standard.
        gulv = n.get("gulv")
        if gulv is None and margin is not None:
            sett = n.get("laveste_sett")
            if sett is not None:
                gulv = int(sett * (1 - margin))
        under_gulvet = gulv is not None and minoritet < gulv

        if under_gulvet:
            varsler.append(Varsel(
                f"{kilde}.{felt} (innhold {minoritet} under gulvet "
                f"{gulv} — laveste på {n.get('uker', '?')} uker; "
                f"{tall['rader']} rader leveres fortsatt)",
                kilde, felt, "gulv", minoritet))
        elif strekk[felt] >= grense or (minoritet > 0 and forrige_strekk >= grense):
            fast = fast_verdi(felt)
            if fast is None:
                if minoritet == 0:
                    varsler.append(Varsel(
                        f"{kilde}.{felt} (tomt {strekk[felt]} kjøringer på rad, "
                        f"grense {grense}; {tall['rader']} rader leveres fortsatt, "
                        f"alle «{tall['toppverdi']}»)",
                        kilde, felt, "nullstrekk", tall["toppverdi"]))
            elif minoritet > 0 or str(tall["toppverdi"]) != fast:
                naa = (f"{minoritet} av {tall['rader']} rader er noe annet"
                       if minoritet > 0 else
                       f"alle {tall['rader']} rader er «{tall['toppverdi']}»")
                varsler.append(
                    f"{kilde}.{felt} («{fast}» i hvert snapshot fra det "
                    f"første; nå er {naa} — verdien har endret seg)")

    return strekk, varsler


def dager_samme_kropp(kilde: str, kropp: str, observed_at: str) -> int:
    """Hvor mange dager kilden har sendt akkurat denne kroppen.

    Fra den første hentingen i den ubrutte rekka av snapshots med samme
    `raw_hash`, talt bakover fra den nyeste, til kjøredatoen. Lest av
    snapshotene og ikke av health.json: en teller i health.json ville
    startet på null den dagen prøven ble tatt i bruk, og vært blind i
    like mange dager som grensa. Snapshotene vet hvor lenge kroppen har
    stått stille, også for dager før denne koden fantes (CLAUDE.md 1b-3).

    Rekkefølgen er `fetched_at` — når VI fikk kroppen — og ikke
    filnavnets dato. For romming ligger årsfilene 2016–2026 med
    `observed_at` 31.12 og samme henting 03.09, og filnavnet ville satt
    2026-12-31 nyest.

    0 når kroppen ikke finnes i noe snapshot, eller hashen er ukjent.
    """
    if not kropp:
        return 0
    hentinger = []
    for dato in snapshot.datoer(kilde):
        for _, ramme in snapshot.versjoner(kilde, dato):
            hentet = snapshot.fetched_at_i(ramme)
            if not hentet or "raw_hash" not in ramme.columns:
                continue
            h = ",".join(sorted(x for x in ramme["raw_hash"].unique().to_list() if x))
            hentinger.append((hentet, h))
    forste = None
    for hentet, h in sorted(hentinger, reverse=True):
        if hentet[:10] > observed_at:
            continue
        if h != kropp:
            break
        forste = hentet
    if forste is None:
        return 0
    return (date.fromisoformat(observed_at) - date.fromisoformat(forste[:10])).days


def _vurder_stille(kilde: str, kropp: str, observed_at: str) -> Varsel | None:
    """Varsel når kilden har sendt samme kropp lenger enn grensa.

    Motstykket til `samme_kropp` i _vurder_innhold. Den regelen gjør at en
    frossen kilde aldri varsler gjennom innholdsvakten: strekket står
    stille så lenge kroppen er lik, også om den er lik i et år. Et varsel
    skal ikke slås av uten at signalet kommer fram et annet sted, og dette
    er det stedet. Spørsmålet er et annet: ikke «har feltet vært tomt for
    lenge», men «har kilden sluttet å oppdatere seg».

    Grensa er `kilder.<navn>.maks_stille_dager` og MÅLES per kilde. Uten
    den gjøres ingenting: en kilde som skal stå stille (et vedtak, en
    forskrift) har ingen grense å bryte, og en standard ville vært et
    gjett. Se config.yml for hvordan rømmingens 64 er målt.
    """
    grense = config.get(f"kilder.{kilde}.maks_stille_dager", None)
    if grense is None or not kropp:
        return None
    dager = dager_samme_kropp(kilde, kropp, observed_at)
    if dager > int(grense):
        return Varsel(f"{kilde}: samme kropp i {dager} dager, grense {grense}",
                      kilde, None, "stille", kropp)
    return None


PROVER = ("gulv", "nullstrekk", "stille")
_PAAKREVD = ("kilde", "prove", "kvittert", "grunn", "sak", "til")


def _som_dato(verdi) -> date | None:
    """YAML gir `date` for 2027-01-11 og `str` for "2027-01-11"."""
    if isinstance(verdi, date):
        return verdi
    try:
        return date.fromisoformat(str(verdi))
    except ValueError:
        return None


def kjente_funn(liste=None) -> tuple[list[dict], list[str]]:
    """(gyldige oppføringer, feilmeldinger) fra `kjente_funn` i config.yml.

    Utløpsdatoen er PÅKREVD og har ingen standard. Et funn uten dato er
    et varsel slått av for alltid, og det er nøyaktig det lista ikke skal
    kunne bli. En ugyldig oppføring brukes ikke, og feilen går i
    tilsynslista: den skal ses, ikke stille la varselet stå eller falle.
    """
    liste = config.get("kjente_funn", None) if liste is None else liste
    gyldige, feil = [], []
    for i, e in enumerate(liste or [], start=1):
        if not isinstance(e, dict):
            feil.append(f"kjente_funn: oppføring {i} er ikke en tabell og brukes ikke")
            continue
        mangler = [k for k in _PAAKREVD if e.get(k) in (None, "")]
        hva = f"{e.get('kilde', '?')}.{e.get('felt') or '(hele kilden)'}"
        if mangler:
            feil.append(f"kjente_funn: oppføring {i} ({hva}) mangler "
                        f"{', '.join(mangler)} og brukes ikke")
        elif e["prove"] not in PROVER:
            feil.append(f"kjente_funn: oppføring {i} ({hva}) har prøve "
                        f"«{e['prove']}», ikke {', '.join(PROVER)}, og brukes ikke")
        elif _som_dato(e["til"]) is None:
            feil.append(f"kjente_funn: oppføring {i} ({hva}) har utløpsdato "
                        f"«{e['til']}», ikke ÅÅÅÅ-MM-DD, og brukes ikke")
        else:
            gyldige.append({**e, "til": _som_dato(e["til"])})
    return gyldige, feil


def sorter_kjente(varsler: list[str], kjoredato: str,
                  liste=None) -> tuple[list[str], list[str]]:
    """(tilsyn, kjente): varsler som treffer et gyldig kjent funn, flyttes
    ut av tilsynslista og blir linjer for loggen og issuen.

    Et varsel er KJENT når kilde, prøve og felt er de samme som i
    oppføringen (uten `felt` gjelder den hele kilden: prøven «stille»),
    utløpsdatoen ikke er passert, og verdien er den som ble kvittert. Det
    kommer tilbake av seg selv når

      (i)  kjøredatoen er etter `til`, eller
      (ii) verdien er en annen enn `kvittert`: kilden har rettet seg eller
           blitt verre, og begge skal ses.

    Da står det i tilsynslista med en merknad om hvorfor. Verdien er
    minoriteten for gulv, toppverdien for et tomt felt og raw_hash for
    stille — se `Varsel`.

    Hvorfor ikke en kvittering i health.json, som --godta-felt: den
    flytter referansen for godt. Et kjent funn flytter ingenting. Gulvet
    for har_samdrift står på 82 i feltnormalen, målingen fortsetter hver
    uke, og bare SVARET er kjent, i en verdi og til en dato.
    """
    gyldige, feil = kjente_funn(liste)
    i_dag = date.fromisoformat(kjoredato)
    tilsyn, kjente = list(feil), []
    for v in varsler:
        treff = [e for e in gyldige if isinstance(v, Varsel)
                 and e["kilde"] == v.kilde and e["prove"] == v.prove
                 and (e.get("felt") or None) == v.felt]
        if not treff:
            tilsyn.append(v)
            continue
        e = treff[0]
        til = e["til"].strftime("%d.%m.%Y")
        if i_dag > e["til"]:
            tilsyn.append(f"{v} — kjent til {til}, utløpt")
        elif str(e["kvittert"]) != str(v.verdi):
            tilsyn.append(f"{v} — kvittert som kjent med «{e['kvittert']}», "
                          f"nå «{v.verdi}»: kilden har rettet seg eller blitt verre")
        else:
            kjente.append(f"{v} — kjent, til {til} ({e['sak']})")
    return tilsyn, kjente


def godta_felt(kilde: str) -> tuple[bool, str]:
    """Godta kildens nåværende feltsett som det nye normale.

    Egen kvittering, uavhengig av godta_volum(). De to besvarer ulike
    spørsmål: «totalen er legitimt lavere» er ikke «dette feltet finnes
    legitimt ikke lenger». Slår man dem sammen, blir den ene en stille
    aksept av den andre — og et felt som forsvant i samme uke som et
    legitimt volumfall ville blitt svelget med i kjøpet.
    """
    tilstand = les()
    post = tilstand.get(kilde)
    if post is None:
        kjente = ", ".join(sorted(tilstand)) or "(ingen)"
        return False, f"Ukjent kilde '{kilde}'. Kjente kilder: {kjente}"

    sist = post.get("felt_sist")
    if not sist:
        return False, f"'{kilde}' har ikke noe registrert feltsett å godta ennå."

    fjernet = sorted(set(post.get("felt_referanse") or {}) - set(sist))
    post["felt_referanse"] = dict(sist)

    # Innholdsalarmen kvitteres ut sammen med feltalarmen. De to er
    # samme sak sett fra to sider — «feltet er borte» og «feltet er tomt»
    # — og en kvittering som bare tok den ene ville latt jobben stå rød
    # på den andre uten at noe mer kunne gjøres herfra.
    #
    # Strekket nullstilles. GULVET i feltnormalen røres IKKE: det ligger
    # append-only i data/feltnormal/ og skal bygges på nytt bevisst, med
    # en begrunnelse som blir stående. Se core/feltnormal.py.
    tomme = sorted(f for f, v in (post.get("innhold_nullstrekk") or {}).items() if v)
    post["innhold_nullstrekk"] = {}
    skriv(tilstand)

    biter = []
    if fjernet:
        biter.append(f"godtok at {', '.join(fjernet)} er borte")
    if tomme:
        biter.append(f"nullstilte innholdsstrekket for {', '.join(tomme)}")
    if not biter:
        return True, f"{kilde}: feltreferansen er allerede lik dagens feltsett."
    return True, (
        f"{kilde}: {'; '.join(biter)}. "
        f"Commit health.json i datarepoet for å feste kvitteringen."
    )


def godta_volum(kilde: str) -> tuple[bool, str]:
    """Godta kildens siste volum som det nye friske nivået.

    Kvitteringen for et REELT fall. Halveres en kilde fordi etaten
    faktisk avviklet halve registeret, er alarmen riktig første gang og
    støy alle uker etterpå. Løsningen er den samme som ellers i dette
    repoet: fiks kilden, eller ta et bevisst valg og skriv det ned —
    ikke skru av vakten.

    Skriver health.json og returnerer (ok, melding). Selve kvitteringen
    er commiten av health.json i datarepoet: git log viser når nivået
    ble godtatt, og commit-meldingen sier hvorfor.
    """
    tilstand = les()
    post = tilstand.get(kilde)
    if post is None:
        kjente = ", ".join(sorted(tilstand)) or "(ingen)"
        return False, f"Ukjent kilde '{kilde}'. Kjente kilder: {kjente}"

    nytt = post.get("antall_sist")
    if not nytt:
        return False, f"'{kilde}' har ikke noe registrert volum å godta ennå."

    gammelt = post.get("volum_referanse")
    post["volum_referanse"] = nytt
    post["volum_lavt_paa_rad"] = 0
    skriv(tilstand)

    return True, (
        f"{kilde}: volumreferanse {gammelt} -> {nytt}. "
        f"Commit health.json i datarepoet for å feste kvitteringen."
    )


def les() -> dict:
    if not HEALTH_PATH.exists():
        return {}
    return json.loads(HEALTH_PATH.read_text(encoding="utf-8"))


def dager_siden_ok(kilde: str, i_dag: str,
                   tilstand: dict | None = None) -> int | None:
    """Dager siden kilden sist ble hentet MED HELL. None = vet ikke.

    Dette er spørsmålet frekvensvakten faktisk stiller. Den spurte før
    snapshot.dager_siden_observasjon(), som svarer på noe annet: hvor
    gammel den nyeste observasjonen er. For en kilde uten etterslep er
    de like. For lusetall med uker_etterslep=4 er de det aldri — nyeste
    fil er ALLTID datert fire uker tilbake, også når kilden kjører
    perfekt, så vakten leste permanent 28 dager (F4).

    Deretter spurte den `sist_forsok`, og det var F8: et FORSØK er ikke
    et RESULTAT. Lusetall feilet tre ganger 24.08 med invalid_client —
    `sist_ok=null`, `feil_paa_rad=3` — og vakten svarte «hentet i dag,
    går hver 7. dag». Kilden ble forsøkt, ikke hentet. Karantenen som
    fulgte var syv dager, og uke 31 måtte hentes med --tving.

    Konsekvensen hvis den regelen står: en kilde som feiler i mandagens
    cron er i karantene til neste mandag. Da er uka forbi, og en uke
    som er forbi kan ikke hentes. Det er nøyaktig den irreversible
    feilen systemet finnes for å hindre.

    `sist_ok` og ikke `feil_paa_rad > 0`: begge ville løst dagens sak,
    men de spør ulike spørsmål. `feil_paa_rad` svarer «gikk det galt
    etter forrige suksess» — et tall som KORRELERER med det vi vil
    vite, og som må holdes i takt med `sist_ok` for å fortsette å
    korrelere. To felt som kan svare ulikt er hele mønsteret fra F6 og
    F7. `sist_ok` svarer direkte på det vakten skal vite: når har vi
    sist noe å vise til. Ett felt, ett oppslag, ingen avstand mellom
    spørsmålet og målingen.

    Følgen er at vakten nå måler alderen på det vi HAR, ikke på det vi
    prøvde. Et forsøk som feiler rett etter en fersk suksess gir ikke
    hastverk: lyktes vi i går, ligger gårsdagens data på disk, og
    ingenting er i fare. Men i det øyeblikket en periode faktisk står
    på spill — ukas cron feiler, og `sist_ok` er syv dager gammel — er
    kilden forfalt ved neste kjøring, ikke om syv dager til.

    Ikke `fetched_at` fra proveniensen: health.json er én liten fil som
    allerede leses hver kjøring, mens proveniensen krever å åpne
    parquet-filer. (F4s andre argument — at en feilende kilde ikke
    skriver parquet — gjelder ikke lenger her, for det er nettopp de
    vellykkede kjøringene vi spør om nå. Lesekostnaden avgjør alene.)

    None returneres når vi ikke VET når kilden sist lyktes: kilden
    mangler i health.json, eller posten mangler `sist_ok` — inkludert
    `sist_ok: null`, som er det en kilde som ALDRI har lykkes har
    stående. Kalleren behandler None som forfalt. Fallback-oppførselen
    skal være å kjøre: en kilde som aldri hentes fordi vi ikke vet når
    den sist ble hentet er verre enn en som hentes for ofte. Det første
    er tapt historikk og kan ikke rettes i etterkant; det andre er en
    ekstra fil med løpenummer.

    Dette er ikke en teoretisk gren. `lusetall` sto i nøyaktig den
    tilstanden i produksjon 24.08: posten fantes, `sist_ok` var null.
    """
    post = (tilstand if tilstand is not None else les()).get(kilde)
    if not post:
        return None

    sist = post.get("sist_ok")
    if not sist:
        return None

    try:
        return (date.fromisoformat(i_dag) - date.fromisoformat(sist)).days
    except ValueError:
        return None   # ulesbar dato: vet ikke -> kjør


def _felt_per_kilde(observasjoner) -> dict[str, dict[str, int]]:
    """{kilde: {felt: antall}} fra observasjonsrammen.

    Kjernen teller selv. En kilde trenger ikke vite at feltvakten finnes
    — dette er tall kjøringen allerede har i hånda.
    """
    if observasjoner is None or observasjoner.is_empty():
        return {}
    telling: dict[str, dict[str, int]] = {}
    for rad in observasjoner.group_by(["source", "field"]).len().iter_rows():
        kilde, felt, antall = rad
        telling.setdefault(str(kilde), {})[str(felt)] = int(antall)
    return telling


def _kropp_per_kilde(observasjoner) -> dict[str, str]:
    """{kilde: råsvarets sha256} fra observasjonsrammen.

    Kommaseparert og sortert hvis en kilde har flere kropper i samme
    kjøring. Tom hash (ikke arkivert) er utelatt: en kilde uten en eneste
    kjent hash står ikke i svaret, og regnes da som ny kropp.
    """
    if (observasjoner is None or observasjoner.is_empty()
            or "raw_hash" not in observasjoner.columns):
        return {}
    ut: dict[str, set[str]] = {}
    for kilde, h in observasjoner.select("source", "raw_hash").unique().iter_rows():
        if h:
            ut.setdefault(str(kilde), set()).add(str(h))
    return {k: ",".join(sorted(v)) for k, v in ut.items()}


def _stemple_kadens(ny: dict, kadens: dict[str, int] | None) -> None:
    """Skriver `min_dager_mellom` på hver kilde kalleren oppgir.

    Tilsynet i datarepoet skal kunne feile onsdag når en UKENTLIG kilde
    mangler ukas snapshot. For å gjøre det må det vite hvilke kilder som
    er ukentlige, og kadensen er erklært på kilden — altså i kodrepoet.

    Tre veier dit, og dette er den tredje:

      1. Tilsynet henter kodrepoet og leser kildene. Det gir vakten to
         nye feilmåter den ikke har i dag — utløpt token og feilende pip
         — og en dead man's switch som kan bli rød av noe annet enn det
         den vakter, blir mutet. Se tilsyn.yml, som med vilje leser ÉN
         fil og ikke har checkout.
      2. Lista hardkodes i tilsynet. Det er en andre sannhet om kadensen,
         og den driver stille: en ny ukentlig kilde blir ikke vaktet, en
         kilde som bytter kadens blir feilvaktet. CLAUDE.md 1b-2 — et mål
         som LIGNER det det skal måle.
      3. Kadensen stemples i health.json, som kodrepoet allerede skriver
         og datarepoet allerede eier. Ingen ny avhengighet mellom
         repoene, og kilden er fortsatt eneste eier av tallet.

    Dette er CLAUDE.md 1b-3: verdien som avgjør om en manglende uke er en
    FEIL eller helt normalt, lagres sammen med dataene. Et health.json
    alene kunne fortelle når vi sist lyktes, men ikke om det var for
    lenge siden — og da kan ingen vakt utenfor kodrepoet svare på det.

    ALLE registrerte kilder, ikke bare dagens resultater. En kilde som
    ikke var forfalt i dag står ikke i `resultater`, og en kilde som
    feilet gjør det med `ok=False`. Stemplet vi bare dem som leverte,
    ville feltet manglet i ukevis for nettopp de kildene tilsynet finnes
    for å se — og tilsynet måtte valgt mellom å tie om dem eller å fyre
    falskt. Kadensen er en ERKLÆRING fra kilden, ikke en måling av
    kjøringen, så den er like sann for en kilde som ikke kjørte.

    Kilder som ikke finnes i `ny` fra før får en post med bare kadensen i
    seg. Det er med vilje: en nylagt kilde blir da synlig for tilsynet
    med én gang, i stedet for først den uka den lykkes.
    """
    for navn, dager in (kadens or {}).items():
        ny.setdefault(navn, {})["min_dager_mellom"] = dager


def _stemple_hopp(ny: dict, hoppet: dict[str, str] | None,
                  observed_at: str) -> None:
    """Kvitterer ut at kjøringen hoppet over kilden MED VILJE.

    Tilsynet skal feile når en ukentlig kilde mangler ukas snapshot. Uten
    dette feltet kan det ikke skille de to tilfellene som ser like ut i
    health.json:

      - kilden ble ikke forsøkt fordi uka alt lå skrevet (helt i orden), og
      - kilden ble ikke forsøkt i det hele tatt (uka er tapt).

    `reguleringsomraader` er det første tilfellet i drift. `gjelder_for()`
    returnerer datoen rådet ble avgitt — en FAST dato — så steg 2b i run.py
    hopper over kilden hver uke så lenge den datoen ligger skrevet. Dens
    `sist_ok` sto derfor frosset på 2026-09-14 med `feil_paa_rad = 0`, og en
    ukekontroll som bare leste `sist_ok` ville gjort tilsynet rødt hver
    onsdag for alltid. En alarm som alltid står rød blir mutet, og en mutet
    dead man's switch er verre enn ingen.

    `feil_paa_rad > 0` ble vurdert som skille og forkastet: det ser bare
    kilder som BLE FORSØKT, og tilfellet B2 finnes for er nettopp kilden
    som IKKE ble forsøkt. biomasselag uke 40 hadde aldri blitt sett.

    KJØREDATOEN, som `sist_ok` og `sist_forsok`. Feltet sier «denne
    kjøringen hoppet over kilden», og det er en opplysning om OSS — ikke om
    hvilken periode dataene gjelder for (CLAUDE.md 1b-7).

    Stemples BARE for steg 2b. De tre andre stedene en kilde kan falle ut
    av kjøringen skal ikke kvitteres ut her:

      - `--bare` utelater de ti andre kildene. Kvitterte vi dem ut, ville
        én manuell kjøring gjort tilsynet blindt for en uke de faktisk
        manglet. En manuell avgrensning er ikke en påstand om at de andre
        er i orden.
      - Frekvensvakten (steg 2) holder igjen en ukentlig kilde bare når
        `sist_ok` ALT ligger i denne ISO-uka. Da svarer `sist_ok` på
        tilsynets spørsmål direkte, og et ekstra felt ville vært et andre
        svar på samme spørsmål.
      - En kilde med `enabled = False` kommer aldri ut av
        `registry.discover()`, så run.py kan ikke kvittere for den. Står
        den fra før i health.json, vil tilsynet fyre på den hver uke.
        Ingen kilde er i den tilstanden i dag (health.json har 9 poster,
        alle registrerte), så hullet er latent og ikke åpent.
    """
    for navn, grunn in (hoppet or {}).items():
        post = ny.setdefault(navn, {})
        post["sist_hoppet_over"] = observed_at
        post["hopp_grunn"] = grunn


def oppdater(
    resultater: list[Result], observed_at: str, observasjoner=None,
    historisk: bool = False, kadens: dict[str, int] | None = None,
    hoppet: dict[str, str] | None = None,
) -> tuple[dict, list[str]]:
    """Returnerer ny helsetilstand og liste over kilder som trenger tilsyn.

    Tre uavhengige grunner havner i samme liste: kilden er "nede" (har
    fungert minst én gang før, feiler nå), kilden har ALDRI fungert,
    eller kilden leverte men med et volumfall over terskelen.

    Lista er en TILSYNSLISTE, ikke en feilliste. Alle innslagene blir en
    ::warning:: i run.py; det som feller jobben er `r.ok is False`, som
    run.py leser direkte fra resultatene. De to første grunnene over
    følger av nettopp det og feller jobben på den veien — den tredje
    gjør det ikke, fordi kilden leverte.

    De to første skilles i teksten, ikke i konsekvensen. "Nede" betyr at
    noe som virket har sluttet å virke; "har aldri levert" betyr at
    kilden aldri har vært i drift. Det er to helt ulike oppgaver for den
    som leser meldingen, og de skal ikke se like ut.

    `kadens` er {kilde: min_dager_mellom} for ALLE registrerte kilder, og
    stemples på hver post. Se `_stemple_kadens` for hvorfor den må dekke
    alle og ikke bare dagens resultater.

    `hoppet` er {kilde: grunn} for kilder kjøringen hoppet over MED VILJE.
    Se `_stemple_hopp`.

    `historisk=True` for backfill: tilstanden røres ikke i det hele tatt.
    Volum- og feltreferansen er høyvannsmerker mot FORRIGE KJØRING, og
    hundrevis av historiske uker skrevet etter hverandre ville enten fyrt
    alarmen konstant eller løftet referansen til et nivå ingen ukentlig
    kjøring kan møte. Helsetilstanden handler om om innsamlingen virker
    nå, ikke om hvordan registeret så ut i 2014.
    """
    if historisk:
        return les(), []

    forrige = les()
    normal = feltnormal.les()
    innhold_per_kilde = feltnormal.mål_ramme(observasjoner)

    # Kilder som IKKE kjørte i dag (fordi de ikke var forfalt) skal beholde
    # tilstanden sin. Bygde vi dicten fra bare dagens resultater, forsvant
    # `sist_ok` for dem — og da ville alarmen "har fungert før, er nede nå"
    # aldri kunne utløses for en kilde som hoppes over en uke.
    ny: dict = dict(forrige)
    nede: list[str] = []
    felt_per_kilde = _felt_per_kilde(observasjoner)
    kropp_per_kilde = _kropp_per_kilde(observasjoner)

    for r in resultater:
        gammel = forrige.get(r.source, {})
        strekk = 0 if r.ok else gammel.get("feil_paa_rad", 0) + 1

        # TOM LEVERING: kilden svarte uten feil, men med null rader, og den
        # har levert før. Da er ingenting hentet, og det skal ikke se ut som
        # om noe ble det. Fram til 06.10.2026 fikk den `sist_ok` som enhver
        # annen vellykket kjøring, mens run.py hoppet over snapshotet fordi
        # det ikke var noe å skrive. Tilsynet så `sist_ok` i denne ISO-uka
        # og meldte OK, og frekvensvakten holdt kilden igjen resten av uka:
        # en uke uten snapshot, og alle tre vaktene grønne.
        #
        # `sist_ok` røres derfor ikke. Det er det som får tilsynet til å
        # regne uka som manglende og frekvensvakten til å prøve igjen ved
        # tirsdagens gjenkjøring. Varselet havner i tilsynslista, og run.py
        # gjør det til ::warning:: og DELVIS. CLAUDE.md 1b-2: et FORSØK er
        # ikke et RESULTAT, og et tomt svar er et forsøk.
        #
        # OGSÅ FOR EN NY KILDE. Til 07.10.2026 gjaldt regelen bare når
        # referansen var over null, med den begrunnelsen at en kilde som
        # aldri har levert ikke har noen forventning å bryte. Men `sist_ok`
        # sier ikke «svaret var som ventet» — det sier «vi fikk noe». En ny
        # kilde som svarte tomt første gang fikk `sist_ok`, tilsynet så
        # uka som hentet, og ingen hadde noensinne sett en rad fra den.
        # Samme feil som over, bare i kildens første uke i stedet for i en
        # vilkårlig uke senere.
        tom = r.ok and r.count == 0
        referanse_for = gammel.get("volum_referanse") or 0

        # En kilde som er nede leverte ingenting, og 0 observasjoner skal
        # ikke få lov til å ødelegge referansenivået. Da beholdes både
        # referansen og lav-strekken urørt til kilden er oppe igjen.
        if r.ok:
            referanse, volum_strekk, volum_varsel = _vurder_volum(
                r.source, r.count, gammel
            )
        else:
            referanse = gammel.get("volum_referanse")
            volum_strekk = gammel.get("volum_lavt_paa_rad", 0)
            volum_varsel = None

        # UFULLSTENDIG: kilden leverte, men volumvakten slo til, og run.py
        # skrev snapshotet merket (se `ufullstendig()`). Fra 03.11.2026 er
        # det som en tom levering: et halvt svar er et forsøk, ikke et
        # resultat (1b-2). `sist_ok` røres ikke, så frekvensvakten regner
        # uka som uhentet og tirsdagens gjenkjøring prøver på nytt; gir den
        # også et ufullstendig snapshot, ser tilsynet uka som manglende
        # etter fristen i jobber.yml. Snapshotet blir stående (regel 2).
        ufullstendig_naa = r.ok and not tom and volum_varsel is not None

        ny[r.source] = {
            "sist_ok": (observed_at if r.ok and not tom and not ufullstendig_naa
                        else gammel.get("sist_ok")),
            "sist_forsok": observed_at,
            "feil_paa_rad": strekk,
            "antall_sist": r.count,
            "siste_feil": "" if r.ok else r.error.strip().splitlines()[-1][:300],
            "volum_referanse": referanse,
            "volum_lavt_paa_rad": volum_strekk,
            # Endepunktet som svarte DENNE kjøringen. Tom streng = kilden
            # oppga ikke noe, eller ingen svarte. Se Source.endepunkt.
            "endepunkt": r.endepunkt,
            # Kildens egne advarsler fra DENNE kjøringen, ordrett. Før
            # 02.10.2026 sto de bare i jobbloggen, og en kilde som hentet
            # fra et reserve-endepunkt var da usynlig for den som leser
            # health.json. Overskrives hver kjøring: lista sier hva som
            # gjaldt sist, ikke hva som har gjeldt noen gang.
            "advarsler_sist": list(r.advarsler),
        }
        # Datoen for siste tomme levering, båret videre som `sist_ok`.
        if gammel.get("sist_tom") and not tom:
            ny[r.source]["sist_tom"] = gammel["sist_tom"]
        # Og for siste ufullstendige, på samme måte.
        if ufullstendig_naa:
            ny[r.source]["sist_ufullstendig"] = observed_at
        elif gammel.get("sist_ufullstendig"):
            ny[r.source]["sist_ufullstendig"] = gammel["sist_ufullstendig"]

        # Feltvakt: kun når kilden faktisk leverte. En nede kilde har
        # ingen felter, og skal ikke få referansen sin rasert.
        felt_varsel = None
        innhold_varsler: list[str] = []
        if r.ok:
            felt_naa = felt_per_kilde.get(r.source, {})
            felt_referanse, felt_varsel = _vurder_felter(r.source, felt_naa, gammel)
            ny[r.source]["felt_referanse"] = felt_referanse
            if felt_naa:
                ny[r.source]["felt_sist"] = felt_naa
            elif gammel.get("felt_sist"):
                ny[r.source]["felt_sist"] = gammel["felt_sist"]

            # Innholdsvakt. Egen prøve, ikke en utvidelse av den over:
            # «kom feltet» og «sa det noe» er to spørsmål, og et felt kan
            # svare ja på det første i 171 uker mens svaret på det andre
            # er nei. Se _vurder_innhold.
            innhold_naa = innhold_per_kilde.get(r.source, {})
            kropp = kropp_per_kilde.get(r.source, "")
            nullstrekk, innhold_varsler = _vurder_innhold(
                r.source, innhold_naa, gammel, normal, observed_at,
                lambda k=r.source: snapshot.les_mellom(k, "0000-00-00", observed_at),
                samme_kropp=bool(kropp) and gammel.get("innhold_raw_hash") == kropp)
            # Bare strekket lagres, ikke selve målingene. Målt: `innhold_sist`
            # for alle 72 felter ville tatt health.json fra 5,4 til 19,9 kB —
            # nesten firedoblet en fil som skrives om hver uke, med tall som
            # kan regnes ut fra snapshotet på nytt når som helst. Strekket
            # kan ikke det: det er tilstand som bygges opp over tid.
            ny[r.source]["innhold_nullstrekk"] = {
                f: v for f, v in nullstrekk.items() if v
            }
            # Datoen strekket sist ble talt for. Uten den kan ikke en
            # rekjøring samme dag skilles fra neste ukes innsamling, og
            # strekket ville telt filer i stedet for observasjoner.
            ny[r.source]["innhold_strekk_dato"] = observed_at
            # Kroppen strekket sist ble talt av. Uten den er hver kjøring
            # en ny observasjon, også når kilden sendte nøyaktig det samme
            # som forrige uke (se _vurder_innhold). Bare når kroppen er
            # kjent: ukjent er ikke en verdi, og neste kjøring telles da.
            if kropp and innhold_naa:
                ny[r.source]["innhold_raw_hash"] = kropp
            elif not innhold_naa and gammel.get("innhold_raw_hash"):
                ny[r.source]["innhold_raw_hash"] = gammel["innhold_raw_hash"]
            # Normalen strekket ble talt mot. Se _vurder_innhold.
            if normal.get("fil"):
                ny[r.source]["innhold_normal"] = normal["fil"]
        else:
            if gammel.get("felt_referanse"):
                ny[r.source]["felt_referanse"] = gammel["felt_referanse"]
            if gammel.get("felt_sist"):
                ny[r.source]["felt_sist"] = gammel["felt_sist"]
            # Nede kilde: strekket står stille. Et felt som ikke ble hentet
            # har ikke vært tomt — det har ikke vært spurt.
            if gammel.get("innhold_nullstrekk"):
                ny[r.source]["innhold_nullstrekk"] = gammel["innhold_nullstrekk"]
            if gammel.get("innhold_strekk_dato"):
                ny[r.source]["innhold_strekk_dato"] = gammel["innhold_strekk_dato"]
            if gammel.get("innhold_normal"):
                ny[r.source]["innhold_normal"] = gammel["innhold_normal"]
            if gammel.get("innhold_raw_hash"):
                ny[r.source]["innhold_raw_hash"] = gammel["innhold_raw_hash"]

        # En aktiv kilde som feiler skal ALLTID rapporteres. De to
        # tilfellene betyr ikke det samme for den som leser meldingen, og
        # skilles derfor i teksten — men begge feller jobben, via
        # `r.ok is False` i run.py og ikke via denne lista.
        #
        # Den gamle regelen krevde `sist_ok`, altså at kilden hadde
        # lykkes minst én gang før. Antakelsen var at en ny kilde er en du
        # sitter og ser på mens du skriver den. Den holder ikke: legges
        # kilden til av en agent og cron fyrer fem dager senere, feiler
        # den i det uendelige med exit 0, og ingen får vite det.
        if not r.ok:
            if gammel.get("sist_ok"):
                # `feil_paa_rad` teller KJØRINGER som feilet, ikke uker.
                # Se kommentaren i _vurder_volum.
                nede.append(f"{r.source} (nede, kjøring {strekk})")
            else:
                nede.append(
                    f"{r.source} (har ALDRI levert — feilet {strekk} "
                    f"kjøring(er) på rad, sist: "
                    f"{ny[r.source]['siste_feil'] or 'ukjent feil'})"
                )

        # Leverte, men mistenkelig lite av det -> samme alarm, annen årsak.
        # Fyrer hver uke så lenge nivået er brutt, ikke bare uka det skjedde.
        #
        # Den tomme leveringen får sin egen tekst i stedet for volumvaktens
        # «volum 0 %»: den sier at uka MANGLER, ikke at den er tynn.
        if tom:
            ny[r.source]["sist_tom"] = observed_at
            if referanse_for > 0:
                nede.append(
                    f"{r.source} (tom levering: 0 rader mot referanse "
                    f"{referanse_for} — ikke regnet som hentet, "
                    f"uka mangler snapshot, kjøring {volum_strekk})"
                )
            else:
                # Ingen referanse å telle strekket mot, så det telles her.
                ny[r.source]["tom_paa_rad"] = gammel.get("tom_paa_rad", 0) + 1
                nede.append(
                    f"{r.source} (tom levering: 0 rader, og kilden har aldri "
                    f"levert en rad — ikke regnet som hentet, kjøring "
                    f"{ny[r.source]['tom_paa_rad']})"
                )
        elif volum_varsel:
            nede.append(volum_varsel)

        # Et felt som forsvant er egen sak, med egen kvittering.
        if felt_varsel:
            nede.append(felt_varsel)

        # Et felt som kom, men sluttet å si noe, er en tredje sak.
        nede.extend(innhold_varsler)

        # Og en kilde som har sluttet å oppdatere seg, en fjerde. Bare når
        # kilden leverte: en nede kilde har ingen kropp å måle.
        if r.ok and not tom:
            stille = _vurder_stille(r.source, kropp_per_kilde.get(r.source, ""),
                                    observed_at)
            if stille:
                nede.append(stille)

    # ETTER løkka, ikke inni: `ny[r.source] = {...}` over bygger posten på
    # nytt fra grunnen og ville slettet stempelet igjen.
    _stemple_kadens(ny, kadens)
    _stemple_hopp(ny, hoppet, observed_at)

    return ny, nede


def skriv(tilstand: dict) -> None:
    HEALTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    HEALTH_PATH.write_text(
        json.dumps(tilstand, indent=2, ensure_ascii=False), encoding="utf-8"
    )
