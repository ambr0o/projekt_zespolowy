import sqlite3

import pytest

import database


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Każdy test dostaje własną, pustą bazę w katalogu tymczasowym."""
    db_file = tmp_path / "test_finanse.db"
    monkeypatch.setattr(database, "get_db_path", lambda: str(db_file))
    database.init_db()
    return db_file


@pytest.fixture
def trip_group():
    """Grupa z trzema osobami. Zwraca (group_id, {imię: member_id})."""
    group_id = database.create_group("Wyjazd w góry", ["Ania", "Bartek", "Celina"])
    members = {
        name: member_id for member_id, name in database.get_group_members(group_id)
    }
    return group_id, members


def all_ids(members):
    return list(members.values())


# ---------- init_db ----------


def test_init_db_creates_group_expense_tables(temp_db):
    conn = sqlite3.connect(temp_db)
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    conn.close()
    assert {"group_expenses", "group_expense_shares"} <= tables


def test_init_db_can_run_again_without_losing_data(trip_group):
    group_id, members = trip_group
    database.add_group_expense(
        group_id, "Nocleg", "300", members["Ania"], all_ids(members), "2026-11-20"
    )
    database.init_db()
    assert len(database.get_group_expenses(group_id)) == 1


# ---------- get_group_members ----------


def test_get_group_members_returns_ids_and_names_in_order(trip_group):
    group_id, _members = trip_group
    names = [name for _member_id, name in database.get_group_members(group_id)]
    assert names == ["Ania", "Bartek", "Celina"]


# ---------- add_group_expense / get_group_expenses ----------


def test_add_group_expense_stores_expense(trip_group):
    group_id, members = trip_group
    expense_id = database.add_group_expense(
        group_id, "  Zakupy  ", "90,00", members["Ania"], all_ids(members), "2026-11-20"
    )
    assert database.get_group_expenses(group_id) == [
        (expense_id, "2026-11-20", "Zakupy", 9000, "Ania", 3)
    ]


def test_add_group_expense_splits_leftover_grosze_to_earliest_members(
    trip_group, temp_db
):
    group_id, members = trip_group
    expense_id = database.add_group_expense(
        group_id, "Kawa", "1.00", members["Celina"], all_ids(members), "2026-11-20"
    )
    conn = sqlite3.connect(temp_db)
    shares = dict(
        conn.execute(
            "SELECT member_id, share_grosze FROM group_expense_shares WHERE expense_id = ?",
            (expense_id,),
        ).fetchall()
    )
    conn.close()
    assert shares == {members["Ania"]: 34, members["Bartek"]: 33, members["Celina"]: 33}


def test_get_group_expenses_newest_first(trip_group):
    group_id, members = trip_group
    payer = members["Ania"]
    database.add_group_expense(
        group_id, "Stary", "10", payer, all_ids(members), "2026-11-01"
    )
    database.add_group_expense(
        group_id, "Nowy", "10", payer, all_ids(members), "2026-11-25"
    )
    titles = [row[2] for row in database.get_group_expenses(group_id)]
    assert titles == ["Nowy", "Stary"]


def test_get_group_expenses_only_for_given_group(trip_group):
    group_id, members = trip_group
    other_id = database.create_group("Mieszkanie", ["Darek", "Ela"])
    database.add_group_expense(
        group_id, "Nocleg", "300", members["Ania"], all_ids(members), "2026-11-20"
    )
    assert database.get_group_expenses(other_id) == []


@pytest.mark.parametrize(
    ("title", "amount", "date_str"),
    [
        ("   ", "10", "2026-11-20"),
        ("Zakupy", "abc", "2026-11-20"),
        ("Zakupy", "0", "2026-11-20"),
        ("Zakupy", "-5", "2026-11-20"),
        ("Zakupy", "0.001", "2026-11-20"),
        ("Zakupy", "NaN", "2026-11-20"),
        ("Zakupy", "Infinity", "2026-11-20"),
        ("Zakupy", "10", "20-11-2026"),
    ],
)
def test_add_group_expense_rejects_invalid_input(trip_group, title, amount, date_str):
    group_id, members = trip_group
    with pytest.raises(ValueError):
        database.add_group_expense(
            group_id, title, amount, members["Ania"], all_ids(members), date_str
        )
    assert database.get_group_expenses(group_id) == []


def test_add_group_expense_rejects_empty_participants(trip_group):
    group_id, members = trip_group
    with pytest.raises(ValueError):
        database.add_group_expense(
            group_id, "Zakupy", "10", members["Ania"], [], "2026-11-20"
        )


def test_add_group_expense_rejects_payer_from_other_group(trip_group):
    group_id, members = trip_group
    other_id = database.create_group("Mieszkanie", ["Darek", "Ela"])
    outsider_id = database.get_group_members(other_id)[0][0]
    with pytest.raises(ValueError):
        database.add_group_expense(
            group_id, "Zakupy", "10", outsider_id, all_ids(members), "2026-11-20"
        )


def test_add_group_expense_rejects_participant_from_other_group(trip_group):
    group_id, members = trip_group
    other_id = database.create_group("Mieszkanie", ["Darek", "Ela"])
    outsider_id = database.get_group_members(other_id)[0][0]
    with pytest.raises(ValueError):
        database.add_group_expense(
            group_id,
            "Zakupy",
            "10",
            members["Ania"],
            [members["Ania"], outsider_id],
            "2026-11-20",
        )


# ---------- delete_group_expense / delete_group ----------


def test_delete_group_expense_removes_expense_and_shares(trip_group, temp_db):
    group_id, members = trip_group
    expense_id = database.add_group_expense(
        group_id, "Nocleg", "300", members["Ania"], all_ids(members), "2026-11-20"
    )
    database.delete_group_expense(expense_id)

    assert database.get_group_expenses(group_id) == []
    conn = sqlite3.connect(temp_db)
    shares_left = conn.execute("SELECT COUNT(*) FROM group_expense_shares").fetchone()[
        0
    ]
    conn.close()
    assert shares_left == 0


def test_delete_group_removes_its_expenses(trip_group, temp_db):
    group_id, members = trip_group
    database.add_group_expense(
        group_id, "Nocleg", "300", members["Ania"], all_ids(members), "2026-11-20"
    )
    database.delete_group(group_id)

    conn = sqlite3.connect(temp_db)
    expenses_left = conn.execute("SELECT COUNT(*) FROM group_expenses").fetchone()[0]
    shares_left = conn.execute("SELECT COUNT(*) FROM group_expense_shares").fetchone()[
        0
    ]
    conn.close()
    assert (expenses_left, shares_left) == (0, 0)
    assert database.get_all_groups() == []


# ---------- get_group_balances ----------


def test_get_group_balances_without_expenses_are_zero(trip_group):
    group_id, _members = trip_group
    balances = [
        (name, balance) for _id, name, balance in database.get_group_balances(group_id)
    ]
    assert balances == [("Ania", 0), ("Bartek", 0), ("Celina", 0)]


def test_get_group_balances_after_expenses(trip_group):
    group_id, members = trip_group
    # Ania płaci 90 zł za wszystkich, Bartek płaci 20 zł za siebie i Celinę.
    database.add_group_expense(
        group_id, "Zakupy", "90", members["Ania"], all_ids(members), "2026-11-20"
    )
    database.add_group_expense(
        group_id,
        "Bilety",
        "20",
        members["Bartek"],
        [members["Bartek"], members["Celina"]],
        "2026-11-21",
    )
    balances = {
        name: balance for _id, name, balance in database.get_group_balances(group_id)
    }
    assert balances == {"Ania": 6000, "Bartek": -2000, "Celina": -4000}
    assert sum(balances.values()) == 0
