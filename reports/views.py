from datetime import date

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from ledger.views import get_member_group

from .services import (
    export_group_csv,
    export_group_pdf,
    get_member_monthly_summary,
    get_monthly_category_breakdown,
)


@login_required
def monthly_analytics_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    today = timezone.localdate()

    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
        if not (1 <= month <= 12):
            month = today.month
    except ValueError:
        year, month = today.year, today.month

    breakdown = get_monthly_category_breakdown(group.id, year, month)
    member_summary = get_member_monthly_summary(group.id, year, month)

    months = [(m, date(2000, m, 1).strftime('%B')) for m in range(1, 13)]
    years = list(range(today.year - 3, today.year + 2))

    return render(request, 'reports/monthly_analytics.html', {
        'group': group,
        'year': year,
        'month': month,
        'months': months,
        'years': years,
        'breakdown': breakdown,
        'member_summary': member_summary,
    })


def _parse_date(val: str | None):
    if not val:
        return None
    try:
        return date.fromisoformat(val)
    except ValueError:
        return None


@login_required
def export_csv_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    start_date = _parse_date(request.GET.get('start'))
    end_date = _parse_date(request.GET.get('end'))
    return export_group_csv(group, start_date=start_date, end_date=end_date)


@login_required
def export_pdf_view(request, group_id: int):
    group = get_member_group(group_id, request.user)
    start_date = _parse_date(request.GET.get('start'))
    end_date = _parse_date(request.GET.get('end'))
    return export_group_pdf(group, start_date=start_date, end_date=end_date)
