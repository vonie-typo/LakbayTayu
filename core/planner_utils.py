"""
Pure helpers for the trip planner (no Django imports, so they are easy to test).

* split_amount  - divide money fairly, to the centavo
* settle        - who owes whom, from a list of shared expenses
* budget_summary - estimated vs actual, per category
"""

from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal('0.00')
CENT = Decimal('0.01')


def to_money(value):
    """Decimal rounded to centavos, or None."""
    if value is None or value == '':
        return None
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def split_amount(amount, n):
    """Split `amount` into n shares that add up to exactly `amount` (extra centavos go to the first people)."""
    cents = int((Decimal(amount) * 100).to_integral_value(rounding=ROUND_HALF_UP))
    base, extra = divmod(cents, n)
    return [Decimal(base + (1 if i < extra else 0)) / 100 for i in range(n)]


def settle(member_ids, expenses):
    """
    member_ids: list of member ids, in display order.
    expenses:   list of (amount, paid_by_id, split_ids). An empty split_ids means everyone.
                Expenses with no amount or no payer are ignored.
    Returns (balances, transfers):
      balances  {member_id: Decimal}   positive = is owed money, negative = owes money
      transfers [(from_id, to_id, Decimal)]  a short list of payments that settles everyone
    """
    balance = {m: ZERO for m in member_ids}
    for amount, payer, split_ids in expenses:
        if amount is None or amount <= 0 or payer not in balance:
            continue
        wanted = set(split_ids or member_ids)
        people = [m for m in member_ids if m in wanted]
        if not people:
            continue
        for person, share in zip(people, split_amount(amount, len(people))):
            balance[person] -= share
        balance[payer] += amount

    creditors = [[b, m] for m, b in balance.items() if b > 0]
    debtors = [[-b, m] for m, b in balance.items() if b < 0]
    creditors.sort(key=lambda x: (-x[0], member_ids.index(x[1])))
    debtors.sort(key=lambda x: (-x[0], member_ids.index(x[1])))

    transfers = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        pay = min(debtors[i][0], creditors[j][0])
        if pay > 0:
            transfers.append((debtors[i][1], creditors[j][1], pay))
        debtors[i][0] -= pay
        creditors[j][0] -= pay
        if debtors[i][0] == 0:
            i += 1
        if creditors[j][0] == 0:
            j += 1
    return balance, transfers


def budget_summary(rows, categories, limit=None):
    """
    rows: list of (category, estimated, actual); actual may be None (not spent yet).
    Returns totals, one entry per category, and what is left of the budget limit.
    """
    by_cat = {c: {'estimated': ZERO, 'actual': ZERO} for c in categories}
    est_total = act_total = ZERO
    for category, estimated, actual in rows:
        slot = by_cat.setdefault(category, {'estimated': ZERO, 'actual': ZERO})
        slot['estimated'] += estimated or ZERO
        slot['actual'] += actual or ZERO
        est_total += estimated or ZERO
        act_total += actual or ZERO
    return {
        'estimated': est_total,
        'actual': act_total,
        'by_category': by_cat,
        'limit': limit,
        'remaining': (limit - act_total) if limit is not None else None,
        'projected_remaining': (limit - max(est_total, act_total)) if limit is not None else None,
    }
