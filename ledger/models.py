from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class ExpenseGroup(models.Model):
    CURRENCY_CHOICES = [
        ('INR', 'INR (₹)'),
        ('USD', 'USD ($)'),
        ('EUR', 'EUR (€)'),
        ('GBP', 'GBP (£)'),
    ]

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default='INR')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_expense_groups',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.currency})'

    @property
    def currency_symbol(self):
        return {'INR': '₹', 'USD': '$', 'EUR': '€', 'GBP': '£'}.get(self.currency, self.currency)


class GroupMembership(models.Model):
    ROLE_ADMIN = 'ADMIN'
    ROLE_MEMBER = 'MEMBER'
    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Admin'),
        (ROLE_MEMBER, 'Member'),
    ]

    group = models.ForeignKey(ExpenseGroup, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='group_memberships')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['group', 'user'], name='uniq_group_user'),
        ]
        ordering = ['joined_at']

    def __str__(self):
        return f'{self.user.username} in {self.group.name} ({self.role})'


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=32, default='bi-tag')

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Expense(models.Model):
    SPLIT_EQUAL = 'EQUAL'
    SPLIT_PERCENTAGE = 'PERCENTAGE'
    SPLIT_EXACT = 'EXACT'
    SPLIT_CHOICES = [
        (SPLIT_EQUAL, 'Equal'),
        (SPLIT_PERCENTAGE, 'Percentage'),
        (SPLIT_EXACT, 'Exact Amounts'),
    ]

    group = models.ForeignKey(ExpenseGroup, on_delete=models.CASCADE, related_name='expenses')
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='paid_expenses',
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='expenses')
    title = models.CharField(max_length=180)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    split_type = models.CharField(max_length=12, choices=SPLIT_CHOICES, default=SPLIT_EQUAL)
    expense_date = models.DateField()
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_expenses',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reverses = models.OneToOneField(
        'self',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='reversed_by',
    )
    is_voided = models.BooleanField(default=False)

    class Meta:
        ordering = ['-expense_date', '-created_at']
        indexes = [
            models.Index(fields=['group', 'expense_date'], name='idx_expense_group_date'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(amount=Decimal('0.00')),
                name='expense_amount_nonzero',
            ),
        ]

    def __str__(self):
        return f'{self.title} ({self.amount})'

    @property
    def is_reversal(self):
        return self.reverses_id is not None


class ExpenseSplit(models.Model):
    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name='splits')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='expense_splits')
    amount_owed = models.DecimalField(max_digits=12, decimal_places=2)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['expense', 'user'], name='uniq_expense_split_user'),
        ]

    def __str__(self):
        return f'{self.user.username} owes {self.amount_owed} on #{self.expense_id}'


class Settlement(models.Model):
    group = models.ForeignKey(ExpenseGroup, on_delete=models.CASCADE, related_name='settlements')
    payer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='settlements_sent',
    )
    payee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='settlements_received',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=255, blank=True)
    settled_at = models.DateField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_settlements',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reverses = models.OneToOneField(
        'self',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='reversed_by',
    )
    is_voided = models.BooleanField(default=False)

    class Meta:
        ordering = ['-settled_at', '-created_at']
        indexes = [
            models.Index(fields=['group', 'settled_at'], name='idx_settlement_group_date'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(payer=F('payee')),
                name='settlement_payer_not_payee',
            ),
            models.CheckConstraint(
                condition=~Q(amount=Decimal('0.00')),
                name='settlement_amount_nonzero',
            ),
        ]

    def __str__(self):
        return f'{self.payer.username} -> {self.payee.username}: {self.amount}'

    @property
    def is_reversal(self):
        return self.reverses_id is not None


class GroupTask(models.Model):
    group = models.ForeignKey(ExpenseGroup, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=200)
    is_completed = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_group_tasks',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_completed', '-created_at']

    def __str__(self):
        return f'[{"x" if self.is_completed else " "}] {self.title}'
