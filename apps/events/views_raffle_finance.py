from .raffle_results import eligible_tickets
from .raffle_selection import selected_raffle, selected_raffle_or_404
"""The raffle view reads the same ledger as the event's general finance."""
import csv
from urllib.parse import urlencode
from django.db.models import Q, Sum
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404,render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from apps.core.permissions import management_required
from apps.core.utils import cents_to_reais,escape_csv_cell,log_audit
from apps.finance.models import FinancialEntry,FinancialEntryKind as K,Expense,ExpenseStatus
from apps.finance.entry_actions import attach_entry_actions
from apps.reporting.forms import DateRangeForm
from apps.reporting.selectors import in_period, event_timezone
from apps.checkout.models import Order
from .models_raffles import MotorcycleRaffle
from .raffle_sales import seller_summaries


@management_required
@never_cache
@require_GET
def raffle_finance(request,event_id):
    event=request.management_event
    raffle=selected_raffle_or_404(request,event)
    form=DateRangeForm(request.GET)
    valid=form.is_valid()
    event_tz=event_timezone(event)
    # Lançamentos deste sorteio; os antigos sem sorteio marcado ficam com o sorteio principal (adulto).
    loose=Q(kind__in=[K.RECEITA_SORTEIO,K.ESTORNO_SORTEIO],raffle__isnull=True) if event.motorcycle_raffle and raffle.pk==event.motorcycle_raffle.pk else Q(pk__in=[])
    entries=FinancialEntry.objects.filter(event=event).filter(Q(raffle=raffle)|loose)
    expenses=Expense.objects.filter(event=event,raffle=raffle,status=ExpenseStatus.PENDING)
    if valid:
        start,end=form.cleaned_data['date_start'],form.cleaned_data['date_end']
        entries=in_period(entries,'recognized_at',start,end,tz=event_tz)
        expenses=in_period(expenses,'due_at',start,end,date_field=True)
    else:
        entries=entries.none();expenses=expenses.none()
    if request.GET.get('export')=='csv' and valid:
        response=HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition']=f'attachment; filename="financeiro-sorteio-{event.slug}.csv"'
        response.write('\ufeff')
        writer=csv.writer(response,delimiter=';')
        writer.writerow(['Data','Tipo','Descrição','Valor (R$)','Referência'])
        for entry in entries.order_by('recognized_at','pk').iterator():
            writer.writerow([entry.recognized_at.isoformat(),entry.get_kind_display(),escape_csv_cell(entry.description),
                cents_to_reais(entry.amount_cents_signed),escape_csv_cell(entry.source_reference)])
        log_audit(actor=request.user,event_id=event.pk,action='RAFFLE_FINANCE_EXPORTED',entity_type='MotorcycleRaffle',entity_id=raffle.pk,request=request)
        return response
    values=entries.aggregate(received=Sum('amount_cents_signed',filter=Q(kind=K.RECEITA_SORTEIO)),
        refunds=Sum('amount_cents_signed',filter=Q(kind=K.ESTORNO_SORTEIO)),
        fees=Sum('amount_cents_signed',filter=Q(kind=K.TAXA_MERCADO_PAGO)),
        costs=Sum('amount_cents_signed',filter=Q(kind=K.DESPESA)),net=Sum('amount_cents_signed'))
    totals={key:cents_to_reais(-(value or 0) if key in ['refunds','costs','fees'] else (value or 0)) for key,value in values.items()}
    pending_cents=expenses.aggregate(n=Sum('amount_cents'))['n'] or 0
    net_cents=values['net'] or 0
    balance_after_payables_cents=net_cents-pending_cents
    totals.update(pending=cents_to_reais(pending_cents),net_cents=net_cents,
        balance_after_payables_cents=balance_after_payables_cents,
        balance_after_payables=cents_to_reais(balance_after_payables_cents))
    page=Paginator(entries.order_by('-recognized_at','-pk'),30).get_page(request.GET.get('page'))
    page.object_list=attach_entry_actions(page.object_list,event)
    return render(request,'gestao/raffles/finance.html',{'event':event,'event_tz':event_tz,'raffle':raffle,'totals':totals,'date_form':form,
        'page_obj':page,
        'digital_count':eligible_tickets(raffle).filter(source='REGISTRATION').count(),
        'paper_sold':eligible_tickets(raffle).filter(source='PAPER').count(),
        'online_count':eligible_tickets(raffle).filter(source='ONLINE').count(),
        'seller_count':eligible_tickets(raffle).filter(source='SELLER').count(),
        'seller_pending':sum(max(0,s.pending_cents) for s in seller_summaries(raffle)),
        'orders_page':Paginator(Order.objects.filter(event=event,lines__raffle=raffle).distinct().order_by('-created_at','-pk'),20).get_page(request.GET.get('orders_page')),
        'filter_query':urlencode({k:v.isoformat() for k,v in form.cleaned_data.items() if v}) if valid else ''},status=200 if valid else 400)
