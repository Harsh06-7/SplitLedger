from decimal import Decimal

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ledger.assistant import detect_group_theme
from ledger.models import Category, Expense, ExpenseGroup, GroupMembership, GroupTask, Settlement
from ledger.services import (
    ZERO,
    LedgerValidationError,
    compute_splits,
    create_expense,
    create_settlement,
    get_group_net_balances,
    simplify_debts,
    void_expense,
    void_settlement,
)


class LedgerCoreTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='pw')
        self.bob = User.objects.create_user(username='bob', password='pw')
        self.charlie = User.objects.create_user(username='charlie', password='pw')
        self.outsider = User.objects.create_user(username='outsider', password='pw')

        self.group = ExpenseGroup.objects.create(
            name='Trip Group',
            currency='USD',
            created_by=self.alice,
        )
        for u in (self.alice, self.bob, self.charlie):
            GroupMembership.objects.create(group=self.group, user=u)

        self.category = Category.objects.first()
        self.today = timezone.localdate()

    def test_equal_split_distributes_rounding_remainder(self):
        splits = compute_splits(
            Decimal('100.00'),
            Expense.SPLIT_EQUAL,
            [self.alice, self.bob, self.charlie],
        )
        amounts = [row[1] for row in splits]
        self.assertEqual(amounts, [Decimal('33.34'), Decimal('33.33'), Decimal('33.33')])
        self.assertEqual(sum(amounts), Decimal('100.00'))

    def test_percentage_and_exact_split_validation(self):
        with self.assertRaises(LedgerValidationError):
            compute_splits(
                Decimal('100.00'),
                Expense.SPLIT_PERCENTAGE,
                [self.alice, self.bob],
                {self.alice.id: Decimal('60.00'), self.bob.id: Decimal('30.00')},
            )

        with self.assertRaises(LedgerValidationError):
            compute_splits(
                Decimal('50.00'),
                Expense.SPLIT_EXACT,
                [self.alice, self.bob],
                {self.alice.id: Decimal('20.00'), self.bob.id: Decimal('20.00')},
            )

    def test_db_check_constraint_prevents_self_settlement(self):
        with self.assertRaises(IntegrityError):
            Settlement.objects.create(
                group=self.group,
                payer=self.alice,
                payee=self.alice,
                amount=Decimal('10.00'),
                settled_at=self.today,
                created_by=self.alice,
            )

    def test_sql_balances_and_debt_simplification(self):
        # Alice pays 90.00 split equally -> Alice +60, Bob -30, Charlie -30
        create_expense(
            group=self.group,
            paid_by=self.alice,
            category=self.category,
            title='Dinner',
            amount=Decimal('90.00'),
            split_type=Expense.SPLIT_EQUAL,
            expense_date=self.today,
            created_by=self.alice,
            participants=[self.alice, self.bob, self.charlie],
        )
        # Bob pays 30.00 for Charlie only -> Bob +30, Charlie -30
        # Net: Alice +60, Bob 0, Charlie -60
        create_expense(
            group=self.group,
            paid_by=self.bob,
            category=self.category,
            title='Taxi',
            amount=Decimal('30.00'),
            split_type=Expense.SPLIT_EXACT,
            expense_date=self.today,
            created_by=self.bob,
            participants=[self.charlie],
            raw_values={self.charlie.id: Decimal('30.00')},
        )

        balances = get_group_net_balances(self.group.id)
        by_user = {b['username']: b['net_balance'] for b in balances}
        self.assertEqual(by_user['alice'], Decimal('60.00'))
        self.assertEqual(by_user['bob'], Decimal('0.00'))
        self.assertEqual(by_user['charlie'], Decimal('-60.00'))
        self.assertEqual(sum(by_user.values()), ZERO)

        transfers = simplify_debts(balances)
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]['from_username'], 'charlie')
        self.assertEqual(transfers[0]['to_username'], 'alice')
        self.assertEqual(transfers[0]['amount'], Decimal('60.00'))

    def test_immutable_void_expense_and_settlement(self):
        exp = create_expense(
            group=self.group,
            paid_by=self.alice,
            category=self.category,
            title='Hotel',
            amount=Decimal('120.00'),
            split_type=Expense.SPLIT_EQUAL,
            expense_date=self.today,
            created_by=self.alice,
            participants=[self.alice, self.bob],
        )
        void_expense(expense_id=exp.id, group=self.group, actor=self.alice)
        with self.assertRaises(LedgerValidationError):
            void_expense(expense_id=exp.id, group=self.group, actor=self.alice)

        balances = get_group_net_balances(self.group.id)
        for b in balances:
            self.assertEqual(b['net_balance'], ZERO)

        st = create_settlement(
            group=self.group,
            payer=self.bob,
            payee=self.alice,
            amount=Decimal('25.00'),
            settled_at=self.today,
            created_by=self.bob,
        )
        void_settlement(settlement_id=st.id, group=self.group, actor=self.bob)
        balances_after = get_group_net_balances(self.group.id)
        for b in balances_after:
            self.assertEqual(b['net_balance'], ZERO)

    def test_permissions_and_exports(self):
        create_expense(
            group=self.group,
            paid_by=self.alice,
            category=self.category,
            title='Snacks',
            amount=Decimal('15.00'),
            split_type=Expense.SPLIT_EQUAL,
            expense_date=self.today,
            created_by=self.alice,
            participants=[self.alice, self.bob],
        )

        # Non-member blocked
        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.get(reverse('ledger:group_detail', args=[self.group.id])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('reports:export_csv', args=[self.group.id])).status_code,
            403,
        )

        # Member allowed + exports work
        self.client.force_login(self.alice)
        self.assertEqual(
            self.client.get(reverse('ledger:group_detail', args=[self.group.id])).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse('reports:monthly_analytics', args=[self.group.id])).status_code,
            200,
        )
        csv_resp = self.client.get(reverse('reports:export_csv', args=[self.group.id]))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])

        pdf_resp = self.client.get(reverse('reports:export_pdf', args=[self.group.id]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertIn('application/pdf', pdf_resp['Content-Type'])

    def test_add_expense_and_settlement_views_post(self):
        self.client.force_login(self.alice)
        exp_resp = self.client.post(
            reverse('ledger:add_expense', args=[self.group.id]),
            {
                'title': 'Coffee',
                'amount': '12.00',
                'category': self.category.id,
                'paid_by': self.alice.id,
                'split_type': Expense.SPLIT_EQUAL,
                'expense_date': self.today.isoformat(),
                'participants': [self.alice.id, self.bob.id],
            },
        )
        self.assertEqual(exp_resp.status_code, 302)
        self.assertTrue(Expense.objects.filter(group=self.group, title='Coffee').exists())

        set_resp = self.client.post(
            reverse('ledger:add_settlement', args=[self.group.id]),
            {
                'payer': self.bob.id,
                'payee': self.alice.id,
                'amount': '6.00',
                'settled_at': self.today.isoformat(),
                'note': 'Settled coffee',
            },
        )
        self.assertEqual(set_resp.status_code, 302)
        self.assertTrue(Settlement.objects.filter(group=self.group, note='Settled coffee').exists())

    def test_admin_can_remove_settled_member_and_delete_group(self):
        GroupMembership.objects.filter(group=self.group, user=self.alice).update(
            role=GroupMembership.ROLE_ADMIN
        )

        # Non-admin (bob) gets 403 on remove member and delete group
        self.client.force_login(self.bob)
        self.assertEqual(
            self.client.post(
                reverse('ledger:remove_member', args=[self.group.id, self.charlie.id])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse('ledger:delete_group', args=[self.group.id])
            ).status_code,
            403,
        )

        # Admin cannot remove member with unsettled balance
        exp = create_expense(
            group=self.group,
            paid_by=self.alice,
            category=self.category,
            title='Tickets',
            amount=Decimal('20.00'),
            split_type=Expense.SPLIT_EQUAL,
            expense_date=self.today,
            created_by=self.alice,
            participants=[self.alice, self.bob],
        )
        self.client.force_login(self.alice)
        self.client.post(reverse('ledger:remove_member', args=[self.group.id, self.bob.id]))
        self.assertTrue(GroupMembership.objects.filter(group=self.group, user=self.bob).exists())

        # Admin can remove charlie (0.00 balance)
        self.client.post(reverse('ledger:remove_member', args=[self.group.id, self.charlie.id]))
        self.assertFalse(GroupMembership.objects.filter(group=self.group, user=self.charlie).exists())

        # Void expense (creates reversal FK) then delete group cleanly
        void_expense(expense_id=exp.id, group=self.group, actor=self.alice)
        del_resp = self.client.post(reverse('ledger:delete_group', args=[self.group.id]))
        self.assertEqual(del_resp.status_code, 302)
        self.assertFalse(ExpenseGroup.objects.filter(id=self.group.id).exists())

    def test_destination_theme_ai_suggestions_and_todo_crud(self):
        goa_group = ExpenseGroup.objects.create(
            name='Goa Trip 2026',
            currency='INR',
            created_by=self.alice,
        )
        GroupMembership.objects.create(group=goa_group, user=self.alice, role=GroupMembership.ROLE_ADMIN)

        theme = detect_group_theme(goa_group.name)
        self.assertEqual(theme['theme_class'], 'theme-beach')
        self.assertTrue(any('Goa' in s['title'] for s in theme['suggestions']))

        # Non-member cannot add a task
        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.post(reverse('ledger:add_task', args=[goa_group.id]), {'title': 'Sunscreen'}).status_code,
            403,
        )

        # Member can add, toggle, and delete a task
        self.client.force_login(self.alice)
        self.client.post(reverse('ledger:add_task', args=[goa_group.id]), {'title': 'Pack SPF 50'})
        task = GroupTask.objects.get(group=goa_group, title='Pack SPF 50')
        self.assertFalse(task.is_completed)

        self.client.post(reverse('ledger:toggle_task', args=[goa_group.id, task.id]))
        task.refresh_from_db()
        self.assertTrue(task.is_completed)

        self.client.post(reverse('ledger:delete_task', args=[goa_group.id, task.id]))
        self.assertFalse(GroupTask.objects.filter(id=task.id).exists())
