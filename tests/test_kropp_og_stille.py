"""Innholdsvakten og råsvaret: én kropp er én observasjon (økt T1).

Uke 48 og 49 ble DELVIS fordi `romming.lokalitet_status`, `plassering` og
`vannmiljo` sto «tomt 13 kjøringer på rad». Feltene var ikke døde: hele
kroppen var lik, `raw_hash` 42e2edf5… i alle 14 romming-snapshots fra
03.09 til 30.11. Én observasjon, talt 13 ganger.

Prøvene mot datarepoet hoppes over der det ikke finnes (kodrepoets
Actions); lokalt og i porten står det ved siden av kodrepoet.
"""

from __future__ import annotations

import polars as pl
import pytest

from core import feltnormal, health, paths, runner, snapshot
from core.contract import Observation

EKTE_RAW = paths.ROT.parent / "havbruk-radar-data" / "data" / "raw"
ROMMING_HASH = "42e2edf55995024cbc50599899aad8cf0ce19e8f94c2ed9186f8291342974fde"


def _ramme(dato, felt, verdier, raw_hash="", kilde="falsk"):
    return snapshot.to_frame([
        Observation(str(i), "lokalitet", f"L{i}", felt, str(v), kilde, dato,
                    raw_hash=raw_hash)
        for i, v in enumerate(verdier)
    ])


def _vakt(tmp_path, monkeypatch, normal=None, tilstand=None):
    monkeypatch.setattr(health, "HEALTH_PATH", tmp_path / "health.json")
    monkeypatch.setattr(feltnormal, "FELTNORMAL_DIR", tmp_path / "feltnormal")
    if normal is not None:
        feltnormal.skriv(normal, "2026-01-01", "test")
    health.skriv(tilstand or {})


def _kjor(kilde, dato, ramme):
    tilstand, tilsyn = health.oppdater(
        [runner.Result(kilde, True, ramme.height)], dato, ramme)
    health.skriv(tilstand)
    return tilstand, tilsyn


DATOER = [f"2026-{m:02d}-{d:02d}" for m, d in
          [(9, 7), (9, 14), (9, 21), (9, 28), (10, 5), (10, 12), (10, 19),
           (10, 26), (11, 2), (11, 9), (11, 16), (11, 23), (11, 30)]]


# ------------------------------------------------------------- punkt 2

def test_samme_kropp_flytter_ikke_strekket(tmp_path, monkeypatch):
    """Tretten uker, samme råsvar: én observasjon, strekk 1."""
    _vakt(tmp_path, monkeypatch)
    for dato in DATOER:
        tilstand, _ = _kjor("falsk", dato, _ramme(dato, "flagg", ["SJØ"] * 57,
                                                  raw_hash="a" * 64))
    assert tilstand["falsk"]["innhold_nullstrekk"] == {"flagg": 1}
    assert tilstand["falsk"]["innhold_raw_hash"] == "a" * 64


def test_ny_kropp_teller_som_foer(tmp_path, monkeypatch):
    """Lusetall: en ny kropp hver uke, og strekket teller hver av dem."""
    _vakt(tmp_path, monkeypatch)
    for i, dato in enumerate(DATOER):
        tilstand, _ = _kjor("falsk", dato, _ramme(dato, "flagg", ["False"] * 10,
                                                  raw_hash=f"{i:064x}"))
    assert tilstand["falsk"]["innhold_nullstrekk"] == {"flagg": 13}


def test_ukjent_kropp_teller_som_ny(tmp_path, monkeypatch):
    """Tom hash er fraværet av en verdi, ikke en verdi: to ukjente kropper
    er ikke «samme kropp», og strekket telles som før regelen kom."""
    _vakt(tmp_path, monkeypatch)
    for dato in DATOER[:3]:
        tilstand, _ = _kjor("falsk", dato, _ramme(dato, "flagg", ["x"] * 5))
    assert tilstand["falsk"]["innhold_nullstrekk"] == {"flagg": 3}
    assert "innhold_raw_hash" not in tilstand["falsk"]


def test_kroppen_som_endrer_seg_teller_igjen(tmp_path, monkeypatch):
    _vakt(tmp_path, monkeypatch)
    _kjor("falsk", DATOER[0], _ramme(DATOER[0], "flagg", ["x"] * 5, raw_hash="a" * 64))
    _kjor("falsk", DATOER[1], _ramme(DATOER[1], "flagg", ["x"] * 5, raw_hash="a" * 64))
    tilstand, _ = _kjor("falsk", DATOER[2],
                        _ramme(DATOER[2], "flagg", ["x"] * 5, raw_hash="b" * 64))
    assert tilstand["falsk"]["innhold_nullstrekk"] == {"flagg": 2}


def test_samme_kropp_kjorer_provene_likevel(tmp_path, monkeypatch):
    """Strekket står stille, men et varsel som allerede gjelder, går som
    før — akkurat som ved en rekjøring samme dag."""
    _vakt(tmp_path, monkeypatch,
          {"falsk": {"flagg": {"gulv": 0, "median": 40, "uker": 500,
                               "normalt_nullstrekk": 3, "dodt_naa": 0}}},
          {"falsk": {"innhold_nullstrekk": {"flagg": 13},
                     "innhold_raw_hash": "a" * 64}})
    tilstand, tilsyn = _kjor("falsk", "2026-01-08",
                             _ramme("2026-01-08", "flagg", ["False"] * 20,
                                    raw_hash="a" * 64))
    assert tilstand["falsk"]["innhold_nullstrekk"] == {"flagg": 13}
    assert len(tilsyn) == 1 and "tomt 13 kjøringer på rad" in tilsyn[0]


def test_nede_kilde_beholder_kroppen(tmp_path, monkeypatch):
    _vakt(tmp_path, monkeypatch, tilstand={
        "falsk": {"sist_ok": "2026-01-01", "innhold_raw_hash": "a" * 64}})
    tilstand, _ = health.oppdater(
        [runner.Result("falsk", False, 0, error="nede")], "2026-01-08", None)
    assert tilstand["falsk"]["innhold_raw_hash"] == "a" * 64


# ----------------------------------------------------- mot datarepoet

@pytest.fixture
def ekte_raw(monkeypatch):
    if not EKTE_RAW.exists():
        pytest.skip("datarepoet står ikke ved siden av kodrepoet")
    monkeypatch.setattr(snapshot, "RAW_DIR", EKTE_RAW)


def test_rommingshistorikken_gir_strekk_1(tmp_path, monkeypatch, ekte_raw):
    """De 13 ukentlige romming-snapshotene, kjørt gjennom vakten på nytt.
    Uten normal, som 07.09 da den første ble talt: strekket telles fra 0.

    Med kroppene ville det gitt 1. Uten (hashen strøket) gir det 13, som
    er tallet som sto i health.json 30.11 og gjorde uke 48 og 49 DELVIS.
    """
    _vakt(tmp_path, monkeypatch)
    ukentlige = [d for d in snapshot.datoer("romming") if d in DATOER]
    assert ukentlige == DATOER, "de 13 ukentlige snapshotene fra 07.09 til 30.11"

    for dato in ukentlige:
        ramme = snapshot.gjeldende("romming", dato)
        assert ramme["raw_hash"].unique().to_list() == [ROMMING_HASH]
        tilstand, _ = _kjor("romming", dato, ramme)
    for felt in ("lokalitet_status", "plassering", "vannmiljo"):
        assert tilstand["romming"]["innhold_nullstrekk"][felt] == 1, felt

    _vakt(tmp_path, monkeypatch)
    for dato in ukentlige:
        ramme = snapshot.gjeldende("romming", dato).with_columns(
            raw_hash=pl.lit(""))
        tilstand, _ = _kjor("romming", dato, ramme)
    for felt in ("lokalitet_status", "plassering", "vannmiljo"):
        assert tilstand["romming"]["innhold_nullstrekk"][felt] == 13, felt


@pytest.mark.parametrize("felt, fra", [
    ("har_rensefisk", "2023-04-24"),
    ("har_medikamentell_behandling", "2024-01-08"),
])
def test_lusetalls_dode_felter_varsler_fortsatt(tmp_path, monkeypatch, ekte_raw,
                                               felt, fra):
    """F10 i ekte lusetall: en ny kropp hver uke, så strekket teller som før
    og varselet kommer i den 13. uka. Normalen er syntetisk (uten
    `dodt_fra`), som før dødsfallene var målt utenfra."""
    _vakt(tmp_path, monkeypatch,
          {"lusetall": {felt: {"gulv": 0, "median": 40, "uker": 500,
                               "normalt_nullstrekk": 3, "dodt_naa": 0}}})
    datoer = [d for d in snapshot.datoer("lusetall") if d >= fra][:13]
    hasher = set()
    for dato in datoer:
        ramme = snapshot.gjeldende("lusetall", dato)
        hasher.add(tuple(ramme["raw_hash"].unique().sort().to_list()))
        ramme = ramme.filter(pl.col("field") == felt)
        tilstand, tilsyn = _kjor("lusetall", dato, ramme)
    assert len(hasher) == 13, "en ny kropp hver uke"
    assert tilstand["lusetall"]["innhold_nullstrekk"][felt] == 13
    assert any(f"lusetall.{felt} (tomt 13 kjøringer på rad" in t for t in tilsyn), tilsyn


# ------------------------------------------------------------- punkt 3

def _grense(monkeypatch, verdier: dict):
    """Overstyrer config.get for nøklene i `verdier`, resten som før."""
    from core import config
    ekte = config.get
    monkeypatch.setattr(config, "get",
                        lambda sti, standard=None: verdier[sti] if sti in verdier
                        else ekte(sti, standard))


def _skriv(tmp_path, monkeypatch, kropper):
    """Ett snapshot per (dato, hash) med hentetidspunktet samme dag."""
    monkeypatch.setattr(snapshot, "RAW_DIR", tmp_path / "raw")
    for dato, h in kropper:
        snapshot.write([Observation("1", "lokalitet", "L1", "flagg", "x", "falsk",
                                    dato, fetched_at=f"{dato}T10:00:00+00:00",
                                    raw_hash=h)], dato)


def test_frossen_kilde_varsler_over_grensa(tmp_path, monkeypatch):
    _vakt(tmp_path, monkeypatch)
    _grense(monkeypatch, {"kilder.falsk.maks_stille_dager": 64})
    datoer = ["2026-09-07", "2026-09-14", "2026-11-09", "2026-11-16"]
    _skriv(tmp_path, monkeypatch, [(d, "a" * 64) for d in datoer])

    assert health.dager_samme_kropp("falsk", "a" * 64, "2026-11-16") == 70
    _, tilsyn = _kjor("falsk", "2026-11-16",
                      _ramme("2026-11-16", "flagg", ["x"], raw_hash="a" * 64))
    assert tilsyn == ["falsk: samme kropp i 70 dager, grense 64"]


def test_under_grensa_er_stille(tmp_path, monkeypatch):
    _vakt(tmp_path, monkeypatch)
    _grense(monkeypatch, {"kilder.falsk.maks_stille_dager": 64})
    _skriv(tmp_path, monkeypatch, [("2026-09-14", "a" * 64), ("2026-11-16", "a" * 64)])
    _, tilsyn = _kjor("falsk", "2026-11-16",
                      _ramme("2026-11-16", "flagg", ["x"], raw_hash="a" * 64))
    assert tilsyn == [], "63 dager er ikke flere enn 64"


def test_ny_kropp_starter_tellingen_paa_nytt(tmp_path, monkeypatch):
    """Rekka er UBRUTT bakover fra den nyeste: en annen kropp imellom, og
    tellingen starter etter den."""
    _vakt(tmp_path, monkeypatch)
    _grense(monkeypatch, {"kilder.falsk.maks_stille_dager": 64})
    _skriv(tmp_path, monkeypatch, [("2026-07-06", "a" * 64), ("2026-09-07", "b" * 64),
                                   ("2026-09-14", "a" * 64), ("2026-11-16", "a" * 64)])
    assert health.dager_samme_kropp("falsk", "a" * 64, "2026-11-16") == 63
    _, tilsyn = _kjor("falsk", "2026-11-16",
                      _ramme("2026-11-16", "flagg", ["x"], raw_hash="a" * 64))
    assert tilsyn == []


def test_uten_grense_ingen_stilleprove(tmp_path, monkeypatch):
    """Grensa måles per kilde. En kilde uten den har ingenting å bryte."""
    _vakt(tmp_path, monkeypatch)
    _skriv(tmp_path, monkeypatch, [("2025-01-06", "a" * 64), ("2026-11-16", "a" * 64)])
    _, tilsyn = _kjor("falsk", "2026-11-16",
                      _ramme("2026-11-16", "flagg", ["x"], raw_hash="a" * 64))
    assert tilsyn == []


def test_bare_romming_har_grense():
    """Grensa SETTES bare for rømming (økt T1). De andre står i rapporten."""
    from core import config
    med = sorted(k for k, v in (config.get("kilder", {}) or {}).items()
                 if isinstance(v, dict) and "maks_stille_dager" in v)
    assert med == ["romming"]
    assert config.get("kilder.romming.maks_stille_dager") == 64


def test_rommingen_er_stille_i_95_dager_07_12(tmp_path, monkeypatch, ekte_raw):
    """Mot de ekte snapshotene: kroppen ble hentet første gang 03.09.
    30.11 er det 88 dager, og mandag 07.12 95 — over grensa på 64."""
    assert health.dager_samme_kropp("romming", ROMMING_HASH, "2026-11-30") == 88
    _vakt(tmp_path, monkeypatch)
    ramme = snapshot.gjeldende("romming", "2026-11-30").with_columns(
        observed_at=pl.lit("2026-12-07"))
    _, tilsyn = _kjor("romming", "2026-12-07", ramme)
    assert "romming: samme kropp i 95 dager, grense 64" in tilsyn


# ------------------------------------------------------------- punkt 4

SAMDRIFT = {"kilde": "akvakultur", "felt": "har_samdrift", "prove": "gulv",
            "kvittert": 39, "grunn": "kjent feil i kilden", "sak": "PR #15",
            "til": "2027-01-11"}


def _gulvvarsel(minoritet=39):
    return health.Varsel(
        f"akvakultur.har_samdrift (innhold {minoritet} under gulvet 82 — laveste på "
        f"8 uker; 1786 rader leveres fortsatt)",
        "akvakultur", "har_samdrift", "gulv", minoritet)


def test_kjent_funn_setter_ikke_tilsyn():
    tilsyn, kjente = health.sorter_kjente([_gulvvarsel()], "2026-12-07", [SAMDRIFT])
    assert tilsyn == []
    assert kjente == [f"{_gulvvarsel()} — kjent, til 11.01.2027 (PR #15)"]


def test_utlopsdatoen_er_siste_dag_det_gjelder():
    """(i) Datoen passert: varselet kommer tilbake av seg selv."""
    assert health.sorter_kjente([_gulvvarsel()], "2027-01-11", [SAMDRIFT])[0] == []
    tilsyn, kjente = health.sorter_kjente([_gulvvarsel()], "2027-01-18", [SAMDRIFT])
    assert kjente == []
    assert tilsyn == [f"{_gulvvarsel()} — kjent til 11.01.2027, utløpt"]


@pytest.mark.parametrize("naa", [35, 40])
def test_en_annen_verdi_kommer_tilbake(naa):
    """(ii) Kilden har rettet seg (40) eller blitt verre (35). Begge ses."""
    tilsyn, kjente = health.sorter_kjente([_gulvvarsel(naa)], "2026-12-07", [SAMDRIFT])
    assert kjente == []
    assert len(tilsyn) == 1 and f"kvittert som kjent med «39», nå «{naa}»" in tilsyn[0]


def test_andre_varsler_rores_ikke():
    andre = [health.Varsel("akvakultur.har_samlokalisering (innhold 39 …)",
                           "akvakultur", "har_samlokalisering", "gulv", 39),
             health.Varsel("akvakultur.har_samdrift (tomt …)",
                           "akvakultur", "har_samdrift", "nullstrekk", "False"),
             "romming (nede, kjøring 1)"]
    tilsyn, kjente = health.sorter_kjente(andre, "2026-12-07", [SAMDRIFT])
    assert tilsyn == andre and kjente == []


def test_stille_kjennes_paa_kroppen():
    e = {"kilde": "romming", "prove": "stille", "kvittert": ROMMING_HASH,
         "grunn": "g", "sak": "s", "til": "2027-01-11"}
    v = health.Varsel("romming: samme kropp i 95 dager, grense 64",
                      "romming", None, "stille", ROMMING_HASH)
    assert health.sorter_kjente([v], "2026-12-07", [e])[0] == []
    ny = health.Varsel("romming: samme kropp i 70 dager, grense 64",
                       "romming", None, "stille", "b" * 64)
    assert health.sorter_kjente([ny], "2026-12-07", [e])[0] != [], \
        "en ny kropp som står stille, er ikke den kvitterte"


@pytest.mark.parametrize("mangler", ["til", "kvittert", "grunn", "sak", "prove"])
def test_en_oppforing_uten_paakrevd_felt_brukes_ikke_og_ses(mangler):
    e = {k: v for k, v in SAMDRIFT.items() if k != mangler}
    tilsyn, kjente = health.sorter_kjente([_gulvvarsel()], "2026-12-07", [e])
    assert kjente == []
    assert tilsyn[0].startswith("kjente_funn: oppføring 1 (akvakultur.har_samdrift) mangler")
    assert tilsyn[1] == _gulvvarsel()


def test_ugyldig_dato_og_prove_brukes_ikke():
    for feil, ord_ in (({"til": "snart"}, "utløpsdato"), ({"prove": "volum"}, "prøve")):
        tilsyn, kjente = health.sorter_kjente([_gulvvarsel()], "2026-12-07",
                                              [{**SAMDRIFT, **feil}])
        assert kjente == [] and ord_ in tilsyn[0] and tilsyn[1] == _gulvvarsel()


def test_lista_i_config():
    """har_samdrift (gulv, 39) og romming (stille, hele hashen) til
    11.01.2027. Romming var klasse B i punkt 1; oppføringen er Heines
    beslutning 01.12, mens Fiskeridirektoratet svarer."""
    gyldige, feil = health.kjente_funn()
    assert feil == []
    assert [(e["kilde"], e.get("felt"), e["prove"], e["kvittert"], str(e["til"]))
            for e in gyldige] == [
        ("akvakultur", "har_samdrift", "gulv", 39, "2027-01-11"),
        ("romming", None, "stille",
         "42e2edf55995024cbc50599899aad8cf0ce19e8f94c2ed9186f8291342974fde", "2027-01-11"),
    ]


def test_vakta_merker_gulvvarselet(tmp_path, monkeypatch):
    """Hele veien: _vurder_innhold gir et Varsel med minoriteten som verdi."""
    _vakt(tmp_path, monkeypatch,
          {"falsk": {"flagg": {"gulv": 82, "median": 83, "uker": 8,
                               "normalt_nullstrekk": 0, "dodt_naa": 0}}})
    _, tilsyn = _kjor("falsk", "2026-12-07",
                      _ramme("2026-12-07", "flagg", ["True"] * 39 + ["False"] * 1747))
    assert len(tilsyn) == 1
    v = tilsyn[0]
    assert isinstance(v, health.Varsel)
    assert (v.kilde, v.felt, v.prove, v.verdi) == ("falsk", "flagg", "gulv", 39)
