import csv
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.db import connection
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ledger.models import Expense, ExpenseGroup, Settlement
from ledger.services import CENT, ZERO, get_group_net_balances, simplify_debts


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return start, end


def get_monthly_category_breakdown(group_id: int, year: int, month: int) -> dict:
    """SQL GROUP BY + HAVING query for monthly spending by category."""
    start_date, end_date = _month_bounds(year, month)
    sql = """
        SELECT
            c.id,
            c.name,
            c.icon,
            COUNT(e.id) AS tx_count,
            COALESCE(SUM(e.amount), 0) AS total_amount
        FROM ledger_category c
        INNER JOIN ledger_expense e ON e.category_id = c.id
        WHERE e.group_id = %s
          AND e.expense_date >= %s
          AND e.expense_date < %s
        GROUP BY c.id, c.name, c.icon
        HAVING COALESCE(SUM(e.amount), 0) != 0
        ORDER BY total_amount DESC, c.name ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [group_id, start_date, end_date])
        rows = cursor.fetchall()

    categories = []
    grand_total = ZERO
    for row in rows:
        amt = Decimal(str(row[4])).quantize(CENT)
        grand_total += amt
        categories.append({
            'category_id': row[0],
            'name': row[1],
            'icon': row[2],
            'tx_count': row[3],
            'total_amount': amt,
            'pct': Decimal('0.0'),
        })

    if grand_total > ZERO:
        for cat in categories:
            cat['pct'] = ((cat['total_amount'] / grand_total) * Decimal('100')).quantize(Decimal('0.1'))

    return {
        'categories': categories,
        'grand_total': grand_total,
        'start_date': start_date,
        'end_date': end_date,
    }


def get_member_monthly_summary(group_id: int, year: int, month: int) -> list[dict]:
    """SQL summary of each member's paid vs owed amounts for a given month."""
    start_date, end_date = _month_bounds(year, month)
    sql = """
        SELECT
            u.username,
            COALESCE(paid_tbl.paid, 0) AS paid,
            COALESCE(owed_tbl.owed, 0) AS owed
        FROM ledger_groupmembership gm
        INNER JOIN auth_user u ON u.id = gm.user_id
        LEFT JOIN (
            SELECT paid_by_id, SUM(amount) AS paid
            FROM ledger_expense
            WHERE group_id = %s AND expense_date >= %s AND expense_date < %s
            GROUP BY paid_by_id
        ) paid_tbl ON paid_tbl.paid_by_id = u.id
        LEFT JOIN (
            SELECT es.user_id, SUM(es.amount_owed) AS owed
            FROM ledger_expensesplit es
            INNER JOIN ledger_expense e ON e.id = es.expense_id
            WHERE e.group_id = %s AND e.expense_date >= %s AND e.expense_date < %s
            GROUP BY es.user_id
        ) owed_tbl ON owed_tbl.user_id = u.id
        WHERE gm.group_id = %s
        ORDER BY paid DESC, u.username ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [group_id, start_date, end_date, group_id, start_date, end_date, group_id])
        rows = cursor.fetchall()

    return [
        {
            'username': row[0],
            'paid': Decimal(str(row[1])).quantize(CENT),
            'owed': Decimal(str(row[2])).quantize(CENT),
        }
        for row in rows
    ]


def export_group_csv(group: ExpenseGroup, start_date=None, end_date=None) -> HttpResponse:
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{group.name.lower().replace(" ", "_")}_statement.csv"'
    writer = csv.writer(response)
    writer.writerow(['Type', 'Date', 'Title / Note', 'Category', 'Paid By / Payer', 'Payee / Split Type', 'Amount', 'Status'])

    expenses = Expense.objects.filter(group=group).select_related('category', 'paid_by')
    settlements = Settlement.objects.filter(group=group).select_related('payer', 'payee')
    if start_date:
        expenses = expenses.filter(expense_date__gte=start_date)
        settlements = settlements.filter(settled_at__gte=start_date)
    if end_date:
        expenses = expenses.filter(expense_date__lte=end_date)
        settlements = settlements.filter(settled_at__lte=end_date)

    for exp in expenses:
        status = 'Reversal' if exp.is_reversal else ('Voided' if exp.is_voided else 'Active')
        writer.writerow([
            'Expense',
            exp.expense_date.isoformat(),
            exp.title,
            exp.category.name,
            exp.paid_by.username,
            exp.get_split_type_display(),
            f'{exp.amount:.2f}',
            status,
        ])

    for st in settlements:
        status = 'Reversal' if st.is_reversal else ('Voided' if st.is_voided else 'Active')
        writer.writerow([
            'Settlement',
            st.settled_at.isoformat(),
            st.note or 'Settlement payment',
            '-',
            st.payer.username,
            st.payee.username,
            f'{st.amount:.2f}',
            status,
        ])

    return response


def export_group_pdf(group: ExpenseGroup, start_date=None, end_date=None) -> HttpResponse:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=f'{group.name} Statement')
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f'SplitLedger Statement: {group.name} ({group.currency})', styles['Title']))
    elements.append(Spacer(1, 10))

    balances = get_group_net_balances(group.id)
    transfers = simplify_debts(balances)

    # Balances Table
    elements.append(Paragraph('Member Net Balances', styles['Heading2']))
    bal_data = [['Member', 'Paid', 'Share', 'Settlements Net', 'Net Balance']]
    for b in balances:
        s_net = b['settlements_sent'] - b['settlements_received']
        bal_data.append([
            b['display_name'],
            f"{b['total_paid']:.2f}",
            f"{b['total_owed']:.2f}",
            f"{s_net:.2f}",
            f"{b['net_balance']:.2f}",
        ])
    bal_table = Table(bal_data, hAlign='LEFT')
    bal_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(bal_table)
    elements.append(Spacer(1, 14))

    # Simplified Settlements
    elements.append(Paragraph('Simplified Settlement Plan', styles['Heading2']))
    if transfers:
        tr_data = [['From', 'To', f'Amount ({group.currency})']]
        for t in transfers:
            tr_data.append([t['from_display'], t['to_display'], f"{t['amount']:.2f}"])
        tr_table = Table(tr_data, hAlign='LEFT')
        tr_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f766e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(tr_table)
    else:
        elements.append(Paragraph('All balances are settled!', styles['Normal']))
    elements.append(Spacer(1, 14))

    # Expenses Ledger
    elements.append(Paragraph('Expense Ledger', styles['Heading2']))
    expenses = Expense.objects.filter(group=group).select_related('category', 'paid_by')
    if start_date:
        expenses = expenses.filter(expense_date__gte=start_date)
    if end_date:
        expenses = expenses.filter(expense_date__lte=end_date)

    exp_data = [['Date', 'Title', 'Category', 'Paid By', 'Amount', 'Status']]
    for exp in expenses[:100]:
        status = 'Reversal' if exp.is_reversal else ('Voided' if exp.is_voided else 'Active')
        exp_data.append([
            exp.expense_date.isoformat(),
            exp.title[:32],
            exp.category.name,
            exp.paid_by.username,
            f"{exp.amount:.2f}",
            status,
        ])
    exp_table = Table(exp_data, hAlign='LEFT')
    exp_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(exp_table)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{group.name.lower().replace(" ", "_")}_statement.pdf"'
    return response
