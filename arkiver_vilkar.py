"""Arkiverer vilkårssidene kildene våre gis ut under, som kropper med hash.

    python arkiver_vilkar.py                 # arkiver det som finnes nå
    python arkiver_vilkar.py --torrkjor      # si hva som ville skjedd

Kjøres månedlig av `vilkar.yml` i datarepoet.

## Hvorfor

`docs/LISENSKJEDE.md` siterer vilkårene ordrett, med datoen de ble lest.
Fram til 06.10.2026 lå ingen av sidene i arkivet: sitatene var lest, men
ikke tatt vare på, og en påstand om hva en tredjepart skrev en gitt dag
kunne ikke etterprøves mot det som faktisk sto der. Vilkår endres uten at
noe i dataene beveger seg (LISENSKJEDE.md, ingressen), og den forrige
versjonen finnes ikke hos utgiveren når den nye er lagt ut. Samme
argument som CLAUDE.md 1b-5 punkt 2, for en annen slags kropp.

## Hva som lagres

Kroppen slik den kom, gzippet, i `data/arkiv/vilkar-<part>/`, gjennom
`raw.arkiver_ny()`: en kropp som er byte-identisk med en som allerede
ligger der, skrives ikke på nytt. Hashen er sha256 av de ukomprimerte
bytene, som for alle andre arkivkropper.

HTML-sider bærer ofte markup som endrer seg uten at teksten gjør det
(skript-hasher, tokens). Loggfila har derfor også `tekst_sha256`: hashen
av den synlige teksten, så en leser kan se om VILKÅRENE endret seg eller
bare sida rundt dem. Det er en hjelp til å lese, ikke en erstatning for
kroppen.

`published_at` leses fra `Last-Modified` der tjenesten sender den, og
står ellers tom — aldri hentetidspunktet (CLAUDE.md 1b-7).

En kropp som er kortere enn halvparten av forrige versjon, eller som
mangler partens kjennetegn, går i karantene (`regler()`, core/karantene.py)
i stedet for inn i serien, og kjøringen ender rød.

## Hvorfor dette ikke er en kilde

En vilkårsside er ikke data om havbruk, og den gir ingen `Observation`.
Den arkiveres som `arkiver_auksjon.py` gjør: kroppen først, og et
eventuelt uttrekk senere av noe som er skrevet mot en kropp som finnes.

## Kodeproveniens

Fra 06.10.2026, som de andre arkiverte kroppene. Før noe hentes, kaller
skriptet `kodeproveniens.krev_sporbar()`, samme sperre som `run.py`:
arbeidstreet må være rent og HEAD må finnes på origin/main, ellers
stopper det med `::error::` og exit 1. Hver arkivert kropp får
`kode_commit`, `kode_rent` og `fetched_at` i dagens loggfil, ved siden
av sha256-en. Loggfila er sidevogna: én per kjøring, ikke én per kropp.
`--torrkjor` skriver ingen fil og er unntatt, som i run.py. Logger
skrevet før 06.10.2026 har ikke feltene, og de fylles ikke inn i
ettertid (CLAUDE.md regel 2). Se
docs/beslutninger/2026-10-06-arkivkropper-kodeproveniens.md.
"""

import argparse
import datetime as dt
import gzip
import hashlib
import json
import sys

import httpx

from core import karantene
from core import kodeproveniens
from core import raw as raw_arkiv
from core.karantene import synlig_tekst
from sources import _http

# Én mappe per part, så `arkiver_ny()` sammenligner hver side bare med
# sine egne tidligere kropper. Adressene er de LISENSKJEDE.md siterer.
SIDER = {
    "barentswatch": "https://www.barentswatch.no/artikler/api-vilkar",
    "fiskeridir": ("https://www.fiskeridir.no/statistikk-tall-og-analyse/"
                   "lisens-for-bruk-av-fiskeridirektoratets-data"),
    # FLYTTET. LISENSKJEDE.md siterte `/bruk-av-data-fra-bronnoysund-
    # registrene/apne-data/` (lest 14.09.2026). MÅLT 06.10.2026: den gir
    # 404, og Brregs egen gamle adresse `/produkter-og-tjenester/apne-data/`
    # videresender hit. Lisenssetningen står ordrett på denne siden.
    "brreg": ("https://www.brreg.no/bruke-data-fra-bronnoysundregistrene/"
              "datasett-og-api/"),
    # `lovdata` (https://lovdata.no/info/brukeravtale) til 04.11.2026.
    # Lovdata-hentingene er stoppet: robots.txt stenger hele lovdata.no
    # for `User-agent: *` (MALING-NYE-KILDER F10.3), og Heine bestemte
    # 03.11 at ingenting hentes automatisk derfra. Kroppene i
    # `vilkar-lovdata/` står; en ny versjon av brukeravtalen oppdages av
    # den månedlige regelverkssjekken og legges inn for hånd (RUNBOOK).
    # Fra 09.10.2026: vilkåret `unntaksvekst` og analysesiden for
    # unntaksvekst bygger på. Se sources/unntaksvekst.py, `attribusjon`.
    "mattilsynet": ("https://www.mattilsynet.no/om-mattilsynet/"
                    "vil-du-bruke-innhold-fra-mattilsynet"),
    # Fra 03.11.2026 (docs/MALING-NYE-KILDER.md). NMDCs landingsside for
    # regomr.geojson, som utgivelsesvakt.py arkiverer: CC BY 4.0 står her
    # (LISENSKJEDE merknad D). DOI-en videresender hit.
    "nmdc": ("https://metadata.nmdc.no/metadata-api/landingpage/"
             "cf16c4a384162756a63ab26c9380e000"),
    # Bransjemedia, kandidat c. Arkivert fordi de er grunnen til at RSS-
    # fangsten IKKE bygges: Fiskeribladet og Intrafish krever avtale for
    # «skraping, crawling, indeksering, tekst/datautvinning». iLaks har
    # ingen vilkårsside å arkivere.
    #
    # `kyst` (Oceanspace Medias abonnementsvilkår for Kyst.no) til
    # 03.12.2026. Den dagen svarte sida med en bot-vegg, «Are we human?»,
    # en proof-of-work-sjekk fra Labrador (2 101 B, sha256 c3d71229…), og
    # kroppen gikk i karantene. Den er kvittert avvist: utgiveren stenger
    # automatisk henting, og vi går ikke rundt veggen — ikke via Wayback,
    # ikke med en annen user-agent. Kroppene i `vilkar-kyst/` står, den
    # siste fra 08.11.2026 (LISENSKJEDE.md, raden for bransjemedia).
    "fiskeribladet": "https://www.fiskeribladet.no/vilkar",
    "intrafish": "https://www.intrafish.no/vilkar",
    # Fra 08.11.2026 (økt 4e, R4 punkt 1): vilkårene for arkivmappene som
    # sto uten rad i LISENSKJEDE.md (mappetabellen der).
    #
    # Kystverket: AIS-dataene BarentsWatch videreformidler (`ais-bw*`), og
    # siden `ais-5632` ble vurdert mot. Adressen er den
    # `/navigasjonstjenester/ais/tilgang-pa-ais-data/` videresender til.
    "kystverket": ("https://www.kystverket.no/sjotransport-og-havn/ais/"
                   "tilgang-pa-ais-data/"),
    # regjeringen.no svarer 403 for oss (også på robots.txt). Siden
    # bunnteksten lenker til, er hentet fra Wayback, som pressemeldingene
    # i `regjeringen-pressemeldinger/`. Den gjelder BILDER OG VIDEO; at det
    # ikke finnes en side for tekst, er nettopp det kroppen belegger.
    "regjeringen": ("https://web.archive.org/web/20260719185943id_/"
                    "https://www.regjeringen.no/no/om-nettstedet/"
                    "bruk-av-bilder-og-videomateriale/id2715005/"),
    # NVA (Nasjonalt vitenarkiv) er der ekspertgruppens og styringsgruppens
    # rapporter ligger (KILDE-EKSPERTGRUPPEN.md, KARTLEGGING-STYRINGSGRUPPEN.md).
    # Utgiverens egen metadatapost per rapport, med `license` per fil. Se
    # `HODER`: uten Accept svarer API-et 303 til landingssiden.
    "nva-ekspertgruppen-2023": ("https://api.nva.unit.no/publication/"
                                "01994cb82ce4-31ac5354-b12a-42ed-820d-53c7742dbf55"),
    "nva-ekspertgruppen-2024": ("https://api.nva.unit.no/publication/"
                                "01994cb7facb-da5afa0e-2dc3-4765-a015-38945ec9331c"),
    "nva-ekspertgruppen-2025": ("https://api.nva.unit.no/publication/"
                                "019aba84ab68-b20c77b4-309f-44d5-93b6-f2d1f9a2d4c2"),
    "nva-styringsgruppen-2025": ("https://api.nva.unit.no/publication/"
                                 "019aba7bca57-4c5e6ab3-6e6e-4452-b168-0791a751b0a1"),
    # Lisenstekstene selv (R4 punkt 1: «arkivere NLOD- og CC BY-teksten»).
    # Brreg og Mattilsynet oppgir ingen egen attribusjonsform, og formen
    # LISENSKJEDE siterer for dem står i NLOD punkt 5, ikke på deres sider.
    # Fiskeridirektoratet lenker til 1.0, Brreg og Mattilsynet til 2.0.
    "nlod-1.0": "https://data.norge.no/nlod/no/1.0",
    "nlod-2.0": "https://data.norge.no/nlod/no/2.0",
}

# Ekstra hoder per part. NVA-API-et gir JSON bare når det blir bedt om det.
HODER = {part: {"Accept": "application/json"}
         for part in SIDER if part.startswith("nva-")}

LOGG_KILDE = "vilkar"

# ## Når en kropp er mistenkt (MALING-DRIFT F1.1, fra 03.11.2026)
#
# Til 03.11.2026 lagret skriptet alt som kom med status 200: en feilside,
# en tom liste og en halv kropp ble fem nye kropper hver, og kjøringen var
# grønn. Nå går en mistenkt kropp i karantene (core/karantene.py), og
# kjøringen ender rød.
#
# Mot forrige versjon av samme vilkår:
#   * synlig tekst minst HALVPARTEN av forrige versjons, og
#   * kjennetegnet under i den synlige teksten.
# Første versjon av et vilkår har ingen forrige, og ikke noe målt
# kjennetegn: der gjelder bare minstelengden.
#
# KJENNETEGNET er målt i arkivet 03.11.2026, i hver kropp som lå der (2–3
# per part, analyse/drift/kjennetegn.txt). Fire av sidene nevner lisensen
# de er arkivert for, NLOD; Mattilsynets side nevner den ikke, men hviler
# på opphavsretten. Forsvinner ordet, er det enten ikke vilkårssiden
# lenger, eller så har vilkåret endret seg — begge deler skal en leser se
# før kroppen blir forrige versjon.
KJENNETEGN = {
    "barentswatch": "NLOD",
    "fiskeridir": "NLOD",
    "brreg": "NLOD",
    "mattilsynet": "opphavsrett",
    # Fra 03.11.2026, målt i den synlige teksten på sidene slik de ble
    # hentet den dagen (docs/MALING-NYE-KILDER.md, c og e). NMDC: lisensen
    # utgivelsesvakten hviler på. Fiskeribladet og Intrafish: ordet i
    # forbudet som er grunnen til at RSS-fangsten ikke bygges.
    "nmdc": "CC BY 4.0",
    "fiskeribladet": "datautvinning",
    "intrafish": "datamining",
    # Fra 08.11.2026, målt i kroppene hentet den dagen. Kystverket: lisensen.
    # regjeringen.no: sidas tittel. NVA: lisensverdien selv, «Generelle
    # bruksvilkår». Skifter en rapport lisens, skal det SES før kroppen blir
    # forrige versjon — det er en endring i vilkåret, ikke i markupen.
    "kystverket": "NLOD",
    "regjeringen": "opphavsrett",
    "nva-ekspertgruppen-2023": "copyright-act",
    "nva-ekspertgruppen-2024": "copyright-act",
    "nva-ekspertgruppen-2025": "copyright-act",
    "nva-styringsgruppen-2025": "copyright-act",
    # Ordet hver bestemmelse i lisensen er skrevet rundt (målt 08.11.2026).
    "nlod-1.0": "lisensgiver",
    "nlod-2.0": "lisensgiver",
}
# Halvparten av den korteste synlige teksten i arkivet, vilkar-brreg med
# 1 480 tegn (analyse/drift/kjennetegn.txt). Samme halvering som regelen
# mot forrige versjon; feilsiden i MALING-DRIFT har 62.
MINSTE_TEKST = 740
ANDEL_AV_FORRIGE = 0.5


def kilde(part: str) -> str:
    return f"vilkar-{part}"


def regler(part: str) -> list:
    """Reglene for en ny kropp for `part`, mot det som ligger i serien."""
    tidligere = raw_arkiv.kropper(kilde(part))
    if not tidligere:
        return [karantene.ikke_tom, karantene.minst_tekst(MINSTE_TEKST)]
    with gzip.open(tidligere[-1], "rb") as f:
        forrige = f.read()
    ut = [karantene.ikke_tom, karantene.andel_av_forrige(forrige, ANDEL_AV_FORRIGE)]
    if part in KJENNETEGN:
        ut.append(karantene.nevner(KJENNETEGN[part]))
    else:
        print(f"::warning::Vilkårsarkivering: {part} har ingen målt KJENNETEGN. "
              f"Mål det i arkivet (analyse/drift/kjennetegn.py) og før det opp.")
    return ut


def _hent(klient: httpx.Client, url: str) -> tuple[bytes, str]:
    hoder = next((HODER[p] for p, u in SIDER.items() if u == url and p in HODER), {})
    r = _http.get(klient, url, hva=f"vilkårsarkiv {url}", headers=hoder)
    # En Wayback-kropp: utgiverens Last-Modified er bevart som
    # X-Archive-Orig-Last-Modified. Waybacks egne tidspunkter er ARKIVETS,
    # ikke utgiverens (CLAUDE.md 1b-7 punkt 2).
    if "web.archive.org/" in url:
        return r.content, r.headers.get("X-Archive-Orig-Last-Modified", "")
    return r.content, r.headers.get("Last-Modified", "")


def arkiver(klient: httpx.Client, part: str, url: str, dato: str,
            torr: bool) -> dict:
    try:
        kropp, utgitt = _hent(klient, url)
    except Exception as e:
        print(f"::error::Vilkårsarkivering: {url} kunne ikke hentes: {e}")
        return {"part": part, "url": url, "feil": str(e)}

    tekst_sha = hashlib.sha256(synlig_tekst(kropp).encode("utf-8")).hexdigest()
    post = {"part": part, "url": url, "byte": len(kropp),
            "tekst_sha256": tekst_sha, "published_at": utgitt}
    grunner = karantene.vurder(kropp, regler(part))
    if torr:
        print(f"  {'ville satt i karantene' if grunner else 'ville arkivert'}  "
              f"{len(kropp):>7} B  {url}" + (f"  ({'; '.join(grunner)})" if grunner else ""))
        return dict(post, torrkjoring=True, grunn=grunner)

    # Når VI hentet kroppen (CLAUDE.md 1b-7: OSS, ikke kilden).
    hentet = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if grunner:
        return dict(post, **karantene.sett_inn(
            kilde(part), dato, kropp, grunner, jobb="vilkar", fetched_at=hentet,
            url=url, published_at=utgitt, tekst_sha256=tekst_sha))
    sha, ny = raw_arkiv.arkiver_ny(kilde(part), dato, kropp)
    print(f"  {'NY' if ny else 'uendret':<8} {len(kropp):>7} B  "
          f"{sha[:16]}…  tekst {tekst_sha[:12]}…  {url}")
    return dict(post, sha256=sha, ny=ny, fetched_at=hentet)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--torrkjor", action="store_true")
    p.add_argument("--dato", default="",
                   help="observed_at for arkivfilene. Standard: i dag. "
                        "Sendes inn og leses ikke av noen underfunksjon (1b).")
    a = p.parse_args(argv)

    dato = a.dato or dt.date.today().isoformat()
    print(f"Vilkårsarkivering {dato}" + ("  (TØRRKJØRING)" if a.torrkjor else ""))

    # KAN KJØRINGEN GJØRES REDE FOR? Spurt før noe hentes. Se modulens
    # docstring, «Kodeproveniens».
    proveniens: dict = {}
    if not a.torrkjor:
        try:
            sha, tilstand = kodeproveniens.krev_sporbar()
        except kodeproveniens.IkkeSporbar as e:
            print(f"::error::Vilkårsarkiveringen startet ikke: {e}")
            return 1
        proveniens = {"kode_commit": sha, "kode_rent": tilstand}
        print(f"  kode        {sha[:12]}  rent, på origin/main")

    # Ingen egen User-Agent: `sources/_http.py` setter den for alle kall,
    # med kontaktadressen fra HAVBRUK_KONTAKT, og overstyrer kallerens.
    with httpx.Client(timeout=60.0, follow_redirects=True) as klient:
        logg = [arkiver(klient, part, url, dato, a.torrkjor)
                for part, url in SIDER.items()]

    for r in logg:
        if "sha256" in r:
            r.update(proveniens)

    nye = sum(1 for r in logg if r.get("ny"))
    feil = sum(1 for r in logg if "feil" in r)
    # En tørrkjøring som ville satt noe i karantene, er like rød som den
    # ekte ville vært: det er det den finnes for å si.
    karantenert = sum(1 for r in logg if r.get("status") == karantene.STATUS
                      or (r.get("torrkjoring") and r.get("grunn")))
    print(f"\n{len(logg)} side(r), {nye} ny(e) kropp(er), {feil} feil, "
          f"{karantenert} i karantene.")

    if not a.torrkjor:
        mappe = raw_arkiv.ARKIV_DIR / LOGG_KILDE
        mappe.mkdir(parents=True, exist_ok=True)
        # Løpenummer ved flere kjøringer samme dag, som de andre skriptene.
        # Til 03.11.2026 ble loggen hoppet over når dagens fantes: en
        # kjøring for hånd samme dag som en annen la nye kropper i arkivet
        # uten fetched_at og kode_commit (docs/MALING-NYE-KILDER.md).
        sti, n = mappe / f"{dato}.logg.json", 2
        while sti.exists():
            sti, n = mappe / f"{dato}.{n}.logg.json", n + 1
        sti.write_text(json.dumps(logg, indent=2, ensure_ascii=False))
        print(f"Logg: {sti}")

    # RØD ved én eneste feil. Kjøringen er månedlig, og en vilkårsside som
    # ikke kan hentes er en måned uten belegg for den parten. De andre
    # sidene er arkivert uansett. En kropp i karantene er det samme: den
    # er tatt vare på, men parten har ingen ny versjon i serien.
    return 1 if feil or karantenert else 0


if __name__ == "__main__":
    sys.exit(main())
