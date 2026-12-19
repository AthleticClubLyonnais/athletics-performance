"""Tests for the records workbook reader and relay record detection."""

from athletics_performance.club_records import (
    ClubRecord,
    analyze_relays,
    read_records_workbook,
    relay_base_event,
    relay_team_sex,
    unverified_records_report,
)
from athletics_performance.diagnostics import Diagnostics
from athletics_performance.manual_entries import read_manual_entries
from athletics_performance.siffa import build_club_results, read_siffa_exports

from .siffa_fixtures import (
    record_row,
    siffa_line,
    write_export,
    write_records_workbook,
)


class TestWorkbook:
    def test_reads_records(self, tmp_path):
        p = write_records_workbook(
            tmp_path / "r.xlsx",
            [
                record_row(),
                record_row(cle="k2", sexe="Femme", performance="11''90", perf_num=11.9),
            ],
        )
        recs = read_records_workbook(str(p))
        assert len(recs) == 2 and isinstance(recs[0], ClubRecord)
        r = recs[0]
        assert (r.event, r.sex, r.category, r.exists, r.is_individual, r.is_relay) == (
            "100m",
            "M",
            "SE",
            True,
            True,
            False,
        )
        assert r.value_effective == 10.5 and r.better_is == "min"

    def test_comparable_value_wins(self, tmp_path):
        p = write_records_workbook(
            tmp_path / "r.xlsx", [record_row(perf_num_comp=10.45)]
        )
        assert read_records_workbook(str(p))[0].value_effective == 10.45

    def test_missing_sheet_or_column_is_an_error(self, tmp_path):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.title = "Autre"
        wb.save(tmp_path / "a.xlsx")
        diag = Diagnostics(echo=False)
        assert (
            read_records_workbook(str(tmp_path / "a.xlsx"), diag) == [] and not diag.ok
        )

        wb = Workbook()
        wb.active.title = "Records"
        wb.active.append(["epreuve", "sexe"])
        wb.save(tmp_path / "b.xlsx")
        diag = Diagnostics(echo=False)
        read_records_workbook(str(tmp_path / "b.xlsx"), diag)
        assert "colonnes absentes" in diag.errors[0]

    def test_event_name_variants_are_unified(self, tmp_path):
        rows = [
            record_row(cle="a", epreuve="50m Haies (65)"),
            record_row(cle="b", epreuve="50m Haies (65)", sexe="Femme"),
            record_row(cle="c", epreuve="50m haies (65)", categorie="MI"),
        ]
        diag = Diagnostics(echo=False)
        recs = read_records_workbook(
            str(write_records_workbook(tmp_path / "r.xlsx", rows)), diag
        )
        assert {r.event for r in recs} == {"50m Haies (65)"}
        assert "variantes d'écriture" in diag.warnings[0]

    def test_verification_comments(self, tmp_path):
        p = write_records_workbook(
            tmp_path / "r.xlsx",
            [record_row(verification="NON RETROUVE")],
            [{"cle": "k1", "commentaire": "à vérifier"}],
        )
        assert read_records_workbook(str(p))[0].comment == "à vérifier"


class TestRelayHelpers:
    def test_team_sex(self):
        assert relay_team_sex("A (SEM/95), B (SEM/96)", "4 X 100m") == "M"
        assert relay_team_sex("A (CAF/08), B (JUF/07)", "4 X 100m") == "F"
        assert relay_team_sex("A (SEM/95), B (JUF/07)", "4 X 100m") == "X"
        assert relay_team_sex("A (MI/12)", "4 X 100m") is None
        assert relay_team_sex("", "4 X 400m mixte") == "X"

    def test_base_event_ignores_mixte_suffix(self):
        assert relay_base_event("4 X 400m (mixte)") == relay_base_event("4 X 400m")

    def test_relay_sex_follows_event_name_or_flag(self):
        mixed = ClubRecord(
            event="4 X 400m Mixte",
            sex="M",
            category="SE",
            exists=True,
            performance="",
            value=None,
            value_comp=None,
            athlete="",
            date_record="",
            place="",
            exact_date=None,
            group="",
            unit="s",
            better_is="min",
            is_relay=True,
            is_individual=False,
            mixed=False,
            verification="",
        )
        assert mixed.relay_sex == "X"


def relay_setup(tmp_path, relay_lines, manual=None):
    recs = read_records_workbook(
        str(
            write_records_workbook(
                tmp_path / "r.xlsx",
                [
                    record_row(
                        cle="r1",
                        epreuve="4 X 100m",
                        sexe="Femme",
                        categorie="SE",
                        relais=1,
                        performance="48''00",
                        perf_num=48.0,
                        athlete="A, B, C, D",
                        date_record="2020-06",
                        groupe="Relais",
                    )
                ],
            )
        )
    )
    write_export(tmp_path, "a", relay_lines)
    hist = build_club_results(read_siffa_exports(str(tmp_path)), ["4 X 100m"]).results
    return recs, hist


TEAM = "A SEF (SEF/95), B SEF (SEF/96), C SEF (SEF/97), D SEF (SEF/98)"


class TestAnalyzeRelays:
    def test_faster_relay_beats_the_record(self, tmp_path):
        recs, hist = relay_setup(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="47''50",
                    date="06/12/2026",
                    relay_detail=TEAM,
                    relay_cat="SE",
                )
            ],
        )
        out = analyze_relays(hist, recs)
        (ev,) = out.events
        assert (ev.event, ev.sex, ev.category, ev.value, ev.date) == (
            "4 X 100m",
            "F",
            "SE",
            47.5,
            20261206,
        )
        assert ev.previous == "48''00" and out.patches[recs[0].relay_key] is ev
        assert out.report[0][0] == "RELAIS BATTU"

    def test_best_of_several_in_a_row_chains_records(self, tmp_path):
        lines = [
            siffa_line(
                event="4 X 100m",
                perf="47''50",
                date="01/12/2026",
                relay_detail=TEAM,
                relay_cat="SE",
            ),
            siffa_line(
                event="4 X 100m",
                perf="47''00",
                date="06/12/2026",
                relay_detail=TEAM,
                relay_cat="SE",
            ),
        ]
        recs, hist = relay_setup(tmp_path, lines)
        out = analyze_relays(hist, recs)
        assert [e.value for e in out.events] == [47.5, 47.0]
        assert out.events[1].previous == "47''50"
        assert out.patches[recs[0].relay_key].value == 47.0

    def test_same_time_same_month_confirms_the_workbook_record(self, tmp_path):
        recs, hist = relay_setup(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="48''00",
                    date="14/06/2020",
                    relay_detail=TEAM,
                    relay_cat="SE",
                )
            ],
        )
        out = analyze_relays(hist, recs)
        assert out.events == [] and out.confirmed[recs[0].relay_key] == 20200614

    def test_faster_relay_before_the_record_date_is_flagged_for_check(self, tmp_path):
        recs, hist = relay_setup(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="47''00",
                    date="01/05/2019",
                    relay_detail=TEAM,
                    relay_cat="SE",
                )
            ],
        )
        out = analyze_relays(hist, recs)
        assert out.events == [] and out.report[0][0] == "RELAIS A VERIFIER"

    def test_team_of_unknown_sex_faster_than_record_is_reported(self, tmp_path):
        recs, hist = relay_setup(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="45''00",
                    relay_detail="A, B, C, D",
                    relay_cat="SE",
                )
            ],
        )
        out = analyze_relays(hist, recs)
        assert out.report[0][2] == "sexe indéterminé"

    def test_category_without_record_is_reported(self, tmp_path):
        recs, hist = relay_setup(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="50''00",
                    relay_detail="A (MIF/12), B (MIF/12), C (MIF/12), D (MIF/12)",
                    relay_cat="MI",
                )
            ],
        )
        out = analyze_relays(hist, recs)
        assert out.report[0][0] == "RELAIS SANS RECORD AU CLASSEUR"

    def test_manual_relay_is_taken_into_account(self, tmp_path):
        recs, hist = relay_setup(tmp_path, [siffa_line()])
        man = tmp_path / "m.csv"
        man.write_text(
            "type;epreuve;sexe;categorie;performance;date;lieu;relayeurs\n"
            f"relais;4 X 100m;Femme;SE;47''00;06/12/2026;Lyon;{TEAM}\n",
            encoding="utf-8",
        )
        entries = read_manual_entries(str(man), ["4 X 100m"], {"4 X 100m": "s"}, hist)
        out = analyze_relays(hist, recs, entries.relays)
        assert [e.value for e in out.events] == [47.0] and out.events[
            0
        ].source == "saisie manuelle"


class TestUnverifiedReport:
    def test_statuses_and_periods(self, tmp_path):
        rows = [
            record_row(cle="a", verification="NON RETROUVE", annee=1999),
            record_row(
                cle="b", epreuve="200m", verification="NON RETROUVE", annee=2010
            ),
            record_row(
                cle="c", epreuve="400m", verification="NON RETROUVE", annee=2022
            ),
            record_row(
                cle="d", epreuve="4 X 100m", relais=1, verification="", categorie="SE"
            ),
            record_row(cle="e", epreuve="800m", verification="ok"),
            record_row(
                cle="f", epreuve="1500m", record_existe=0, verification="NON RETROUVE"
            ),
        ]
        recs = read_records_workbook(
            str(write_records_workbook(tmp_path / "r.xlsx", rows))
        )
        out = unverified_records_report(
            recs,
            periods=[(0, "before 2003"), (2003, "2003-2019"), (2020, "2020 onwards")],
        )
        status = {r[1]: (r[0], r[8]) for r in out}
        assert status["100m"] == ("NON RETROUVE", "before 2003")
        assert status["200m"][1] == "2003-2019"
        assert status["400m"][1] == "2020 onwards"
        # no periods: the column stays empty
        assert {r[8] for r in unverified_records_report(recs)} == {""}
        assert status["4 X 100m"][0] == "RELAIS NON RETROUVE"
        assert "800m" not in status and "1500m" not in status

    def test_relay_found_in_data_is_not_reported(self, tmp_path):
        recs = read_records_workbook(
            str(
                write_records_workbook(
                    tmp_path / "r.xlsx", [record_row(epreuve="4 X 100m", relais=1)]
                )
            )
        )
        assert unverified_records_report(recs, relay_ok={recs[0].relay_key}) == []


def test_records_workbook_name_and_date():
    import datetime

    from athletics_performance.club_records import (
        records_workbook_date,
        records_workbook_name,
    )

    assert records_workbook_name() == "club_records_latest.xlsx"
    d = datetime.date(2026, 12, 19)
    assert records_workbook_name(d) == "club_records_20261219.xlsx"
    assert records_workbook_date(records_workbook_name(d)) == d
    assert records_workbook_date("club_records_20261124_v10.xlsx") == datetime.date(
        2026, 11, 24
    )
    assert records_workbook_date("club_records_latest.xlsx") is None
    assert records_workbook_date("club_records_20261399.xlsx") is None
    assert records_workbook_date("autre.xlsx") is None
    # a club chooses its own prefix
    assert records_workbook_name(d, prefix="ace_records") == "ace_records_20261219.xlsx"
    assert records_workbook_date("ace_records_20261219.xlsx", "ace_records") == d
    assert records_workbook_date("ace_records_20261219.xlsx") is None
