"""Tests for GDPR exclusions."""

from athletics_performance.privacy import Exclusions
from athletics_performance.siffa import build_club_results, read_siffa_exports

from .siffa_fixtures import siffa_line, write_export


def history(tmp_path):
    write_export(
        tmp_path,
        "a",
        [
            siffa_line(licence="111", last="DUPONT-MARTIN", first="Anna"),
            siffa_line(licence="222", last="DURAND", first="Béa"),
        ],
    )
    return build_club_results(read_siffa_exports(str(tmp_path)), ["100m"]).results


def excl_file(tmp_path, text):
    p = tmp_path / "excl.txt"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_modes(tmp_path):
    ex = Exclusions(excl_file(tmp_path, "# c\n111\n222;supprimer\n"), history(tmp_path))
    assert (
        ex.mode("111") == "anonyme"
        and ex.mode("222") == "supprime"
        and ex.mode("333") is None
    )
    assert ex.summary() == "1 anonymisé(s), 1 supprimé(s)"


def test_absent_licences_are_listed(tmp_path):
    ex = Exclusions(excl_file(tmp_path, "111\n999\n"), history(tmp_path))
    assert ex.absents == ["999"]


def test_labels_are_stable_pseudonyms(tmp_path):
    ex = Exclusions(excl_file(tmp_path, "111\n222\n"), history(tmp_path))
    assert ex.label("111") == "Athlète anonyme n° 1"
    assert ex.label("222") == "Athlète anonyme n° 2"
    assert ex.label("111") == "Athlète anonyme n° 1"


def test_names_in_free_text_are_replaced_in_both_orders_and_without_accents(tmp_path):
    ex = Exclusions(excl_file(tmp_path, "111\n222\n"), history(tmp_path))
    txt = "Anna DUPONT MARTIN (SEF/95), DURAND bea (SEF/96), Chloé LEROY"
    assert (
        ex.text(txt)
        == "Athlète anonymisé (SEF/95), Athlète anonymisé (SEF/96), Chloé LEROY"
    )


def test_no_exclusion_file_changes_nothing(tmp_path):
    ex = Exclusions(None, history(tmp_path))
    assert ex.modes == {} and ex.text("Anna DUPONT") == "Anna DUPONT"
