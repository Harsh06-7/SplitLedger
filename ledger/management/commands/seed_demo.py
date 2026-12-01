from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from ledger.models import Category, Expense, ExpenseGroup, GroupMembership
from ledger.services import create_expense, create_settlement


class Command(BaseCommand):
    help = 'Seed demo users, group, expenses, and settlements for SplitLedger.'

    def handle(self, *args, **options):
        alice, _ = User.objects.get_or_create(
            username='alice',
            defaults={'email': 'alice@example.com', 'first_name': 'Alice'},
        )
        alice.set_password('password123')
        alice.save()

        bob, _ = User.objects.get_or_create(
            username='bob',
            defaults={'email': 'bob@example.com', 'first_name': 'Bob'},
        )
        bob.set_password('password123')
        bob.save()

        charlie, _ = User.objects.get_or_create(
            username='charlie',
            defaults={'email': 'charlie@example.com', 'first_name': 'Charlie'},
        )
        charlie.set_password('password123')
        charlie.save()

        group, created = ExpenseGroup.objects.get_or_create(
            name='Apartment 4B',
            defaults={
                'description': 'Shared rent, groceries, and utilities for Apartment 4B.',
                'currency': 'INR',
                'created_by': alice,
            },
        )
        for user, role in [
            (alice, GroupMembership.ROLE_ADMIN),
            (bob, GroupMembership.ROLE_MEMBER),
            (charlie, GroupMembership.ROLE_MEMBER),
        ]:
            GroupMembership.objects.get_or_create(group=group, user=user, defaults={'role': role})

        if created or not group.expenses.exists():
            today = timezone.localdate()
            rent_cat = Category.objects.get(slug='rent-housing')
            groc_cat = Category.objects.get(slug='groceries')
            util_cat = Category.objects.get(slug='utilities-internet')

            create_expense(
                group=group,
                paid_by=alice,
                category=rent_cat,
                title='Monthly Rent',
                amount=Decimal('30000.00'),
                split_type=Expense.SPLIT_PERCENTAGE,
                expense_date=today - timedelta(days=5),
                created_by=alice,
                participants=[alice, bob, charlie],
                raw_values={
                    alice.id: Decimal('40.00'),
                    bob.id: Decimal('35.00'),
                    charlie.id: Decimal('25.00'),
                },
            )
            create_expense(
                group=group,
                paid_by=bob,
                category=groc_cat,
                title='Weekly Groceries',
                amount=Decimal('2450.00'),
                split_type=Expense.SPLIT_EQUAL,
                expense_date=today - timedelta(days=3),
                created_by=bob,
                participants=[alice, bob, charlie],
            )
            create_expense(
                group=group,
                paid_by=charlie,
                category=util_cat,
                title='Fiber Internet & Electricity',
                amount=Decimal('3200.00'),
                split_type=Expense.SPLIT_EXACT,
                expense_date=today - timedelta(days=1),
                created_by=charlie,
                participants=[alice, bob, charlie],
                raw_values={
                    alice.id: Decimal('1200.00'),
                    bob.id: Decimal('1000.00'),
                    charlie.id: Decimal('1000.00'),
                },
            )
            create_settlement(
                group=group,
                payer=bob,
                payee=alice,
                amount=Decimal('5000.00'),
                settled_at=today,
                created_by=bob,
                note='Partial rent transfer',
            )

        self.stdout.write(self.style.SUCCESS(
            'Demo data ready! Users: alice, bob, charlie (password: password123)'
        ))
