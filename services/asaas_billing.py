"""Conciliação e controle de acesso das cobranças SaaS do Asaas.

Somente eventos autenticados e correlacionados a assinaturas locais podem alterar
uma assinatura. O ID do webhook é persistido na mesma transação das alterações.
"""
import calendar
import sqlite3
from datetime import date, datetime, timedelta, timezone


PAID = {'pago', 'recebido', 'confirmed'}
INVALID = {'estornado', 'chargeback', 'cancelado'}
PAYMENT_EVENTS = {
    'PAYMENT_CREATED': 'pendente', 'PAYMENT_UPDATED': 'pendente',
    'PAYMENT_CONFIRMED': 'pago', 'PAYMENT_RECEIVED': 'pago',
    'PAYMENT_OVERDUE': 'vencido', 'PAYMENT_DELETED': 'cancelado',
    'PAYMENT_REFUNDED': 'estornado', 'PAYMENT_PARTIALLY_REFUNDED': 'estornado',
    'PAYMENT_CHARGEBACK_REQUESTED': 'chargeback',
    'PAYMENT_CHARGEBACK_DISPUTE': 'chargeback',
    'PAYMENT_AWAITING_CHARGEBACK_REVERSAL': 'chargeback',
    'PAYMENT_CHARGEBACK_REVERSED': 'pago',
    'PAYMENT_CREDIT_CARD_CAPTURE_REFUSED': 'vencido',
}


def add_month(data):
    """Próximo período mensal sem perder o final do mês."""
    y, m = data.year, data.month + 1
    if m > 12:
        y, m = y + 1, 1
    return date(y, m, min(data.day, calendar.monthrange(y, m)[1]))


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def paid_until(cur, aid):
    """Último fim de ciclo financeiro confirmado e não estornado."""
    rows = cur.execute("""SELECT vencimento FROM pagamentos_saas
        WHERE assinatura_id=? AND lower(status) IN ('pago','recebido','confirmed')
        ORDER BY vencimento DESC""", (aid,)).fetchall()
    dates = [add_month(d) for (value,) in rows if (d := parse_date(value))]
    return max(dates) if dates else None


def _set_account(cur, assinatura, plano, status):
    cur.execute("""UPDATE assinaturas_saas SET plano_codigo=?, status=?,
        atualizado_em=CURRENT_TIMESTAMP WHERE id=?""", (plano, status, assinatura['id']))
    cur.execute("UPDATE usuarios SET plano_codigo=?, assinatura_status=? WHERE id=?",
                (plano, status, assinatura['usuario_id']))
    if assinatura['escola_id']:
        cur.execute("UPDATE escolas SET plano_codigo=? WHERE id=?",
                    (plano, assinatura['escola_id']))


def reconcile(cur, aid, today=None):
    """Reconcilia o plano com os comprovantes, inclusive estornos e atraso.

    Uma cobrança vencida de um ciclo novo não retira dias já pagos no ciclo
    anterior. Um evento antigo não pode reativar um acesso depois de estorno.
    """
    today = today or date.today()
    cur.row_factory = sqlite3.Row if hasattr(cur, 'row_factory') else None
    a = cur.execute('SELECT * FROM assinaturas_saas WHERE id=?', (aid,)).fetchone()
    if not a or (a['gateway'] or '').lower() != 'asaas' or a['isento']:
        return
    if a['status'] in ('cancelada', 'suspensa', 'isenta'):
        return
    until = paid_until(cur, aid)
    cur.execute('UPDATE assinaturas_saas SET pago_ate=? WHERE id=?',
                (until.isoformat() if until else None, aid))
    if a['cancelamento_agendado']:
        # Estorno posterior ao cancelamento não dá direito a dias estornados.
        trial_date = parse_date(a['teste_fim']) if a['status'] == 'trial' else None
        direito = max((d for d in (until, trial_date) if d), default=None)
        limite = direito.isoformat() if direito and direito > today else today.isoformat()
        if not a['acesso_ate'] or parse_date(a['acesso_ate']) > parse_date(limite):
            cur.execute('UPDATE assinaturas_saas SET acesso_ate=? WHERE id=?', (limite, aid))
        return
    if a['status'] == 'trial' and (d := parse_date(a['teste_fim'])) and today <= d:
        return
    if until and today < until:
        _set_account(cur, a, 'professor', 'ativa')
    elif a['plano_codigo'] == 'gratuito' and a['status'] == 'gratuita':
        # Usuário gratuito pode configurar cobrança sem perder recursos básicos.
        return
    else:
        _set_account(cur, a, 'professor', 'pendente')


def _resolve_subscription(cur, subscription_id, customer_id):
    if subscription_id:
        row = cur.execute("""SELECT * FROM assinaturas_saas
            WHERE gateway_subscription_id=? ORDER BY id DESC LIMIT 1""", (subscription_id,)).fetchone()
        if row:
            return row
    # Checkout hospedado gera a assinatura mais tarde, sem externalReference.
    # Relacione APENAS a um checkout de cartão pendente do mesmo cliente.
    if customer_id:
        return cur.execute("""SELECT * FROM assinaturas_saas
            WHERE gateway_customer_id=? AND gateway_checkout_id IS NOT NULL
              AND gateway_subscription_id IS NULL AND checkout_status IN ('aguardando','pago')
              AND COALESCE(cancelamento_agendado,0)=0
            ORDER BY id DESC LIMIT 1""", (customer_id,)).fetchone()
    return None


def process_event(db, event):
    """Processa o webhook dentro de uma transação; devolve True se conciliado.

    Eventos desconhecidos são ignorados. Eventos financeiros sem assinatura
    correspondente NÃO geram liberação via cliente genérico.
    """
    cur = db.cursor()
    cur.row_factory = sqlite3.Row
    event_id = str(event.get('id') or '').strip()
    event_name = str(event.get('event') or '').strip().upper()
    if not event_id or not event_name:
        raise ValueError('Identificação de webhook ausente.')
    db.execute('BEGIN IMMEDIATE')
    if cur.execute('SELECT 1 FROM asaas_webhook_eventos WHERE event_id=?', (event_id,)).fetchone():
        db.commit()
        return False
    known = False
    obj = event.get('checkout') or {}
    if event_name.startswith('CHECKOUT_') and event_name in ('CHECKOUT_CREATED','CHECKOUT_PAID','CHECKOUT_CANCELED','CHECKOUT_EXPIRED'):
        checkout_id = str(obj.get('id') or '')
        if checkout_id:
            row = cur.execute('SELECT * FROM assinaturas_saas WHERE gateway_checkout_id=?', (checkout_id,)).fetchone()
            if row:
                known = True
                status = {'CHECKOUT_CREATED':'aguardando','CHECKOUT_PAID':'pago',
                          'CHECKOUT_CANCELED':'cancelado','CHECKOUT_EXPIRED':'expirado'}[event_name]
                # Nunca reative checkout cancelado/expirado por evento atrasado.
                if row['checkout_status'] not in ('cancelado','expirado') or status in ('cancelado','expirado'):
                    cur.execute('UPDATE assinaturas_saas SET checkout_status=?, atualizado_em=CURRENT_TIMESTAMP WHERE id=?',
                                (status, row['id']))

    elif event_name.startswith('SUBSCRIPTION_') and event_name in (
            'SUBSCRIPTION_CREATED','SUBSCRIPTION_UPDATED','SUBSCRIPTION_INACTIVATED','SUBSCRIPTION_DELETED'):
        sub = event.get('subscription') or {}
        sub_id = str(sub.get('id') or '')
        customer = str(sub.get('customer') or '')
        reference = str(sub.get('externalReference') or '')
        row = None
        if reference.startswith('arkedu-assinatura-'):
            try:
                aid = int(reference.rsplit('-',1)[1])
                row = cur.execute('SELECT * FROM assinaturas_saas WHERE id=?', (aid,)).fetchone()
            except ValueError:
                pass
        if not row:
            row = _resolve_subscription(cur, sub_id, customer)
        if row and sub_id and (not row['gateway_subscription_id'] or row['gateway_subscription_id'] == sub_id):
            known = True
            if event_name in ('SUBSCRIPTION_INACTIVATED','SUBSCRIPTION_DELETED'):
                cur.execute('UPDATE assinaturas_saas SET renovacao_automatica=0 WHERE id=?', (row['id'],))
            else:
                billing = {'PIX':'pix','BOLETO':'boleto','CREDIT_CARD':'credit_card'}.get(str(sub.get('billingType') or '').upper())
                cur.execute("""UPDATE assinaturas_saas SET gateway='asaas', gateway_subscription_id=?,
                    gateway_customer_id=COALESCE(gateway_customer_id,?),
                    proxima_cobranca=COALESCE(?,proxima_cobranca),
                    metodo_pagamento=COALESCE(?,metodo_pagamento), atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                    (sub_id, customer or None, sub.get('nextDueDate'), billing, row['id']))

    elif event_name in PAYMENT_EVENTS:
        p = event.get('payment') or {}
        payment_id = str(p.get('id') or '')
        sub_id = str(p.get('subscription') or '')
        if payment_id:
            existing = cur.execute('SELECT * FROM pagamentos_saas WHERE gateway_payment_id=?', (payment_id,)).fetchone()
            row = cur.execute('SELECT * FROM assinaturas_saas WHERE id=?', (existing['assinatura_id'],)).fetchone() if existing else _resolve_subscription(cur, sub_id, str(p.get('customer') or ''))
            # Para proteger de colisão entre contas de clientes que têm mais de uma
            # assinatura, pagamentos sem subscription só são aceitos se já vinculados.
            if row and (existing or (sub_id and sub_id == row['gateway_subscription_id'])):
                known = True
                new_status = PAYMENT_EVENTS[event_name]
                if event_name in ('PAYMENT_CREATED','PAYMENT_UPDATED'):
                    new_status = {
                        'CONFIRMED':'pago','RECEIVED':'pago','RECEIVED_IN_CASH':'pago',
                        'OVERDUE':'vencido','REFUNDED':'estornado',
                        'CHARGEBACK_REQUESTED':'chargeback','DELETED':'cancelado',
                    }.get(str(p.get('status') or '').upper(),new_status)
                old_status = existing['status'] if existing else None
                # Eventos fora de ordem não retrocedem um pagamento já liquidado,
                # estornado ou cancelado para CREATED/OVERDUE.
                if old_status in PAID and new_status in ('pendente','vencido'):
                    new_status = old_status
                if old_status in INVALID and new_status in ('pendente','vencido'):
                    new_status = old_status
                if old_status == 'estornado' and new_status == 'pago' and event_name != 'PAYMENT_CHARGEBACK_REVERSED':
                    new_status = old_status
                billing = {'PIX':'pix','BOLETO':'boleto','CREDIT_CARD':'credit_card'}.get(str(p.get('billingType') or '').upper())
                if existing:
                    cur.execute("""UPDATE pagamentos_saas SET status=?,forma_pagamento=COALESCE(?,forma_pagamento),
                        vencimento=COALESCE(?,vencimento),invoice_url=COALESCE(?,invoice_url),
                        bank_slip_url=COALESCE(?,bank_slip_url),
                        pago_em=CASE WHEN ?='pago' THEN COALESCE(pago_em,CURRENT_TIMESTAMP) ELSE NULL END WHERE id=?""",
                        (new_status,billing,p.get('dueDate'),p.get('invoiceUrl'),p.get('bankSlipUrl'),new_status,existing['id']))
                else:
                    cur.execute("""INSERT INTO pagamentos_saas(assinatura_id,gateway,gateway_payment_id,forma_pagamento,
                        valor,status,vencimento,invoice_url,bank_slip_url,pago_em)
                        VALUES (?,?,?,?,?,?,?,?,?,CASE WHEN ?='pago' THEN CURRENT_TIMESTAMP ELSE NULL END)""",
                        (row['id'],'asaas',payment_id,billing,float(p.get('value') or 0),new_status,
                         p.get('dueDate'),p.get('invoiceUrl'),p.get('bankSlipUrl'),new_status))
                if sub_id and not row['gateway_subscription_id']:
                    cur.execute('UPDATE assinaturas_saas SET gateway_subscription_id=? WHERE id=?', (sub_id,row['id']))
                reconcile(cur, row['id'])
    # Persistir mesmo eventos de tipos irrelevantes para não repetir trabalho.
    cur.execute('INSERT INTO asaas_webhook_eventos(event_id,evento,conciliado) VALUES(?,?,?)',
                (event_id,event_name,int(known)))
    db.commit()
    return known
