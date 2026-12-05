"""Kildens koder og feltnavn på norsk. VISNINGSLAGET, og bare der.

`TN`, `SALMON`, `rod`, `farge__lesemaate` og `4680.0` er kildens eget
vokabular. Det er riktig i dataene og feil på en side: en oppdretter som
ser «4680.0 TN» ser at hun leser noe som er dumpet, ikke noe som er
skrevet, og slutter å stole på tallet ved siden av.

## Hvorfor en egen modul, og ikke `core/` eller `nettsted.py`

**Ikke `core/`.** Der ligger kontrakten mellom en kilde og lageret, og en
norsk etikett er ikke en del av den. Lå tabellen der, ville en kilde før
eller siden skrevet «tonn» inn i `Observation.value` framfor `TN` — og da
er oversettelsen i dataene, som er nøyaktig det som ikke skal skje.
Regel 1 i CLAUDE.md sier at `core/` ikke endres for en kilde; dette er
den samme grensa fra motsatt side.

**Ikke `nettsted.py`.** To grunner. Tabellen vokser med hvert kodede felt
en ny kilde tar med seg, og den trenger sin egen prøve. Og `vis.py`
skriver `oversikt.html` av de samme snapshotene: to steder som staver
«tonn» hver for seg er formen F6 og F7 hadde.

## Tre regler

1. **Dataene røres ikke.** `data/raw/`, changeloggen, lusetall-CSV-en og
   JSON-LD-en bærer kildens egne verdier. Denne modulen leses bare av en
   mal som skal leses av et menneske. `test_visningsord` holder CSV-en og
   JSON-LD-en utenfor, og det er den prøven som gjør tabellen trygg å
   utvide.

2. **En ukjent kode slipper igjennom UENDRET, og telles.** Faller en ny
   kode ut av tabellen, er det riktige å vise kildens verdi framfor å
   skjule den eller finne på en oversettelse. Men en stille fallthrough
   er hvordan «SALMON» står på siden igjen om et halvår uten at noen ser
   det, så `UKJENTE` teller hver gang det skjer og byggerapporten skriver
   tallet. Samme begrunnelse som at `filtrert_bort()` skrives hver
   kjøring: et tall man bare ser når det er galt, er et tall ingen
   kjenner normalverdien til.

3. **ORGANISASJONSNUMMER GRUPPERES ALDRI.** Publiseringsvaktens
   `NI_SIFFER` er `(?<![^\\W_]|[.,])\\d{9}(?![^\\W_]|[.,])` — ni siffer
   på rad, uten bokstav, siffer, punktum eller komma inntil.
   «928 957 489» er ikke ni siffer på rad, og en vakt som ikke kan
   tokenisere tallet kan ikke spørre om det er gjort rede for. Derfor er
   `MENGDEFELT` en OPT-IN-liste: et felt grupperes bare hvis det står
   der. Se `test_orgnummer_grupperes_aldri`.

## Oversettelsene er ORDRETTE, ikke tolkninger

`SALMON` blir «laks», ikke «laks og ørret». Fiskeridirektoratet
dokumenterer ikke hvilke arter kodene omfatter — hverken i
`docs/KILDE-AKVAKULTUR.md` eller i responsen vi arkiverer — og en side
som skrev «laks og ørret» ville lagt til en påstand kilden ikke har gjort.
Regel 4 i CLAUDE.md: skill mellom bekreftet og antatt.
"""

from __future__ import annotations

import collections
import datetime as _dt
import re as _re
from zoneinfo import ZoneInfo as _ZoneInfo

# Hver gang en kode faller ut av tabellen: {(felt, kode): antall}.
# Bokføring for byggerapporten, ikke tilstand som påvirker utputtet —
# `verdi()` svarer likt enten telleren er tom eller full.
UKJENTE: collections.Counter = collections.Counter()


# ---------------------------------------------------------------- koder
#
# Nøkkelen er kildens verdi ORDRETT, med kildens egen bruk av store og
# små bokstaver. `akvakultur` skriver enhetene i store bokstaver og
# vanntypen i blandede, og tabellen speiler det framfor å normalisere:
# normaliserer vi, må vi også normalisere ved oppslag, og da er det to
# steder å glemme det ene.

ENHET = {
    "TN": "tonn",
    "KG": "kilo",
    "STK": "stykk",
    "DA": "dekar",
    "M2": "kvadratmeter",
    "M3": "kubikkmeter",
    # MÅLT 20.09.2026: 2 rader i `eierskap`, én tillatelse — NT-LV-0302,
    # `KOMM-AKLIV` (akvakulturdyr i tidlige livsstadier), 5 500 L. Et
    # kulturvolum for levendefôr, og L er SI-symbolet. Koden sto ikke i
    # nyeste akvakultur-snapshot og ble funnet av `UKJENTE` ved første
    # bygg — som er hele grunnen til at telleren finnes.
    "L": "liter",
}

ART = {
    "SALMON": "laks",
    "OTHER_FISH": "annen fisk",
    "SHELL_FISH": "skalldyr",
    "ALGAE": "alger",
}

FARGE = {"rod": "rød", "gul": "gul", "gronn": "grønn"}

VANNTYPE = {
    "Salt": "saltvann",
    "Fresh": "ferskvann",
    "Brackish": "brakkvann",
    "Mixed": "blandet",
}

PLASSERING = {
    "Offshore": "i sjø",
    "Onshore": "på land",
    "Ocean": "åpent hav",
}

KLARERING = {"PERMANENT": "permanent", "TEMPORARY": "midlertidig"}

# FORMÅLET MED TILLATELSEN (`tillatelse_formal`, R1c 03.12.2026).
# Registeret skriver formålet i versaler; ordet er norsk fra før, og her
# står det med små bokstaver. De ti verdiene er registerets egen kodeliste,
# GET /api/v1/license-types/intentions, hentet 03.12.2026.
FORMAAL = {
    "KOMMERSIELL": "kommersiell",
    "SLAKTEMERD": "slaktemerd",
    "FORSKNING": "forskning",
    "UTVIKLING": "utvikling",
    "UNDERVISNING": "undervisning",
    "VISNING": "visning",
    "FISKEPARK": "fiskepark",
    "MANNTALL": "manntall",
    "FANGSTBASERT": "fangstbasert",
    "KULTIVERING": "kultivering",
}

# TILLATELSESTYPEN (`tillatelse_type`, R1c 03.12.2026). Verdien er
# registerets ETIKETT: «Etikett som f.eks. KOMM-MATF.» (Akvakultur-
# registerets OpenAPI 1.0.0, `LicenseTypeOverview.tag`, hentet 03.12.2026).
# Den er en forkortelse av to felt registeret oppgir i klartekst på samme
# tillatelse: formålet (`intentionValue`) og produksjonsstadiet
# (`productionStageValue`). Ordene her er de to verdiene, i etikettens
# rekkefølge og med små bokstaver. Ingenting er tolket.
#
# MÅLT 03.12.2026 i arkivet av `eierskap` fra 30.11.2026 (2 953
# tillatelser): 19 etiketter, og hver har nøyaktig ett par av formål og
# produksjonsstadium. `MANN-MATF` står ikke der; den er målt i arkivet fra
# 21.09.2026 (én tillatelse, MANNTALL og Matfisk).
# `test_raakoder.test_hver_etikett_i_nyeste_arkiv_har_registerets_ord`
# holder tabellen mot nyeste arkiv.
TILLATELSESTYPE = {
    "KOMM-MATF": "kommersiell, matfisk",
    "KOMM-SETT": "kommersiell, settefisk",
    "KOMM-STAM": "kommersiell, stamfisk",
    "KOMM-STAMD": "kommersiell, stamdyr",
    "KOMM-ALTKO": "kommersiell, alger til konsum",
    "KOMM-ALTFA": "kommersiell, alger tidlig fase",
    "KOMM-AKKON": "kommersiell, akvakulturdyr til konsum",
    "KOMM-AKLIV": "kommersiell, akvakulturdyr i tidlige livsstadier",
    "KOMM-AKRAS": "kommersiell, akvakulturdyr til råstoff",
    "KOMM-HAVB": "kommersiell, havbeite",
    "SLAK-MATF": "slaktemerd, matfisk",
    "FORS-MATF": "forskning, matfisk",
    "FORS-STAM": "forskning, stamfisk",
    "UTV-MATF": "utvikling, matfisk",
    "UNDE-MATF": "undervisning, matfisk",
    "UNDE-SETT": "undervisning, settefisk",
    "VISN-MATF": "visning, matfisk",
    "FISK-MATF": "fiskepark, matfisk",
    "FA-MATF": "fangstbasert, matfisk",
    "MANN-MATF": "manntall, matfisk",
}

# EIERTYPEN (`eier_type` og `mottaker_type`, R1c 03.12.2026). Verdien er
# registerets `typeValue`, et engelsk kodeord. Registeret oppgir det norske
# navnet i `typeName` på samme enhet, og ordene her er de navnene med små
# bokstaver.
#
# MÅLT 03.12.2026 med GET /api/v1/entities?entity-nr=<orgnr>, én eller to
# enheter av hver type i arkivet fra 30.11.2026: Aksjeselskap (463 enheter
# i arkivet), Organisasjonsledd (8), Stiftelse (4), Allmennaksjeselskap (2),
# Kommune (1), Forening (1) og Samvirkeforetak (1). `typeName` arkiveres
# ikke, så tabellen kan ikke holdes mot arkivet av en prøve.
#
# PERSONTYPENE STÅR IKKE HER. En eier som er en person hentes ikke og
# vises ikke (regel 3, `sources.eierskap.er_person`). En type som ikke er
# målt, vises ordrett og telles.
EIERTYPE = {
    "LimitedLiabilityCompany": "aksjeselskap",
    "PublicLimitedCompany": "allmennaksjeselskap",
    "OrganizationalSection": "organisasjonsledd",
    "Foundation": "stiftelse",
    "Association": "forening",
    "Municipality": "kommune",
    "CoopCompany": "samvirkeforetak",
}

# LOKALITETENS STATUS I BIOMASSELAGET (`lokalitet_status`, R1c 03.12.2026).
# Kildens felt er `status_lokalitet`, og laget har INGEN kodeliste for det:
# metadataene for lag 0 (gis.fiskeridir.no, Yggdrasil/Biomasse, hentet
# 03.12.2026) oppgir bare aliaset «status lokalitet» og typen streng. Hva
# ordet dekker, sier kilden altså ikke.
#
# MÅLT 03.12.2026: «AKTIV» er eneste verdi i alle 13 snapshots (14 539
# rader). Ordet er norsk fra før og står her med små bokstaver; en annen
# verdi vises ordrett og telles.
LOKALITETSSTATUS = {"AKTIV": "aktiv"}

# `versjon_status` — hva registeret sier om SELVE OPPFØRINGEN, ikke om
# anlegget. MÅLT 22.09.2026: alle 1 782 lokaliteter har `APPROVED`.
#
# At kolonnen da er konstant er ikke en grunn til å utelate den: feltet
# finnes for å kunne være noe annet, og en side som bare viste det når
# det var noe annet ville vært en side der ingen kjenner normalverdien.
VERSJONSSTATUS = {
    "APPROVED": "godkjent",
    "PENDING": "til behandling",
    "REJECTED": "avslått",
    "WITHDRAWN": "trukket",
}

# `versjon_aarsak` — hvorfor registeret laget en ny versjon av
# oppføringen. Kildens egne koder, oversatt. Alle 16 er MÅLT i nyeste
# snapshot; en kode som ikke står her vises ordrett og telles.
VERSJONSAARSAK = {
    "NEW_SITE": "ny lokalitet",
    "IMPORTED": "importert fra gammelt register",
    "SYNCH_FROM_OLD_AREG": "synkronisert fra gammelt register",
    "COORDINATES": "koordinater endret",
    "CAPACITY_CHANGE": "kapasitet endret",
    "CAPACITY_ADJUSTMENT": "kapasitet justert",
    "AREA_EVENT": "arealhendelse",
    "AREA_PLACEMENT": "arealplassering",
    "JOINT_OPERATIONS": "samdrift startet",
    "JOINT_OPERATIONS_ENDED": "samdrift avsluttet",
    "JOINT_OPERATIONS_SHARE_CHANGED": "samdriftsandel endret",
    "TEMP_SITE_PERM_GRANTED": "midlertidig lokalitet gjort permanent",
    "PERM_SITE_TEMP_GRANTED": "permanent lokalitet gjort midlertidig",
    "PERM_SITE_RESURRECTED": "permanent lokalitet gjenopprettet",
    "SITE_GRANT_EXTENDED": "klarering forlenget",
    "DECISION_STATUS_CHANGED": "vedtaksstatus endret",
}

# Tre, ikke to. `kapitteloverskrift` står ikke i nyeste vedtak, men i
# changeloggen: 4 rader fra 2020-12-31, PO 4 og PO 5. Definisjonen står i
# `sources/trafikklysvedtak.py`; fra 21.10.2026 vises den med leserens
# ord (Heines tekstrunde), og kildens verdi i dataene er uendret.
LESEMAATE = {
    "ordrett": "i forskriften",
    "kapitteloverskrift": "i kapitteloverskriften",
    "kapittelhjemmel": "utledet",
    # TREDJE BELEGGSGRAD, fra 23.09.2026. Fargen står ikke i noen
    # forskrift, og det er ikke en mangel i kilden: trafikklyset
    # avgjøres i to trinn, og et GULT område krever ingen bestemmelse.
    # Den står i departementets kunngjøring av fargeleggingen. Se
    # `beslutning.py`. Ikke en verdi i `farge__lesemaate` — nettstedet
    # setter den — men den har ett navn som de andre.
    "beslutning": "i kunngjøringen",
    # INGEN KILDE: verken forskriften eller kunngjøringen nevner området i
    # runden. Nøkkelen er klassen malen setter (`runde--ingen`, skravert
    # som «ikke oppgitt» i tegnforklaringen). Til 22.10.2026 sto «ingen
    # bestemmelse å lese» her — et navn fra før kunngjøringen ble lest, da
    # forskriften var eneste kilde. MÅLT 22.10.2026: ingen forskriftsrad
    # har tom farge, så tilstanden er nøyaktig «ingen kilde sier», og
    # ingen av de 65 cellene i dag er i den.
    "ingen": "ikke oppgitt",
    # BARE KUNNGJØRINGEN SIER NOE, og den vises ikke (rødt lag F12,
    # 04.11.2026): lisensen for regjeringen.no er ikke avklart, se
    # `nettsted.KUNNGJORINGER_VISES`. Ikke «ikke oppgitt» — det ville sagt
    # at ingen kilde nevner området, og kunngjøringen gjør det.
    "ikke_vist": "bare i kunngjøringen, som ikke vises",
}

JANEI = {"True": "ja", "False": "nei", "true": "ja", "false": "nei"}

# SYKDOMSFLAGGENE I LUSETALL, og hvorfor ordlyden er så forsiktig.
#
# BarentsWatchs OpenAPI-dokumentasjon (hentet 22.09.2026) sier om
# feltet bare: «Does the site have ISA disease this week». Den skiller
# ikke MISTANKE fra PÅVIST.
#
# At skillet FINNES hos kilden, er derimot dokumentert i det samme
# skjemaet: `IlaPd.ruling` har verdiene «Mistanke or Påvist», og
# `IlaPdCase` bærer både `suspectedDate` og `confirmedDate` — og
# `disproved`. Den ENE boolske verdien vi får per uke kan altså dekke
# begge tilstandene, og hvilken av dem den dekker står ikke skrevet.
#
# «satt» og «ikke satt» sier hva vi VET: at et flagg står. Ordet
# «påvist» ville vært en påstand om en veterinærmedisinsk konklusjon vi
# ikke har lest noe sted, og om et anlegg med navn og adresse. Det
# brukes ikke før det er målt. Se docs/APNE-SPORSMAL.md.
FLAGG = {"True": "satt", "False": "ikke satt",
         "true": "satt", "false": "ikke satt"}

# Hvilket felt som slår opp i hvilken tabell. Et felt som ikke står her,
# vises ordrett — og det er standarden, ikke et uhell.
KODET: dict[str, dict[str, str]] = {
    "kapasitet_enhet": ENHET,
    "arter": ART,
    "farge": FARGE,
    "vanntype": VANNTYPE,
    "plasseringstype": PLASSERING,
    "klareringstype": KLARERING,
    "versjon_status": VERSJONSSTATUS,
    "har_ila": FLAGG,
    "har_pd": FLAGG,
    "versjon_aarsak": VERSJONSAARSAK,
    "farge__lesemaate": LESEMAATE,
    "prodomraade_status": {k.upper(): v for k, v in FARGE.items()}
                          | {"RØD": "rød", "GUL": "gul", "GRØNN": "grønn"},
    "er_slakteri": JANEI,
    "har_samdrift": JANEI,
    "har_samlokalisering": JANEI,
    "har_kommersiell_aktivitet": JANEI,
    "konkurs": JANEI,
    "under_avvikling": JANEI,
    "under_tvangsavvikling": JANEI,
    "er_i_konsern": JANEI,
    "ansatte_er_registrert": JANEI,
    "registrert_i_foretaksregisteret": JANEI,
    "registrert_i_mvaregisteret": JANEI,
    "tillatelse_type": TILLATELSESTYPE,
    "tillatelse_formal": FORMAAL,
    "eier_type": EIERTYPE,
    "mottaker_type": EIERTYPE,
    "lokalitet_status": LOKALITETSSTATUS,
}

# FELTENE DER FILENE BÆRER KILDENS KODE (R1c, 03.12.2026).
#
# Ukefilene (CSV, JSON, regneark og datapakke) har siden 16.09.2026 hatt
# verdiene slik siden viser dem: «tonn» og «laks». Det endres ikke, for en
# kolonne som skifter innhold er et brudd for den som leser fila med et
# skript. For feltene som fikk ord i R1c gjelder det samme hensynet motsatt
# vei: filene har alltid hatt registerets kode i dem, og beholder den.
# Siden viser ordet, og koden står ett klikk unna.
#
# `filverdi()` er døra, og `nettsted._hendelse()` er den eneste som bruker
# den. Et nytt kodet felt skal stå her hvis filene allerede bærer koden.
KODE_I_FILER = frozenset({"tillatelse_type", "tillatelse_formal",
                          "eier_type", "mottaker_type", "lokalitet_status"})

# FELTENE DER VERDIEN ER EN LISTE, med skilletegnet kilden bruker.
#
# «OTHER_FISH; SALMON» er to koder, ikke én: hvert ledd slås opp for
# seg, ellers faller hele strengen ut av tabellen og telles som ukjent.
#
# Fra 25.09.2026 bærer tabellen også de feltene som ikke KODES, men som
# er lister — `tillatelser`, `tillatelser_trukket` og `lokaliteter`.
# Oppslaget er en no-op for dem (de står ikke i `KODET`), og det er ikke
# derfor de står her: `listeendring()` spør denne tabellen om hva som er
# en liste, og en liste over lister som ikke er DENNE ville vært to
# steder å glemme et felt.
#
# Skilletegnet er kildens: `akvakultur` og `eierskap` skriver «; »,
# `biomasselag` skriver «;». Splittingen tåler begge (den strippes),
# sammenføyningen bruker kildens eget.
LISTEFELT = {
    "arter": "; ",
    "arter_tilstede": ";",
    "tillatelser": "; ",
    "tillatelser_trukket": "; ",
    "lokaliteter": "; ",
}

# Feltene der verdien er en MENGDE og skal ha tusenskille. OPT-IN, og det
# er regel 3 i modulens docstring: `kommunenummer` 5503 er ikke 5 503,
# `breddegrad` 68.9288 er ikke 68 928,8, og et organisasjonsnummer som
# grupperes gjør publiseringsvakten blind for seg selv.
MENGDEFELT = frozenset({
    "kapasitet", "kapasitet_midlertidig",
    "tillatelser_antall", "lokaliteter_antall", "artsbegrensninger_antall",
    "antall_ansatte", "antall_aksjer", "aksjekapital",
    "historiske_navn_antall", "paategninger_antall",
})

# U+00A0. Et vanlig mellomrom lar «4 680» brekke over to linjer midt i
# tallet; det gjør ikke dette.
TUSENSKILLE = " "


# ------------------------------------------------------------ feltnavn
#
# Etiketten som står i «Felt»-kolonnen og i registertabellen. Kildens
# feltnavn blir værende i `data-felt` — det er markupkontrakten, og det
# er den maskiner leser. Dette er det mennesker leser.

FELTNAVN = {
    # akvakultur
    "arter": "Arter",
    "artsbegrensninger_antall": "Artsbegrensninger",
    "breddegrad": "Breddegrad",
    "er_slakteri": "Slakteri",
    "forste_klarering": "Første klarering",
    "fylke": "Fylke",
    "fylkesnummer": "Fylkesnummer",
    "har_kommersiell_aktivitet": "Kommersiell aktivitet",
    "har_samdrift": "Samdrift",
    "har_samlokalisering": "Samlokalisering",
    "kapasitet": "Kapasitet",
    "kapasitet_enhet": "Kapasitetsenhet",
    "kapasitet_midlertidig": "Midlertidig kapasitet",
    "klareringstype": "Klareringstype",
    "kommune": "Kommune",
    "kommunenummer": "Kommunenummer",
    "lengdegrad": "Lengdegrad",
    "navn": "Navn",
    "plasseringstype": "Plassering",
    "prodomraade_kode": "Produksjonsområde",
    "prodomraade_navn": "Produksjonsområdets navn",
    "prodomraade_status": "Trafikklysfarge",
    "tillatelser": "Tillatelser",
    "tillatelser_antall": "Antall tillatelser",
    "tillatelser_trukket": "Trukne tillatelser",
    "vanntype": "Vanntype",
    "versjon_aarsak": "Versjonsårsak",
    # NØYTRAL ORDLYD, se `FLAGG`. Ikke «ILA påvist».
    "har_ila": "ILA-flagg i BarentsWatch",
    "har_pd": "PD-flagg i BarentsWatch",
    "versjon_gyldig_fra": "Versjon gyldig fra",
    "versjon_status": "Versjonsstatus",
    # eierskap
    "eier_navn": "Eier",
    "eier_orgnr": "Eiers organisasjonsnummer",
    "eier_type": "Eiertype",
    "kapasitet_type": "Kapasitetstype",
    "lokaliteter": "Lokaliteter",
    "lokaliteter_antall": "Antall lokaliteter",
    "organisasjonsform": "Organisasjonsform",
    "portefoljetype": "Porteføljetype",
    "produksjonsstadium": "Produksjonsstadium",
    "tildelt_navn": "Tildelt til",
    "tildelt_orgnr": "Tildelt til, organisasjonsnummer",
    "tildelt_tid": "Tildelt",
    "tillatelse_formal": "Tillatelsens formål",
    "tillatelse_type": "Tillatelsestype",
    # eierskap_historikk
    "dato_forbehold": "Datoforbehold",
    "journal_dato": "Journalført",
    "journal_nr": "Journalnummer",
    "mottaker_navn": "Mottaker",
    "mottaker_orgnr": "Mottakers organisasjonsnummer",
    "mottaker_type": "Mottakertype",
    "rekkefolge": "Nr. i rekka",
    "tillatelse_nr": "Tillatelse",
    # trafikklysvedtak
    "farge": "Farge",
    "farge__lesemaate": "Grunnlag",
    # enhetsregisteret
    "aksjekapital": "Aksjekapital",
    "aktivitet": "Aktivitet",
    "ansatte_er_registrert": "Ansatte er registrert",
    "antall_aksjer": "Antall aksjer",
    "antall_ansatte": "Antall ansatte",
    "er_i_konsern": "I konsern",
    "historiske_navn_antall": "Historiske navn",
    "institusjonell_sektorkode": "Institusjonell sektorkode",
    "kapital_innfort_dato": "Kapital innført",
    "kapital_valuta": "Kapitalvaluta",
    "konkurs": "Konkurs",
    "landkode": "Landkode",
    "mva_registreringsdato": "Registrert i mva-registeret",
    "naeringskode": "Næringskode",
    "naeringskode2": "Næringskode 2",
    "naeringskode3": "Næringskode 3",
    "postnummer": "Postnummer",
    "poststed": "Poststed",
    "registreringsdato": "Registrert",
    "registrert_i_foretaksregisteret": "I Foretaksregisteret",
    "registrert_i_mvaregisteret": "I mva-registeret",
    "siste_innsendte_aarsregnskap": "Siste innsendte årsregnskap",
    "stiftelsesdato": "Stiftet",
    "vedtektsdato": "Vedtektsdato",
    "under_avvikling": "Under avvikling",
    "under_tvangsavvikling": "Under tvangsavvikling",
    "vedtektsfestet_formaal_hash": "Vedtektsfestet formål (hash)",
    # biomasselag og romming. Feltene når en leser gjennom
    # changeloggen selv om ingen av kildene har egen tabell ennå —
    # `UKJENTE` fant dem ved første bygg, med 384 og 66 treff.
    "siste_rapport": "Siste månedsrapport",
    "arter_tilstede": "Arter til stede",
    "antall_arter": "Antall arter til stede",
    "har_fisk": "Fisk til stede",
    "arts_forbehold": "Forbehold om artsfeltet",
    "lokalitet_status": "Lokalitetsstatus",
    # changeloggens egne kolonner
    "observed_at": "Gjelder dato",
    "fetched_at": "Hentet",
    "published_at": "Utgitt av kilden",
    "source": "Kilde",
}


# ------------------------------------------------------------ kildenavn
#
# `eierskap_historikk` er mappa i `data/raw/` og verdien i
# `source`-kolonnen. Det er et arbeidsnavn: det sier hvilken fil raden
# ligger i, ikke hvem som står bak tallet. En «Kilde»-kolonne som sier
# «eierskap_historikk» ber leseren kjenne katalogstrukturen vår.
#
# Formen er UTGIVER, DATASETT. Utgiveren er den som må navngis etter
# lisensen, og datasettet er det som skiller to serier fra samme utgiver
# — Fiskeridirektoratet står bak seks av dem.
#
# HVERT NAVN ER LEST AV KILDENS EGEN MODUL, ikke funnet på: docstringen
# i `sources/<navn>.py` navngir tjenesten, og `LISENSRAD` i nettsted.py
# navngir hjemmelen. Der de to bruker ulike ord, står tjenestens.
# CLAUDE.md regel 4 — et navn vi ikke har lest, er et gjett om en
# tredjepart.
#
# En kilde som ikke står her kommer ORDRETT igjennom og telles, som alt
# annet i denne modulen. Standarden er arbeidsnavnet, ikke en gjettet
# forskjønning.
KILDENAVN = {
    "akvakultur": "Fiskeridirektoratet, Akvakulturregisteret",
    "biomasse": "Fiskeridirektoratet, biomassestatistikk",
    "biomasselag": "Fiskeridirektoratet, biomasselaget",
    "eierskap": "Fiskeridirektoratet, akvakulturtillatelser",
    "eierskap_historikk": "Fiskeridirektoratet, eierskapshistorikk",
    "romming": "Fiskeridirektoratet, rømmingsmeldinger",
    "enhetsregisteret": "Brønnøysundregistrene, Enhetsregisteret",
    "enhetsregisteret_oppslag": "Brønnøysundregistrene, Enhetsregisteret, oppslag på nummer",
    "lusetall": "BarentsWatch, fiskehelse",
    "sjotemperatur": "BarentsWatch, sjøtemperatur",
    "trafikklysvedtak": "Lovdata, kapasitetsjusteringsforskriftene",
    "ekspertgruppen": "Ekspertgruppen for vurdering av lusepåvirkning",
    "reguleringsomraader": "Havforskningsinstituttet, reguleringsområder",
    "unntaksvekst": "Mattilsynet, søknader om unntaksvekst 2025/2026",
}

# HERKOMSTLINJA BRUKER BARE UTGIVEREN, forkortet: «Fiskeridir. ·
# 30.09.2026». Linja står under hver påstand på lokalitetssiden, og hele
# navnet fra `KILDENAVN` ville gjort en grå linje om til en setning.
# Datasettet står i beviset under, der det er plass (se `paastand.py`).
#
# Samme regel som `KILDENAVN`: en kilde som ikke står her kommer ordrett
# igjennom og telles, og et forkortet navn finnes ikke uten et fullt.
KILDE_KORT = {
    "akvakultur": "Fiskeridir.",
    "biomasse": "Fiskeridir.",
    "biomasselag": "Fiskeridir.",
    "eierskap": "Fiskeridir.",
    "eierskap_historikk": "Fiskeridir.",
    "romming": "Fiskeridir.",
    "enhetsregisteret": "Brønnøysund",
    "enhetsregisteret_oppslag": "Brønnøysund",
    "lusetall": "BarentsWatch",
    "sjotemperatur": "BarentsWatch",
    "trafikklysvedtak": "Lovdata",
    # VÅRE EGNE PÅSTANDER: at vi begynte å hente, at vi ikke har sett noe
    # endre seg. Ikke en kilde i data/raw/, og derfor ikke i `KILDENAVN`.
    "kystloggen": "Kystloggen",
}

# DATASETTET ALENE, uten utgiveren: «Akvakulturregisteret». Der utgiveren
# allerede står i en grå linje ved siden av, eller siden handler om én
# utgiver, er «Fiskeridirektoratet, Akvakulturregisteret» to ord for mye
# per rad. Kilde-id-en («akvakultur») er vårt mappenavn og står aldri i
# synlig tekst.
DATASETT = {
    "akvakultur": "Akvakulturregisteret",
    "biomasse": "Biomassestatistikken",
    "biomasselag": "Biomasselaget",
    "eierskap": "Tillatelsene",
    "eierskap_historikk": "Eierhistorikken",
    "enhetsregisteret": "Enhetsregisteret",
    "lusetall": "Lusetall",
    "sjotemperatur": "Sjøtemperatur",
    # Samme ord som i `KILDENAVN`. Begge kom med bevisblokka på selskaps-
    # og områdesidene (R1a, 26.11.2026); uten dem sto kilde-id-en der.
    "trafikklysvedtak": "Kapasitetsjusteringsforskriftene",
}

# ------------------------------------------------------------- oppslag

def felt(navn: str) -> str:
    """Feltnavnet som etikett. Ukjent navn kommer ordrett igjennom.

    Ingen automatisk forskjønning (ingen `.replace("_", " ").title()`):
    den ville gjort `farge__lesemaate` til «Farge  Lesemaate» og
    `prodomraade_kode` til «Prodomraade Kode», altså gjettet, og gjettet
    feil, uten at noen kunne se at det var et gjett. Lista er skrevet av
    et menneske eller så står kildens navn der.
    """
    if navn in FELTNAVN:
        return FELTNAVN[navn]
    UKJENTE[("(feltnavn)", navn)] += 1
    return navn


def kilde(navn: object) -> str:
    """Kildenavnet slik en leser skal se det. Ukjent navn kommer ordrett
    igjennom og telles, som `felt()` og `verdi()`.

    Tom streng inn gir tom streng ut: fravær er ikke en kilde.
    """
    tekst = "" if navn is None else str(navn).strip()
    if not tekst:
        return ""
    if tekst in KILDENAVN:
        return KILDENAVN[tekst]
    UKJENTE[("(kildenavn)", tekst)] += 1
    return tekst


def datasett(navn: object) -> str:
    """Datasettets navn uten utgiveren. Se `DATASETT`."""
    tekst = "" if navn is None else str(navn).strip()
    if not tekst:
        return ""
    if tekst in DATASETT:
        return DATASETT[tekst]
    UKJENTE[("(datasett)", tekst)] += 1
    return tekst


def kilde_kort(navn: object) -> str:
    """Utgiveren forkortet, til herkomstlinja. Se `KILDE_KORT`."""
    tekst = "" if navn is None else str(navn).strip()
    if not tekst:
        return ""
    if tekst in KILDE_KORT:
        return KILDE_KORT[tekst]
    UKJENTE[("(kildenavn kort)", tekst)] += 1
    return tekst


def vurdering(utgiver: object) -> str:
    """«BarentsWatchs vurdering»: den grå linja ved en påstand som er
    kildens egen slutning (`paastand.VURDERT`).

    HVEM SOM HAR VURDERT, ikke et nivå i modellen vår. Til R1c
    (03.12.2026) sto «BarentsWatch · uke 45, 2026 · vurdert» på 1 033
    lokalitetssider, og ordet kunne like gjerne være vårt. Slutningen er
    BarentsWatchs: et anlegg som ikke har rapportert lus på fire uker
    eller mer, regner de som uten fisk (`isFallow` i API-dokumentasjonen,
    arkivert 02.11.2026).

    Et navn som slutter på s, x eller z får apostrof. En forkortelse med
    punktum bøyes ikke: «Fiskeridir.s» er ikke norsk.
    """
    navn = "" if utgiver is None else str(utgiver).strip()
    if not navn:
        return "kildens vurdering"
    if not navn[-1].isalpha():
        return f"vurdering fra {navn}"
    return f"{navn}{'’' if navn[-1].lower() in 'sxz' else 's'} vurdering"


def verdi(navn: str, raa: object, kilde: str = "") -> str:
    """Verdien på norsk. Ukjent kode kommer ordrett igjennom og telles.

    `kilde` trengs bare for `navn`, som er et selskap i
    enhetsregisteret og et sted i de andre kildene (se `navneregel()`).
    """
    tekst = "" if raa is None else str(raa).strip()
    if not tekst:
        return tekst

    # ET TIDSSTEMPEL ER EN DATO PÅ EN SIDE. Registeret lagrer
    # `2023-12-31T23:00:00Z`; det er midnatt 1. januar norsk tid, og et
    # rått tidsstempel i en tabellcelle er dessuten kildens format og
    # ikke et lesbart svar. Se `oslodato()`. Datoen står som en dato på
    # siden, etter datoregelen ved `_ISODATO`: ISO bare i `datetime`.
    if _TIDSSTEMPEL.match(tekst):
        return kortdato(oslodato(tekst))
    if _ISODATO.fullmatch(tekst):
        return kortdato(tekst)

    regel = navneregel(navn, kilde)
    if regel is not None:
        return regel(tekst)

    if navn in LISTEFELT:
        # «OTHER_FISH; SALMON» er to koder, ikke én. Slås hele strengen
        # opp, faller den ut av tabellen og telles som ukjent — og
        # MÅLT 20.09.2026 er 11 av 15 `arter`-verdier sammensatte, så
        # det ville vært flertallet.
        skille = LISTEFELT[navn]
        ledd = [_kode(navn, d) for d in tekst.split(skille.strip()) if d.strip()]
        return skille.join(ledd)

    if navn in MENGDEFELT:
        return tall(tekst)

    return _kode(navn, tekst)


def filverdi(navn: str, raa: object, kilde: str = "") -> str:
    """Verdien slik en NEDLASTING bærer den. Se `KODE_I_FILER`.

    Kildens kode for feltene som står der, ellers det samme som `verdi()`.
    Teller ikke en ukjent kode: fila viser koden uansett.
    """
    if navn in KODE_I_FILER:
        return "" if raa is None else str(raa).strip()
    return verdi(navn, raa, kilde)


def kode_og_ord(navn: str, raa: object) -> tuple[str, str] | None:
    """(kildens kode, ordet siden viser) når de to er ULIKE, ellers `None`.

    Til lista «Registerets koder» bak et klikk under en tabell som viser
    ordet. En kode uten ord, eller et felt som ikke er kodet, gir `None`:
    da står koden alt i tabellen, og det er ingenting å slå opp.
    """
    kode = "" if raa is None else str(raa).strip()
    ord_ = (KODET.get(navn) or {}).get(kode)
    if not kode or ord_ is None or ord_ == kode:
        return None
    return kode, ord_


def listeledd(navn: str, raa: object) -> list[str]:
    """Verdien som LEDD, hvert oversatt for seg. Tom verdi gir tom liste.

    Er feltet ikke et listefelt, er svaret hele verdien som ett ledd —
    det er den sanne lesningen, og den som ikke later som om et
    enkeltfelt er en liste.
    """
    tekst = "" if raa is None else str(raa).strip()
    if not tekst:
        return []
    if navn not in LISTEFELT:
        return [verdi(navn, tekst)]
    skille = LISTEFELT[navn].strip()
    return [_kode(navn, d) for d in tekst.split(skille) if d.strip()]


def listeendring(navn: str, fra: object, til: object) -> dict | None:
    """Hva som kom til og hva som falt bort. `None` for et ikke-listefelt.

    ## Hvorfor forskjellen og ikke begge listene

    En lokalitet med fjorten tillatelser som mister én, viste fjorten
    numre, en pil og tretten numre. Leseren måtte lese to lister og
    finne det ene som ikke står i begge — og det er nøyaktig det en
    maskin skal gjøre framfor et menneske.

    REKKEFØLGEN ER KILDENS, ikke sortert på nytt. `akvakultur` sorterer
    `connections` selv (se `_lisensnumre`), og en ny sortering her ville
    vært et andre sted rekkefølgen bestemmes.

    Et ledd som står i BEGGE er uendret og nevnes ikke. Er ingenting
    endret, er begge listene tomme — det svarer ærlig på «hva er
    forskjellen», og den som kaller avgjør hva en tom forskjell betyr.
    """
    if navn not in LISTEFELT:
        return None
    for_ = listeledd(navn, fra)
    etter = listeledd(navn, til)
    fra_sett, til_sett = set(for_), set(etter)
    return {"lagt_til": [d for d in etter if d not in fra_sett],
            "fjernet": [d for d in for_ if d not in til_sett]}


def _kode(navn: str, raa: str) -> str:
    raa = raa.strip()
    tabell = KODET.get(navn)
    if tabell is None:
        return raa
    if raa in tabell:
        return tabell[raa]
    UKJENTE[(navn, raa)] += 1
    return raa


def tall(raa: object) -> str:
    """«4680.0» -> «4 680». Det som ikke er et tall kommer uendret ut.

    Desimaler beholdes når de finnes: 0.5 tonn er et halvt tonn, og en
    avrunding her ville vært en endring av verdien på veien til leseren.
    MÅLT 20.09.2026: hver `kapasitet` i nyeste snapshot har `.0`, så i
    praksis er grenen tom i dag — men en kilde som en dag leverer 0.5
    skal ikke få den rundet bort i stillhet.
    """
    tekst = "" if raa is None else str(raa).strip()
    try:
        x = float(tekst)
    except ValueError:
        return tekst
    if x != x or x in (float("inf"), float("-inf")):
        return tekst
    heltall, _, desimal = f"{x:,.10f}".rstrip("0").rstrip(".").partition(".")
    heltall = heltall.replace(",", TUSENSKILLE)
    return f"{heltall},{desimal}" if desimal else heltall


def prosent(raa: object, desimaler: int = 1) -> str:
    """«96.35» -> «96,3 %». Norsk desimaltegn, hardt mellomrom.

    KOMMA OG IKKE PUNKTUM: punktum er tusenskille i norsk, og «96.35 %»
    leses av en norsk leser som nittiseks tusen. Mellomrommet foran
    prosenttegnet er hardt, av samme grunn som tusenskillet er det —
    tegnet skal ikke havne alene på neste linje.

    ÉN desimal er standarden: to desimaler på en dekningsgrad er en
    presisjon tallet ikke har, siden teller og nevner begge er
    ukeferske. Det som ikke er et tall kommer uendret ut, som ellers i
    modulen.
    """
    tekst = "" if raa is None else str(raa).strip()
    if not tekst:
        return tekst
    try:
        verdi = float(tekst.replace("\u00a0", "").replace(",", "."))
    except ValueError:
        return tekst
    ut = f"{verdi:.{desimaler}f}".replace(".", ",")
    # «96,0 %» skrives «96 %»: en desimal som alltid er null er ikke en
    # presisjon, den er støy.
    if ut.endswith(",0"):
        ut = ut[:-2]
    return f"{ut}\u00a0%"


def maalt(mengde: object, enhet: object) -> str:
    """«4680.0», «TN» -> «4 680 tonn». Enheten står ALLTID ved tallet.

    Den varierer mellom tonn, stykk, dekar, kvadratmeter, kubikkmeter og
    kilo i det samme snapshotet, og et tall uten enhet er ubrukelig —
    det sto i captionen fra før, og her er det håndhevet.
    """
    m = tall(mengde)
    e = verdi("kapasitet_enhet", enhet)
    if not m:
        return ""
    return f"{m} {e}" if e else m


def ukjente_rapport() -> list[str]:
    """Én linje per kode som falt ut av tabellen, mest brukte først."""
    return [f"{felt_}: «{kode}» x{antall}"
            for (felt_, kode), antall in UKJENTE.most_common()]


# --------------------------------------------------------------- DATOER
#
# Overleveringens harde krav 5, ordrett:
#
#     Datoer: i løpende tekst «16. september 2026». I tabeller brukes
#     ISO («2026-09-16»). Uker skrives «uke 38, 2026». ISO-uke
#     (`2026-W38`) står bare i filer, URL-er og `title`/hover.
#
# Det er tre skrivemåter av det samme tidspunktet, og de ligger her av
# samme grunn som «tonn»: to steder som staver september hver for seg er
# formen F6 og F7 hadde. ISO-formen står IKKE her — den er kildens verdi
# og skrives uendret, som alt annet i dataene.
#
# MÅNEDSNAVNENE ER EN LISTE, ikke `locale`. `locale.setlocale(LC_TIME,
# "nb_NO")` avhenger av hvilke lokaliteter som er installert på maskinen
# som bygger, og en byggejobb som gir «September» på én maskin og
# «september» på en annen er en side som endrer seg uten at noen rørte
# den. Tolv strenger er billigere enn den avhengigheten.
MAANEDER = ("januar", "februar", "mars", "april", "mai", "juni", "juli",
            "august", "september", "oktober", "november", "desember")


# SONEN REGISTERET SKRIVER MIDNATT I.
#
# Akvakulturregisteret og pub-aqua lagrer datoer som tidsstempler i UTC:
# `2010-11-10T23:00:00Z` ER midnatt 11. november norsk tid. Leses
# datodelen som den står, blir hver eneste slik dato en dag for tidlig.
#
# MÅLT 24.09.2026 i nyeste øyeblikksbilde per kilde: 6 094 av 6 507
# verdier (94 %) faller på en annen dato i Europe/Oslo enn i UTC —
# `akvakultur.forste_klarering` 1 782 av 1 782, `eierskap.tildelt_tid`
# 2 854 av 2 943, `akvakultur.versjon_gyldig_fra` 1 458 av 1 782.
#
# SONEN OG IKKE ET FAST TIMETALL: om sommeren skriver registeret
# `T22:00:00Z`, om vinteren `T23:00:00Z`. Et påslag på én time ville
# vært riktig halve året — samme form som feilene i CLAUDE.md 1b.
#
# DE LAGREDE VERDIENE RØRES IKKE. Dette er visningslaget; `observed_at`
# og `fetched_at` er og blir UTC — se `tidspunkt()`, som bevisst IKKE
# regner om, fordi den viser VÅRT hentetidspunkt og skriver «UTC».
OSLO = _ZoneInfo("Europe/Oslo")

_TIDSSTEMPEL = _re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
_ISODATO = _re.compile(r"\d{4}-\d{2}-\d{2}")

# DATOREGEL, ÉN FOR HELE NETTSTEDET (R1a, 26.11.2026). En dato i synlig
# tekst er aldri ISO; ISO står bare i `<time datetime>`, i filer og i
# URL-er. Formen velges her og ikke i malene:
#
#     kortdato()  «30.09.2026»        tabeller, lister, tabelltitler,
#                                     herkomstlinja og registerverdier
#     dato()      «30. september 2026»  løpende tekst, i en setning
#
# MÅLT 25.11.2026 på bygget av 32cfa52: 156 587 ISO-datoer i synlig tekst,
# fra `verdi()` (tidsstempler ble ISO) og fra 44 malsteder som skrev
# `<time datetime="{{ x }}">{{ x }}</time>`. Lusedelen på lokalitetssiden
# (tabellen, notene og grafen, om lag 100 000) venter på syklusstripa
# (16c). Skal sidene ha ÉN form overalt, er det `dato()` som endres.


def oslodato(iso: object) -> str:
    """Datoen et tidsstempel faller på i Europe/Oslo, som «2010-11-11».

    Det som ikke er et tidsstempel med klokkeslett kommer UENDRET ut —
    en ren dato er allerede kildens dato, og en tom streng er fravær.
    Samme regel som resten av modulen: det som ikke kjennes igjen,
    røres ikke.

    Et tidsstempel UTEN sone leses som UTC. Det er den eneste lesningen
    som stemmer med hvordan `core/` skriver dem, og å gjette lokal tid
    ville gjort svaret avhengig av hvilken maskin bygget kjørte på.
    """
    tekst = "" if iso is None else str(iso).strip()
    if not _TIDSSTEMPEL.match(tekst):
        return tekst
    try:
        naar = _dt.datetime.fromisoformat(tekst.replace("Z", "+00:00"))
    except ValueError:
        return tekst
    if naar.tzinfo is None:
        naar = naar.replace(tzinfo=_dt.timezone.utc)
    return naar.astimezone(OSLO).date().isoformat()


def _dagen(iso: object) -> tuple[str, _dt.date | None]:
    """(teksten uendret, datoen den er — eller None).

    KUTTER IKKE PÅ TEGN 10. Et førsteutkast gjorde `str(iso)[:10]`, og
    «ikke en dato» kom da ut som «ikke en da» — en verdi som ikke er en
    dato ble til en annen verdi som heller ikke er en dato, og som
    dessuten er feil. Regel 2 i denne modulen sier at det som ikke
    kjennes igjen skal komme UENDRET igjennom.

    Tidsstempel deles på «T» fordi det er ISO-8601s eget skille, ikke
    fordi datoen tilfeldigvis er ti tegn lang.
    """
    tekst = "" if iso is None else str(iso).strip()
    # ET TIDSSTEMPEL MED KLOKKESLETT ER EN ANNEN DAG I OSLO enn i UTC,
    # nesten alltid. Se `oslodato()`.
    dagen = oslodato(tekst) if _TIDSSTEMPEL.match(tekst) else \
        tekst.partition("T")[0]
    try:
        return tekst, _dt.date.fromisoformat(dagen)
    except ValueError:
        return tekst, None


def dato(iso: object) -> str:
    """«2026-09-16» -> «16. september 2026». For LØPENDE TEKST.

    Det som ikke er en ISO-dato kommer uendret ut. En tom streng blir
    tom: fravær er ikke 1. januar.
    """
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    return f"{d.day}. {MAANEDER[d.month - 1]} {d.year}"


def kortdato(iso: object) -> str:
    """«2026-09-30» -> «30.09.2026». For HERKOMSTLINJA, ikke løpende tekst.

    Linja under en påstand skal være kort nok til å stå på én linje på
    390 px ved siden av utgiveren. Det som ikke er en dato kommer
    uendret ut, som i `dato()`.
    """
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    return f"{d.day:02d}.{d.month:02d}.{d.year}"


def dagmaaned(iso: object) -> str:
    """«2026-12-28» -> «28. desember». Dag og måned, uten år.

    BARE der året står i samme setning, eller datoen er den nærmeste:
    forsidens flater fra R1c (03.12.2026), med Heines tekster «Låst 12.
    oktober og 9. november» og «Første svar kommer 28. desember». Ellers
    gjelder datoregelen over: `dato()` i løpende tekst, `kortdato()` i
    tabeller og lister. Det som ikke er en dato, kommer uendret ut.
    """
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    return f"{d.day}. {MAANEDER[d.month - 1]}"


def maaned(iso: object) -> str:
    """«2017-10» -> «oktober 2017». For LØPENDE TEKST.

    Månedsserier — biomasse er den ene i dag — er datert med år og måned
    og ingen dag. `dato()` ville latt «2017-10» falle igjennom uendret,
    fordi det ikke er en ISO-dato: kildens eget format ville stått på
    siden, som er nøyaktig det denne modulen finnes for å hindre.

    En hel ISO-dato tåles og kuttes til måneden. Det som ikke er en
    måned kommer uendret ut, som ellers her.
    """
    tekst = "" if iso is None else str(iso).strip()
    aar, _, resten = tekst.partition("-")
    nr = resten[:2]
    if not (len(aar) == 4 and aar.isdigit() and nr.isdigit()
            and 1 <= int(nr) <= 12):
        return tekst
    return f"{MAANEDER[int(nr) - 1]} {aar}"


def uke(iso: object) -> str:
    """«2026-09-16» -> «uke 38, 2026». ISO-uke og ISO-år.

    ISO-ÅRET, ikke kalenderåret: 2019-12-30 er mandag i uke 1 av 2020,
    og «uke 1, 2019» ved siden av «uke 52, 2019» er to uker som ligger
    ett år fra hverandre. Samme regel som `nettsted._isouke`.
    """
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    aar, ukenr, _ = d.isocalendar()
    return f"uke {ukenr}, {aar}"


def uker(fra: object, til: object) -> str:
    """Et strekk av uker, fra og med til og med: «uke 26–39, 2013».

    Én uke er «uke 26, 2013». Går strekket over et årsskifte (ISO-år),
    står året på begge: «uke 40, 2013–uke 27, 2015». Det som ikke er to
    datoer, kommer ut som `uke()` av hver, uendret der den er det.
    """
    _, a = _dagen(fra)
    _, b = _dagen(til)
    if a is None or b is None:
        return f"{uke(fra)}–{uke(til)}"
    (aa, ua, _), (ab, ub, _) = a.isocalendar(), b.isocalendar()
    if (aa, ua) == (ab, ub):
        return f"uke {ua}, {aa}"
    if aa == ab:
        return f"uke {ua}–{ub}, {aa}"
    return f"uke {ua}, {aa}–uke {ub}, {ab}"


def isouke(iso: object) -> str:
    """«2026-09-16» -> «2026-W38». Bare i filer, URL-er og `title`."""
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    aar, ukenr, _ = d.isocalendar()
    return f"{aar}-W{ukenr:02d}"


def ukespenn(iso: object) -> str:
    """Datoen -> «14.–20. september 2026», uka den ligger i.

    Spennet er mandag til søndag i ISO-uka, og måneds- og årsnavnet
    skrives bare én gang når begge endene ligger i samme måned. Går uka
    over et månedsskifte, står måneden på begge: «29. september–5.
    oktober 2026». Over et årsskifte står året også.
    """
    tekst, d = _dagen(iso)
    if d is None:
        return tekst
    mandag = d - _dt.timedelta(days=d.weekday())
    sondag = mandag + _dt.timedelta(days=6)
    if mandag.year != sondag.year:
        return (f"{mandag.day}. {MAANEDER[mandag.month - 1]} {mandag.year}"
                f"–{sondag.day}. {MAANEDER[sondag.month - 1]} {sondag.year}")
    if mandag.month != sondag.month:
        return (f"{mandag.day}. {MAANEDER[mandag.month - 1]}"
                f"–{sondag.day}. {MAANEDER[sondag.month - 1]} {sondag.year}")
    return (f"{mandag.day}.–{sondag.day}. "
            f"{MAANEDER[sondag.month - 1]} {sondag.year}")


def tidspunkt(stempel: object) -> str:
    """«2026-09-16T04:09:31+00:00» -> «16. september 2026 kl. 04.09».

    PUNKTUM OG IKKE KOLON mellom time og minutt: det er norsk
    rettskriving, og et kolon i en klokkeslettangivelse midt i en
    setning leses som et innrykk.

    SONEN FØLGER MED I STRENGEN og regnes ikke om. Tidsstempelet er vårt
    eget `fetched_at`, og det er skrevet i UTC — se core/contract.py. Å
    regne det om til norsk tid her ville vært en andre påstand om når vi
    hentet, ved siden av den ekte, og de to kan svare ulikt rundt
    midnatt. Se CLAUDE.md 1b.
    """
    tekst = "" if stempel is None else str(stempel).strip()
    if not tekst:
        return ""
    dagen, _, klokka = tekst.partition("T")
    vist = dato(dagen)
    if not vist or len(klokka) < 5 or not klokka[:5].replace(":", "").isdigit():
        return vist
    return f"{vist} kl. {klokka[:2]}.{klokka[3:5]} UTC"


# ----------------------------------------------------------- TITTELFORM
#
# Akvakulturregisteret skriver lokalitetsnavn i VERSALER: «OTERNESET»,
# «TUHOLMANE Ø», «LISTA FLY- OG NÆRINGSPARK». MÅLT 22.09.2026: 1 744 av
# 1 782 navn er heilt i versaler.
#
# Versaler i en 88-piksels overskrift er ikke en opplysning om navnet —
# det er en egenskap ved registerets inntastingsfelt. Overleveringen ber
# derfor om tittelform i H1, og om at ORIGINALEN står i
# registerfelt-tabellen. Begge deler, og det er poenget: den ene er
# lesbar, den andre er etterprøvbar.
#
# ## Regelen er SMAL, og det er med vilje
#
# 1. Er navnet ikke heilt i versaler, RØRES DET IKKE. Registeret har da
#    alt tatt et valg om store og små bokstaver, og vi skal ikke gjette
#    at det er feil. (38 navn.)
# 2. Et ord med siffer i står uendret. «17B» er ikke «17b».
# 3. Romertall, himmelretningsforkortelser og en MÅLT liste over
#    initialord står i versaler.
# 4. Småord står med liten forbokstav når de ikke er først.
# 5. Alt annet får stor forbokstav og små resten.
#
# ## Grensa, sagt rett ut
#
# Et initialord som ikke står i lista blir «Vgs» framfor «VGS». Lista er
# MÅLT mot dagens 1 782 navn og dekker dem — men den er en liste, og en
# ny lokalitet med et nytt initialord er ikke dekket.
#
# Alternativet var å GJETTE på at korte ord i versaler er initialord, og
# det ville tatt «VAL», «MO», «TAU», «AGA», «ØYE» og «FLØ» med seg. Alle
# seks er ekte stedsnavn i registeret, og «VAL» framfor «Val» er en
# feil ingen kan se er en feil. En liste som er for kort gir en synlig
# skrivefeil; et gjett som er for bredt gir en usynlig.
#
# Originalen står uansett i registerfelt-tabellen, og den er den
# siterbare.

# De 16 himmelretningene, norske forkortelser. Står i versaler.
HIMMELRETNING = frozenset({
    "N", "NNØ", "NØ", "ØNØ", "Ø", "ØSØ", "SØ", "SSØ",
    "S", "SSV", "SV", "VSV", "V", "VNV", "NV", "NNV",
    # ONO er den engelsk-pregede skrivemåten for ØNØ, og den står i
    # registeret. Den er MÅLT, ikke antatt.
    "ONO", "NO",
})

# Initialord MÅLT i dagens navn. Se grensa over.
INITIALORD = frozenset({"VGS", "NFH", "HIB", "IMS", "NCMM"})

# Småord med liten forbokstav når de ikke står først.
SMAAORD = frozenset({"og", "i", "på", "til", "ved", "for", "av", "med",
                     "under", "over", "mot", "fra"})

_ROMERTALL = _re.compile(r"[IVXLC]+")
_ORDDELER = _re.compile(r"([^\W\d_]+)", _re.UNICODE)


def tittelform(navn: object) -> str:
    """«OTERNESET» -> «Oterneset». Rører ikke et navn som ikke er versaler."""
    tekst = "" if navn is None else str(navn).strip()
    if not tekst or tekst != tekst.upper() or not any(c.isalpha() for c in tekst):
        return tekst

    biter = _ORDDELER.split(tekst)
    ut, er_forste = [], True
    for i, bit in enumerate(biter):
        if i % 2 == 0:          # skilletegn og siffer
            ut.append(bit)
            continue
        if bit in HIMMELRETNING or bit in INITIALORD or _ROMERTALL.fullmatch(bit):
            ut.append(bit)
        elif not er_forste and bit.lower() in SMAAORD:
            ut.append(bit.lower())
        else:
            ut.append(bit[:1] + bit[1:].lower())
        er_forste = False
    return "".join(ut)


# ---------------------------------------------------- SELSKAPSNAVN
#
# Brønnøysund og Fiskeridirektoratet skriver selskapsnavn i VERSALER.
# MÅLT 08.10.2026: 2 129 av 2 139 navn i eierskap og enhetsregisteret.
# «MOWI SEAWATER NORWAY AS» øverst på en side er samme sak som
# «OTERNESET» i en H1: en egenskap ved registerets inntastingsfelt, ikke
# en opplysning om selskapet. Visningen er «Mowi Seawater Norway AS»; den
# RÅ verdien står i registerfeltene, i siteringen og i nedlastingene.
#
# ## Regelen er tittelformens, med fire tillegg for selskaper
#
# 1. Er navnet ikke heilt i versaler, RØRES DET IKKE (10 navn, som
#    «Firda Canning Co. A/S»).
# 2. ORGANISASJONSFORMEN STÅR I VERSALER — AS, ASA, NUF, DA, ENK og
#    resten. Det er ikke pynt: publiseringsvaktens personformprøve leser
#    kodene som hele ord i VERSALER, og et «Da» der det sto «DA» ville
#    vært et navn vakten ikke lenger kunne se formen på.
# 3. ORD UTEN VOKAL er initialord: NRS, SMS, LTD, GMBH. Ingen av dem er
#    et ord som kan uttales.
# 4. INITIALORD MED VOKAL er en MÅLT liste, som for lokalitetsnavnene: et
#    gjett på «korte ord» ville tatt SEA, COD, NOR og ODE med seg, og de
#    er ord. Lista er for kort heller enn for bred — en for kort liste gir
#    «Afc Analytics AS», som synes; et for bredt gjett gir «SEA», som
#    ikke synes som en feil.
# 5. Enkeltbokstaver er initialer og står i versaler: «E. Karstensen».

ORGFORMER = frozenset({
    "AS", "ASA", "DA", "ANS", "SA", "BA", "NUF", "KS", "IKS", "FKF", "SF",
    "STI", "FLI", "PRE", "AL", "KBO", "SÆR", "ENK", "SE", "AB", "EHF",
    "INC", "LTD", "LLC", "GMBH", "KG", "CV", "SIA",
})

# MÅLT i dagens 2 139 navn: initialord som har en vokal i seg.
INITIALORD_SELSKAP = frozenset({
    "AFC", "ABP", "JDA", "GTO", "ILF", "OHS", "OFS", "CIT", "MME", "KIJ",
    "VAQ", "RIA", "EB", "TY", "AF", "RAS",
})

# Initialord med egen skrivemåte.
EGEN_SKRIVEMAATE = {"FOU": "FoU", "GMBH": "GmbH"}

_VOKALER = frozenset("AEIOUYÆØÅÁÀÂÄÉÈÊËÍÌÎÏÓÒÔÖÚÙÛÜ")


def selskapsnavn(navn: object) -> str:
    """«MOWI SEAWATER NORWAY AS» -> «Mowi Seawater Norway AS».

    Rører ikke et navn som ikke er versaler. Organisasjonsformen,
    initialord og initialer står i versaler — se regelen over.
    """
    tekst = "" if navn is None else str(navn).strip()
    if not tekst or tekst != tekst.upper() or not any(c.isalpha() for c in tekst):
        return tekst

    biter = _ORDDELER.split(tekst)
    ut, er_forste = [], True
    for i, bit in enumerate(biter):
        if i % 2 == 0:          # skilletegn og siffer
            ut.append(bit)
            continue
        # Et ord som henger sammen med et siffer («XY123AB», «3X») står
        # uendret, som i tittelformen.
        foran = biter[i - 1][-1:] if i else ""
        etter = biter[i + 1][:1] if i + 1 < len(biter) else ""
        if foran.isdigit() or etter.isdigit():
            ut.append(bit)
        elif bit in EGEN_SKRIVEMAATE:
            ut.append(EGEN_SKRIVEMAATE[bit])
        elif (bit in ORGFORMER or bit in INITIALORD_SELSKAP
              or len(bit) == 1
              or not set(bit) & _VOKALER
              or (len(bit) <= 4 and _ROMERTALL.fullmatch(bit))):
            ut.append(bit)
        elif not er_forste and bit.lower() in SMAAORD:
            ut.append(bit.lower())
        else:
            ut.append(bit[:1] + bit[1:].lower())
        er_forste = False
    return "".join(ut)


def kommunenavn(kommune: object, fylke: object = "") -> str:
    """«HERØY I MØRE OG ROMSDAL», «MØRE OG ROMSDAL» -> «Herøy, Møre og Romsdal».

    Kommunen i tittelform, og fylket etter et komma når det er oppgitt.
    Registeret skiller like kommunenavn med «I <fylke>» i selve
    kommunenavnet; står fylket rett etter, sier det samme to ganger, og
    tillegget tas bort i visningen. Den rå verdien står i registerfeltene.
    """
    k = tittelform(kommune)
    f = tittelform(fylke)
    if f and k.lower().endswith(" i " + f.lower()):
        k = k[: -len(" i " + f)]
    return f"{k}, {f}" if k and f else (k or f)


# ------------------------------------------------------- NAVNEREGELEN
#
# ÉN FORM PÅ SIDENE, KILDENS SKRIVEMÅTE I NEDLASTINGENE (R1a, 26.11.2026).
# Til da sto registerets versaler ved siden av tittelformen: tidslinja på
# Kviksholmen sa «BOLAKS SJØ AS → BOLAKS FJORDBRUK AS» over en tabell med
# «Bolaks Fjordbruk AS», og siteringen på selskapssiden «AUSTEVOLL MELAKS
# AS» under h1 «Austevoll Melaks AS» (D1 A3). MÅLT 25.11.2026 på bygget av
# 32cfa52: versaler fra registeret i siteringen (478 selskapssider), i
# registerfeltene (navn, kommune, fylke, poststed), i tidslinja og
# endringstabellene (eier_navn, tildelt_navn, navn) og i
# overføringstabellen (mottaker_navn).
#
# Selskaper får `selskapsnavn()` (AS og ASA alltid i versaler), steder
# `tittelform()`. CSV, regneark, JSON og JSON-LD går ikke gjennom denne
# modulen og bærer kildens skrivemåte. Publiseringsvakten sammenligner
# navn med `casefold()`, så formen gjør ingen forskjell der.
SELSKAPSNAVNFELT = frozenset({"eier_navn", "tildelt_navn", "mottaker_navn"})
STEDSNAVNFELT = frozenset({"kommune", "fylke", "poststed", "lokalitet_navn",
                           "prodomraade_navn"})
# `navn` er et selskap i enhetsregisteret og et sted i akvakultur,
# biomasselaget og rømming. Er kilden ukjent, røres navnet ikke: et
# selskapsnavn i `tittelform()` ville fått «Da» for DA, og
# publiseringsvaktens personformprøve leser formen i VERSALER.
SELSKAPSNAVNKILDER = frozenset({"enhetsregisteret"})
STEDSNAVNKILDER = frozenset({"akvakultur", "biomasselag", "romming"})


def navneregel(felt: str, kilde: str = ""):
    """Funksjonen som gir navnet i `felt` sin form på siden, eller None.

    Formen er bare store og små bokstaver: `casefold()` av svaret er
    `casefold()` av kildens verdi, og det er det vakten sammenligner."""
    if felt in SELSKAPSNAVNFELT or (felt == "navn" and kilde in SELSKAPSNAVNKILDER):
        return selskapsnavn
    if felt in STEDSNAVNFELT or (felt == "navn" and kilde in STEDSNAVNKILDER):
        return tittelform
    return None


def liste(ord_: list[str], bindeord: str = "og") -> str:
    """«a», «a og b», «a, b og c». Norsk, uten Oxford-komma.

    Finnes fordi forsidens setning om HVA tallet teller bygges av
    slagene som faktisk er der — en fast setning ville stått og løyet
    den uka et slag mangler.

    `bindeord` er «eller» der setningen er en nektelse: «verken A, B
    eller C». «Verken A, B og C» er ikke norsk.
    """
    rene = [o for o in ord_ if o]
    if not rene:
        return ""
    if len(rene) == 1:
        return rene[0]
    return ", ".join(rene[:-1]) + f" {bindeord} " + rene[-1]


# NORSK ALFABETISK ORDEN: æ, ø og å står etter z, i den rekkefølgen. Python
# sorterer etter kodepunkt, og da kommer å foran æ: «Åfjord» foran «Ørland».
# De tre tegnene etter «z» i ASCII tar plassene.
_NORSK_ORDEN = str.maketrans("æøå", "{|}")


def alfabetisk(ord_: set[str] | list[str]) -> list[str]:
    """«Meløy», «Åfjord», «Lurøy», «Ørland» -> «Lurøy», «Meløy», «Ørland»,
    «Åfjord». Store og små bokstaver sorteres likt."""
    return sorted(ord_, key=lambda o: o.casefold().translate(_NORSK_ORDEN))


# ---------------------------------------------------------------- tall + ord
#
# «1 tillatelser» sto på lokalitetssiden fra den ble bygget. Feilen er
# ikke en usannhet, men den er den slags slurv en leser bruker til å
# avgjøre om resten er til å stole på — og den kommer tilbake hver gang
# noen skriver `{{ n }} tillatelser` i en mal.
#
# Derfor én hjelper, brukt overalt, og en test som holder 0, 1 og 2.
#
# NULL TAR FLERTALL på norsk: «0 tillatelser», ikke «0 tillatelse». Bare
# 1 tar entall. Det gjelder også −1, som ikke forekommer her, men som
# regelen dekker uten unntak.

def antall(n: object, entall: str, flertall: str) -> str:
    """«1 tillatelse», «2 tillatelser», «0 tillatelser».

    Begge formene oppgis. Norsk flertall er ikke en regel man kan regne
    seg til — «lokalitet/lokaliteter», «selskap/selskaper»,
    «område/områder», «uke/uker» — og en hjelper som gjettet ville tatt
    feil stille.
    """
    try:
        verdi = int(n)
    except (TypeError, ValueError):
        return f"{n} {flertall}"
    return f"{tall(verdi)} {entall if abs(verdi) == 1 else flertall}"


def alle(n: object, entall: str, flertall: str) -> str:
    """«Den ene tillatelsen», «Alle 13 tillatelsene».

    Formene er BESTEMTE her — «tillatelsen», ikke «tillatelse» — fordi
    det er formen setningene bruker: «Alle 13 tillatelsene», «De 5
    ukene».

    Egen funksjon og ikke et flagg på `antall()`: med tallet foran et
    bestemt substantiv blir «Alle 1 tillatelsen» galt uansett hvordan
    tallet skrives. Det er determinativen som må byttes, ikke tallet.
    """
    try:
        verdi = int(n)
    except (TypeError, ValueError):
        return f"Alle {n} {flertall}"
    if abs(verdi) == 1:
        return f"Den ene {entall}"
    return f"Alle {tall(verdi)} {flertall}"
