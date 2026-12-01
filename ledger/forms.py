from decimal import Decimal
from django import forms
from django.contrib.auth.models import User
from django.utils import timezone

from .models import Category, Expense, ExpenseGroup, Settlement


class GroupCreateForm(forms.ModelForm):
    class Meta:
        model = ExpenseGroup
        fields = ('name', 'description', 'currency')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
        }


class AddMemberForm(forms.Form):
    identifier = forms.CharField(
        label='Username or Email',
        max_length=150,
        help_text='Enter an existing user\'s username or email address.',
    )

    def clean_identifier(self):
        val = self.cleaned_data['identifier'].strip()
        user = User.objects.filter(username__iexact=val).first() or User.objects.filter(email__iexact=val).first()
        if not user:
            raise forms.ValidationError('No user found with that username or email.')
        return user


class ExpenseForm(forms.Form):
    title = forms.CharField(max_length=180)
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    category = forms.ModelChoiceField(queryset=Category.objects.all())
    paid_by = forms.ModelChoiceField(queryset=User.objects.none())
    split_type = forms.ChoiceField(choices=Expense.SPLIT_CHOICES, initial=Expense.SPLIT_EQUAL)
    expense_date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 2}))

    def __init__(self, *args, members_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        if members_qs is not None:
            self.fields['paid_by'].queryset = members_qs


class SettlementForm(forms.Form):
    payer = forms.ModelChoiceField(queryset=User.objects.none())
    payee = forms.ModelChoiceField(queryset=User.objects.none())
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    settled_at = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    note = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, members_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        if members_qs is not None:
            self.fields['payer'].queryset = members_qs
            self.fields['payee'].queryset = members_qs
