import pytest

from settlement import compute_balances, minimize_transfers, split_equally

# ---------- split_equally ----------


def test_split_equally_divides_evenly():
    assert split_equally(9000, [1, 2, 3]) == {1: 3000, 2: 3000, 3: 3000}


def test_split_equally_gives_leftover_grosze_to_first_members():
    assert split_equally(100, [1, 2, 3]) == {1: 34, 2: 33, 3: 33}
    assert split_equally(1001, [5, 7, 9, 11]) == {5: 251, 7: 250, 9: 250, 11: 250}


def test_split_equally_shares_always_sum_to_amount():
    for amount in range(1, 500):
        for people in range(1, 8):
            shares = split_equally(amount, list(range(people)))
            assert sum(shares.values()) == amount


def test_split_equally_single_person_gets_everything():
    assert split_equally(4550, [3]) == {3: 4550}


@pytest.mark.parametrize("amount", [0, -100])
def test_split_equally_rejects_non_positive_amount(amount):
    with pytest.raises(ValueError):
        split_equally(amount, [1, 2])


def test_split_equally_rejects_empty_member_list():
    with pytest.raises(ValueError):
        split_equally(100, [])


def test_split_equally_rejects_duplicate_members():
    with pytest.raises(ValueError):
        split_equally(100, [1, 1])


# ---------- compute_balances ----------


def test_compute_balances_single_expense():
    # Osoba 1 płaci 90 zł za trzy osoby.
    expenses = [(1, {1: 3000, 2: 3000, 3: 3000})]
    assert compute_balances([1, 2, 3], expenses) == {1: 6000, 2: -3000, 3: -3000}


def test_compute_balances_multiple_expenses_cancel_out():
    expenses = [
        (1, {1: 5000, 2: 5000}),
        (2, {1: 5000, 2: 5000}),
    ]
    assert compute_balances([1, 2], expenses) == {1: 0, 2: 0}


def test_compute_balances_member_without_expenses_has_zero():
    expenses = [(1, {1: 1000, 2: 1000})]
    assert compute_balances([1, 2, 3], expenses) == {1: 1000, 2: -1000, 3: 0}


def test_compute_balances_payer_not_in_split():
    # Osoba 1 płaci za osoby 2 i 3, sama nie korzysta.
    expenses = [(1, {2: 2500, 3: 2500})]
    assert compute_balances([1, 2, 3], expenses) == {1: 5000, 2: -2500, 3: -2500}


def test_compute_balances_always_sum_to_zero():
    expenses = [
        (1, split_equally(10001, [1, 2, 3])),
        (2, split_equally(333, [2, 3])),
        (3, split_equally(7, [1, 2, 3, 4])),
    ]
    assert sum(compute_balances([1, 2, 3, 4], expenses).values()) == 0


def test_compute_balances_rejects_unknown_payer():
    with pytest.raises(ValueError):
        compute_balances([1, 2], [(9, {1: 100})])


def test_compute_balances_rejects_unknown_member_in_shares():
    with pytest.raises(ValueError):
        compute_balances([1, 2], [(1, {9: 100})])


# ---------- minimize_transfers ----------


def apply_transfers(balances, transfers):
    result = dict(balances)
    for debtor, creditor, amount in transfers:
        result[debtor] += amount
        result[creditor] -= amount
    return result


def test_minimize_transfers_nothing_to_settle():
    assert minimize_transfers({1: 0, 2: 0}) == []
    assert minimize_transfers({}) == []


def test_minimize_transfers_two_people():
    assert minimize_transfers({1: 5000, 2: -5000}) == [(2, 1, 5000)]


def test_minimize_transfers_one_creditor_many_debtors():
    transfers = minimize_transfers({1: 6000, 2: -3000, 3: -3000})
    assert transfers == [(2, 1, 3000), (3, 1, 3000)]


def test_minimize_transfers_largest_debtor_pays_largest_creditor_first():
    balances = {1: 7000, 2: 1000, 3: -6000, 4: -2000}
    assert minimize_transfers(balances) == [(3, 1, 6000), (4, 1, 1000), (4, 2, 1000)]


def test_minimize_transfers_settles_everything_with_at_most_n_minus_1_transfers():
    balances = {1: 1234, 2: -500, 3: 2000, 4: -2734, 5: 0, 6: -1, 7: 1}
    transfers = minimize_transfers(balances)
    assert all(amount > 0 for _debtor, _creditor, amount in transfers)
    assert all(value == 0 for value in apply_transfers(balances, transfers).values())
    assert len(transfers) <= len(balances) - 1


def test_minimize_transfers_rejects_unbalanced_input():
    with pytest.raises(ValueError):
        minimize_transfers({1: 100, 2: -50})
