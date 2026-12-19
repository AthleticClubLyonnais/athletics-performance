"""Tests for the manual results file."""

import datetime

from athletics_performance.diagnostics import Diagnostics
from athletics_performance.manual_entries import read_manual_entries
from athletics_performance.siffa import build_club_results, read_siffa_exports

from .siffa_fixtures import siffa_line, write_export

HEADER = "type;epreuve;sexe;categorie;performance;date;lieu;licence;nom;prenom;annee_naissance;vent;relayeurs;commentaire\n"
EVENTS = ["100m", "Longueur", "4 X 100m"]
UNITS = {"100m": "s", "Longueur": "m", "4 X 100m": "s"}


def run(tmp_path, body, history=()):
    p = tmp_path / "m.csv"
    p.write_text(HEADER + body, encoding="utf-8")
    diag = Diagnostics(echo=False)
    return read_manual_entries(str(p), EVENTS, UNITS, history, diag), diag


def test_missing_file_gives_empty_result():
    out = read_manual_entries(None, EVENTS, UNITS, [])
    assert out.results == [] and out.relays == []


def test_individual_entry(tmp_path):
    out, diag = run(
        tmp_path,
        "individuelle;100m;Femme;SE;11''50;05/12/2026;Lyon;1234;DUPONT;Anna;1995;+1,0;;\n",
    )
    assert diag.ok
    (r,) = out.results
    assert (r.event, r.sex, r.category, r.category_override, r.value) == (
        "100m",
        "F",
        "SE",
        "SE",
        11.5,
    )
    assert (
        r.date == datetime.date(2026, 12, 5)
        and r.source == "manuel"
        and r.wind == "+1,0"
    )


def test_known_licence_completes_the_name(tmp_path):
    write_export(
        tmp_path,
        "a",
        [siffa_line(licence="1234", last="DUPONT", first="Anna", perf="12''00")],
    )
    hist = build_club_results(read_siffa_exports(str(tmp_path)), EVENTS).results
    out, diag = run(
        tmp_path, "individuelle;100m;Femme;SE;11''50;05/12/2026;Lyon;1234;;;;;;\n", hist
    )
    assert diag.ok and out.results[0].last_name == "DUPONT"


def test_result_already_in_sifa_is_ignored(tmp_path):
    write_export(
        tmp_path, "a", [siffa_line(licence="1234", date="05/12/2026", perf="11''50")]
    )
    hist = build_club_results(read_siffa_exports(str(tmp_path)), EVENTS).results
    out, _ = run(
        tmp_path, "individuelle;100m;Femme;SE;11''50;05/12/2026;Lyon;1234;;;;;;\n", hist
    )
    assert out.results == [] and out.duplicates == 1


def test_relay_entry(tmp_path):
    out, diag = run(
        tmp_path,
        "relais;4 X 100m;Mixte;SE;45''00;06/12/2026;Lyon;;;;;;A (SEF/95), B (SEM/95);\n",
    )
    assert diag.ok
    (r,) = out.relays
    assert (r.sex, r.date, r.category, r.source) == (
        "X",
        20261206,
        "SE",
        "saisie manuelle",
    )


def test_comment_lines_are_ignored(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("# commentaire\n" + HEADER, encoding="utf-8")
    out = read_manual_entries(str(p), EVENTS, UNITS, [])
    assert out.results == []


def test_invalid_lines_are_reported_and_skipped(tmp_path):
    body = (
        "autre;100m;Femme;SE;11''50;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100;Femme;SE;11''50;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Mixte;SE;11''50;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Femme;XX;11''50;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Femme;VE;11''50;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Femme;SE;abc;05/12/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Femme;SE;11''50;31/02/2026;Lyon;1;A;B;;;;\n"
        "individuelle;100m;Femme;SE;11''50;05/12/2026;Lyon;1;;;;;;\n"
        "relais;4 X 100m;Femme;SE;45''00;06/12/2026;Lyon;;;;;;;\n"
    )
    out, diag = run(tmp_path, body)
    assert out.results == [] and out.relays == [] and len(diag.errors) == 9
    assert "proche" in diag.errors[1] or "inconnue" in diag.errors[1]


def test_missing_required_columns(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("type;epreuve\nindividuelle;100m\n", encoding="utf-8")
    diag = Diagnostics(echo=False)
    read_manual_entries(str(p), EVENTS, UNITS, [], diag)
    assert "colonnes obligatoires absentes" in diag.errors[0]
