from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .assistant import detect_group_theme
from .forms import AddMemberForm, ExpenseForm, GroupCreateForm, SettlementForm
from .models import Expense, ExpenseGroup, GroupMembership, GroupTask, Settlement
from .services import (
    ZERO,
    LedgerValidationError,
    create_expense,
    create_settlement,
    delete_group,
    get_group_net_balances,
    remove_group_member,
    simplify_debts,
    void_expense,
    void_settlement,
)


def get_member_group(group_id: int, user) -> ExpenseGroup:
    group = get_object_or_404(ExpenseGroup, id=group_id)
    if not GroupMembership.objects.filter(group=group, user=user).exists():
        raise PermissionDenied('You are not a member of this group.')
    return group


def require_group_admin(group: ExpenseGroup, user) -> None:
    if not GroupMembership.objects.filter(
        group=group, user=user, role=GroupMembership.ROLE_ADMIN
    ).exists():
        raise PermissionDenied('Only group admins can perform this action.')


@login_required
def dashboard_view(request):
    memberships = (
        GroupMembership.objects.filter(user=request.user)
        .select_related('group')
        .order_by('-group__created_at')
    )
    groups_data = []
    for m in memberships:
        balances = get_group_net_balances(m.group_id)
        my_balance = next((b['net_balance'] for b in balances if b['user_id'] == request.user.id), ZERO)
        total_spend = Expense.objects.filter(group=m.group).aggregate(total=Sum('amount'))['total'] or ZERO
        groups_data.append({
            'group': m.group,
            'role': m.role,
            'my_balance': my_balance,
            'total_spend': total_spend,
            'member_count': len(balances),
        })

    return render(request, 'ledger/dashboard.html', {'groups_data': groups_data})


@login_required
def group_create_view(request):
    if request.method == 'POST':
        form = GroupCreateForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                group = form.save(commit=False)
                group.created_by = request.user
                group.save()
                GroupMembership.objects.create(
                    group=group,
                    user=request.user,
                    role=GroupMembership.ROLE_ADMIN,
                )
            messages.success(request, f'Group "{group.name}" created.')
            return redirect('ledger:group_detail', group_id=group.id)
    else:
        form = GroupCreateForm()
    return render(request, 'ledger/group_form.html', {'form': form})


@login_required
def group_detail_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    balances = get_group_net_balances(group.id)
    transfers = simplify_debts(balances)
    my_balance = next((b['net_balance'] for b in balances if b['user_id'] == request.user.id), ZERO)
    total_spend = Expense.objects.filter(group=group).aggregate(total=Sum('amount'))['total'] or ZERO

    expenses = (
        Expense.objects.filter(group=group)
        .select_related('paid_by', 'category', 'reverses')
        .prefetch_related('splits__user')[:50]
    )
    settlements = (
        Settlement.objects.filter(group=group)
        .select_related('payer', 'payee', 'reverses')[:30]
    )

    member_form = AddMemberForm()
    is_admin = GroupMembership.objects.filter(
        group=group, user=request.user, role=GroupMembership.ROLE_ADMIN
    ).exists()
    theme = detect_group_theme(group.name, group.description)
    tasks = list(GroupTask.objects.filter(group=group))
    completed_tasks = sum(1 for t in tasks if t.is_completed)
    task_progress = int((completed_tasks / len(tasks)) * 100) if tasks else 0

    return render(request, 'ledger/group_detail.html', {
        'group': group,
        'balances': balances,
        'transfers': transfers,
        'my_balance': my_balance,
        'total_spend': total_spend,
        'expenses': expenses,
        'settlements': settlements,
        'member_form': member_form,
        'is_admin': is_admin,
        'theme': theme,
        'tasks': tasks,
        'completed_tasks': completed_tasks,
        'task_progress': task_progress,
    })


@login_required
@require_POST
def add_member_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    form = AddMemberForm(request.POST)
    if form.is_valid():
        user_to_add = form.cleaned_data['identifier']
        _, created = GroupMembership.objects.get_or_create(
            group=group,
            user=user_to_add,
            defaults={'role': GroupMembership.ROLE_MEMBER},
        )
        if created:
            messages.success(request, f'{user_to_add.username} added to {group.name}.')
        else:
            messages.info(request, f'{user_to_add.username} is already a member.')
    else:
        for err in form.errors.values():
            messages.error(request, err[0])
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
def add_expense_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    members_qs = User.objects.filter(group_memberships__group=group).order_by('username')

    if request.method == 'POST':
        form = ExpenseForm(request.POST, members_qs=members_qs)
        selected_ids = request.POST.getlist('participants')
        participants = list(members_qs.filter(id__in=selected_ids))
        raw_values = {}
        parse_error = None
        for u in participants:
            raw_str = request.POST.get(f'split_value_{u.id}', '').strip()
            if raw_str:
                try:
                    raw_values[u.id] = Decimal(raw_str)
                except InvalidOperation:
                    parse_error = f'Invalid split number for {u.username}.'
                    break

        if parse_error:
            messages.error(request, parse_error)
        elif form.is_valid():
            cd = form.cleaned_data
            try:
                create_expense(
                    group=group,
                    paid_by=cd['paid_by'],
                    category=cd['category'],
                    title=cd['title'],
                    amount=cd['amount'],
                    split_type=cd['split_type'],
                    expense_date=cd['expense_date'],
                    created_by=request.user,
                    participants=participants,
                    raw_values=raw_values,
                    notes=cd['notes'],
                )
                messages.success(request, f'Expense "{cd["title"]}" recorded.')
                return redirect('ledger:group_detail', group_id=group.id)
            except LedgerValidationError as exc:
                messages.error(request, str(exc))
    else:
        form = ExpenseForm(members_qs=members_qs, initial={'paid_by': request.user})

    return render(request, 'ledger/expense_form.html', {
        'group': group,
        'form': form,
        'members': list(members_qs),
    })


@login_required
@require_POST
def void_expense_view(request, group_id: int, expense_id: int):
    group = get_member_group(group_id, request.user)
    try:
        void_expense(expense_id=expense_id, group=group, actor=request.user)
        messages.success(request, 'Expense voided with an offsetting reversal entry.')
    except LedgerValidationError as exc:
        messages.error(request, str(exc))
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
def add_settlement_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    members_qs = User.objects.filter(group_memberships__group=group).order_by('username')

    if request.method == 'POST':
        form = SettlementForm(request.POST, members_qs=members_qs)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                create_settlement(
                    group=group,
                    payer=cd['payer'],
                    payee=cd['payee'],
                    amount=cd['amount'],
                    settled_at=cd['settled_at'],
                    created_by=request.user,
                    note=cd['note'],
                )
                messages.success(request, 'Settlement recorded.')
                return redirect('ledger:group_detail', group_id=group.id)
            except LedgerValidationError as exc:
                messages.error(request, str(exc))
    else:
        initial = {}
        if request.GET.get('payer'):
            initial['payer'] = request.GET['payer']
        if request.GET.get('payee'):
            initial['payee'] = request.GET['payee']
        if request.GET.get('amount'):
            initial['amount'] = request.GET['amount']
        form = SettlementForm(members_qs=members_qs, initial=initial)

    return render(request, 'ledger/settlement_form.html', {'group': group, 'form': form})


@login_required
@require_POST
def void_settlement_view(request, group_id: int, settlement_id: int):
    group = get_member_group(group_id, request.user)
    try:
        void_settlement(settlement_id=settlement_id, group=group, actor=request.user)
        messages.success(request, 'Settlement voided with an offsetting reversal entry.')
    except LedgerValidationError as exc:
        messages.error(request, str(exc))
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
@require_POST
def remove_member_view(request, group_id: int, user_id: int):
    group = get_member_group(group_id, request.user)
    require_group_admin(group, request.user)
    target_user = get_object_or_404(User, id=user_id)
    try:
        remove_group_member(group=group, target_user=target_user, actor=request.user)
        messages.success(request, f'{target_user.username} removed from {group.name}.')
    except LedgerValidationError as exc:
        messages.error(request, str(exc))
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
@require_POST
def delete_group_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    require_group_admin(group, request.user)
    group_name = group.name
    try:
        delete_group(group=group, actor=request.user)
        messages.success(request, f'Group "{group_name}" has been deleted.')
    except LedgerValidationError as exc:
        messages.error(request, str(exc))
        return redirect('ledger:group_detail', group_id=group.id)
    return redirect('ledger:dashboard')


@login_required
@require_POST
def add_task_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    title = request.POST.get('title', '').strip()
    if title:
        GroupTask.objects.create(group=group, title=title[:200], created_by=request.user)
        messages.success(request, 'To-do item added.')
    else:
        messages.error(request, 'To-do title cannot be empty.')
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
@require_POST
def toggle_task_view(request, group_id: int, task_id: int):
    group = get_member_group(group_id, request.user)
    task = get_object_or_404(GroupTask, id=task_id, group=group)
    task.is_completed = not task.is_completed
    task.save(update_fields=['is_completed'])
    return redirect('ledger:group_detail', group_id=group.id)


@login_required
@require_POST
def delete_task_view(request, group_id: int, task_id: int):
    group = get_member_group(group_id, request.user)
    task = get_object_or_404(GroupTask, id=task_id, group=group)
    task.delete()
    return redirect('ledger:group_detail', group_id=group.id)
