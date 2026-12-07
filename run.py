"""Inngangspunkt. Én kjøring, elleve steg.

    python run.py                 # alle kilder som er forfalt
    python run.py --bare enhetsregisteret
    python run.py --torrkjor      # hent og vis alt, skriv ingenting
    python run.py --tving         # kjør selv om kilden ble hentet nylig
    python run.py --planlagt      # den ukentlige cron-kjøringen
    python run.py --fasit         # treffrate på avgjorte prediksjoner

Hver kilde har sin egen `min_dager_mellom`. Kjøringen henter bare de som
er forfalt, slik at en ny kilde kan aktiveres midt i uka uten å skrive
dagens snapshot for de andre på nytt.

`--torrkjor` hopper over forfallssjekken med vilje: en tørrkjøring er til
for å inspisere data, og da vil du se alt.

`--planlagt` er for workflowen, ikke for deg ved tastaturet. En manuell
kjøring som ikke finner noe forfalt skal være stille — det er riktig at
en kilde hentet i går ikke hentes på nytt. Men den SAME hendelsen på den
ukentlige cron-kjøringen betyr at uka gikk uten et snapshot, usynlig for
alt annet enn denne linjen. `--planlagt` gjør det skillet eksplisitt:
null forfalte kilder er da en feil, ikke en stille exit.

Exit-koden betyr én ting, og bare den: **noe som skulle vært skrevet,
ble ikke skrevet.**

    1   ingen kilder å hente (--planlagt), manglende nøkkel, en kilde
        som kastet et unntak i fetch/parse, eller et prediksjonsanslag
        som ikke lot seg lese
    0   alt som skulle skrives ble skrevet — også når en vakt ber om
        tilsyn

Skillet går mellom en LEVERANSE som uteble og en OBSERVASJON om
innholdet. Et kvalitetsvarsel (KREVER TILSYN) er det siste, og delte
signal med det første fram til 31.08.2026. Et formatavvik i
predictions/ er derimot en uteblitt leveranse: anslaget hoppes over av
`predictions.evaluer()`, og et anslag som ikke ble avgjort i vinduet
sitt blir aldri avgjort. Se
docs/beslutninger/2026-08-31-tilsyn-feiler-ikke-jobben.md.
"""

import argparse
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))   # så run.py virker uansett hvor du står

from core import (  # noqa: E402
    changelog, config, diff, feltnormal, health, kodeproveniens, miljo, paths,
    predictions, registry, runner, signals, snapshot,
)


def _actions_output(navn: str, verdi: str) -> None:
    """Skriv et steg-utfall til GitHub Actions, uten å bruke exit-koden.

    Exit-koden er ETT bit, og den er allerede lovet bort: den betyr «uka
    mangler data». Alt annet workflowen trenger å vite om kjøringen må
    derfor ha sin egen kanal, ellers ender det med at et nytt tilfelle
    presses inn i det ene bitet og to ulike hendelser blir umulige å
    skille — som var nøyaktig tilstanden før 31.08.2026, da et
    kvalitetsvarsel og en tapt kilde begge var «exit 1».

    Stille no-op utenfor Actions. Lokalt finnes ikke GITHUB_OUTPUT, og en
    kjøring på laptopen skal ikke feile av at den ikke gjør det.
    """
    sti = os.environ.get("GITHUB_OUTPUT")
    if not sti:
        return
    with open(sti, "a", encoding="utf-8") as f:
        f.write(f"{navn}={verdi}\n")


def _feilprove_delvis(kjoredato: str) -> bool:
    """Skal denne kjøringen være en DELVIS laget med vilje?

    Bare når samle.yml er startet for hånd (`GITHUB_EVENT_NAME` er
    `workflow_dispatch`) OG kjøredatoen står i `feilprove.delvis` i
    config.yml. Begge, med vilje: datoen alene ville truffet mandagens
    cron, eventen alene enhver manuell innsamling.
    """
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        return False
    return kjoredato in (config.get("feilprove.delvis", []) or [])


def _hopp_ny_for_uka(hoppet: dict[str, str], kjoredato: str) -> bool:
    """Gir kvitteringen for `hoppet` tilsynet noe det ikke har for ISO-uka?

    True når minst én hoppet kilde mangler `sist_hoppet_over` i samme
    ISO-uke som kjøredatoen. En dato som ikke kan leses, teller som
    manglende: vet vi ikke, skrives kvitteringen heller enn å tie (samme
    retning som tilsynets `_isouke`). Kjøredatoen er den run.py slo opp;
    denne slår ikke opp klokka selv (CLAUDE.md 1b).
    """
    uke = date.fromisoformat(kjoredato).isocalendar()[:2]
    tilstand = health.les()
    for navn in hoppet:
        stemplet = (tilstand.get(navn) or {}).get("sist_hoppet_over")
        try:
            if date.fromisoformat(stemplet).isocalendar()[:2] == uke:
                continue
        except (TypeError, ValueError):
            pass
        return True
    return False


def endepunktlinjer(endringer) -> list[str]:
    """Én linje per kilde der endringene spenner over to endepunkter,
    eller over et ukjent og et kjent. Tom liste når ingen gjør det.

    Står i både commit-meldingen og kjøringsloggen. Uten den ser 29
    endringer fra et reserve-endepunkt ut som 29 endringer i sjøen.
    """
    linjer = []
    for hva, rader in (("endepunktbytte", diff.endepunktbytte(endringer)),
                       ("endepunkt ukjent på den ene siden",
                        diff.endepunkt_uavklart(endringer))):
        if rader.is_empty():
            continue
        for (kilde, fra, til), gruppe in sorted(
                rader.group_by(["source", "forrige_endepunkt", "endepunkt"]),
                key=lambda x: tuple(str(v) for v in x[0])):
            linjer.append(
                f"{kilde}: {gruppe.height} endringer på "
                f"{gruppe['entity_id'].n_unique()} entiteter over {hva} "
                f"({_kort_endepunkt(fra)} → {_kort_endepunkt(til)}). "
                f"Talt med, ikke filtrert.")
    return linjer


def _kort_endepunkt(url) -> str:
    """`…/services/Yggdrasil/Biomasse/MapServer/0` -> `Biomasse/0`.
    Tom eller None -> «ukjent»."""
    if not url:
        return "ukjent"
    deler = str(url).rstrip("/").split("/")
    if len(deler) >= 3 and deler[-2] in ("MapServer", "FeatureServer"):
        return f"{deler[-3]}/{deler[-1]}"
    return str(url)


def bygg_commitmelding(kjoredato: str, resultater, endringer, scoret,
                       fasit=None) -> str:
    """Commit-meldingen er nyhetsbrevet ditt de neste fire månedene.

    Du leser den i GitHub-appen på telefonen. Ingen nettside nødvendig.
    """
    # `scoret` er nå ALLE endringer, ikke bare treffene. Overskriften sier
    # begge tall: uklassifiserte er den ærlige målingen av blindsonen, og
    # den skal stå i nyhetsbrevet, ikke bare i loggen.
    traff = signals.treff(scoret)
    uklassifisert = scoret.height - traff.height

    # Utvalgsutvidelse er ikke bevegelse, og skal ikke summeres som det.
    # Uten dette skillet het kjøringen 24.08 «26673 endringer», mens 25804
    # av dem var 908 selskaper som kom inn fordi næringskodelista ble
    # utvidet. Tallet i emnelinjen er det du leser på telefonen, og det
    # skal svare på hva som SKJEDDE.
    bevegelse = diff.bevegelse(endringer)
    utvidelse = endringer.height - bevegelse.height

    linjer = [
        f"Snapshot {kjoredato} — {bevegelse.height} endringer, "
        f"{traff.height} scoret, {uklassifisert} uklassifiserte"
        + (f", {utvidelse} utvalgsutvidelse" if utvidelse else ""),
        "",
    ]

    for rad in traff.head(10).iter_rows(named=True):
        navn = rad["entity_name"] or rad["entity_id"]
        linjer.append(
            f"* {navn}: {rad['field']} {rad['old_value']} -> {rad['new_value']}"
            f" [{rad['signal']}]"
        )

    if traff.height == 0 and bevegelse.height:
        linjer.append("* ingen endringer traff en signalregel")

    # Utvidelsen får sin egen linje, ikke bare et tall i toppen. Uka
    # utvalget vokser er verdt å se i loggen — det er den uka enhver
    # senere sammenligning må ta hensyn til.
    if utvidelse:
        berort = (endringer.filter(pl.col("change_type") == diff.UTVALGSUTVIDELSE)
                  ["entity_id"].n_unique())
        linjer.append("")
        linjer.append(
            f"Utvalget ble utvidet: {berort} entitet(er) kom inn, "
            f"{utvidelse} rader merket utvalgsutvidelse (ikke bevegelse)."
        )

    # Endepunktet. Radene er TALT med over — de filtreres ikke — og
    # derfor må meldingen si at noen av dem kan skyldes byttet.
    endepunkt = endepunktlinjer(endringer)
    if endepunkt:
        linjer.append("")
        linjer += endepunkt

    # Hvilke felter blindsonen består av. Dette er lista over regler som
    # mangler, sortert etter hvor mye de ville fanget.
    topp_uten = signals.uklassifiserte_felter(scoret)
    if topp_uten:
        linjer.append("")
        linjer.append("Uklassifisert, vanligste felter:")
        for felt, antall in topp_uten:
            linjer.append(f"* {felt}: {antall}")

    # Fasit på anslag som forfalt denne uka. Dette er den eneste delen av
    # meldingen som sier noe om DEG og ikke om registrene.
    if fasit is not None and fasit.height:
        linjer.append("")
        linjer.append(f"Prediksjoner avgjort: {fasit.height}")
        for rad in fasit.iter_rows(named=True):
            merke = {"traff": "TRAFF", "bom": "bom  "}.get(rad["utfall"], "?    ")
            linjer.append(
                f"* [{merke}] {rad['id']} {rad['entitet']}.{rad['felt']}"
                f" — {rad['begrunnelse']}"
            )

    # Gyldighetsdatoen står per kilde, ikke bare kjøredatoen i toppen.
    # Uten den ser en lusetall-linje i uke 34 ut som om den handler om
    # uke 34, og det gjør den ikke — den handler om uke 30.
    linjer.append("")
    for r in resultater:
        gjelder = f" (gjelder {r.gjelder_for})" if r.gjelder_for != kjoredato else ""
        linjer.append(f"{'ok  ' if r.ok else 'FEIL'} {r.source}: {r.count}{gjelder}")

    return "\n".join(linjer)


def bygg_feltnormal(kjoredato: str, bare: str | None = None) -> int:
    """Etabler hva hvert felt NORMALT inneholder, fra hele historikken.

    Egen kommando og ikke noe den ukentlige kjøringen gjør. Det var
    nettopp en referanse som oppdaterte seg selv hver uke som festet
    dødsleiet til `har_rensefisk` som normaltilstand: den ble satt
    sommeren 2026, da feltet hadde vært tomt i 171 uker, og vakten
    målte deretter dagens null mot gårsdagens null.

    Skriver en NY fil i data/feltnormal/, aldri over en som finnes.
    «Hva var normalen i uke X» skal kunne besvares av dataene.

    `bare` bygger ÉN kilde på nytt og tar de andre uendret med fra
    normalen som gjelder. Lagt til 12.10.2026 for `dodt_fra` på
    `har_rensefisk`: en full ombygging samme dag ville også senket
    `laveste_sett` for flere felt i andre kilder (enhetsregisteret
    `siste_innsendte_aarsregnskap` 79 -> 70) og gitt `unntaksvekst` og
    `sjotemperatur.lusegrense` sin første normal. Det er referanser som
    flytter seg i forbifarten (CLAUDE.md 1b-4), og et spørsmål om én
    kilde skal ikke stille det for alle.
    """
    kilder = registry.discover()
    normal = {}
    dodsfall: list[str] = []
    gjeldende = feltnormal.les() if bare else {}
    if bare:
        if not gjeldende:
            print("  --bare krever en normal å bygge videre på; ingen finnes.")
            return 1
        if bare not in {k.name for k in kilder}:
            print(f"  Ukjent kilde '{bare}'.")
            return 1
        kilder = [k for k in kilder if k.name == bare]
        normal = {k: v for k, v in gjeldende["kilder"].items() if k != bare}
    print(f"\nBygger innholdsnormal per {kjoredato}"
          + (f", bare {bare}; resten uendret fra {gjeldende['fil']}" if bare else "")
          + "\n")
    for kilde in kilder:
        historikk = snapshot.les_mellom(kilde.name, "0000-00-00", kjoredato)
        if not historikk:
            print(f"  {kilde.name:<20} ingen snapshots — hoppet over")
            continue
        dodt_fra = config.get(f"kilder.{kilde.name}.dodt_fra", None) or {}
        normal[kilde.name] = feltnormal.bygg(historikk, dodt_fra)
        for felt, dato in sorted(dodt_fra.items()):
            dodsfall.append(f"{kilde.name}.{felt} fra {dato}")
        # DATOER, ikke filer. les_mellom() gir flere innslag for samme
        # dato når det finnes løpenummerfiler, og bygg() kollapser dem —
        # så filtallet ville overdrevet grunnlaget. akvakultur så ut til
        # å hvile på åtte observasjoner mens den hvilte på to.
        datoer = len({d for d, _ in historikk})
        tynt = "" if datoer >= feltnormal.MIN_DATOER_FOR_GULV else \
            f"  <- for tynt for gulv (krever {feltnormal.MIN_DATOER_FOR_GULV})"
        print(f"  {kilde.name:<20} {datoer} datoer / {len(historikk)} filer "
              f"({historikk[0][0]} .. {historikk[-1][0]}), "
              f"{len(normal[kilde.name])} felter{tynt}")

    if not normal:
        print("\n  Ingen historikk å bygge av.")
        return 1

    pakket = {"kilder": normal, "maks_nullstrekk": feltnormal.STANDARD_MAKS_NULLSTREKK}
    print()
    for linje in feltnormal.sammendrag(pakket):
        print(linje)

    begrunnelse = f"bygget fra all historikk til og med {kjoredato}"
    if bare:
        begrunnelse = (f"{bare} bygget fra all historikk til og med "
                       f"{kjoredato}; de andre kildene uendret fra "
                       f"{gjeldende['fil']}")
    if dodsfall:
        # Står i fila, ikke bare i config: en referanse skal kunne svare
        # på hva den ble bygget med (CLAUDE.md 1b-3).
        begrunnelse += ("; regnet som døde etter config.yml dodt_fra: "
                        + ", ".join(dodsfall))
    sti = feltnormal.skriv(normal, kjoredato, begrunnelse)
    print(f"\n  skrevet: {sti}")
    print("  Commit fila i datarepoet — den er grunnlaget alarmene måles mot.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bare", help="kjør kun én kilde")
    parser.add_argument("--torrkjor", action="store_true", help="ikke skriv filer")
    parser.add_argument("--tving", action="store_true",
                        help="kjør selv om dagens snapshot finnes (skriver ny fil med løpenummer)")
    parser.add_argument("--planlagt", action="store_true",
                        help="dette er den ukentlige cron-kjøringen: null forfalte "
                             "kilder er en feil, ikke en stille exit")
    parser.add_argument("--bygg-feltnormal", action="store_true",
                        help="bygg innholdsnormalen fra HELE historikken og "
                             "skriv den som ny fil i data/feltnormal/. "
                             "Kjør denne én gang, og på nytt bare når du "
                             "bevisst vil flytte normalen.")
    parser.add_argument("--godta-felt", metavar="KILDE",
                        help="godta kildens nåværende feltsett som nytt normalt, "
                             "og avslutt. Kvitteringen for et felt som legitimt "
                             "er borte — uavhengig av --godta-volum")
    parser.add_argument("--godta-volum", metavar="KILDE",
                        help="godta kildens siste volum som nytt friskt nivå, og "
                             "avslutt. Kvitteringen for et reelt fall — bruk den "
                             "når volumvarselet er riktig, ikke for å dempe det")
    parser.add_argument("--fasit", action="store_true",
                        help="vis treffrate for avgjorte prediksjoner, og avslutt")
    args = parser.parse_args()

    # Lesing, ikke innsamling: viser fasit og avslutter.
    if args.fasit:
        feil = predictions.valider()
        for f in feil:
            print(f"  FORMATFEIL {f}")
        rate = predictions.treffrate()
        if rate.height == 0:
            print("Ingen avgjorte prediksjoner ennå.")
        else:
            print(rate)
        return 1 if feil else 0

    # Kvittering, ikke innsamling: skriver health.json og avslutter.
    if args.godta_volum:
        ok, melding = health.godta_volum(args.godta_volum)
        print(melding)
        return 0 if ok else 1

    # Egen kvittering med vilje: at totalen legitimt er lavere er ikke
    # det samme som at et felt legitimt er borte.
    if args.godta_felt:
        ok, melding = health.godta_felt(args.godta_felt)
        print(melding)
        return 0 if ok else 1

    # Dagen VI kjører. Ikke det samme som datoen dataene gjelder for —
    # den spør vi hver kilde om under, med gjelder_for(). Alt som handler
    # om oss (frekvensvakt, helsetilstand, prediksjonsvindu) måles mot
    # denne; alt som handler om verden måles mot kildens egen dato.
    kjoredato = datetime.now(timezone.utc).date().isoformat()

    # Bygger normal fra historikken og avslutter. Står ETTER kjoredato
    # fordi den daterer fila, og kjøredatoen slås opp nøyaktig ett sted
    # (CLAUDE.md 1b) — ikke fordi den samler inn noe.
    if args.bygg_feltnormal:
        return bygg_feltnormal(kjoredato, args.bare)

    # 1. Finn kilder
    kilder = registry.discover()

    # Hele registeret, tatt vare på FØR --bare filtrerer og før
    # velg_forfalte binder `kilder` om til bare de forfalte. Kadensen til
    # hver kilde stemples i health.json for alle sammen, slik at tilsynet
    # i datarepoet kan se hvilke som er ukentlige uten å kjenne koden.
    # Se health._stemple_kadens: en kilde som ikke var forfalt i dag er
    # like ukentlig som en som var det, og en --bare-kjøring skal ikke
    # gjøre de andre usynlige for vakten.
    alle_kilder = list(kilder)

    if args.bare:
        kilder = [k for k in kilder if k.name == args.bare]
    if not kilder:
        print("Ingen aktive kilder funnet.")
        return 1

    print(f"\nKjøring {kjoredato}")


    # 1b. Har de aktive kildene nøklene sine? Spurt NÅ, samlet, for alle.
    #
    # FØR frekvensvakten, ikke etter. Det er ikke en detalj: lørdagens
    # test-dispatch hoppet over lusetall via finnes_allerede() og gikk
    # grønt med en secret som ikke fantes. Hullet sto åpent fra 18.08 og
    # ble oppdaget mandag 24.08 05:00 — av cron, som er den ene kjøringen
    # der en tapt uke faktisk koster en uke. Sjekken kjøres derfor på en kilde
    # som skal hoppes over i dag også: en manglende nøkkel er feil i
    # oppsettet, ikke i denne kjøringen, og den skal si fra den dagen
    # den oppstår framfor den dagen den rammer.
    #
    # Meldingen navngir ALLE manglende variabler. Én om gangen ville med
    # ukentlig cron blitt én uke per nøkkel.
    mangler = miljo.manglende(kilder)
    if mangler:
        print()
        print(miljo.forklar(mangler))
        print(f"\n::error::Innsamlingen startet ikke: "
              f"{', '.join(sorted(mangler))} er ikke satt.")
        return 1

    # 1c. KAN DENNE KJØRINGEN GJØRES REDE FOR?
    #
    # Spurt FØR noe hentes, og ETTER nøkkelsjekken: en manglende
    # secret er en feil i oppsettet som skal meldes den dagen den
    # oppstår, uansett hva arbeidstreet ser ut som. Rekkefølgen er
    # målt, ikke valgt på magefølelse — `test_run_py_stopper_for_
    # innsamlingen` holder den.
    #
    # F15 skjedde to ganger. Første gang lå 47 commits upushet i to
    # uker og mandagens snapshot fikk personformer i seg; andre gang
    # sto en tillatelse igjen i snapshotet 21.09 fordi kjøringen brukte
    # kode fra før 16.09. Ingen av delene var synlige i dataene.
    #
    # `--torrkjor` er unntatt, og bare den: den skriver ingen fil, så
    # det finnes ingen fil som kan bli uetterprøvbar. Alt annet stopper
    # høylytt. Det finnes ikke noe flagg for å hoppe over dette — et
    # slikt flagg ville stått i cron-jobben om et halvt år.
    if not args.torrkjor:
        try:
            sha, _ = kodeproveniens.krev_sporbar()
        except kodeproveniens.IkkeSporbar as e:
            print()
            print(f"::error::Innsamlingen startet ikke: {e}")
            return 1
        print(f"  kode        {sha[:12]}  rent, på origin/main")

    # 1d. FEILPRØVE (CLAUDE.md §8, krav 3). En kjøring startet for hånd på
    # en dato i `feilprove.delvis` (config.yml) ender DELVIS med vilje, FØR
    # noe hentes: varselet skal vises å komme uten at et snapshot må merkes
    # eller en uke røres. Eventen leses av Actions, ikke av klokka; en
    # planlagt kjøring er aldri en feilprøve.
    if not args.torrkjor and _feilprove_delvis(kjoredato):
        print(f"\n  FEILPRØVE {kjoredato}: ingenting hentes eller skrives.")
        print("::warning::KREVER TILSYN: feilprøve — DELVIS laget med vilje "
              "(config.yml feilprove.delvis, CLAUDE.md §8 krav 3). Ingen kilde "
              "er hentet, og ingen fil er skrevet.")
        _actions_output("tilsyn", "true")
        _actions_output("mangler", "")
        return 0

    # 2. Hopp over kilder som ble hentet nylig nok
    #
    # «hentet» betyr HENTET, ikke forsøkt. Linja under sa «hentet i dag»
    # om lusetall 24.08, som hadde feilet tre ganger samme dag og aldri
    # levert en rad — se F8 i health.dager_siden_ok. Vakten måler nå
    # sist_ok, så ordet i utskriften og tallet bak det er samme sak.
    if not args.torrkjor and not args.tving:
        kilder, venter = runner.velg_forfalte(kilder, kjoredato)
        for kilde, dager in venter:
            nar = "i dag" if dager == 0 else f"for {dager} dag(er) siden"
            # Kadensen sies med DEN ENHETEN vakten målte i. En ukentlig
            # kilde holdes igjen fordi uka er hentet, ikke fordi det er
            # under sju dager siden, og «går hver 7. dag» om en kilde
            # hentet for 1 dag siden ville sendt leseren til å vente seks
            # dager på noe som frigis ved ukeskiftet. Samme krav som
            # resten av vaktutskriftene: si det du målte.
            if kilde.min_dager_mellom == runner.UKENTLIG:
                aar, uke = date.fromisoformat(kjoredato).isocalendar()[:2]
                kadens = f"går én gang per ISO-uke (nå {aar}-W{uke:02d})"
            else:
                kadens = f"går hver {kilde.min_dager_mellom}. dag"
            print(f"  [vent] {kilde.name:<20} hentet {nar}, {kadens}")

        if not kilder:
            if args.planlagt:
                print("\n::error::Planlagt kjøring samlet ingenting — alle kilder "
                      "ble hoppet over av frekvensvakten. Uka er tapt hvis dette "
                      "ikke undersøkes.")
                return 1
            print("\n  Ingen kilder er forfalt. --tving overstyrer.")
            return 0

    # 2b. Hopp over uker som allerede ligger skrevet.
    #
    # Frekvensvakten spør «er det lenge siden sist», denne spør «finnes
    # denne uka allerede». For en kilde uten etterslep er de nesten det
    # samme spørsmålet. For lusetall er de det ikke: kjører du to ganger
    # i samme uke, peker begge kjøringene på SAMME gyldighetsdato, og
    # uten denne vakten blir den andre en .2-fil ved siden av den første.
    #
    # Sjekken skjer før hentingen, som i backfill.py: en uke som er
    # ferdig skal ikke koste et API-kall for å oppdages.
    #
    # --tving overstyrer. Det er hele poenget med flagget, og løpenummeret
    # finnes nettopp for det tilfellet der du vet hva du gjør.
    # Kilder denne kjøringen hoppet over MED VILJE, med grunnen. Settes bare
    # av steg 2b. Tilsynet i datarepoet kan ellers ikke skille «uka lå
    # skrevet fra før» fra «kilden ble aldri forsøkt», og de to ser like ut
    # i health.json. Se health._stemple_hopp for hvorfor de tre ANDRE
    # stedene en kilde faller ut ikke kvitteres ut her.
    hoppet: dict[str, str] = {}

    # Kilder med en dato som bare ligger som ufullstendige snapshots. De
    # hentes på nytt (se under), og changeloggen for datoen skal da være
    # det hele snapshotets, også når det ikke gir en eneste endring.
    gjentatt: set[str] = set()

    if not args.torrkjor and not args.tving:
        skrevet = [k for k in kilder
                   if k.name in snapshot.finnes_allerede(k.gjelder_for(kjoredato))]
        # LIGGER DATOEN BARE UFULLSTENDIG, er uka ikke hentet (fra
        # 03.11.2026). Mandagens halve snapshot blir stående, og
        # gjenkjøringen skriver et nytt ved siden av (løpenummer). Det er
        # frekvensvakten over som slipper kilden gjennom — health.oppdater
        # gir et ufullstendig snapshot ingen `sist_ok` — og her den ikke
        # skal stoppes igjen.
        for kilde in skrevet:
            gjelder = kilde.gjelder_for(kjoredato)
            if not snapshot.helt_skrevet(kilde.name, gjelder):
                gjentatt.add(kilde.name)
                print(f"  [delvis] {kilde.name:<20} {gjelder} ligger bare som "
                      f"ufullstendig snapshot; hentes på nytt")
        ferdige = [k for k in skrevet if k.name not in gjentatt]
        for kilde in ferdige:
            gjelder = kilde.gjelder_for(kjoredato)
            print(f"  [har]  {kilde.name:<20} {gjelder} "
                  f"ligger skrevet fra før")
            hoppet[kilde.name] = f"{gjelder} ligger skrevet fra før"
        kilder = [k for k in kilder if k not in ferdige]

        if not kilder:
            # Kvitteringen skrives FØR returen. Hoppet står ellers bare i
            # Actions-loggen, og den utløper mens snapshotene blir liggende
            # — da ville tilsynet onsdag ikke kunne se at hoppet var med
            # vilje.
            #
            # MEN BARE NÅR DEN ER NY FOR ISO-UKA (fra 07.12.2026). Grenen
            # ble kalt smal, og den er det ikke: den er tirsdagens
            # gjenkjøring i hver frisk uke. Frekvensvakten holder igjen de
            # ukentlige, og 2b hopper over de med etterslep — alle hoppet,
            # ingenting hentet. Kvitteringen flyttet da `sist_hoppet_over`
            # fra mandag til tirsdag, i samme ISO-uke, og det var hele
            # commiten: 10.11, 18.11 og 25.11 skrev samle.yml bare
            # health.json (1e49999, 5c825fd, 00fdd69), med MANDAGENS
            # emnelinje fra siste_kjoring.txt. main flyttet seg, bygg.yml
            # bygde hele nettstedet, og Publiser prøvde igjen.
            #
            # Tilsynet spør bare om ISO-uka (`_isouke` i datarepoets
            # tilsyn.py), så en kvittering fra mandag svarer det samme som
            # en fra tirsdag. Står hver hoppet kilde alt kvittert denne
            # uka, skriver kjøringen ingenting: arbeidstreet er rent,
            # samle.yml har ingenting å committe, og main står der den
            # sto. Mangler én kvitteringen for uka, skrives fila som før.
            if _hopp_ny_for_uka(hoppet, kjoredato):
                health.skriv(health.oppdater(
                    [], kjoredato, None,
                    kadens={k.name: k.min_dager_mellom for k in alle_kilder},
                    hoppet=hoppet,
                )[0])
            else:
                print("  Hoppene er alt kvittert for denne ISO-uka; "
                      "health.json røres ikke.")
            if args.planlagt:
                print("\n::error::Planlagt kjøring samlet ingenting — alle kilder "
                      "hadde allerede skrevet snapshotet sitt. Undersøk om "
                      "jobben kjørte to ganger.")
                return 1
            print("\n  Alle kilder har allerede skrevet. --tving overstyrer.")
            return 0

    # 3. Kjør dem, isoler feil
    observasjoner, resultater = runner.run_all(
        kilder, kjoredato, arkiver=not args.torrkjor
    )
    for r in resultater:
        print(f"  [{'ok  ' if r.ok else 'FEIL'}] {r.source:<20} {r.count:>6} observasjoner")
        if not r.ok:
            print(f"         {r.error.strip().splitlines()[-1]}")

    if args.torrkjor:
        print(f"\nTørrkjøring — {len(observasjoner)} observasjoner, ingenting skrevet.")
        return 0

    # 4 og 5. Diff og skriv, PER KILDE og på kildens egen dato.
    #
    # Én dato for hele kjøringen var feilen: lusetall henter uke N-4, så
    # kjøredatoen ligger fire uker etter uka dataene gjelder for. Fila
    # het da 2026-08-24 mens radene i den var observert 2026-07-27, og
    # backfillen av den samme uka skrev 2026-07-27 — samme uke, to
    # filnavn, en skjøt midt i serien.
    #
    # Diffen må fortsatt skje FØR skrivingen for hver kilde, ellers
    # finner previous() kildens egen ferske fil og diffen blir tom.
    naa = snapshot.to_frame(observasjoner)
    endringsdeler = []
    filer = []
    kilde_per_navn = {k.name: k for k in kilder}
    # Helsetilstanden FØR denne kjøringen, lest én gang: volumvaktens
    # referanse er den samme for merket her og for varselet i steg 8.
    helse_for = health.les()

    for r in resultater:
        if not r.ok:
            continue
        egne = [o for o in observasjoner if o.source == r.source]
        if not egne:
            continue
        # UFULLSTENDIG, spurt før snapshotet skrives (MALING-DRIFT F3.1).
        # Snapshotet skrives likevel, så uka ikke blir et hull; merket står
        # på radene, og diffen lager ingen «borte» fra det. Volumvarselet i
        # steg 8 står som før.
        merke = health.ufullstendig(r.source, r.count, helse_for)
        if merke == "ja":
            print(f"  [delvis] {r.source:<20} snapshotet skrives merket "
                  f"ufullstendig; changeloggen lager ingen «borte» fra det")
        # `startdatofelt` er kildens eget navn på entitetens fødselsdato.
        # Uten det ville en ekte nyregistrering i en utvidelsesuke blitt
        # merket utvalgsutvidelse sammen med de gamle — se diff.compare.
        kilde = kilde_per_navn.get(r.source)
        endringsdeler.append(diff.compare(
            snapshot.to_frame(egne), r.gjelder_for,
            startdatofelt=getattr(kilde, "startdatofelt", ""),
            ufullstendig=merke == "ja",
        ))
        filer += snapshot.write(egne, r.gjelder_for, ufullstendig=merke)

    endringer = diff.slaa_sammen(endringsdeler)

    # 6. Scor endringene
    scoret = signals.score(endringer)

    # 7. Legg til i endringsloggen (egen fil per dato, aldri omskriving)
    changelog.skriv_per_dato(endringer)
    # En gjenkjøring etter et ufullstendig snapshot som ikke ga en eneste
    # endring: radene fra det ufullstendige skal ikke bli stående.
    for r in resultater:
        if (r.ok and r.source in gjentatt and r.count
                and endringer.filter(pl.col("source") == r.source).is_empty()):
            changelog.tom_for(r.source, r.gjelder_for)

    # 8. Oppdater helsetilstand
    #
    # KJØREDATOEN, ikke gyldighetsdatoen. health.json svarer på «når
    # forsøkte vi sist», og det er et spørsmål om oss. Sendes kildens
    # gyldighetsdato hit, tror frekvensvakten at lusetall sist kjørte for
    # fire uker siden hver eneste uke — nøyaktig feilen F4 rettet.
    #
    # `naa` sendes med: feltvakten teller rader per (kilde, felt) og ser
    # et felt forsvinne som volumvakten er for grovkornet til å merke.
    tilstand, nede = health.oppdater(
        resultater, kjoredato, naa,
        kadens={k.name: k.min_dager_mellom for k in alle_kilder},
        hoppet=hoppet,
    )
    health.skriv(tilstand)
    # Kjente funn med utløpsdato (`kjente_funn` i config.yml): et varsel
    # som treffer et, står i loggen og issuen som «kjent, til <dato>», men
    # setter ikke tilsyn og gjør ikke uka DELVIS. Se health.sorter_kjente.
    nede, kjente = health.sorter_kjente(nede, kjoredato)

    # 9. Avgjør prediksjoner hvis vinduet er ute
    #
    # REKKEFØLGE: må skje ETTER snapshot.write(). Et anslag med vindu som
    # lukker i dag skal se dagens observasjon. Flyttes dette opp foran
    # skrivingen, dømmes anslaget på forrige ukes tall og taper en uke —
    # stille, fordi utfallet blir et fullt gyldig "bom".
    #
    # Et formatavvik felles IKKE kjøringen der og da. Innsamlingen er
    # viktigere enn prediksjonene: mister du uka, kan den ikke hentes
    # igjen, mens en feilskrevet YAML kan rettes i morgen. Avviket
    # samles opp og gjør jobben rød på slutten — ::error::, ikke
    # ::warning::.
    #
    # Det er IKKE et tilsynsvarsel, og lå i tilsyn-lista i noen timer
    # 31.08.2026 fordi beslutningsteksten ble lest bokstavelig. Et
    # anslag som ikke lot seg lese, ble hoppet over av evaluer() — det
    # er en leveranse som uteble, ikke en observasjon om at dataene ser
    # rare ut. Og «i morgen» finnes ikke for et anslag hvis vindu lukket
    # i dag.
    #
    # KJØREDATOEN: «er vinduet ute nå» er et spørsmål om kalenderen, ikke
    # om hvilken uke en enkelt kilde gjelder for. Et anslag med frist
    # 24.08 forfaller 24.08, uansett hvor stort etterslep kilden det
    # måles mot har.
    formatfeil = predictions.valider()
    fasit = predictions.evaluer(kjoredato)
    predictions.skriv(fasit, kjoredato)

    # 10. Skriv commit-melding
    melding = bygg_commitmelding(kjoredato, resultater, endringer, scoret, fasit)
    paths.COMMIT_MSG_PATH.parent.mkdir(parents=True, exist_ok=True)
    paths.COMMIT_MSG_PATH.write_text(melding, encoding="utf-8")

    # 11. Oppsummer
    traff = signals.treff(scoret)
    uklassifisert = scoret.height - traff.height
    bevegelse = diff.bevegelse(endringer)
    utvidelse = endringer.height - bevegelse.height

    print(f"\n  {len(filer)} snapshot skrevet")
    print(f"  {bevegelse.height} endringer, {traff.height} scoret, "
          f"{uklassifisert} uklassifiserte")
    if utvidelse:
        berort = (endringer.filter(pl.col("change_type") == diff.UTVALGSUTVIDELSE)
                  ["entity_id"].n_unique())
        print(f"  {utvidelse} rader er utvalgsutvidelse ({berort} nye entiteter "
              f"i utvalget) — lagret, men ikke talt som bevegelse")
    for linje in endepunktlinjer(endringer):
        print(f"  {linje}")

    # Den ene summen som ikke kan stemme ved et sammentreff. Går den ikke
    # opp, teller scoringen feil, og da er alt under her upålitelig.
    if scoret.height != endringer.height:
        print(f"::error::Scoringen mistet rader: {scoret.height} ut mot "
              f"{endringer.height} inn. Se docs/SIGNALREGLER.md punkt 0.")

    if fasit.height:
        print(f"  {fasit.height} prediksjon(er) avgjort:")
        for rad in fasit.iter_rows(named=True):
            print(f"    · [{rad['utfall']}] {rad['id']} — {rad['begrunnelse']}")

    for rad in traff.head(15).iter_rows(named=True):
        print(f"    · {rad['entity_name']}: {rad['field']} "
              f"{rad['old_value']} → {rad['new_value']}  [{rad['signal']}]")

    # Blindsonen, med navn. Uten denne lista vet du ikke hva du ikke ser.
    topp_uten = signals.uklassifiserte_felter(scoret)
    if topp_uten:
        print("  uklassifisert, vanligste felter:")
        for felt, antall in topp_uten:
            print(f"    · {felt}: {antall}")

    # Tre ulike årsaker havner i samme liste, og de peker på hver sin
    # oppgave: kilden er nede (har fungert før, feiler nå), den leverte
    # for lite (volumvakten), eller den leverte men ba om tilsyn
    # (Source.advarsler, f.eks. et NACE-søk uten treff). Meldingen sier
    # derfor ikke "leverer ikke" — to av tre tilfeller leverte. Hver
    # enkelt streng sier hvilken det er.
    #
    # Alle tre er OBSERVASJONER OM INNHOLDET. `formatfeil` sto her fram
    # til 31.08.2026 og hører ikke hjemme: den sier at en fil vi selv
    # eier ikke lot seg lese, og det er en uteblitt leveranse. Se
    # feilende-lista nederst.
    tilsyn = (nede
              + [a for r in resultater for a in r.advarsler])

    if tilsyn:
        print(f"\n  KREVER TILSYN: {', '.join(tilsyn)}")
        # ::warning::, ikke exit 1. Se
        # docs/beslutninger/2026-08-31-tilsyn-feiler-ikke-jobben.md.
        #
        # Strekket bak et innholdsvarsel NULLSTILLES IKKE når terskelen
        # er brutt. Et brudd rødlyser derfor hver uke til rotårsaken er
        # fikset — 90 og 172 uker for lusetalls to døde felter — og en
        # status som er rød av grunner som ikke er DENNE ukas problem,
        # slutter å bære informasjon. Da leses ikke det røde krysset,
        # og det er verst den uka en reell feil kommer i tillegg.
        #
        # Annotasjonen står på egen linje uten innrykk: GitHub tolker
        # bare ::-kommandoer som begynner i kolonne 0.
        print(f"::warning::KREVER TILSYN: {', '.join(tilsyn)}")

    # Kjente funn: i loggen og, via ::warning::, i issuen hvis noe annet
    # åpner den. Ikke i `tilsyn`, så de gjør ikke uka DELVIS alene.
    if kjente:
        print(f"\n  KJENT, IKKE TILSYN: {', '.join(kjente)}")
        print(f"::warning::KJENT, IKKE TILSYN: {', '.join(kjente)}")

    # DELVIS-merket i commit-meldingen hang på exit-koden, og bare på
    # den. Skulle merket fulgt exit-koden videre, ville denne endringen
    # stille gjort ukene med et kvalitetsvarsel om til hele uker i
    # `git log` — samme feilmodus som merket ble innført for å hindre.
    # Datarepoets samle.yml leser derfor dette utfallet i tillegg til
    # exit-koden, og merket står nøyaktig der det sto før.
    _actions_output("tilsyn", "true" if tilsyn else "false")

    # Det som feller jobben: noe som skulle vært skrevet, ble det ikke.
    # To kilder til det, med hver sin melding fordi de krever helt ulike
    # ting av den som leser loggen. Begge samles opp før returen — den
    # ene skal ikke skjule den andre.
    tapt = False

    # (a) En kilde som var forfalt og skulle hentes, men som kastet et
    # unntak i fetch/parse. Da mangler uka en kilde, og uka kan ikke
    # hentes igjen senere — regel 5 i CLAUDE.md. Det er en annen
    # alvorlighetsgrad enn «et felt ser mistenkelig stabilt ut over
    # tid», og de to skal ikke dele signal.
    #
    # Målt på `resultater`, ikke på tilsyn-lista: `nede` blander de to
    # kategoriene i én liste av strenger, og «lyktes hentingen» er et
    # spørsmål r.ok svarer på direkte. Å lese det ut av teksten igjen
    # ville vært nok et mål som LIGNER det vi vil vite (CLAUDE.md 1b-2).
    feilende = [r.source for r in resultater if not r.ok]

    # Navnene ut til workflowen, i sin egen kanal — samme grunn som
    # `tilsyn`: exit-koden er ett bit og er lovet bort til «uka mangler
    # data», og den kan ikke bære HVILKE kilder det gjelder.
    #
    # Uten dette måtte samle.yml påstå noe den ikke vet. Den sa «Denne uka
    # har ikke noe fullstendig snapshot» også når én av elleve kilder
    # feilet — og da er de ti andre skrevet, uka er delvis og ikke tom, og
    # den som leser meldingen får et verre bilde enn det som er sant.
    #
    # TOM STRENG er ikke «ingen kilder feilet». Den er «vi vet ikke»:
    # dør kjøringen før denne linja, eller feiler checkout av kodrepoet
    # slik at run.py aldri starter, settes utfallet aldri, og
    # `${{ steps.samle.outputs.mangler }}` blir tom. De to tilfellene må
    # skilles av LESEREN, og samle.yml gjør det på `outcome` ved siden av.
    # Samme skille som `utvalg` og `published_at`: fraværet av en verdi er
    # ikke en verdi (CLAUDE.md 1b-3, 1b-7).
    _actions_output("mangler", ",".join(feilende))

    if feilende:
        print(f"\n::error::Innsamlingen feilet for {', '.join(feilende)}. "
              f"Denne uka mangler kilden(e) over, og uka kan ikke hentes "
              f"igjen senere.")
        tapt = True

    # (b) Et anslag i predictions/ som ikke lot seg lese. Samme form,
    # annet objekt: `predictions.evaluer()` hopper over anslaget, så et
    # vindu som lukket i dag blir aldri avgjort. Fila er vår egen og kan
    # rettes på et minutt — men bare hvis noen får vite det, og en
    # ::warning:: i et Annotations-panel er ikke det.
    if formatfeil:
        print(f"\n::error::Prediksjonsformat: {', '.join(formatfeil)}. "
              f"Anslaget ble ikke avgjort denne kjøringen — et vindu som "
              f"lukket i dag, lukket uten dom.")
        tapt = True

    return 1 if tapt else 0


if __name__ == "__main__":
    raise SystemExit(main())
