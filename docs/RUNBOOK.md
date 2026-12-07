# Runbook — drift, sikring og veien til nettside

## Hvor dataene faktisk ligger

To repo:

    havbruk-radar        offentlig — koden. Dette repoet.
    havbruk-radar-data   privat — historikken. Snapshotene.

Innsamlingen kjøres FRA datarepoet, som henter denne koden ved hver
kjøring. Retningen er et sikkerhetsvalg: et privat repo som leser
offentlig kode trenger ingen hemmelighet.

Historikken finnes dermed på minst tre steder uten at du gjør noe:
GitHub, klonen på din egen maskin, og hver Actions-kjøring. Et git-repo
er ikke en database du kan miste halvparten av — hver klon er en
fullstendig kopi. Det er den viktigste grunnen til at git ble valgt
over en database her.

Kjøre innsamlingen lokalt:

    HAVBRUK_DATA_DIR=../havbruk-radar-data/data python run.py

Uten miljøvariabelen skrives det til `data/` i dette repoet, som er
gitignorert nettopp for at en lokal kjøring ikke skal havne i kodrepoet.

## Lokalt oppsett

Actions kjører Python 3.12. Kjør samme versjon lokalt, ellers finner du
versjonsforskjeller i produksjon mandag morgen i stedet for på skjermen din.
`.python-version` i rota sier hvilken versjon som gjelder; pyenv og de fleste
verktøy plukker den opp automatisk.

    brew install python@3.12          # om nødvendig
    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt
    python -m pytest tests/ -q        # skal være grønt før du pusher

Avhengighetene er pinnet eksakt. Oppgradering er en bevisst handling:
bump versjonen i `requirements.txt`, kjør testene, commit.

## Nøkler: to steder, begge må stemme

Nøkler ligger aldri i fil. De refereres som `${NAVN}` i `config.yml` og
hentes fra miljøet — `~/.havbruk.env` lokalt, Actions-secrets i
datarepoet i drift. I dag er det to: `BARENTSWATCH_CLIENT_ID` og
`BARENTSWATCH_CLIENT_SECRET`.

De kreves av to kilder — `lusetall` og `sjotemperatur` — og er deklarert
i BEGGE blokkene i `config.yml`, ikke bare i den ene. Det er ikke
duplisering for duplikatets skyld: `core/miljo.py` spør per AKTIV kilde,
så en nøkkel som bare sto under `lusetall` ville vært usynlig den dagen
`lusetall` slås av og `sjotemperatur` står igjen alene. Feilmeldingen
navngir da begge config-stiene, som er riktig — det er to kilder som
mister innloggingen, ikke én.

**I drift er det to ledd, ikke ett.** Secreten må finnes i datarepoets
innstillinger, OG den må eksponeres til «Samle inn»-steget i `samle.yml`
via `env:`. Mangler det ene, ser det ut som det andre er i orden.
`${{ secrets.X }}` på en secret som ikke finnes blir tom streng — så
workflowen setter variabelen, og loggen sier likevel «er ikke satt».

Feiler en kjøring på dette, stopper `run.py` før innsamlingen og lister
ALLE manglende variabler samlet:

    2 miljøvariabel(er) kreves av en aktiv kilde, men er ikke satt:

      BARENTSWATCH_CLIENT_ID
          kreves av config-nøkkelen 'kilder.lusetall.client_id'

Sjekken ligger foran frekvensvakten med vilje: en manglende nøkkel er
feil i oppsettet, ikke i denne kjøringen, og skal si fra selv om kilden
uansett ville blitt hoppet over i dag. Se `core/miljo.py` og
`docs/beslutninger/2026-08-24-miljovariabler-sjekkes-for-innsamling.md`.

En ny kilde som trenger en nøkkel gjør tre ting, og ingen av dem er i
`core/`: skriver `${NAVN}` i sin blokk i `config.yml`, legger secreten i
datarepoet, og legger linja i `env:` i `samle.yml`. Sjekken finner den
selv.

## Sikring — det som faktisk kan gå galt

Rangert etter sannsynlighet, ikke etter hvor dramatisk det høres ut.

**1. Du mister GitHub-kontoen.** Klart mest sannsynlige tap. Nytt
telefonnummer, mistet 2FA-app, ingen recovery codes lagret.
→ Slå på 2FA, last ned recovery codes, legg dem et sted som ikke er
telefonen din. Ti minutter, én gang.

**2. En kilde slutter å levere og du merker det ikke.** Feilisoleringen
gjør jobben grønn selv når en kilde er død. `core/health.py` løser dette:
en kilde som kaster gir rød jobb og e-post fra GitHub.

Et KVALITETSVARSEL gjør det ikke — det blir en ::warning:: i
Annotations-panelet og et `DELVIS:`-prefiks i commit-meldingen. Da må du
faktisk se etter det, og commit-meldingen er stedet: den ligger i
GitHub-appen på telefonen uansett. Se
`docs/beslutninger/2026-08-31-tilsyn-feiler-ikke-jobben.md`.

**3. Actions deaktiveres.** GitHub slår av planlagte kjøringer etter 60
dager uten commit-aktivitet på default branch. Kun commits teller — ikke
tagger, issues eller PR-er.

To ting gjør at dette trolig ikke rammer deg: innsamlingen committer et
snapshot hver uke, og GitHubs egen formulering gjelder eksplisitt
*offentlige* repo. Datarepoet er privat og er sannsynligvis ikke omfattet.

"Trolig" og "sannsynligvis" er med vilje — dette er ikke verifisert i
praksis. Får du e-post om deaktivering: åpne datarepoet og trykk enable,
ellers står innsamlingen stille.

**4. Du ødelegger historikken selv.** `git push --force` etter en rebase.
→ Slå på branch protection på `main` i repo-innstillingene.

**5. GitHub forsvinner.** Minst sannsynlig. Speilingen til GitLab
(<https://gitlab.com/NordboeRadar-group/havbruk-radar-data>) er en
**bevist backup** fra 06.10.2026. Speilingen har pushet jevnlig siden
29.09.2026. Før det var `SPEIL_URL` og `SPEIL_TOKEN` ikke satt, og jobben
hadde aldri lyktes.

Gjenopprettingsprøven 06.10.2026 klonet fra GitLab til en tom mappe og
sammenlignet med `origin/main` på GitHub. Den skrev ikke til noen remote.

| Sjekk | Resultat |
|---|---|
| HEAD | `66d88dc` på begge |
| Historikk | 125 commits, alle hasher like og i samme rekkefølge |
| Rot-treet | likt (`a1e704c`), og `git fsck --full --strict` er ren |
| `data/raw` | 1850 filer, like i git-treet og i sha256 på disk |
| `data/arkiv` | 4858 filer, like i git-treet og i sha256 på disk |
| `data/changelog` | 1774 filer, like i git-treet og i sha256 på disk |
| `run.py --torrkjor` mot klonen | exit 0, alle 11 kilder ok, klonen urørt etterpå |
| Lesesidene mot klonen | samme utfall som mot GitHub-kopien, linje for linje |

`--torrkjor` hopper over frekvensvakten og `finnes_allerede()` og leser
derfor nesten ikke datamappa. Lesesidene ble kjørt for seg for å dekke
det. Mot kjøredato 2026-10-12 kjørte de `velg_forfalte`,
`finnes_allerede`, `siste_dato`, `datoer`, `previous` (antall rader og
hash), `dager_siden_ok`, `changelog.les_alt` (1 019 694 rader) og
`kodeproveniens_per_fil`.

Hva prøven IKKE dekker: at innsamlingen kan KJØRE fra GitLab. Datarepoets
`.github/workflows/` følger med i klonen, men GitLab kjører ikke GitHub
Actions. Forsvinner GitHub, er historikken trygg. Den ukentlige jobben
må da settes opp på nytt, enten med Actions på et nytt GitHub-repo eller
med GitLab CI. Til det er gjort, går det tapt én uke per uke (regel 5).

Står `speil.yml` rød, er det ikke støy: da stopper backupen fra den
dagen.

Fra 13.10.2026 starter `speil.yml` etter hver tidsstempling
(workflow_run: fangstjobb → `stempel.yml` → `speil.yml`), med mandag
07:00 og tirsdag 21:00 UTC som reserve. Rekkefølgen står i workflow_run
og ikke i klokkeslett: planlagte kjøringer startet 4–8 timer etter
cron-tiden (målt 12.10.2026). To speilinger kjører aldri samtidig
(concurrency-gruppen `speil`); hver gjør `git push --force`.

Speilworkflowen hører hjemme i DATAREPOET, ikke her — koden er allerede
offentlig og finnes i enhver klone, mens historikken er det eneste som
ikke kan skaffes på nytt. Codeberg eller GitLab, begge gratis.

Hemmelighetene heter `SPEIL_URL` og `SPEIL_TOKEN`. Det finnes ingen
bryter: `speil.yml` kjører alltid og blir rød når en av dem mangler.
Variabelen `SPEILING_AKTIV` slo jobben på fram til 05.09.2026, og ble
fjernet fordi en manglende variabel gjorde at jobben ble hoppet over uten
et ord — tre uker uten backup så ut som tre uker med. Workflowen leser den
ikke lenger. (En enda eldre versjon av dokumentasjonen sa `MIRROR_URL`,
som aldri har vært riktig.)

## Varslene som kommer til deg

Tre kanaler, og hver av dem svarer på sitt eget spørsmål:

| Kanal | Svarer på | Hvor du ser det |
|---|---|---|
| Rød jobb | En kilde mangler i snapshotet, eller noe stoppet kjøringen | E-post fra GitHub |
| Issuen «Innsamlingen trenger tilsyn» | Kjøringen endte DELVIS eller rød | Varsel fra GitHub når den opprettes eller kommenteres. Du nevnes med @ |
| `HEARTBEAT_URL` | Kjøringen skjedde i det hele tatt | E-post fra overvåkingstjenesten når signalet uteblir |
| `TILSYN_HEARTBEAT_URL` | `tilsyn.yml` kjørte til slutten (fra 02.11.2026) | Som over |
| `PULS_URL` på kystvakt-1 | BarentsWatch-lytteren har meldinger i siste regnskapsførte time, uavhengig av GitHub (fra 02.11.2026) | Som over |
| Issuen «Publiseringen trenger tilsyn» | kystloggen.no svarte ikke som bygget sa, etter en publisering fra `publiser.yml` | Som innsamlingens issue. Se «Publisering fra GitHub» |
| Rød «Publiser» og issuen «Automatisk publisering stoppet» | Et automatisk bygg ble ikke lagt ut; det venter på «ja» | E-post fra GitHub og issuevarsel |
| Issuen «Automatisk tilbakerullet» | Røyktesten feilet etter en automatisk utlegging, og kystloggen.no ble rullet tilbake (eller ikke — issuen sier hvorfor) | Issuevarsel. Lukkes for hånd |

Issuen lages og lukkes av `.github/varsel.py` i datarepoet, som siste
steg i `samle.yml`. Den lukkes av seg selv når en kjøring som faktisk
samlet inn ender helt grønn. Tirsdagens gjenkjøring i en frisk uke rører
den ikke. Lukker du den for hånd, åpnes en ny ved neste DELVIS kjøring.

### Suksess gir ingen e-post (fra 07.12.2026)

Ingen kommentar, @ eller ny issue når noe går bra eller løser seg. En
issue lukkes UTEN kommentar (før: «Helt grønn igjen: … Lukker.»), og en
automatisk utlegging åpner ingen issue (før: en @-kommentar i
«Automatisk publisert», #16, for hver utlegging). Suksess står i
`docs/publiseringslogg.tsv` i datarepoet og i kjøringens logg, der
`varsel.py` skriver ukas tall og tilbakerullingskommandoen.

Det som trenger deg, gir e-post som før: en DELVIS eller rød innsamling
(issue med @), en kropp i karantene og stillhet (tilsynet rødt), en rød
planlagt fangst, en automatisk utlegging som stoppet på a–d, og en
tilbakerulling.

**En vanlig uke nå**: mandagens innsamling, bygg og utlegging går, og
tirsdagens gjenkjøring finner alt hentet. Det gir ingen issue, ingen
kommentar og ingen rød kjøring. Healthchecks sender en «up»-e-post når
en sjekk som var «down», får signal igjen; den er en suksess-e-post, og
den slås av i Healthchecks, ikke her (*ikke prøvd herfra*).

### Hvilke e-poster GitHub sender (lest 07.12.2026)

Fra GitHubs egen dokumentasjon. Der den tier, står det at den tier.

- **Følger du repoet**, abonnerer du på aktiviteten i det: «When you
  watch a repository, you're subscribing to updates for activity in that
  repository.» ([About notifications](https://docs.github.com/en/account-and-profile/managing-subscriptions-and-notifications-on-github/setting-up-notifications/about-notifications))
- **Uten å følge** får du varsel når du nevnes med @, når du har kommentert
  eller opprettet tråden, og når du endret tilstanden på den (samme side,
  «default subscriptions»). Derfor står @ først i hver problemtekst fra
  `varsel.py`: varselet hviler da ikke på watch-innstillingen.
- **«Custom» med «Issues»** gir varsel for oppdateringer på hver issue i
  repoet, også gamle ([Configuring notifications](https://docs.github.com/en/account-and-profile/managing-subscriptions-and-notifications-on-github/setting-up-notifications/configuring-notifications)).
- **Kjøringer i Actions**: varsel når kjøringer du har utløst er ferdige,
  også vellykkede, med valget å bare få dem for feilede («Only notify for
  failed workflows», under System → Actions). En PLANLAGT workflow
  varsler den som opprettet den, eller den som sist endret cron-uttrykket
  eller slo den på igjen ([Notifications for workflow runs](https://docs.github.com/en/actions/monitoring-and-troubleshooting-workflows/monitoring-workflows/notifications-for-workflow-runs)).
- **Det dokumentasjonen ikke sier**: om en ny issue eller en lukking
  alene gir e-post til den som følger repoet; om en kjøring startet av
  `github-actions[bot]` (bygg.yml → Publiser) varsler noen; og om egne
  handlinger gir e-post som standard (innstillingen «Your own updates»
  finnes, standardverdien er ikke oppgitt). Tellingen 19.11–03.12 (V1
  punkt 5) regner lukkinger som e-post og Publiser-kjøringene som
  uavklart.

### Feilprøven for varselet (CLAUDE.md §8, krav 3)

`feilprove.delvis` i `config.yml` er en liste med datoer (UTC). På en
slik dato ender en kjøring av `samle.yml` som er startet FOR HÅND, DELVIS
med vilje: `run.py` henter og skriver ingenting, og `varsel.py` åpner
«Innsamlingen trenger tilsyn» med @. Planlagte kjøringer røres aldri.
Neste kjøring som samler inn og ender helt grønn, lukker issuen uten
kommentar — det er den andre halvdelen av prøven.

```bash
gh workflow run samle.yml -R heinenordboe-cloud/havbruk-radar-data
```

Kjøringen sender signal til `HEARTBEAT_URL` som en vanlig innsamling.
Uteblir ukas ekte innsamling, sier tilsynet det onsdag likevel.
Skriv utfallet i `feilprove` for `samle.yml` i datarepoets `jobber.yml`.

### Overvåking utenfra: `HEARTBEAT_URL`

Alle andre vakter kjører på GitHub. Blir Actions slått av, kontoen låst
eller cron droppet, tier de alle sammen — `tilsyn.yml` også. Den eneste
vakten som ikke deler skjebne med det den vokter, er en tjeneste utenfor
GitHub som venter på et signal hver uke og sier fra når det uteblir.

`samle.yml` sender et GET til `HEARTBEAT_URL` når innsamlingen skjedde:
«Samle inn» og «Commit snapshot» gikk, og `run.py` kom til slutten.
**Også når kjøringen er DELVIS.** Kvaliteten har issuen. Et
innholdsvarsel som står i ukevis ville ellers holdt overvåkingen rød i
ukevis, og da blir den mutet.

Mangler secreten, gir første steg en `::warning::` og innsamlingen går
som før. Det samme gjelder `HAVBRUK_KONTAKT`.

**Oppsett, en gang.** Eksemplet er Healthchecks.io (gratisnivå, ingen
installasjon). Cronitor og Better Stack virker likt: en URL som skal
kalles, og et varsel når den ikke blir det.
*Ikke prøvd herfra: stegene er skrevet ut fra hvordan tjenesten er
beskrevet, ikke fra et oppsett noen har gjort. Rett dem når du har gjort
det.*

1. Lag en konto på healthchecks.io med e-postadressen du vil varsles på.
2. Lag en ny «check». Navn: `havbruk-radar innsamling`.
3. Velg tidsplan som **cron**: `0 5 * * 1`, tidssone **UTC**. Det er
   mandagens innsamling i `samle.yml`.
4. **Grace time: 2 dager.** Tirsdagens gjenkjøring går 19:00 UTC, 38
   timer etter mandagen, og den skal få reparere en mandag som uteble før
   noen blir varslet. Med 2 dager kommer varselet onsdag 05:00 UTC, en
   time før `tilsyn.yml`.
5. Kopier ping-adressen (`https://hc-ping.com/<uuid>`).
6. I datarepoet: Settings → Secrets and variables → Actions → New
   repository secret. Navn `HEARTBEAT_URL`, verdi adressen. Sett også
   `HAVBRUK_KONTAKT` der hvis den mangler.
7. Kall adressen én gang for hånd for å se at checken går grønn:

       curl -fsS https://hc-ping.com/<uuid>

   En manuell kjøring av `samle.yml` sender **ikke** signal i en uke der
   alle kilder allerede er hentet: `run.py` samler ikke inn, og det er
   da signalet holdes tilbake. Første ekte signal kommer mandagen etter.

Adressen er en hemmelighet: den som har den, kan holde vakten grønn.
Den står derfor i secrets og ikke i workflowen.

**Byttet 02.11.2026.** Adressen til `havbruk-radar innsamling` hadde
stått i et skjermbilde. Ny sjekk med samme tidsplan og frist (tabellen
under); den gamle slettes tirsdag 10.11.

### Tre sjekker fra 02.11.2026

Tilsynet kjører på GitHub, og stopper Actions, stopper varslene også.
Derfor to sjekker til i samme tjeneste, hver med sin egen adresse:

| Navn i Healthchecks | Tidsplan | Frist | Sender | Adressen ligger i |
|---|---|---|---|---|
| `havbruk-radar innsamling 2` | cron `0 5 * * 1`, UTC | 2 dager | `samle.yml`, når innsamlingen skjedde | secret `HEARTBEAT_URL` i datarepoet |
| `havbruk-radar tilsyn` | periode 1 dag | 4 timer (se under) | `tilsyn.yml`, siste steg, uansett utfall | secret `TILSYN_HEARTBEAT_URL` i datarepoet |
| `kystvakt-1 ais-bw` | periode 1 time | 3 timer (se under) | `regnskap.py time bw` (:10 hver time), når den nyeste timen som fikk regnskap har meldinger med MMSI | `/etc/kystvakt/puls-ais.env`, linja `PULS_URL=…`, `ais:ais` 0400 |

**Tilsynets frist er 4 timer, ikke 2.** MÅLT 02.11.2026: 23,1–25,8
timer mellom planlagte kjøringer siden 13.10 (cron 06:00, start 10–14
UTC). Med 2 timer ville 1 dag + frist vært 26 timer, bare 12 minutter
over største målte avstand. Med 4 timer er det 28. Gir den likevel falsk
«down», er fristen det som skal opp — ikke signalet som skal flyttes.

**Tilsynet sender uansett utfall.** At det fant stillhet, sier den røde
haken, og den varsler GitHub selv. Signalet sier bare at tilsynet kjørte.

**Kystvakt-1 sender fra regnskapet**, ikke fra lytteren: regnskapet er
det som har talt meldingene. Den nyeste timen avgjør — tas flere timer
igjen og den siste er tom, uteblir signalet. Står regnskapsjobben, uteblir
det også. **Fristen er 3 timer**, fordi regnskapet for en time venter
opptil to timer på 5632 (se `regnskap.py`). Signalet kan altså komme to
timer etter timen det gjelder, uten at bw er stille, og en frist på én
time ville gitt falsk «down».

**Adressene går aldri gjennom chatten eller en kommando Claude kjører.**
Secrets settes fra din egen terminal; `gh` spør etter verdien uten å
vise den:

```bash
gh secret set HEARTBEAT_URL -R heinenordboe-cloud/havbruk-radar-data
```

```bash
gh secret set TILSYN_HEARTBEAT_URL -R heinenordboe-cloud/havbruk-radar-data
```

Fila på kystvakt-1 skriver du selv, som `barentswatch-ais.env`: lim inn
adressen og trykk Enter (den skrives etter `PULS_URL=`).

```bash
ssh -t vakt@kystvakt 'sudo sh -c "umask 077; { printf PULS_URL=; head -n1; } > /etc/kystvakt/puls-ais.env; chown ais:ais /etc/kystvakt/puls-ais.env; chmod 400 /etc/kystvakt/puls-ais.env"'
```

### Slik prøves «down»: `/fail` på ping-adressen

Send et feilsignal fra din egen terminal, med adressen fra Healthchecks
(den skal ikke gjennom chatten):

```bash
curl -fsS -m 10 https://hc-ping.com/<uuid>/fail
```

Sjekken går «down» med en gang, og e-posten kommer. Neste vanlige signal
gjør den «up» igjen og gir en UP-e-post. For `kystvakt-1 ais-bw` kommer
det innen en time av seg selv. For de to andre kan det ta et døgn eller
en uke, så send et vanlig signal (samme adresse uten `/fail`) når du har
sett DOWN-e-posten.

**Ikke prøv ved å endre tidsplanen eller fristen.** Sjekken går «down» i
dashbordet, men det kommer ingen e-post. Det prøver altså ikke varslingen,
som er det eneste som teller.

**Ikke prøv ved å stoppe senderen** uten å regne på fristen først. Med
periode 1 time + 3 timer må `ais-regnskap-bw.timer` stå i over fire timer
før noe skjer.

Prøvd natt til 03.11.2026, sett av Heine i Healthchecks:

- Ny tidsplan tvang en sjekk «down», men ga ingen e-post.
- Pulsen fra kystvakt-1 kl. 01:10 UTC gjorde `kystvakt-1 ais-bw` «up»
  og ga UP-e-post.
- `/fail` mot ping-adressen gjorde den «down» og ga DOWN-e-post innen
  to minutter.
- Testknappen på e-postkanalen leverte.
- Regnskapstimeren sto stille 22:10–00:25 UTC 02.–03.11. Det ga aldri
  «down», fordi 2 t 15 min er under periode + frist (4 timer). Etter at timeren
  ble startet igjen, tok regnskapet igjen 22Z og 23Z, og pulsen gikk
  00:26:15.

## Publisering: `publiser.py`

Nettstedet ligger på **Cloudflare Pages**, prosjekt `kystloggen`,
domene `kystloggen.no`.

**`www.kystloggen.no` videresender med 301 til `kystloggen.no`, med
samme sti og spørrestreng.** Det er en Redirect Rule i Cloudflare-kontoen
(dash.cloudflare.com → kystloggen.no → Rules), satt 07.10.2026 — ikke
noe i bygget, og ikke noe i `_redirects`. Fram til da svarte begge
vertene 200 med samme side. Over `http://www` er det to hopp: først til
`https://www` («Always Use HTTPS»), så til apex. Røyktesten i
`publiser.yml` sier fra om regelen forsvinner; ingenting annet gjør det.
Se `docs/beslutninger/2026-10-07-www-videresendes.md`.

    python publiser.py                  # forhåndsvisning
    python publiser.py --produksjon     # kystloggen.no
    python publiser.py --uten-bygg      # bruk mappa som den er

**Første gang, og bare da:** Node.js må være installert (det gir
`npx`), og wrangler må være logget inn. Innloggingen skjer i
nettleseren, og skriptet rører ikke nøkler:

    npx wrangler@4.139.0 login

**Versjonen står med vilje.** Steg 5 kjører `npx wrangler@4.139.0`, og
innloggingen skal gjøres av den samme — tilstanden under
`~/Library/Preferences/.wrangler/` er wranglers egen, og to ulike
versjoner som skriver og leser den er to ting som kan si hver sitt.
Hvorfor den er pinnet i det hele tatt: se `WRANGLER` i `publiser.py`.
`tests/test_publiser.py` krever at tallet her og der er det samme.

Node.js er installert uten sudo: den offisielle tarballen fra
nodejs.org, sjekksum verifisert mot `SHASUMS256.txt` før utpakking, i
`~/.local/node`, med én PATH-linje i `~/.zshrc`. v24.21.0 LTS,
23.09.2026.

**Pagefind må også være installert** — samme mønster: offisiell
utgivelse for `aarch64-apple-darwin`, sjekksum sammenlignet før
utpakking, `~/.local/bin/pagefind`. Kommandoene står i
`requirements-verktoy.md`. Uten den bygges siden, men uten søk, og
**steg 4 nekter da produksjon.**

### Prosjektet ble opprettet ÉN gang, med `--force`

    npx wrangler pages project create kystloggen \
        --production-branch main --force

`--force` var nødvendig og skal IKKE gjentas. Wrangler 4.137
videresender `pages project create` til den nye Workers-baserte Pages,
som forventer å BYGGE i mappa den kjøres fra — den lette etter
`./build` og `./_site` og feilet. Vår modell er motsatt: vi laster opp
en ferdigbygget mappe.

Det mislykkede forsøket skrev to ting inn i repoet uoppfordret, og
begge ble fjernet: en `wrangler.jsonc` med feil prosjektnavn
(`havbruk-radar`) og en peker til `_site` som ikke finnes, og fem
linjer i `.gitignore`.

**`.wrangler/` står nå i `.gitignore`**, og det er ikke kosmetikk:
wrangler skriver en hurtigbuffer der hver gang den kjører, og
`publiser.py` steg 1 nekter å publisere fra et urent tre. Uten linja
ville hver eneste publisering stoppet på sin egen hurtigbuffer.

Nøklene ligger IKKE i repoet: `~/Library/Preferences/.wrangler/config/`.

    prosjekt          kystloggen
    produksjonsgren   main
    adresse           https://kystloggen.pages.dev

### Seks steg, og rekkefølgen er poenget

| # | steg | verner mot |
|---|---|---|
| 1 | sporbarhet | begge repoene rene og pushet — F15, to ganger |
| 2 | bygg | fra disk, ikke fra en cache |
| 3 | porten | ETT ukvittert funn stopper. Ingen overstyring |
| 4 | ukas tall | skrevet ut, og du må skrive «ja». Søkeindeksen målt: mangler den, nektes produksjon |
| 5 | wrangler | forhåndsvisning med mindre `--produksjon` |
| 6 | logg | én linje i `docs/publiseringslogg.tsv` i datarepoet |

`--uten-bygg` hopper over steg 2. **Den hopper ikke over porten.**

Steg 2 sender `--vakt-kjores-av "publiser.py steg 3"` til bygget, ikke
`--uten-vakt`. Begge hopper over porten i BYGGET; forskjellen er hva
bygget da skriver. Med `--uten-vakt` står «Siden skal ikke publiseres»,
som er riktig for et utviklingsbygg og var villedende midt i en
publisering der porten kjørte rent i steg 3.

Søkeindeksen måles i steg 4, på filene under `nettsted/pagefind/` — ikke
på byggerapporten, som ikke finnes med `--uten-bygg`. Produksjon nektes
uten indeks; forhåndsvisning advares. Se `docs/design/PAGEFIND.md`.

Steg 4 krever ordet `ja`, skrevet ut. Ikke `y`, ikke enter: et spørsmål
som kan besvares ved et uhell er ikke et spørsmål.

### Hvorfor begge repoene må være rene

Nettstedet er en funksjon av to ting — koden som bygger og dataene som
bygges. En publisering der ett av dem ikke kan gjøres rede for, er en
side ingen kan bygge på nytt, og da er sjekksummen i arkivlinja en
påstand uten dekning.

Skriptet kjører `git pull --ff-only` i datarepoet først, så en
publisering aldri bygger på en eldre kopi enn den som ligger på GitHub.

### Loggen

`docs/publiseringslogg.tsv` i DATAREPOET — der og ikke i koderepoet: en
publisering er en hendelse i historikken, og historikken bor der
dataene bor.

    tidspunkt  miljo  kode_commit  data_commit  uke  deployment_id  deployment_kilde

Skriptet skriver linja, og committer og pusher den selv (steg 6, fra
23.09.2026). `bygg.yml` og `publiser.yml` skriver den samme linja for
sine publiseringer, så loggen dekker begge veiene.

Fra 20.10.2026 står Cloudflares `deployment_id` på linja — id-en
tilbakerullingen tar (se «Tilbakerulling»). Den leses av wranglers egen
utputt i det opplastingen skjer (`WRANGLER_OUTPUT_FILE_PATH`), og
`deployment_kilde` sier hvordan vi vet den:

| `deployment_kilde` | |
|---|---|
| `wrangler` | lest av wrangler i det publiseringen skjedde |
| `tilbakerulling` | id-en en tilbakerulling sendte rollback til (eller fant allerede ute); om Cloudflare bekreftet den, sier røyktesten i samme kjøring |
| `etterfylt` | koblet 20.10.2026 ved commit og tid — de 16 produksjonslinjene før kolonnen kom |

Tom `deployment_id` betyr «vet ikke». Det gjelder forhåndsvisningene fra
`bygg.yml`, som ikke gir id-en videre til logglinja, og en publisering
der wrangler ikke oppga den (en advarsel i kjøringen; siden er ute).

`miljo` er `forhandsvisning`, `produksjon` eller `tilbakerulling`.

### Ingen nøkler — lokalt

`wrangler` autentiserer i nettleseren og lagrer sin egen tilstand under
`~/.config/.wrangler`. `publiser.py` leser den ikke, skriver den ikke,
og ber ikke om den.

Publiseringen fra GitHub bruker et API-token i datarepoets secrets. Det
er en annen nøkkel, med smalere rett — se under.

### Vertsnavnet i en forhåndsvisning

Bygget bruker `kystloggen.no` som kanonisk adresse. På en
forhåndsvisning betyr det at `<link rel=canonical>` peker til
produksjonsdomenet — som er riktig: forhåndsvisningen er en kopi, og
den skal ikke be en søkemotor indeksere seg selv.

Vil du ha en forhåndsvisning som oppgir SIN EGEN adresse:

    HAVBRUK_BASEURL=https://forhandsvisning.kystloggen.pages.dev \
        python publiser.py

## Publisering fra GitHub

Fra 07.10.2026 kan nettstedet bygges og legges ut fra GitHub Actions.
To workflows i DATAREPOET, og koden de kjører ligger i kodrepoet
(`publiser_ci.py`, `royktest.py`):

| Workflow | Starter | Gjør |
|---|---|---|
| **Bygg nettstedet** (`bygg.yml`) | av seg selv når innsamlingen ender grønn (også DELVIS), eller for hånd | bygger, kjører porten, legger ut til **forhåndsvisning**, lagrer byggemappa i 7 dager |
| **Publiser** (`publiser.yml`) | for hånd med «ja», og av `bygg.yml` med `automatisk=ja` etter et grønt bygg | legger et ferdig bygg ut på **kystloggen.no** — automatisk bare når fire vilkår holder — røyktester det, og sletter eldre bygg når alt er grønt |

Godkjenningen er at du starter `Publiser` selv, eller at de fire
vilkårene under holder. Datarepoet er privat på GitHub Free, og der
finnes ikke miljøer med påkrevd godkjenner.

### Automatisk publisering av databygg

Heine bestemte 12.10.2026 at en uke der bare DATA er nytt, kan gå ut av
seg selv, og 02.11.2026 at ny kode kan det også når `test.yml` er grønn
på den. `bygg.yml` starter `publiser.yml` med `automatisk=ja` og sitt
eget run_id etter et grønt bygg. `publiser.yml` stoler ikke på det: den
leser kvitteringen og datarepoet selv (`publiser_ci.py automatisk`), og
legger ut bare når alle fire holder:

| | Vilkår | Leses av |
|---|---|---|
| a | `test.yml` er grønn på akkurat koden bygget er laget med | nyeste kjøring av `test.yml` i kodrepoet med `head_sha` lik `kode_commit` i kvitteringen (Actions-API-et). Etter en tilbakerulling også: koden er den produksjon kjører |
| b | porten fant null ukvitterte funn | `port` i kvitteringen |
| c | uka er ikke DELVIS | emnelinjen på hver innsamlingscommit (skrev `data/health.json` og `data/raw/`) i ISO-uka til den siste, fram til `data_commit` |
| d | ukas tall er i normalbåndet | `maal` i kvitteringen mot `publisering.normalbaand` i `config.yml` |

**Holder ett ikke**, legges ingenting ut. Jobben ender **rød** (fra
02.11.2026; før det var den grønn), issuen «Automatisk publisering
stoppet» sier hvilket vilkår og hvorfor, og bygget venter på «ja» som før
(stegene under, med `run_id` fra issuen). Issuen lukkes av neste
publisering som består røyktesten. Det røde steget er det siste i jobben
og heter «Automatisk utlegging stoppet — bygget venter på «ja»».
Innsamlingen er ikke berørt: ingenting leser Publisers konklusjon som et
signal om den (MÅLT 02.11.2026: `tilsyn.py` har `stillhet: null` for
`publiser.yml`, `varsel.py` leser stegenes utfall).

**Det manuelle «ja» står igjen som nødvei.** Et menneske som har sagt
ja, stoppes ikke av vilkårene, og den automatiske tilbakerullingen
gjelder ikke en manuell utlegging.

**Vilkår a før og etter 02.11.2026.** Fram til da het det «koden er den
produksjon kjører». Uke 45 stoppet på det fordi kodrepoet hadde nye
commits, selv om ingen av dem rørte en fil bygget leser (issue #11 i
datarepoet). Nå spørres den som vet: består koden prøvene?
`publiser_ci.py testkjoring()` henter den nyeste kjøringen av `test.yml`
på hele shaen (en forkortet sha gir 0 treff, ikke en feil). Ikke kjørt,
ikke ferdig, ikke `success`, eller API-et svarer ikke: vilkåret holder
ikke.

**`test.yml` i kodrepoet har aldri kjørt** (MÅLT 02.11.2026: 0 kjøringer
siden den ble registrert 05.09.2026, ingen `github-actions`-suite på noen
commit, Actions påslått). Til den gjør det, holder vilkår a aldri, og
hver uke venter på «ja». Uke 45 ville stoppet også med det nye vilkåret,
på «har ikke kjørt».

**Går bygget ut**, står det i publiseringsloggen, og ukas tall,
kvitteringen og kommandoen som ruller tilbake til utrullingen som var
ute før — med Cloudflares `deployment_id`, ikke et run_id — står i
loggen til Publiser-kjøringen. Fra 07.12.2026 åpnes ingen issue og
skrives ingen kommentar (se «Suksess gir ingen e-post»). Til da kom
issuen «Automatisk publisert». Se «Tilbakerulling» under.

**Én utlegging per uke fra den automatiske kjeden** (fra 07.12.2026).
Et bygg startet av innsamlingen (`startet` i kvitteringen er
`workflow_run`) i en uke som alt har en linje `produksjon` i loggen —
automatisk eller «ja» — legges ikke ut, spør ikke og er grønt:
`publiser_ci.py automatisk` svarer `uke_ute=ja`. Uka er dataenes
(kvitteringens `uke`), ikke kalenderens. Nye data og ny kode går ut med
neste mandagsbygg. Et bygg du starter for hånd (`workflow_dispatch`),
vurderes med a–d som før. Virker først når `publiser.yml` leser
`uke_ute`; utkastet står i `~/kystloggen-utkast/v1/`.

**DELVIS stoppet uke 35–42, ikke alle uker.** Alle åtte ukene 2026-35
til 2026-42 var DELVIS (MÅLT 13.10.2026; fra uke 37 med «tilsyn: true»).
Fra uke 43 har ingen innsamlingscommit merket `DELVIS:` (git log på
`data/health.json`, 02.11.2026), og vilkår c holdt for uke 44 og 45.
Uke 44 gikk ut automatisk 27.10.2026 (issue #10). Står et innholdsvarsel
igjen, stopper uka på c som før.

**Normalbåndet** er målt over alle uker og står med metoden i
`config.yml`. Det flytter seg ikke av seg selv (CLAUDE.md 1b-4). Fra
02.11.2026 kan et nytt bånd gå ut automatisk: `config.yml` ligger i
kodrepoet, og vilkår a krever bare grønn `test.yml` på commiten —
`test_baandet_i_config_er_det_som_er_maalt` er det som holder igjen et
bånd som er endret uten at prøven fulgte med.

**`bygg.yml` endrer ikke innsamlingen.** Den starter først når
`samle.yml` er ferdig, og den eneste skrivingen er logglinja. Bygger den
ikke, er snapshotene uansett skrevet.

Den bygger ikke når innsamlingen ikke skrev noe — tirsdagens
gjenkjøring i en frisk uke. Da står «Innsamlingen skrev ingenting nytt»
i oppsummeringen, og jobben er grønn.

### Tilbakerulling

Fra 20.10.2026 går tilbakerulling via **Cloudflare Pages**, ikke via et
gammelt bygg i GitHub. Byggene i Actions utløper etter 7 dager, og vi
publiserer hver 7. dag: forrige bygg er borte omtrent når det trengs.
Cloudflare beholder hver produksjonsutrulling. `retention-days: 7` i
`bygg.yml` står; et gammelt bygg er reserven, ikke planen.

MÅLT 20.10.2026:

- **Alle 16 produksjonsutrullinger** siden den første (24.09.2026 22:01
  UTC) står hos Cloudflare, og alle 16 svarer på sin egen adresse
  (`<id>.kystloggen.pages.dev`), også den eldste. Hvor lenge Cloudflare
  beholder dem utover det, er ikke målt.
- **Rollback virker.** I prøveprosjektet `kystloggen-prove` (slettet
  etterpå): to utrullinger med wrangler 4.139.0 og publiser.yml-tokenet,
  rollback til den første med API-et — produksjonsadressen svarte med
  den første 16 sekunder etter kallet, og det sto seg. Prosjektets
  `canonical_deployment` var den første; `latest_deployment` var
  fortsatt den andre.

**Én vei, med logg:**

```bash
gh workflow run publiser.yml -R heinenordboe-cloud/havbruk-radar-data \
  -f tilbakerulling=<deployment_id> -f bekreft=ja
```

eller Actions → **Publiser** → **Run workflow**, `tilbakerulling` lik
id-en, `bekreft` «ja», `run_id` tom. Jobben

1. sjekker at id-en er en produksjonsutrulling i `kystloggen` som lyktes,
   og stopper ellers før noe endres,
2. kaller rollback, og krever at Cloudflare deretter oppgir den som
   `canonical_deployment` — venter opptil 90 s (prøven brukte 16),
3. skriver en linje med `miljo` = `tilbakerulling` i publiseringsloggen,
4. røyktester: spør Cloudflare igjen om `canonical_deployment` er id-en,
   og holder kystloggen.no mot utrullingens egen adresse
   (`royktest.py --utrulling`) — det finnes ingen byggemappe å holde den
   mot.

3 og 4 og issuen kjører når rollback-kallet er GJORT (`sendt=ja`, skrevet
før ventingen), ikke når steg 2 er grønt. Gir ventingen opp, kan
produksjon likevel være endret: steg 2 er da rødt, linja står, og
røyktesten blir rød hvis Cloudflare fortsatt ikke oppgir målet. En linje
for mye koster et «ja» neste mandag; en linje for lite slipper koden som
ble rullet bort, ut igjen automatisk.

**Id-en** står i issuen «Automatisk publisert» (forrige utrulling), i
`deployment_id`-kolonnen i publiseringsloggen, og i API-et:

```bash
curl -s "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/kystloggen/deployments?env=production" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
  | python3 -c 'import json,sys; [print(r["created_on"][:19], r["id"]) for r in json.load(sys.stdin)["result"]]'
```

**Ikke rull tilbake i Cloudflares dashbord.** Det virker, men skriver
ingen logglinje, og logglinja er det vilkår a leser: etter en
tilbakerulling kjører produksjon koden og dataene i MÅLUTRULLINGEN, og
linja bærer dem. Uten den sammenligner neste mandag med koden som ble
rullet bort, og slipper den ut igjen automatisk. Med den:

| mandagen etter | vilkår a |
|---|---|
| bygget har koden som ble rullet bort | holder ikke — ny kode går ut med «ja» |
| rullet tilbake for data, samme kode | holder |
| målutrullingen finnes ikke i loggen | holder ikke — koden er ukjent |

Vilkår b, c og d leser ikke loggen. Grønn `test.yml` er i tillegg et
krav i alle tre radene.

### Automatisk tilbakerulling

Fra 02.11.2026. **Feiler røyktesten etter en AUTOMATISK utlegging**,
ruller `publiser.yml` kystloggen.no tilbake av seg selv, samme vei som
over:

1. Før opplastingen leser steget «Forrige produksjon i loggen»
   (`publiser_ci.py i-loggen`) siste linje med `miljo` `produksjon` eller
   `tilbakerulling` og dens `deployment_id`. Etterpå er siste linje
   utleggingen selv.
2. Røyktesten feiler → «Automatisk tilbakerulling» kaller
   `publiser_ci.py tilbakerull` mot den id-en. Oppga Cloudflare en annen
   id før opplastingen (steget «Produksjon før utleggingen»), står en
   advarsel; loggens id brukes.
3. Logglinja `tilbakerulling` og røyktesten mot utrullingens egen
   adresse, når rollback er sendt — som jobben `tilbakerull`.
4. Issuen **«Automatisk tilbakerullet»** sier hva som feilet, målet, og
   røyktesten etterpå. Ble rollback ikke sendt (ingen `deployment_id` i
   loggen, kode eldre enn `i-loggen`, eller Cloudflare nektet før
   kallet), sier issuen at **det feilede bygget er ute**, og gir
   kommandoen over. Den lukkes for hånd.

«Publiseringen trenger tilsyn» fra den første røyktesten står åpen for
bygget som feilet. Mandagen etter stopper vilkår a koden som ble rullet
bort (tabellen over), så den samme feilen går ikke ut igjen av seg
selv. En manuell utlegging med «ja» rulles aldri tilbake automatisk.

### Fra mobilen

1. **Se på bygget først.** GitHub-appen → datarepoet → Actions →
   **Bygg nettstedet** → siste kjøring. Oppsummeringen viser ukas tall
   (de samme som steg 4 i `publiser.py`), sha256 over byggemappa og
   størrelsen. Forhåndsvisningen ligger på
   `https://forhandsvisning.kystloggen.pages.dev`.
2. Actions → **Publiser** → **Run workflow**.
3. `bekreft`: skriv `ja` — nøyaktig, med liten j. Pass på at telefonen
   ikke gjør den stor.
4. `run_id`: la stå tom. Da tas siste vellykkede bygg som har en
   byggemappe. Vil du legge ut et bestemt bygg, er tallet det siste i
   adressen til kjøringen (`…/actions/runs/<run_id>`).
5. **Run workflow**. Jobben laster ned bygget, sjekker sha256 mot det
   `bygg.yml` skrev, legger ut, skriver loggen og røyktester
   forsiden, nyeste uke, to lokaliteter og ett produksjonsområde — og
   at `www.kystloggen.no` gir 301 til samme sti på apex.

*Ikke prøvd herfra: at GitHub-appen viser input-feltene til
`workflow_dispatch`. Gjør den ikke det, virker det samme fra
github.com i nettleseren på telefonen.*

Rød i `Publiser` betyr én av fire ting, og steget som feilet sier
hvilken: `bekreft` var ikke `ja` (og `automatisk` ikke satt), summen
avvek (ingenting er lastet opp), en Cloudflare-nøkkel mangler (ingenting
er lastet opp), eller røyktesten feilet (siden ER ute — da kommer issuen
«Publiseringen trenger tilsyn», og den lukkes av neste røyktest som
går). En automatisk kjøring som vilkårene stoppet, er RØD fra
02.11.2026, i det siste steget; grunnen står i issuen «Automatisk
publisering stoppet». En automatisk kjøring med rød røyktest er rullet
tilbake, eller sier i «Automatisk tilbakerullet» hvorfor ikke.

Røyktesten krever at kontaktadressen står som klartekst
(`mailto:kontakt@kystloggen.no`) på alle fem sidene. Cloudflares **Email
Address Obfuscation** skriver den om til `/cdn-cgi/l/email-protection`
og gjør røyktesten rød — den skal være AV for kystloggen.no
(dash.cloudflare.com → domenet → Scrape Shield). MÅLT 07.10.2026: den
var på om ettermiddagen, og røyktesten var rød på alle fem sidene av den
grunn. Samme kveld var den av, og hele røyktesten gikk grønt.

Røyktesten krever også at `www.kystloggen.no/` og den første
lokaliteten på `www` svarer **301** — ikke 302 eller 308 — med
`Location` lik samme sti på `kystloggen.no`. Den følger ikke
videresendingen; den leser svaret. Bare `https://` måles.

### Cloudflare-tokenet, med minst mulig rett

Én gang. *Ikke prøvd herfra: stegene følger Cloudflares beskrivelse av
Direct Upload fra CI, ikke et oppsett noen har gjort. Rett dem når du
har gjort det.*

1. dash.cloudflare.com → profilikonet → **My Profile** → **API Tokens**
   → **Create Token** → **Create Custom Token**.
2. Navn: `kystloggen publiser.yml`.
3. **Permissions**: én rad — `Account` · `Cloudflare Pages` · `Edit`.
   Ingenting annet: ingen Zone-rettigheter, ingen DNS, ingen Workers.
4. **Account Resources**: `Include` · kontoen der prosjektet
   `kystloggen` ligger. Ikke «All accounts».
5. **Client IP Address Filtering**: la stå tom. GitHubs maskiner har
   ikke faste adresser.
6. **TTL**: valgfritt. Setter du en sluttdato, blir både `bygg.yml` og
   `Publiser` røde med en autentiseringsfeil den dagen — skriv den i
   kalenderen.
7. **Continue to summary** → **Create Token**. Kopier tokenet; det vises
   bare én gang.
8. Konto-ID-en: dash.cloudflare.com → **Workers & Pages**, eller
   adressen når du står i kontoen (`dash.cloudflare.com/<konto-id>/…`).
   Den er ikke hemmelig, men legges ved siden av tokenet.
9. Datarepoet → Settings → Secrets and variables → Actions → **New
   repository secret**, to ganger:

       CLOUDFLARE_API_TOKEN     tokenet
       CLOUDFLARE_ACCOUNT_ID    konto-ID-en

Mangler én av dem, stopper `last-opp` før wrangler kalles og sier
hvilken. Til de er satt, er `bygg.yml` rød i steget «Legg ut til
forhåndsvisning» — byggemappa er da likevel lagret.

Tokenet kan bare legge ut på Pages. Lekker det, kan noen bytte ut
nettstedet — men ikke røre DNS, domenet eller noe annet i kontoen.
Trekk det tilbake samme sted (My Profile → API Tokens → Roll eller
Delete).

### Lagring

GitHub Free har 500 MB til artifacts, delt av hele kontoen. Byggemappa er
ca. 124 MB komprimert. Fra 08.10.2026 holdes den nede på to måter, begge i
datarepoet:

- **`bygg.yml` lagrer i 7 dager**, ikke 14 — både `nettsted` og
  `kvittering`.
- **`publiser.yml` sletter eldre bygg** i steget «Rydd eldre bygg», etter
  røyktesten og bare når hele publiseringen er grønn
  (`.github/rydd_bygg.py`). Det publiserte bygget og alle NYERE står —
  de er ikke lagt ut ennå. «Eldre» er artifactens tidspunkt, ikke run_id.
  En feil der er en advarsel, ikke rødt: siden er allerede ute.

`bygg.yml` skriver størrelsen og summen av alt som ligger i
oppsummeringen, og varsler over 80 %. `publiser.yml` skriver hva den
ryddet og hva som står igjen. For hånd: Actions → Management → Artifacts.

MÅLT 07.10.2026, samme datarepo (e75827c), zip -6 som i `bygg.yml`:

| | filer | på disk | zip -6 |
|---|---|---|---|
| før nedlastingene | 9 057 | 337,7 MB | 67,4 MB |
| med .xlsx og .zip | 12 635 | 408,0 MB | 124,4 MB |

Regnearkene og datapakkene er allerede komprimert (54,4 + 14,1 MB på
disk) og krymper ikke i artifacten. Det som ligger ute 08.10.2026 er ett
bygg fra før nedlastingene: `nettsted` 66 974 390 byte ifølge API-et —
samme mål som zip -6 lokalt, innenfor 0,6 %.

**Samlet lagring etter to bygg**, REGNET av tallene over — ikke avlest,
fordi `bygg.yml` legger ut forhåndsvisning med wrangler og ikke kjøres
for en måling:

| | før 08.10 (14 dager, ingen rydding) | etter |
|---|---|---|
| to bygg i samme uke, ingen publisering | 249 MB + det fra før | 249 MB, til det eldste er 7 dager |
| to ukentlige bygg, den nyeste publisert | 249–373 MB (to–tre ute) | 124 MB |
| verste: fire bygg innen 14 dager | 498 MB | to innen 7 dager: 249 MB |

Byggene i Actions er ikke tilbakerullingen: den går via Cloudflare
(se «Tilbakerulling»). `retention-days` står på 7.

### Filtaket hos Cloudflare Pages

20 000 filer per utrulling på gratisplanen. Porten varsler fra 15 000
(`FILTAK` i `publiseringsvakt.py`). 12 635 filer er 63 % av taket og 84 %
av varslingsgrensa. Veksten er rundt 30 filer i uka (en endringsuke er 17
filer pluss ett søkeutdrag per side, 13), pluss 6 per ny lokalitet — om
lag halvannet år til 15 000, med mindre noe nytt per lokalitet kommer til.

### `publiser.py` lokalt er fortsatt reserven

Alt over kan gjøres for hånd som før — `python publiser.py
--produksjon` fra maskinen, med `npx wrangler@4.139.0 login`. Bruk den
når Actions er nede, når bygget er utløpt (7 dager), når tokenet er
trukket, eller når du vil se steg 4 i terminalen før du svarer.

De to veiene skriver i samme logg. Logglinja fra `bygg.yml` flytter
datarepoets `main`; `publiser.py` tar det inn selv med `git pull
--ff-only` i steg 1.

## Når innsamlingen NEKTER å kjøre

Fra 23.09.2026 stopper `run.py` før den henter noe, hvis kjøringen ikke
kan gjøres rede for. Se `core/kodeproveniens.py` og
`docs/beslutninger/2026-09-23-kodeproveniens-per-snapshot.md`.

### Hva du ser

```
::error::Innsamlingen startet ikke: HEAD abc123def456 finnes ikke på
origin/main. Push først.
  grunnlag: fjernlageret: origin/main = 9f8e7d6c5b4a
```

`run.py` returnerer 1. **Steget i GitHub Actions feiler, workflowen
feiler, og GitHub sender e-post til den som eier repoet** — samme vei
som en hvilken som helst annen feilet planlagt kjøring.

> **Sjekk én gang at ingenting svelger exit-koden.** Har steget
> `continue-on-error: true`, eller ender kommandoen på `|| true`, blir
> en nektet kjøring usynlig. Den skal ikke det.

### Hva du gjør

1. **Push det som mangler.** Det vanligste tilfellet er at en commit
   ligger lokalt.
2. **Kjør samle.yml på nytt** — Actions → samle → Run workflow, uten
   `--tving`.

### En ny kjøring senere i uka er UKAS øyeblikksbilde

Dette er verdt å si rett ut, fordi det avgjør om en nektet mandag er en
tapt uke:

**Den er det ikke.** En nektet kjøring henter ingenting, så:

- `sist_ok` står uendret, og frekvensvakten regner kilden som forfalt
  fortsatt. Den måler når vi sist LYKTES, ikke når vi sist prøvde —
  se F8.
- `finnes_allerede()` finner ingen fil for dagen, så ingenting hoppes
  over.

En kjøring tirsdag samler derfor inn som normalt, **uten flagg**.
Snapshotet får tirsdagens dato, og det er riktig: `observed_at` for en
`henting`-partisjonert kilde ER innsamlingsdatoen. For lusetall og de
andre `verden`-partisjonerte kildene får fila uka den gjelder for, som
alltid.

Fristen er søndag. Kjører du ikke innen da, er uka tapt for godt —
CLAUDE.md regel 5.

### De tre vilkårene, og hva som kan velte dem

| vilkår | git-kommando | kan den svikte i CI? |
|---|---|---|
| git svarer | `git rev-parse HEAD` | ja, ved «dubious ownership» — avvæpnet med `-c safe.directory` på hvert kall |
| treet er rent | `git status --porcelain` | nei, `actions/checkout` gir et rent tre |
| HEAD er på origin/main | `git ls-remote origin refs/heads/main`, ellers `refs/remotes/origin/main` | nei, begge veier er målt |

**Det finnes ikke noe flagg for å hoppe over dette.** `--torrkjor` er
unntatt, og bare den: den skriver ingen fil.

## Når volumvarselet fyrer

Kjøringen er grønn, men commiten er merket `DELVIS:` og loggen har en
linje som denne — **formen er hentet fra `core/health.py`, tallene er
konstruerte, og vakten har aldri fyrt i praksis:**

    enhetsregisteret (volum 62% av referanse 27074: 16786 observasjoner, uke 1)

**Hva det betyr:** kilden svarte uten feil, men leverte 62 % av det
volumet som sist ble godkjent som friskt. Ingen exception, ingen nedetid
— nettopp derfor finnes vakten. Det typiske er at etaten har endret et
feltnavn, `parse()` finner det ikke lenger, og resten av kjeden går
grønt videre med et hull i dataene. "uke 1" er hvor mange uker på rad
nivået har vært lavt; tallet vokser til noen gjør noe.

**Ødelagt kilde eller krympet register?** Rå-arkivet svarer. Råsvaret
fra hver henting ligger i `data/arkiv/<kilde>/<dato>.json.gz`, så
sammenlign denne uka mot forrige:

    cd ../havbruk-radar-data
    zcat data/arkiv/enhetsregisteret/2026-12-14.json.gz | head -c 2000
    zcat data/arkiv/enhetsregisteret/2026-12-07.json.gz | head -c 2000

Er råsvaret omtrent like stort begge uker, men snapshotet skrumpet, er
det VÅR parse som er ødelagt — feltnavn eller struktur er endret. Er
råsvaret selv blitt mindre, har registeret faktisk krympet.

For `enhetsregisteret` er kroppen i arkivet ikke hele svaret. Personformene
og kontaktfeltene (adresselinjer, telefon, mobil, e-post, hjemmeside) er
tatt ut i `fetch()` før arkivering — regel 3 — og hver side bærer
`mottatt_sha256` av det Brreg faktisk sendte. Sammenlign derfor ANTALL
enheter, ikke byte: kroppen fra 09.11.2026 er mindre enn den fra 02.11 uten
at registeret har krympet, fordi den er den første uten kontaktfeltene.
Antallet som ble tatt ut, står i `meta` sist i kroppen:

    zcat data/arkiv/enhetsregisteret/2026-12-14.json.gz | python3 -c \
      'import json,sys; d=json.load(sys.stdin); print(len({e["organisasjonsnummer"] for p in d if "svar" in p for e in p["svar"]["_embedded"]["enheter"]}), d[-1]["meta"])'

**Når kvittering er riktig:** bare i det andre tilfellet — nivået er
reelt og skal bli den nye normalen. Da:

    HAVBRUK_DATA_DIR=../havbruk-radar-data/data python run.py --godta-volum enhetsregisteret

**Når det er å skjule en feil:** hvis råsvaret er uendret. Da er
kvittering å gjøre datatapet permanent og usynlig — vakten slutter å
mase, og hullet fortsetter uke etter uke. Fiks kilden i stedet.
Kvittering er ikke en måte å få innboksen stille på; den er en påstand
om at det lave tallet er sant.

**Etterpå:** `--godta-volum` skriver `data/health.json` i datarepoet.
Commit den — uten commit er kvitteringen borte neste gang Actions
sjekker ut repoet på nytt, og alarmen fyrer igjen mandag.

    git commit -am "Godtar volum <N> for <kilde>: <hva som faktisk skjedde>"

Skriv HVORFOR nivået ble godtatt, ikke bare at det ble det. Om fire
måneder er den commit-meldingen eneste sted som skiller "registeret
krympet" fra "vi ga opp en tirsdag".

**Det finnes ingen ekte kvittering å vise til.** Volumvakten har aldri
fyrt for noen kilde — null `--godta-volum` i hele commit-historikken per
14.09.2026 — så både tallene og begrunnelsen i eksempelet over måtte
vært oppdiktet. De er derfor tatt ut.

Fram til 14.09.2026 sto her et eksempel som så målt ut og ikke var det:

> «Godtar volum 16786 for enhetsregisteret: NACE 10.209 flyttet til eget
> register»

Ingenting av det hadde hendt. `27074` er et ekte tall — 17.08-snapshotet
— men **16786 har aldri forekommet i noe snapshot**, og 10.209 ble
aldri «flyttet til eget register». Koden er utgått i gjeldende SN2007;
innholdet ligger nå i 10.202 og 10.203. Den sto i `config.yml` i to
dager, ga **null treff hele tiden**, og ble fjernet 17.08.2026.

Legg merke til hva det gjør med eksempelet: fordi 10.209 bidro med null
rader, kunne fjerningen av den **ikke** gi noe volumfall i det hele tatt
— langt mindre et fall til 62 %. Eksempelet illustrerte ikke bare en
hendelse som ikke skjedde, men en hendelse som ikke KUNNE skje.

En ekte hendelse ligger i `sources/enhetsregisteret._varsle_tomme_sok()`:
en utgått kode svarer `200 OK` med tom liste, ikke med en feil, og
volumvakten måler totalen per kilde og ser ikke enkeltsøk. Det er den
vakten som fanget 10.209 — ikke volumvakten.

### Det nærmeste en ekte sak, og hvorfor den ikke fyrte

Enhetsregisteret falt 51 622 → 51 524 mellom 24.08 og 14.09.2026. Fallet
er ekte, målt og forklart: fem aksjeselskaper fikk `slettedato` hos Brreg
og falt ut av søket, to konkursbo kom inn. Se
`docs/KILDE-ENHETSREGISTERET.md` punkt 5.2.

**Vakten sa likevel ingenting, og det var riktig.** 0,19 % er langt over
terskelen. Saken er derfor et eksempel på et ekte fall som IKKE skal
kvitteres ut — nivået er friskt, referansen følger med opp av seg selv,
og det er ingenting å godta.

Den dagen vakten faktisk fyrer, erstatt avsnittet over med den saken.
Et kjørt eksempel er verdt mer enn et konstruert, og et konstruert som
ser kjørt ut er verre enn ingen.

## Når innholdsvarselet fyrer

Ser slik ut — som ::warning:: i Annotations, ikke som rød jobb:

    KREVER TILSYN: lusetall.har_rensefisk (tomt 172 kjøringer på rad,
    grense 13; 1777 rader leveres fortsatt, alle «False»)

Merk siste ledd: **radene kommer.** Dette er ikke en kilde som er nede
og ikke et felt som er borte — feltet leveres komplett og har sluttet å
si noe. `har_rensefisk` sto slik i 171 uker uten at noe fyrte, fordi den
gamle vakten telte rader.

Rekkefølgen når det skjer:

1. Slå opp feltet hos kilden. Sluttet den å publisere det, eller sluttet
   verden å ha det? Det er et spørsmål til kilden, ikke til koden.
2. Er svaret «kilden sluttet å levere det»: det er datatap, og det kan
   ikke hentes inn igjen. Noter det i beslutningsloggen.
3. Er svaret «verdien er legitimt konstant nå»: kvitter ut med

       HAVBRUK_DATA_DIR=../havbruk-radar-data/data python run.py --godta-felt lusetall

   Det nullstiller strekket. Det rører IKKE gulvet — gulvet flyttes bare
   ved å bygge normalen på nytt.

**Normalen må være bygget for at vakten skal virke i det hele tatt:**

    HAVBRUK_DATA_DIR=../havbruk-radar-data/data python run.py --bygg-feltnormal

Den leser hele historikken, regner ut hva hvert felt normalt inneholder,
og skriver `data/feltnormal/<dato>.json`. Fila skrives aldri om — en ny
bygging gir en ny fil, og nyeste gjelder. Commit den: den er grunnlaget
alarmene måles mot.

Kjør den på nytt når en kilde har fått nok historikk til at normalen blir
meningsfull. Akvakultur og enhetsregisteret hadde 8–9 snapshots i august
2026, alle fra samme uke — for lite til å påstå at et konstant felt er
dødt.

## Månedlig: revisjonskjøringen

```bash
python backfill.py --kilde biomasse --revisjon
```

**Kjører av seg selv den 22. i måneden**, `revisjon.yml` i datarepoet —
to dager etter at Fiskeridirektoratet publiserer fila på nytt den 20.
Fram til 06.10.2026 sto det her at den «hører i cron», men ingen workflow
kjørte den.

Gikk den rød, står grunnen i loggen: hentingen feilet, en måned mangler
i fila, eller `Grunnlagssprik`. Kjør den på nytt med «Run workflow» i
Actions, eller lokalt med linja over mot datarepoet. Kjøringen er
rekonstruktiv: en måned som går tapt, kan tas igjen senere, fordi hver
publisering er arkivert av den ukentlige innsamlingen.

MÅLT 06.10.2026, lokalt mot en klone av datarepoet: 105 måneder, 0
revidert. Stemmer med en tekstdiff av kroppene: september-utgaven endret
bare juni og juli 2026 mot august-utgaven, og juni var ikke skrevet før
september-utgaven kom.

## Månedlig: vilkårsarkiveringen

```bash
python arkiver_vilkar.py --torrkjor      # se hva den ville hentet
python arkiver_vilkar.py                 # arkiver
```

Kjører av seg selv den 2. i måneden (`vilkar.yml` i datarepoet). Henter
vilkårssidene til BarentsWatch, Fiskeridirektoratet, Brreg, Mattilsynet,
NMDC og bransjemediene og lagrer kroppen i `data/arkiv/vilkar-<part>/` når den er ny. Rød hvis én
side ikke kan hentes. Da har adressen trolig flyttet, slik Brregs gjorde
før 06.10.2026: finn den nye på utgiverens egen side, ikke gjett, og
rett `SIDER` i skriptet og lenka i `docs/LISENSKJEDE.md`.

Endret `tekst_sha256` i loggfila betyr at teksten på sida er en annen.
Les den, og oppdater LISENSKJEDE hvis vilkårene har endret seg.

Lovdatas brukeravtale hentes ikke lenger (fra 04.11.2026). Den sjekkes i
den månedlige regelverkssjekken under, og legges inn for hånd som
forskriftene.

## Lovdata: ingen automatiske hentinger (fra 04.11.2026)

lovdata.no og api.lovdata.no stenger hele nettstedet for `User-agent: *`
i robots.txt (MALING-NYE-KILDER F10.3), og Heine bestemte 03.11.2026 at
ingenting hentes automatisk derfra. Det som hentet før, og hva det gjør nå:

| hva | hentet | nå |
|---|---|---|
| `sources/trafikklysvedtak.py` (`run.py`, `samle.yml`) | ukentlig forsøk, men bare når nyeste runde manglet; siste henting 15.09.2026 | `hent_rapport()` kaster `LovdataStoppet`. Kilden står aktiv og hoppes over i steg 2b hver uke, så tilsynet ser `sist_hoppet_over` og venter ikke på den |
| `arkiver_vilkar.py`, part `lovdata` (`vilkar.yml`) | månedlig, den 2.; siste kropp 02.11.2026 | tatt ut av `SIDER`; `vilkar-lovdata/` står |
| `arkiver_lovdata.py` | for hånd, fire dokumenter; siste kjøring 09.10.2026 | henter ikke; arkiverer en fil lagret i nettleseren (under) |
| `backfill.py --rapporter --kilde trafikklysvedtak` | for hånd | kaster `LovdataStoppet`; `--reparse` leser arkivet som før |

Arkivet står urørt: `trafikklysvedtak/`, `lovdata-*/`, `vilkar-lovdata/`
og `maling-lovdata/`.

### Den månedlige regelverkssjekken

Første virkedag i måneden, sammen med den månedlige sjekken lenger ned.
Åpne i nettleseren, som en leser:

- Lovtidend avdeling I for siste måned: er det en ny forskrift om
  kapasitetsjustering (trafikklyset), eller en endring i
  produksjonsområdeforskriften (FOR-2017-01-16-61) eller
  lakselusforskriften (FOR-2012-12-05-1140)?
- «Sist endret» i dokumenthodet på de to forskriftene og på åndsverkloven:
  er nummeret et annet enn i siste logg i `data/arkiv/lovdata/`?
- Lovdatas brukeravtale (`lovdata.no/info/brukeravtale`): er teksten om
  NLOD og de åpne datasettene endret?

Nei på alle tre: ingenting å gjøre. Ja: legg inn den nye utgaven for
hånd, under.

### En ny utgave av en forskrift, for hånd

1. Åpne dokumentet på lovdata.no og lagre det som «Bare HTML» (ikke
   «Fullstendig»: den skriver om lenkene). Noter klokkeslettet.
2. Dokumentet må stå i `DOKUMENTER` i `arkiver_lovdata.py`. Er det nytt,
   legg det til i en egen commit og push først — skriptet krever kode
   på origin/main.
3. Arkiver kroppen:

   ```bash
   python arkiver_lovdata.py --torrkjor --hentet 2026-12-01T09:15:00+01:00 \
       --fil produksjonsomradeforskriften=~/Downloads/forskrift.html
   python arkiver_lovdata.py --hentet 2026-12-01T09:15:00+01:00 \
       --fil produksjonsomradeforskriften=~/Downloads/forskrift.html
   ```

   `--hentet` er når DU lagret fila, med sone. Det blir `fetched_at`, og
   skriptet tar det aldri fra klokka. `published_at` står tom, og
   Lovdatas egne felt («Sist endret», «Ikrafttredelse») står i loggen som
   Lovdatas. Kroppen havner i `data/arkiv/lovdata-<dokument>/`, loggen i
   `data/arkiv/lovdata/`, merket `hentet_for_hand`.
4. Commit og push kroppen og loggen i datarepoet.

En ny kapasitetsjusteringsforskrift (runde 2028) trenger i tillegg kode:
et uttrekk i `FORSKRIFTER` i `sources/trafikklysvedtak.py`, og en vei for
kilden til å lese den arkiverte kroppen i stedet for å hente. Den veien
er ikke bygget. Kilden står på runde 2026 til den er det.

## Auksjonsarkivering — kjører av seg selv, men bare i sesongen

```bash
python arkiver_auksjon.py --torrkjor      # se hva den ville hentet
python arkiver_auksjon.py                 # arkiver
```

**Datoen for auksjonen i tildelingsrunde 2026 er ikke kjent.**
Pressemeldingen 10.09.2026 (`regjeringen-pressemeldinger/2026-09-10`,
sha256 `7237cbaf…`) sier bare «Auksjonen holdes i løpet av høsten».
Datoen 27.09.2026 som sto her til 12.10.2026, kom fra en side på
regjeringen.no om 2022-runden, publisert 27.07.2022 og merket utdatert.

Resultatet kan hentes i ettertid. Fiskeridirektoratets sider for de seks
rundene 2018–2024 lå fortsatt ute 06.10.2026 og ble arkivert den dagen
(`data/arkiv/auksjon/2026-10-06.*`, sha256 i loggfila). Det som kan gå
tapt, er en versjon av en side som endres, og en pressemelding som bare
finnes i Wayback. Teksten her sa til 12.10.2026 at prisene publiseres én
gang og ikke kan hentes i ettertid; det var feil.

`auksjon.yml` i datarepoet fyrer **125 ganger over 103 døgn**: tre ganger
i døgnet 20.–30.09 (06, 14 og 20 UTC) og daglig 06:17 UTC fra 01.10 til
31.12. Det er ikke overdrevet — GitHubs cron er best effort, og
`arkiver_ny()` skriver bare når innholdet er nytt, så en kjøring som ikke
finner noe koster ingenting. Kommentarene og commit-meldingen i
`auksjon.yml` sa 27.09.2026 og «kan ikke hentes i ettertid» til
13.10.2026; den rettede fila gjelder fra den er lastet opp i datarepoet.

**Én commit per dag er normaltilstanden**: loggfila for datoen skrives
første kjøring, også når ingen kropp er ny («0 ny(e) kropp(er)»). Det er
den commiten tilsynet måler (`.github/jobber.yml`). En ny kropp står i
emnelinjen som et tall over null.

Mistet en dag? Kjør `workflow_dispatch` med `fra` satt bakover —
Wayback holder kroppen selv om Fiskeridirektoratet bytter den ut.

Kroppene er RÅ og ikke parset. Uttrekket av priser per produksjonsområde
er en egen jobb uten frist. Hentingen haster mer, fordi en side kan
endres, men den har ikke en dag den må skje på.

Hva den gjør: leser biomassefila og sjekker om kilden har OMBESTEMT SEG
om måneder vi allerede har skrevet. Der noe er endret, skrives
`<dato>.2.parquet` ved siden av den gamle — som blir stående urørt — og
changelog-fila får det samme løpenummeret. Der ingenting er endret,
skrives ingenting.

Uten datoer tar den alt vi har. Den er trygg å kjøre om igjen: samme fil
gir «0 måneder REVIDERT, N uendret», og en kropp som allerede er arkivert
arkiveres ikke på nytt.

Hvorfor det er verdt to minutter i måneden: biomassefila **reviderer
fortiden**. 490 av 3973 rader endret seg mellom august 2024 og august
2026, over hele serien tilbake til 2017 — lokaliteter som
omklassifiseres mellom produksjonsområder i ettertid. Hos
Fiskeridirektoratet forsvinner forrige versjon den 20. hver måned.
Kjøres ikke denne, forsvinner den for oss også.

### Når den ender rødt

**`GRUNNLAGSSPRIK`** betyr at `source_version` eller `utvalg` er ulikt
mellom de to versjonene. Da kan en forskjell like gjerne være vår egen
parser som kildens revisjon, og kjøringen nekter å påstå det siste.
Har du nettopp bumpet `source_version` med vilje, er dette forventet:
revisjonssporet starter på nytt fra neste skriving, og begge snapshots
står. Er den derimot uventet, har noen endret parseren uten å si fra.

**«N måned(er) MANGLET i fila»** betyr at en måned vi har skrevet ikke
lenger finnes i publiseringen. Det har ikke skjedd, og skulle det skje,
er det verdt å undersøke før noe annet.

## Havbruksfondet: fasitdagen

`havbruksfond.yml` i datarepoet arkiverer Fiskeridirektoratets side,
hvert vedlegg den lenker, og pressemeldingene om fondet, tre ganger i
døgnet (06:41, 14:41 og 20:41 UTC) ut desember. Når fordelingen for 2026
er arkivert, er dette hele fasiten:

```bash
cd ~/havbruk-radar-data && git pull
cd ~/havbruk-radar && .venv/bin/python fasit_havbruksfond.py
```

Kommandoen prøver de to forseglingene (sha256, .ots-summen, fila i hver
commit, stempelet mot Bitcoin-blokkene), leser tabellen fra arkivkroppen
og viser stien og sha256, avgjør pakke 1 og pakke 2, deler avvikene i
tre grupper og skriver utfallet i `data/havbruksfond/fasit-2026.md` og
`.json`. Les `.md`-fila. Kvitter deretter, og push datarepoet:

```bash
.venv/bin/python fasit_havbruksfond.py --kvitter
cd ~/havbruk-radar-data && git add data/havbruksfond && git commit -m "Havbruksfondet 2026: fasiten" && git push
```

Kvitteringen (`lest-fasit-2026.json`) gjelder den ene fila, med summen
av den. Neste bygg viser Fiskeridirektoratets beløp på kommunesidene,
med kilde og datoen vi hentet tabellen. Det samme bygget viser utfallet
per påstand på `/fasiten/havbruksfondet-2026/`: «Traff», «Bom» eller
«Venter på regnearket» der det sto «Venter på fordelingen», lest av
`pakke1.utfall` og `pakke2[n].utfall` i den kvitterte fila. Er
regnearket arkivert, men fasiten ikke kvittert, står det «Ikke avgjort
ennå». Skrives fasiten på nytt med et annet innhold
(`fasit-2026.2.json`), vises ingenting før den nye er kvittert.

| exit | betyr |
|---|---|
| 0 | fasiten er skrevet, eller fordelingen er ikke arkivert ennå |
| 2 | et segl holder ikke. Ingenting er skrevet; se meldingen |
| 3 | noe er kommet som ikke kan leses: et nytt vedlegg uten den kjente tittelen, eller en tabell i ny form. Les kroppen for hånd |

`ots verify` trenger en Bitcoin-node. Uten en står svaret i fila, og
blokkene og merklerøttene fra `ots --no-bitcoin verify` er holdt mot
blockstream.info og mempool.space (se «Tidsstempler» under).

Tørrkjøringen mot 2025-kroppene skriver aldri i datarepoet:

```bash
.venv/bin/python fasit_havbruksfond.py --torrkjor 2025 --ut ~/kystloggen-utkast/L/torrkjoring --sider
```

## Ukentlig: maskinanslagene (fra økt 8)

Hver uke forsegles ett anslag per produksjonsområde for K2
(brakklegginger de neste fire ukene, hovedtype) og K6 (voksne hunnlus om
fire uker, PRØVETYPE). Hva som er registrert, og hvorfor bare de to,
står i `predictions/maskin/FORHANDSREGISTRERING.md`. Modellen er R6s
skript, uendret: `analyse/anslag/anslag_backtest.py`.

**To steder, og en uke ligger på ett** (fra økt 14a, 17.11.2026). Stien
er `predictions/maskin/` i begge repoene, og tillegget
`FORHANDSREGISTRERING-TILLEGG-1.md` sier det samme:

    havbruk-radar        uke 46 og 47, forseglet for hånd, med
                         forseglinger.tsv for dem, og registreringen
                         med tillegget. Røres ikke.
    havbruk-radar-data   fra uke 48: ukefila, .ots, .komplett.ots og
                         forseglinger.tsv. Og fasiten.json og
                         treffliste.md, som dekker ukene begge steder.

Fasiten og trefflista skrives ett sted, i datarepoet. Hver rad oppgir
`repo` og `fil`. Den som skal lese dem, nettstedet også, leser dem der
(`skaar_anslag.FASIT` og `skaar_anslag.TREFFLISTE`).

**Jobben er `anslag.yml` i datarepoet** («Maskinanslag»). Den starter
etter hver innsamling, altså mandag rundt kl. 13:30 UTC og etter
tirsdagens gjenkjøring rundt midnatt, og tirsdag-cron kl. 04:23 UTC er
reserve. Den kjører de to kommandoene under og committer
`predictions/maskin/` i datarepoet med repoets eget token. Den har ingen
nøkkel til kodrepoet og skriver ikke dit: main der er koden alle jobbene
kjører.

```bash
python anslag.py --forsegl
python skaar_anslag.py --oppgrader
```

`anslag.py` skriver `predictions/maskin/<år>-<uke>.yml` i datarepoet,
stempler den med `ots stamp` og fører tidspunktet i `forseglinger.tsv`
ved siden av. Den krever at kodrepoet den kjører fra, er rent og ligger
på origin/main. `skaar_anslag.py` skriver `fasiten.json` og
`treffliste.md`, og oppgraderer ventende stempler i datarepoet til
`.komplett.ots` (en kopi; originalen endres ikke). Begge filene er en
ren funksjon av ukefilene og snapshotene, så en kjøring uten noe nytt
endrer dem ikke.

En tørrkjøring regner ut alt og skriver det i loggen, uten å stemple og
uten å committe. Loggen sier også hvor en ekte kjøring ville skrevet
ukefila, og om kravet om pushet kode holder der jobben kjører:

```bash
gh workflow run anslag.yml -R heinenordboe-cloud/havbruk-radar-data -f torrkjor=true
```

| exit fra `anslag.py` | betyr |
|---|---|
| 0 | ukefila er skrevet og stemplet, eller den fantes og er stemplet nå eller før |
| 1 | `ots stamp` feilet. Ukefila står uten `.ots`, og jobben er rød; neste kjøring samme uke stempler den |
| 2 | nekter: uka er ikke denne uka, fristen søndag er ute, uke T−4 mangler i lusetall eller sjøtemperatur, koden er ikke ren og pushet, ukefila ligger i feil repo, `HAVBRUK_DATA_DIR` peker ikke på datarepoet, eller summen i en `.ots` er ikke fila |

`skaar_anslag.py` gir exit 2 uten å skrive når en uke finnes begge
steder eller i feil repo, når en av kodrepoets to uker mangler, og når
en uke som står i fasiten fra før, ikke lenger har en ukefil.

En ukefil lages aldri på nytt. Mangler den stempel, stemples den. En uke
som ikke er stemplet før søndag kl. 24:00 UTC, er tapt og står i
`fasiten.json` under `ikke_tellende`.

**Fristen.** Tilsynet er rødt fra onsdag når ukas fil mangler stempel
(`maales: ukefil` i datarepoets `jobber.yml`: 1 døgn etter mandag). Da
har kjøringen etter mandagens innsamling, tirsdagens reserve og
kjøringen etter gjenkjøringen vært innom. Målt 17.11.2026 har tilsynet
startet onsdager kl. 10:43–13:23 UTC (`docs/MALING-UKEJOBB.md`, F0c.3).

**Reserven, når tilsynet er rødt onsdag.** Se først hvorfor jobben er
rød (`gh run list --workflow anslag.yml -R heinenordboe-cloud/havbruk-radar-data -L 3`).
Så tre linjer fra Mac-en, før søndag kl. 24:00 UTC:

```bash
cd ~/havbruk-radar && git pull && git -C ../havbruk-radar-data pull
.venv/bin/python anslag.py --forsegl && .venv/bin/python skaar_anslag.py --oppgrader
cd ../havbruk-radar-data && git add predictions/maskin && git commit -m "Maskinanslag forseglet for hånd" && git push
```

Nekter linje to fordi kodrepoet ikke er rent, kjør den fra en fersk
klone i stedet (`git clone https://github.com/heinenordboe-cloud/havbruk-radar`
til en tom mappe, og `~/havbruk-radar/.venv/bin/python` derfra). Nekter
den fordi uke T−4 mangler, er det innsamlingen som må kjøres først;
jobben starter av seg selv etter den.

**Oppgrader aldri et stempel med `ots upgrade` rett på fila.** Klienten
flytter originalen til `.bak` og skriver over navnet, og prøven som
holder stempelet mot `forseglinger.tsv`, blir rød (11.11.2026). Jobben
oppgraderer datarepoets stempler selv. Et stempel i kodrepoet
oppgraderes som en kopi:

```bash
.venv/bin/python stempel.py --oppgrader predictions/maskin/2026-47.yml.ots
```

`tests/test_anslag.py` holder hver linje i `forseglinger.tsv`, begge
steder, mot fila og `.ots`-fila: en stemplet ukefil som er endret, gjør
prøvene røde. Den holder også at kodrepoet har uke 46 og 47 og ingen
andre, og at hver `.komplett.ots` er stemplet for fila og bærer en
blokk. `tests/test_skaar_anslag.py` holder fasiten i datarepoet mot
ukefilene begge steder. `skaar_anslag.py --prov-backtest` regner R6s
tall for K2 og K6 på nytt med modulen og sier om de fortsatt stemmer.

**Feilprøve av en frist** (CLAUDE.md §8, krav 3). Tilsynet kan startes
for hånd som om dagen var en annen, og måle bare én jobb. Kjøringen blir
rød når den jobbens frist ikke holder den dagen, og av ingenting annet:

```bash
gh workflow run tilsyn.yml -R heinenordboe-cloud/havbruk-radar-data -f i_dag=2026-11-25 -f bare=anslag.yml
```

## Daglig: arkivet og tidsstemplene

### Daglig arkiv

```bash
python arkiver_daglig.py --torrkjor     # ny/uendret mot siste lagrede kropp
python arkiver_daglig.py                # skriv
```

`daglig.yml` i datarepoet kjører det hver dag (cron 05:23 UTC, i praksis
4–8 timer senere). For **eierskap**, **biomasselag** og **akvakultur**
skrives kroppen til `data/arkiv/<kilde>/<dato>.daglig.json.gz`
(løpenummer innenfor daglig: `<dato>.daglig.2.json.gz`) bare når den
avviker fra siste lagrede kropp — daglig eller ukentlig. Ellers skrives
bare `<dato>.daglig.logg.json` med sha256, hentetid og «uendret». Loggen
sier `kjoring: daglig` og om kroppen den ble sammenlignet med var daglig
eller ukentlig. Ingen snapshot, ingen changelog, health.json urørt.

**Navnene er disjunkte fra innsamlingens.** samle.yml og daglig.yml skriver
samme mapper fra hver sin checkout; innsamlingen skriver aldri et navn
med `.daglig.`, og holder dem utenfor sin `git add`. Fram til 13.10.2026
kunne begge valgt `<dato>.json.gz` samme dag, og rebasen stoppet da på
konflikt. «Siste lagrede kropp» er `core.raw.orden()`: dato, så
innsamlingens før den daglige samme dato, så løpenummer.

Jobben venter fortsatt til innsamlingen ikke kjører eller står i kø, så
innsamlingens kropp er den siste når det sammenlignes. Har den ventet 90
minutter, stopper den rødt uten å hente, og prøver igjen neste dag.

**Akvakultur sammenlignes på kanonisk form.** API-et gir `speciesTypes` i
skiftende rekkefølge, så kroppen blir aldri byte-lik. Sammenligningen
sorterer den lista (`UORDNET` i skriptet) og ingen andre; det som lagres,
er den rå kroppen. Loggen fører `sha256` og `sha256_kanonisk`. Hvilke
lister, og målingen bak, står i docstringen til `arkiver_daglig.py`.

Tilsynet varsler når ingen daglig logg er committet på 2 døgn.

### Tidsstempler

`stempel.yml` i datarepoet kjører `stempel.py` etter hver fangstjobb
(workflow_run), med søndag-cron som reserve:

```bash
python stempel.py --torrkjor      # hvor mange filer som ikke er stemplet
python stempel.py                 # manifest, stempel, oppgrader ventende
```

Den skriver `data/stempler/<dato>.manifest.txt` med sha256 for hver fil i
`data/arkiv/`, `data/raw/` og `predictions/` som ikke står i et tidligere
manifest, og HEAD i begge repoene. `ots stamp` gir `<manifest>.ots`, som
venter på kalendrene. En senere kjøring oppgraderer en kopi og skriver
`<manifest>.komplett.ots` når den er forankret i en blokk; originalen
endres aldri. Venter et stempel mer enn 2 døgn, gir kjøringen en
`::warning::`.

**Verifisere et stempel**, fra mappa begge repoene ligger i (`~`):

```bash
M=havbruk-radar-data/data/stempler/2026-10-18.manifest.txt   # eksempel

# 1. Filene er de manifestet sier. Uten dette verktøyet:
grep -v '^#' "$M" | grep . | shasum -a 256 -c --quiet && echo filene OK

# 2. Manifestet er det stempelet gjelder, og stempelet peker på en blokk:
pip install opentimestamps-client==0.7.2
ots --no-bitcoin verify -f "$M" "$M.komplett.ots"
#   «To verify manually, check that Bitcoin block N has merkleroot X»

# 3. Blokka har den merkleroten. Hvilken som helst blokkutforsker:
curl -s https://mempool.space/api/block/$(curl -s https://mempool.space/api/block-height/N) \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["merkle_root"])'
```

Med en egen Bitcoin-node svarer `ots verify -f "$M" "$M.komplett.ots"`
(uten `--no-bitcoin`) på 2 og 3 i ett. Kjeden er prøvd 13.10.2026 på
`predictions/havbruksfond-2026.md.ots`: blokk 971138, merkleroot
`b7d19ad3…54a2`, samme svar fra `ots` og mempool.space.

Finnes bare `<manifest>.ots` (ikke `.komplett.ots`), er stempelet et løfte
fra kalendrene, ikke et bevis i kjeden. `ots info "$M.ots"` viser hvilke
kalendre som har det.

Feiler `ots stamp` (kalendrene svarer ikke), blir jobben rød, manifestet
committes likevel, og neste kjøring stempler det.

## AIS: en ny `utlevering.py` på kystvakt-1

`ais-manifest.yml` henter `data/ais/status.json` og dagsmanifestene ved å
logge inn som `utlevering` med nøkkelen i secreten
`AIS_UTLEVERING_NOKKEL`. Hva klienten ber om, ignoreres:
`/var/lib/utlevering/.ssh/authorized_keys` har
`restrict,command="/usr/bin/python3 /opt/kystvakt/utlevering.py"`. Det er
derfor fila under `/opt/kystvakt/` som må byttes når
`kystvakt/utlevering.py` endres i kodrepoet — og bare den. Nøkkelen,
`authorized_keys` og sshd røres ikke.

Fila eies av `root:root` med 644. Første gang gjort 03.11.2026 (gammel
sha256 `e6116000…`, ny `ddc02405…`, med `per_time` til tilsynets
MMSI-grense). Fra kodrepoet, med `<dato>` som dagens dato:

```bash
sha256sum kystvakt/utlevering.py
ssh kystvakt 'sudo -n stat -c "%U:%G %a" /opt/kystvakt/utlevering.py; sudo -n sha256sum /opt/kystvakt/utlevering.py'
ssh kystvakt 'sudo -n cp -p /opt/kystvakt/utlevering.py /opt/kystvakt/utlevering.py.<dato> && cat > /tmp/utlevering.py.ny && sha256sum /tmp/utlevering.py.ny' < kystvakt/utlevering.py
ssh kystvakt 'sudo -n install -o root -g root -m 644 /tmp/utlevering.py.ny /opt/kystvakt/utlevering.py && rm /tmp/utlevering.py.ny && sudo -n sha256sum /opt/kystvakt/utlevering.py'
```

Den første linja og den siste skal gi samme sha256. Prøv den tvungne
kommandoen som brukeren `utlevering`, og kjør svaret gjennom
`ais_manifest.py` i en tom datamappe — ikke i datarepoet:

```bash
ssh kystvakt 'sudo -n -u utlevering /usr/bin/python3 /opt/kystvakt/utlevering.py' > /tmp/utlevering.json
mkdir -p /tmp/aisprove/data && HAVBRUK_DATA_DIR=/tmp/aisprove/data .venv/bin/python ais_manifest.py < /tmp/utlevering.json
```

`ais_manifest.py` skal ende med exit 0 og ikke legge noe i
`/tmp/aisprove/data/arkiv/ais-manifest/karantene/`. Den virkelige prøven
er neste kjøring av «AIS-manifest», som går med nøkkelen; start den med
`gh workflow run ais-manifest.yml --repo heinenordboe-cloud/havbruk-radar-data`.
Feiler noe, legges den gamle tilbake:

```bash
ssh kystvakt 'sudo -n install -o root -g root -m 644 /opt/kystvakt/utlevering.py.<dato> /opt/kystvakt/utlevering.py'
```

### Tjenestelista og gjenopprettingsprøven (04.11.2026)

Fra 04.11.2026 leverer `utlevering.py` også `tjenester` (hver enhet
lyttere.sh slår på, og tjenesten hver timer starter, med `ActiveState`
og `Result`), `python` og `gjenoppretting`. Tilsynet er rødt når en
enhet ikke er `active`, når et resultat ikke er `success`, når Python
på serveren ikke er den samme som i kodrepoet, og når siste
gjenopprettingsprøve feilet eller er eldre enn 35 døgn.

Prøven er `gjenopprett.py`, startet av `ais-gjenopprett.timer` den 5.
hver måned som `ais`: én tilfeldig fil som kopijobben har fått bekreftet,
hentes tilbake fra boksen med rsync, og sha256 regnes på kystvakt-1 og
holdes mot dagsmappens SHA256SUMS. `ais_manifest.py` holder den i
tillegg mot manifestet i datarepoet (`mot_arkivet`). Resultatet ligger i
`/srv/ais/kopi/GJENOPPRETTING.json`.

Installert 04.11.2026 som utleveringen over, én fil om gangen, fra
kodrepoet:

```bash
ssh kystvakt 'sudo -n cp -p /opt/kystvakt/utlevering.py /opt/kystvakt/utlevering.py.2026-11-04'
for f in utlevering.py gjenopprett.py; do
  ssh kystvakt "cat > /tmp/${f}.ny" < "kystvakt/${f}"
  ssh kystvakt "sudo -n install -o root -g root -m 644 /tmp/${f}.ny /opt/kystvakt/${f} && rm /tmp/${f}.ny && sudo -n sha256sum /opt/kystvakt/${f}"
done
for f in ais-gjenopprett.service ais-gjenopprett.timer; do
  ssh kystvakt "cat > /tmp/${f}.ny" < "kystvakt/${f}"
  ssh kystvakt "sudo -n install -o root -g root -m 644 /tmp/${f}.ny /etc/systemd/system/${f} && rm /tmp/${f}.ny"
done
ssh kystvakt 'sudo -n systemctl daemon-reload && sudo -n systemctl enable --now ais-gjenopprett.timer && systemctl list-timers ais-gjenopprett.timer --no-pager'
shasum -a 256 kystvakt/utlevering.py kystvakt/gjenopprett.py
```

Første prøve for hånd, så tilsynet har et resultat før den 5.:

```bash
ssh kystvakt 'sudo -n systemctl start ais-gjenopprett.service; systemctl show -p Result ais-gjenopprett.service; cat /srv/ais/kopi/GJENOPPRETTING.json'
```

Feilen med vilje: `--forvent` med en sum som ikke stemmer, og `--ut` til
en fil utenfor kvitteringsmappa. Den skal ende med exit 1 og `"ok":
false`, og månedens resultat står urørt:

```bash
ssh kystvakt 'sudo -n -u ais /usr/bin/python3 /opt/kystvakt/gjenopprett.py --forvent 0000000000000000000000000000000000000000000000000000000000000000 --ut /tmp/gjenopprett-med-vilje.json /srv/ais/kopi /srv/ais/bw /srv/ais/bw/etterhentet /srv/ais5632/raa; echo "exit=$?"; cat /tmp/gjenopprett-med-vilje.json'
```

Ved neste `sudo bash lyttere.sh` følger alt dette med: skriptet
installerer `utlevering.py` og enhetene sammen, så lista over tjenester
er alltid den skriptet nettopp slo på.

## Ved behov: en eldre utgivelse inn i serien

```bash
python backfill.py --kilde biomasse --arkiv <wayback-url>
```

Ikke en fast jobb. Kjøres når noen finner en arkivkopi av biomassefila
som er eldre enn det vi har — hver av dem er en revisjonstilstand som
ikke finnes noe annet sted.

Kopien skrives som `<dato>.2.parquet` ved siden av den gamle, og
revisjonsradene mot den påfølgende utgivelsen havner i
`changelog/biomasse/<dato>.2.parquet`. Rekkefølgen leses av
`published_at`, ikke av filnavnet: en kopi skrevet i dag kan godt være
den eldste påstanden.

**Uten `published_at` skrives ingenting**, og det er meningen. Kroppen
må bære `Last-Modified` eller `X-Archive-Orig-Last-Modified`. En
arkivkopi uten utgivelsestidspunkt kan ikke plasseres i rekkefølgen, og
en gjettet dato er verre enn ingen kopi.

Kjøringen er idempotent: nøkkelen er utgivelsen, ikke filnavnet, så
samme kopi to ganger gir ikke to snapshots.

Kartlagt 26.08.2026: fire utgivelser til finnes i Wayback, i
JSON-varianten. Se docs/KILDE-BIOMASSE.md punkt 12.

## Månedlig sjekk (to minutter)

Alt i datarepoet:

- Åpne `data/health.json`. Har alle kilder `feil_paa_rad: 0`?
- Samme fil: er `innhold_nullstrekk` tom for alle kilder? Et tall som
  vokser uke for uke er et felt på vei til å dø.
- Se på commit-loggen. Er det commits hver mandag?
- `du -sh data/`. Under 200 MB? Ingen bekymring.
- Regelverkssjekken for Lovdata, se «Lovdata: ingen automatiske
  hentinger». Den er for hånd med vilje.

## Størrelse

Målt 17.08.2026: Enhetsregisteret 118 KB, Akvakulturregisteret 148 KB.
266 KB i uka blir ca. 14 MB i året med dagens to kilder. GitHub anbefaler
å holde repoer under 1 GB og har hard grense på 100 MB per fil.

Du har altså flere tiår med hodehøyde. Skulle det en dag bli trangt, er
løsningen å komprimere gamle snapshots til én fil per år — ikke å slette
noe.

## De fire månedene før nettsiden

Du trenger ikke nettside for å ha nytte av dette. Commit-meldingen
genereres fra endringsloggen og inneholder toppsignalene:

```
Snapshot 2026-09-14 — 23 endringer

* NORDLAKS OPPDRETT AS: antall_ansatte 210 -> 268 [Bemanningsendring over 20 %]
* SALMAR FARMING AS: navn ... [Navneendring]

ok   enhetsregisteret: 13402
```

Åpne GitHub-appen mandag morgen, les commit-meldingen, ferdig. Det er
produktet i miniatyr, og det er nok til å teste om signalreglene dine
faktisk fanger noe interessant — som er det du bør bruke høsten på.

## Når nettsiden skal opp

Ingenting i innsamlingen endres. Dette er hele poenget med å skille
`core/`, `sources/` og datalagringen.

1. `npx degit evidence-dev/template dashboard`
2. Pek Evidence på datarepoets `data/` via DuckDB — den leser parquet
   direkte, ingen import.
3. Koble til en byggetjeneste som kan lese private repo. Vercel, Netlify
   og Cloudflare Pages gjør alle det på gratisplanen. GitHub Pages gjør
   det IKKE — Pages fra privat repo krever GitHub Pro.
4. Actions committer mandag → siden bygges automatisk.

Nettsiden viser avledede tall. Rådataene forblir i det private repoet.

Det finnes ingen server å drifte i den kjeden. Innsamlingen dytter ikke
til nettsiden; nettsiden bygges av den samme committen som allerede skjer.

Fire måneder med data først gjør dessuten dashbordet mye lettere å designe:
du vet da hvilke felter som faktisk endrer seg, og slipper å gjette.

## Offentlig og privat

Koden er offentlig: ubegrensede Actions-minutter, og commit-historikken
er CV-en.

Dataene er private: 2000 gratis Actions-minutter i måneden. **Målt
17.11.2026: 1 321 minutter på de 30 døgnene 18.10–16.11**, 66 % av
kvoten, regnet per jobb og rundet opp til hele minutter
(`docs/MALING-UKEJOBB.md`, F0a.1). Første halvdel av november gikk i en
takt på 1 641 per 30 døgn, og Heine leste ca. 1 600 under Settings →
Billing → Usage 16.11. Ukene er ujevne, fra 214 til 485 minutter: det
som svinger, er kjøringene vi starter selv.

| workflow | minutter på 30 døgn | kjøringer | medianjobb |
|---|---|---|---|
| `bygg.yml` | 271 | 18 | 15 min 26 s |
| `havbruksfond.yml` | 253 | 80 | 2 min 25 s |
| `speil.yml` | 217 | 210 | 16 s |
| `stempel.yml` | 210 | 201 | 29 s |
| de tolv andre | 370 | 196 | |

`speil.yml` og `stempel.yml` betaler nesten alltid ett helt minutt for
en jobb på under et halvt. Ukejobben for maskinanslagene (`anslag.yml`)
er anslått til ca. 27 minutter per 30 døgn. API-et oppgir ikke
fakturerte minutter for repoet, så tallene er regnet av når hver jobb
startet og ble ferdig, ikke lest av regningen. Kommer noe stort til,
måles det på nytt med `analyse/ukejobb/u1_hent.py` og holdes mot Billing.

Registerdataene i seg selv er åpne og kan
hentes av hvem som helst — det som ligger privat er tidsserien, fordi
den ikke kan rekonstrueres i etterkant.

Uansett: aldri nøkler eller tokens i koden. De hører hjemme i GitHub
Secrets. `config.yml` skal bare inneholde ting du er komfortabel med at
andre ser.

### Kode og metode her, funn i `havbruk-analyse` (fra 04.11.2026)

Kodrepoet er offentlig: kode og metode, ikke funn. Tre repo, og hvert
har sitt:

    havbruk-radar        offentlig   kode, metode, kildebeskrivelser,
                                     anslag på kommune- og PO-nivå
    havbruk-radar-data   privat      historikken: snapshots, arkiv, changelog
    havbruk-analyse      privat      funn, analyser og anslag som navngir
                                     selskaper eller orgnr

**Et dokument som navngir selskaper eller orgnr i funn, analyser eller
anslag, skrives i `havbruk-analyse`, med samme sti som det ville hatt
her** (`docs/MALING-X.md`, `analyse/<emne>/…`). Skriptet som lager det,
står her. Det samme navnet i en kildebeskrivelse (`docs/KILDE-*.md`) kan
ligge åpent. `tests/test_offentlig.py` er porten: et 9-sifret orgnr (med
riktig kontrollsiffer) eller et AS/ASA-navn i `docs/`, `analyse/` eller
`predictions/` stopper den, utenom kildebeskrivelsene og enkeltunntakene
med grunn som står i prøven.

Flyttet 04.11.2026 (målt: 34 av 574 filer hadde et treff, tre var funn):
`docs/MALING-FUNN-OKTOBER.md`, `docs/MALING-UKE-39.md` og
`docs/MALING-PANTEKSPONERING.md`. De står i `havbruk-analyse` med commit
og sha256 i `FLYTTET.tsv`; her står en kort fil som peker dit.
Historikken her er ikke skrevet om: snapshotene peker på kode-commits.

**Anslag fra økt 8.** Et anslag per lokalitet eller per selskap skrives i
`havbruk-analyse/predictions/<dato>.yml`, i formatet
`predictions/README.md` beskriver, og stemples før commit:

```bash
ots stamp predictions/<dato>.yml
```

Fila og `.ots` committes sammen i `havbruk-analyse`, med sha256 i
commit-meldingen; en oppgradert kopi blir `<dato>.yml.komplett.ots` etter
et døgn, og originalen endres ikke. Commit-tidspunktet i et privat repo
er ikke et bevis for andre enn oss; stempelet er det. Bare anslag på
kommune- og PO-nivå kan skrives i `predictions/` her, og stemples som før
av `stempel.py`.
