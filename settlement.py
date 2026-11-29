"""Logika rozliczeń grupowych: podział kwot, bilanse i lista przelewów.

Moduł nie zależy od bazy danych ani od interfejsu. Wszystkie kwoty są w groszach,
a osoby są identyfikowane przez id uczestnika grupy.
"""

from collections.abc import Iterable


def split_equally(amount_grosze: int, member_ids: list[int]) -> dict[int, int]:
    """Dzieli kwotę po równo między podane osoby.

    Grosze, które nie dzielą się równo, dostają po kolei pierwsze osoby z listy,
    więc suma udziałów zawsze jest równa kwocie. Przykład: 100 gr na 3 osoby
    daje udziały 34, 33, 33.
    """
    if amount_grosze <= 0:
        raise ValueError("Kwota musi być większa od zera.")
    if not member_ids:
        raise ValueError("Wybierz co najmniej jedną osobę do podziału kwoty.")
    if len(set(member_ids)) != len(member_ids):
        raise ValueError("Ta sama osoba nie może występować w podziale dwa razy.")

    base_share, remainder = divmod(amount_grosze, len(member_ids))
    return {
        member_id: base_share + (1 if index < remainder else 0)
        for index, member_id in enumerate(member_ids)
    }


def compute_balances(
    member_ids: Iterable[int],
    expenses: Iterable[tuple[int, dict[int, int]]],
) -> dict[int, int]:
    """Liczy bilans każdej osoby w groszach.

    `expenses` to pary (id płacącego, {id osoby: udział w groszach}).
    Bilans dodatni oznacza, że innym należy oddać tej osobie pieniądze,
    a ujemny, że ta osoba jest komuś winna.
    """
    balances = {member_id: 0 for member_id in member_ids}
    for payer_id, shares in expenses:
        if payer_id not in balances:
            raise ValueError(f"Płacący (id {payer_id}) nie należy do grupy.")
        balances[payer_id] += sum(shares.values())
        for member_id, share_grosze in shares.items():
            if member_id not in balances:
                raise ValueError(f"Osoba (id {member_id}) nie należy do grupy.")
            balances[member_id] -= share_grosze
    return balances


def minimize_transfers(balances: dict[int, int]) -> list[tuple[int, int, int]]:
    """Wylicza przelewy, które wyrównują wszystkie bilanse.

    Zwraca listę (id dłużnika, id wierzyciela, kwota w groszach). Największy
    dłużnik płaci największemu wierzycielowi, aż oba bilanse zejdą do zera.
    Każdy przelew zamyka bilans co najmniej jednej osoby, więc dla n osób
    przelewów jest najwyżej n - 1.
    """
    if sum(balances.values()) != 0:
        raise ValueError("Suma bilansów musi wynosić zero.")

    # Sortowanie po kwocie malejąco, a przy remisie po id, żeby wynik był zawsze ten sam.
    debtors = sorted(
        (
            [member_id, -balance]
            for member_id, balance in balances.items()
            if balance < 0
        ),
        key=lambda item: (-item[1], item[0]),
    )
    creditors = sorted(
        (
            [member_id, balance]
            for member_id, balance in balances.items()
            if balance > 0
        ),
        key=lambda item: (-item[1], item[0]),
    )

    transfers: list[tuple[int, int, int]] = []
    debtor_index = 0
    creditor_index = 0
    while debtor_index < len(debtors) and creditor_index < len(creditors):
        debtor = debtors[debtor_index]
        creditor = creditors[creditor_index]
        amount = min(debtor[1], creditor[1])
        transfers.append((debtor[0], creditor[0], amount))
        debtor[1] -= amount
        creditor[1] -= amount
        if debtor[1] == 0:
            debtor_index += 1
        if creditor[1] == 0:
            creditor_index += 1
    return transfers
