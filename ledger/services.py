from decimal import Decimal, ROUND_DOWN
from django.db import connection, transaction
from django.utils import timezone

from .models import Category, Expense, ExpenseGroup, ExpenseSplit, GroupMembership, Settlement


CENT = Decimal('0.01')
ZERO = Decimal('0.00')


class LedgerValidationError(Exception):
    """Raised when a ledger operation violates accounting or membership rules."""


def _quantize_cent(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_DOWN)


def _distribute_remainder(total: Decimal, base_amounts: list[Decimal]) -> list[Decimal]:
    """Distribute rounding remainder in 0.01 increments so sum(result) == total."""
    diff_cents = int(((total - sum(base_amounts)) / CENT).to_integral_value())
    adjusted = list(base_amounts)
    for idx in range(abs(diff_cents)):
        step = CENT if diff_cents > 0 else -CENT
        adjusted[idx % len(adjusted)] += step
    return adjusted


def compute_splits(
    amount: Decimal,
    split_type: str,
    participants: list,
    raw_values: dict[int, Decimal] | None = None,
) -> list[tuple]:
    """Return list of (user, amount_owed, percentage_or_none) summing exactly to amount."""
    if amount <= ZERO:
        raise LedgerValidationError('Expense amount must be greater than zero.')
    if not participants:
        raise LedgerValidationError('At least one participant must be selected.')

    raw_values = raw_values or {}

    if split_type == Expense.SPLIT_EQUAL:
        count = Decimal(len(participants))
        base = _quantize_cent(amount / count)
        amounts = _distribute_remainder(amount, [base] * len(participants))
        return [(user, amt, None) for user, amt in zip(participants, amounts)]

    if split_type == Expense.SPLIT_PERCENTAGE:
        percentages = []
        for user in participants:
            pct = raw_values.get(user.id, ZERO)
            if pct < ZERO:
                raise LedgerValidationError('Percentages cannot be negative.')
            percentages.append(pct.quantize(CENT))
        if sum(percentages) != Decimal('100.00'):
            raise LedgerValidationError(
                f'Percentages must sum to 100.00% (got {sum(percentages)}%).'
            )
        base_amounts = [_quantize_cent(amount * pct / Decimal('100')) for pct in percentages]
        amounts = _distribute_remainder(amount, base_amounts)
        return [(user, amt, pct) for user, amt, pct in zip(participants, amounts, percentages)]

    if split_type == Expense.SPLIT_EXACT:
        amounts = []
        for user in participants:
            val = raw_values.get(user.id, ZERO)
            if val < ZERO:
                raise LedgerValidationError('Exact split amounts cannot be negative.')
            amounts.append(val.quantize(CENT))
        if sum(amounts) != amount.quantize(CENT):
            raise LedgerValidationError(
                f'Exact amounts must sum to {amount:.2f} (got {sum(amounts):.2f}).'
            )
        return [(user, amt, None) for user, amt in zip(participants, amounts)]

    raise LedgerValidationError(f'Unsupported split type: {split_type}')


@transaction.atomic
def create_expense(
    *,
    group: ExpenseGroup,
    paid_by,
    category: Category,
    title: str,
    amount: Decimal,
    split_type: str,
    expense_date,
    created_by,
    participants: list,
    raw_values: dict[int, Decimal] | None = None,
    notes: str = '',
) -> Expense:
    """Validate membership and splits, then atomically record an immutable Expense."""
    member_ids = set(
        GroupMembership.objects.filter(group=group).values_list('user_id', flat=True)
    )
    if paid_by.id not in member_ids:
        raise LedgerValidationError('Payer must be a member of the group.')
    for user in participants:
        if user.id not in member_ids:
            raise LedgerValidationError(f'{user.username} is not a member of this group.')

    amount = Decimal(amount).quantize(CENT)
    split_rows = compute_splits(amount, split_type, participants, raw_values)

    expense = Expense.objects.create(
        group=group,
        paid_by=paid_by,
        category=category,
        title=title.strip(),
        amount=amount,
        split_type=split_type,
        expense_date=expense_date,
        notes=notes.strip(),
        created_by=created_by,
    )
    ExpenseSplit.objects.bulk_create([
        ExpenseSplit(expense=expense, user=user, amount_owed=amt, percentage=pct)
        for user, amt, pct in split_rows
    ])
    return expense


@transaction.atomic
def void_expense(*, expense_id: int, group: ExpenseGroup, actor) -> Expense:
    """Create an offsetting reversal entry instead of deleting or editing an Expense."""
    expense = (
        Expense.objects.select_for_update()
        .prefetch_related('splits')
        .filter(id=expense_id, group=group)
        .first()
    )
    if not expense:
        raise LedgerValidationError('Expense not found in this group.')
    if expense.is_reversal:
        raise LedgerValidationError('Cannot void a reversal entry.')
    if expense.is_voided or hasattr(expense, 'reversed_by'):
        raise LedgerValidationError('This expense has already been voided.')

    reversal = Expense.objects.create(
        group=group,
        paid_by=expense.paid_by,
        category=expense.category,
        title=f'[VOID] {expense.title}',
        amount=-expense.amount,
        split_type=expense.split_type,
        expense_date=timezone.localdate(),
        notes=f'Reversal of expense #{expense.id}',
        created_by=actor,
        reverses=expense,
    )
    ExpenseSplit.objects.bulk_create([
        ExpenseSplit(
            expense=reversal,
            user_id=split.user_id,
            amount_owed=-split.amount_owed,
            percentage=split.percentage,
        )
        for split in expense.splits.all()
    ])
    expense.is_voided = True
    expense.save(update_fields=['is_voided'])
    return reversal


@transaction.atomic
def create_settlement(
    *,
    group: ExpenseGroup,
    payer,
    payee,
    amount: Decimal,
    settled_at,
    created_by,
    note: str = '',
) -> Settlement:
    """Record a payment between two group members."""
    if payer.id == payee.id:
        raise LedgerValidationError('Payer and payee must be different users.')
    amount = Decimal(amount).quantize(CENT)
    if amount <= ZERO:
        raise LedgerValidationError('Settlement amount must be greater than zero.')

    member_ids = set(
        GroupMembership.objects.filter(group=group).values_list('user_id', flat=True)
    )
    if payer.id not in member_ids or payee.id not in member_ids:
        raise LedgerValidationError('Both payer and payee must belong to the group.')

    return Settlement.objects.create(
        group=group,
        payer=payer,
        payee=payee,
        amount=amount,
        settled_at=settled_at,
        note=note.strip(),
        created_by=created_by,
    )


@transaction.atomic
def void_settlement(*, settlement_id: int, group: ExpenseGroup, actor) -> Settlement:
    """Create an offsetting reversal for an existing Settlement."""
    settlement = (
        Settlement.objects.select_for_update()
        .filter(id=settlement_id, group=group)
        .first()
    )
    if not settlement:
        raise LedgerValidationError('Settlement not found in this group.')
    if settlement.is_reversal:
        raise LedgerValidationError('Cannot void a reversal settlement.')
    if settlement.is_voided or hasattr(settlement, 'reversed_by'):
        raise LedgerValidationError('This settlement has already been voided.')

    reversal = Settlement.objects.create(
        group=group,
        payer=settlement.payer,
        payee=settlement.payee,
        amount=-settlement.amount,
        settled_at=timezone.localdate(),
        note=f'Reversal of settlement #{settlement.id}',
        created_by=actor,
        reverses=settlement,
    )
    settlement.is_voided = True
    settlement.save(update_fields=['is_voided'])
    return reversal


def get_group_net_balances(group_id: int) -> list[dict]:
    """
    Compute each member's net balance directly in SQL using GROUP BY + COALESCE.
    net_balance = total_paid - total_owed + settlements_sent - settlements_received
    """
    sql = """
        SELECT
            u.id AS user_id,
            u.username AS username,
            COALESCE(NULLIF(TRIM(u.first_name || ' ' || u.last_name), ''), u.username) AS display_name,
            COALESCE(paid_tbl.total_paid, 0) AS total_paid,
            COALESCE(owed_tbl.total_owed, 0) AS total_owed,
            COALESCE(sent_tbl.total_sent, 0) AS settlements_sent,
            COALESCE(recv_tbl.total_recv, 0) AS settlements_received,
            (
                COALESCE(paid_tbl.total_paid, 0)
                - COALESCE(owed_tbl.total_owed, 0)
                + COALESCE(sent_tbl.total_sent, 0)
                - COALESCE(recv_tbl.total_recv, 0)
            ) AS net_balance
        FROM ledger_groupmembership gm
        INNER JOIN auth_user u ON u.id = gm.user_id
        LEFT JOIN (
            SELECT paid_by_id, SUM(amount) AS total_paid
            FROM ledger_expense
            WHERE group_id = %s
            GROUP BY paid_by_id
        ) paid_tbl ON paid_tbl.paid_by_id = u.id
        LEFT JOIN (
            SELECT es.user_id, SUM(es.amount_owed) AS total_owed
            FROM ledger_expensesplit es
            INNER JOIN ledger_expense e ON e.id = es.expense_id
            WHERE e.group_id = %s
            GROUP BY es.user_id
        ) owed_tbl ON owed_tbl.user_id = u.id
        LEFT JOIN (
            SELECT payer_id, SUM(amount) AS total_sent
            FROM ledger_settlement
            WHERE group_id = %s
            GROUP BY payer_id
        ) sent_tbl ON sent_tbl.payer_id = u.id
        LEFT JOIN (
            SELECT payee_id, SUM(amount) AS total_recv
            FROM ledger_settlement
            WHERE group_id = %s
            GROUP BY payee_id
        ) recv_tbl ON recv_tbl.payee_id = u.id
        WHERE gm.group_id = %s
        GROUP BY u.id, u.username, u.first_name, u.last_name,
                 paid_tbl.total_paid, owed_tbl.total_owed,
                 sent_tbl.total_sent, recv_tbl.total_recv
        ORDER BY net_balance DESC, u.username ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [group_id, group_id, group_id, group_id, group_id])
        rows = cursor.fetchall()

    results = []
    for row in rows:
        results.append({
            'user_id': row[0],
            'username': row[1],
            'display_name': row[2],
            'total_paid': Decimal(str(row[3])).quantize(CENT),
            'total_owed': Decimal(str(row[4])).quantize(CENT),
            'settlements_sent': Decimal(str(row[5])).quantize(CENT),
            'settlements_received': Decimal(str(row[6])).quantize(CENT),
            'net_balance': Decimal(str(row[7])).quantize(CENT),
        })
    return results


def simplify_debts(balances: list[dict]) -> list[dict]:
    """
    Greedy min-cash-flow algorithm: match largest creditor with largest debtor
    to minimize the number of settlement transfers required.
    """
    creditors = []
    debtors = []

    for item in balances:
        bal = item['net_balance']
        if bal > ZERO:
            creditors.append([item['user_id'], item['username'], item['display_name'], bal])
        elif bal < ZERO:
            debtors.append([item['user_id'], item['username'], item['display_name'], -bal])

    creditors.sort(key=lambda x: x[3], reverse=True)
    debtors.sort(key=lambda x: x[3], reverse=True)

    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        debtor = debtors[i]
        creditor = creditors[j]
        transfer_amount = min(debtor[3], creditor[3]).quantize(CENT)

        if transfer_amount > ZERO:
            transfers.append({
                'from_user_id': debtor[0],
                'from_username': debtor[1],
                'from_display': debtor[2],
                'to_user_id': creditor[0],
                'to_username': creditor[1],
                'to_display': creditor[2],
                'amount': transfer_amount,
            })

        debtor[3] -= transfer_amount
        creditor[3] -= transfer_amount

        if debtor[3] <= ZERO:
            i += 1
        if creditor[3] <= ZERO:
            j += 1

    return transfers


@transaction.atomic
def remove_group_member(*, group: ExpenseGroup, target_user, actor) -> None:
    """Remove a member from a group if actor is ADMIN and target has a zero net balance."""
    actor_membership = GroupMembership.objects.filter(group=group, user=actor).first()
    if not actor_membership or actor_membership.role != GroupMembership.ROLE_ADMIN:
        raise LedgerValidationError('Only group admins can remove members.')

    target_membership = GroupMembership.objects.filter(group=group, user=target_user).first()
    if not target_membership:
        raise LedgerValidationError('User is not a member of this group.')

    if target_user.id == actor.id:
        raise LedgerValidationError('You cannot remove yourself from the group.')

    if target_membership.role == GroupMembership.ROLE_ADMIN:
        admin_count = GroupMembership.objects.filter(
            group=group, role=GroupMembership.ROLE_ADMIN
        ).count()
        if admin_count <= 1:
            raise LedgerValidationError('Cannot remove the last group admin.')

    balances = get_group_net_balances(group.id)
    target_bal = next((b['net_balance'] for b in balances if b['user_id'] == target_user.id), ZERO)
    if target_bal != ZERO:
        raise LedgerValidationError(
            f'Cannot remove {target_user.username} with an unsettled balance ({target_bal}). '
            'Settle or void their transactions first.'
        )

    target_membership.delete()


@transaction.atomic
def delete_group(*, group: ExpenseGroup, actor) -> None:
    """Delete a group and all its ledger records; only group ADMINs are permitted."""
    actor_membership = GroupMembership.objects.filter(group=group, user=actor).first()
    if not actor_membership or actor_membership.role != GroupMembership.ROLE_ADMIN:
        raise LedgerValidationError('Only group admins can delete this group.')

    # Delete reversal entries first so self-referential PROTECT constraints do not block cascade
    Expense.objects.filter(group=group, reverses__isnull=False).delete()
    Settlement.objects.filter(group=group, reverses__isnull=False).delete()
    group.delete()
