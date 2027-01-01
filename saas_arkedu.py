"""Módulo SaaS da Plataforma Educacional.

Adiciona cadastro de professor autônomo, planos, assinaturas e limites sem
alterar o fluxo das instituições já existentes.
"""
from datetime import datetime, date, timedelta, timezone
import os
import sqlite3
import uuid
import re
import secrets
import hmac
import requests
from flask import flash, redirect, render_template, request, session, url_for, jsonify
from werkzeug.security import generate_password_hash
from services.asaas_billing import process_event, reconcile, paid_until, parse_date
from lgpd_security import descriptografar_cpf, validar_cpf
from services.plano_service import (
    obter_conta, assinatura_ativa, possui_recurso, motivo_recurso,
    verificar_limite, usa_marca_dagua, isencao_vigente, teste_vigente, dias_restantes_teste
)

PLANOS = {
    "gratuito": {
        "nome": "Gratuito", "valor": 0.0, "tipo": "professor",
        "limite_turmas": 1, "limite_alunos": 40, "limite_provas_mes": 1,
        "marca_dagua": 1, "suporte_prioritario": 0,
    },
    "professor": {
        "nome": "Professor", "valor": 39.90, "tipo": "professor",
        "limite_turmas": None, "limite_alunos": None, "limite_provas_mes": None,
        "marca_dagua": 0, "suporte_prioritario": 1,
    },
    "start": {
        "nome": "Start", "valor": 199.0, "tipo": "instituicao",
        "limite_turmas": None, "limite_alunos": 300, "limite_provas_mes": None,
        "marca_dagua": 0, "suporte_prioritario": 0,
    },
    "essencial": {
        "nome": "Essencial", "valor": 299.0, "tipo": "instituicao",
        "limite_turmas": None, "limite_alunos": 700, "limite_provas_mes": None,
        "marca_dagua": 0, "suporte_prioritario": 1,
    },
}


def _cols(cur, table):
    return {r[1] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()}


def migrar(conectar_banco):
    db = conectar_banco(); cur = db.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS planos_saas (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      codigo TEXT UNIQUE NOT NULL,
      nome TEXT NOT NULL,
      tipo_cliente TEXT NOT NULL,
      valor_mensal REAL NOT NULL DEFAULT 0,
      limite_turmas INTEGER,
      limite_alunos INTEGER,
      limite_provas_mes INTEGER,
      marca_dagua INTEGER NOT NULL DEFAULT 0,
      suporte_prioritario INTEGER NOT NULL DEFAULT 0,
      ativo INTEGER NOT NULL DEFAULT 1,
      criado_em TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS assinaturas_saas (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      usuario_id INTEGER NOT NULL,
      escola_id INTEGER,
      plano_codigo TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'ativa',
      gateway TEXT,
      gateway_customer_id TEXT,
      gateway_subscription_id TEXT,
      inicio_em TEXT DEFAULT CURRENT_TIMESTAMP,
      proxima_cobranca TEXT,
      cancelada_em TEXT,
      atualizado_em TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
      FOREIGN KEY(escola_id) REFERENCES escolas(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS pagamentos_saas (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      assinatura_id INTEGER NOT NULL,
      gateway TEXT,
      gateway_payment_id TEXT,
      forma_pagamento TEXT,
      valor REAL NOT NULL,
      status TEXT NOT NULL DEFAULT 'pendente',
      vencimento TEXT,
      pago_em TEXT,
      criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(assinatura_id) REFERENCES assinaturas_saas(id) ON DELETE CASCADE
    );
    """)
    for col, definition in {
        "isento": "INTEGER NOT NULL DEFAULT 0",
        "motivo_isencao": "TEXT",
        "isencao_inicio": "TEXT",
        "isencao_fim": "TEXT",
        "concedida_por": "INTEGER",
        "metodo_pagamento": "TEXT",
        "renovacao_automatica": "INTEGER NOT NULL DEFAULT 1",
        "observacao_cobranca": "TEXT",
        "teste_inicio": "TEXT",
        "teste_fim": "TEXT",
        "plano_pos_teste": "TEXT DEFAULT 'gratuito'",
        "cancelamento_agendado": "INTEGER NOT NULL DEFAULT 0",
        "acesso_ate": "TEXT",
        "pago_ate": "TEXT",
        "gateway_checkout_id": "TEXT",
        "checkout_status": "TEXT",
        "checkout_expira_em": "TEXT",
    }.items():
        if col not in _cols(cur, "assinaturas_saas"):
            cur.execute(f"ALTER TABLE assinaturas_saas ADD COLUMN {col} {definition}")

    for col, definition in {
        "invoice_url": "TEXT",
        "bank_slip_url": "TEXT",
    }.items():
        if col not in _cols(cur, "pagamentos_saas"):
            cur.execute(f"ALTER TABLE pagamentos_saas ADD COLUMN {col} {definition}")

    # Um pagamento e um webhook Asaas devem ser processados uma única vez.
    # Bancos legados podem ter linhas duplicadas da mesma cobrança.
    cur.execute("""DELETE FROM pagamentos_saas WHERE gateway_payment_id IS NOT NULL
        AND id NOT IN (SELECT id FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY gateway_payment_id ORDER BY
                CASE lower(status) WHEN 'estornado' THEN 6 WHEN 'chargeback' THEN 5
                  WHEN 'pago' THEN 4 WHEN 'recebido' THEN 4
                  WHEN 'vencido' THEN 3 WHEN 'cancelado' THEN 2 ELSE 1 END DESC,
                id DESC) AS ordem
            FROM pagamentos_saas WHERE gateway_payment_id IS NOT NULL
        ) WHERE ordem=1)""")
    cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_pagamentos_asaas_gateway_id
        ON pagamentos_saas(gateway_payment_id)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS asaas_webhook_eventos (
        event_id TEXT PRIMARY KEY, evento TEXT NOT NULL,
        conciliado INTEGER NOT NULL DEFAULT 0, recebido_em TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    cur.execute("""CREATE INDEX IF NOT EXISTS idx_assinatura_asaas_subscription
        ON assinaturas_saas(gateway_subscription_id) WHERE gateway_subscription_id IS NOT NULL""")
    for col, definition in {
        "tipo_conta": "TEXT DEFAULT 'institucional'",
        "plano_codigo": "TEXT",
        "assinatura_status": "TEXT DEFAULT 'ativa'",
        "cadastro_autonomo": "INTEGER DEFAULT 0",
    }.items():
        if col not in _cols(cur, "usuarios"):
            cur.execute(f"ALTER TABLE usuarios ADD COLUMN {col} {definition}")
    if "workspace_autonomo" not in _cols(cur, "escolas"):
        cur.execute("ALTER TABLE escolas ADD COLUMN workspace_autonomo INTEGER DEFAULT 0")
    if "plano_codigo" not in _cols(cur, "escolas"):
        cur.execute("ALTER TABLE escolas ADD COLUMN plano_codigo TEXT")

    cur.execute("INSERT OR IGNORE INTO cargos(nome) VALUES ('Professor Autônomo')")

    # Contas antigas que já possuíam o cargo de Professor Autônomo foram
    # criadas antes das colunas SaaS. O DEFAULT institucional não pode
    # transformar essas contas em instituições comuns durante a migração.
    cur.execute("""
        UPDATE usuarios
        SET tipo_conta = 'autonomo',
            cadastro_autonomo = 1,
            plano_codigo = COALESCE(NULLIF(plano_codigo, ''), 'gratuito'),
            assinatura_status = COALESCE(NULLIF(assinatura_status, ''), 'ativa')
        WHERE cargo_id = (SELECT id FROM cargos WHERE nome = 'Professor Autônomo' LIMIT 1)
    """)

    for codigo, p in PLANOS.items():
        cur.execute("""INSERT INTO planos_saas(codigo,nome,tipo_cliente,valor_mensal,
            limite_turmas,limite_alunos,limite_provas_mes,marca_dagua,suporte_prioritario,ativo)
            VALUES(?,?,?,?,?,?,?,?,?,1)
            ON CONFLICT(codigo) DO UPDATE SET nome=excluded.nome, tipo_cliente=excluded.tipo_cliente,
            valor_mensal=excluded.valor_mensal, limite_turmas=excluded.limite_turmas,
            limite_alunos=excluded.limite_alunos, limite_provas_mes=excluded.limite_provas_mes,
            marca_dagua=excluded.marca_dagua, suporte_prioritario=excluded.suporte_prioritario""",
            (codigo,p['nome'],p['tipo'],p['valor'],p['limite_turmas'],p['limite_alunos'],
             p['limite_provas_mes'],p['marca_dagua'],p['suporte_prioritario']))
    db.commit(); db.close()



def _somente_digitos(valor):
    return re.sub(r'\D+', '', valor or '')


def _asaas_base_url():
    custom = (os.environ.get('ASAAS_API_URL') or '').strip().rstrip('/')
    if custom:
        return custom
    ambiente = (os.environ.get('ASAAS_ENV') or 'production').strip().lower()
    return 'https://api-sandbox.asaas.com/v3' if ambiente == 'sandbox' else 'https://api.asaas.com/v3'


class AsaasApiError(RuntimeError):
    """Erro de cobrança com orientação segura para a interface (sem dados sensíveis)."""
    def __init__(self, mensagem, http_status=None, codigo='ASAAS'):
        super().__init__(mensagem)
        self.http_status = http_status
        self.codigo = codigo


def _asaas_configurado():
    # Sem webhook autenticado não é seguro receber pagamentos em produção.
    return bool((os.environ.get('ASAAS_API_KEY') or '').strip() and
                (os.environ.get('ASAAS_WEBHOOK_TOKEN') or '').strip())


def _asaas_request(method, path, *, params=None, json_data=None, timeout=30):
    api_key = (os.environ.get('ASAAS_API_KEY') or '').strip()
    if not api_key:
        raise AsaasApiError('A integração de pagamentos não foi configurada. Contate o suporte.', codigo='CONFIG')
    headers = {'access_token': api_key, 'Content-Type': 'application/json',
               'Accept': 'application/json', 'User-Agent': 'ARK-EDUS/1.0'}
    try:
        resp = requests.request(method, f"{_asaas_base_url()}/{path.lstrip('/')}",
                                headers=headers, params=params, json=json_data, timeout=timeout)
    except requests.Timeout as exc:
        raise AsaasApiError('O Asaas demorou para responder. Consulte sua assinatura antes de enviar novamente, para evitar cobrança duplicada.',
                            codigo='TIMEOUT') from exc
    except requests.RequestException as exc:
        raise AsaasApiError('Não foi possível estabelecer comunicação com o Asaas. Tente mais tarde ou contate o suporte.',
                            codigo='REDE') from exc
    try:
        data = resp.json()
    except ValueError:
        data = None
    if not resp.ok:
        status = resp.status_code
        if status == 401:
            mensagem = 'O Asaas recusou a chave de acesso. A administração precisa conferir a chave e o ambiente (Sandbox ou Produção).'
        elif status == 403:
            mensagem = 'O Asaas negou permissão para esta operação. A administração precisa conferir as permissões da chave de API.'
        elif status == 404:
            mensagem = 'O cadastro ou a assinatura não foi encontrado no Asaas. Confira se a chave corresponde ao ambiente utilizado.'
        elif status == 429:
            mensagem = 'O Asaas está limitando o número de solicitações. Aguarde antes de tentar novamente.'
        elif status >= 500:
            mensagem = 'O Asaas está temporariamente indisponível. Confira sua assinatura antes de reenviar a solicitação.'
        elif status in (400, 422):
            errors = data.get('errors', []) if isinstance(data, dict) else []
            detalhes = ' '.join(str(e.get('description', '')) for e in errors if isinstance(e, dict)).lower()
            if 'cpf' in detalhes or 'cnpj' in detalhes:
                mensagem = 'O Asaas não aceitou o CPF informado. Verifique o CPF do titular.'
            elif 'telefone' in detalhes or 'phone' in detalhes or 'celular' in detalhes:
                mensagem = 'O Asaas não aceitou o telefone informado. Confira o DDD e o número.'
            elif 'vencimento' in detalhes or 'duedate' in detalhes or 'nextduedate' in detalhes:
                mensagem = 'O Asaas recusou a data de cobrança. Contate o suporte para conferir o agendamento.'
            else:
                mensagem = 'O Asaas recusou os dados da assinatura. Confira CPF e telefone; se persistir, contate o suporte.'
        else:
            mensagem = 'Não foi possível concluir a operação no Asaas. Contate o suporte se persistir.'
        raise AsaasApiError(mensagem, http_status=status, codigo='HTTP')
    if not isinstance(data, dict):
        raise AsaasApiError('O Asaas retornou uma resposta inesperada. Consulte o suporte.', codigo='RESPOSTA')
    return data


def _asaas_obter_ou_criar_cliente(usuario_id, nome, email, cpf, telefone, customer_id=None):
    """Cria ou atualiza o cliente Asaas com os dados de cobrança atuais.

    A atualização é importante para contas antigas que chegaram a ser criadas
    no Asaas sem CPF/CNPJ antes de a cobrança ser configurada.
    """
    external = f'arkedu-user-{usuario_id}'
    payload = {
        'name': nome,
        'email': email,
        'cpfCnpj': _somente_digitos(cpf),
        'mobilePhone': _somente_digitos(telefone),
        'externalReference': external,
        'notificationDisabled': False,
    }
    payload = {k:v for k,v in payload.items() if v not in (None, '')}

    if customer_id:
        _asaas_request('PUT', f'/customers/{customer_id}', json_data=payload)
        return customer_id

    encontrados = _asaas_request('GET', '/customers', params={'externalReference': external, 'limit': 1})
    dados = encontrados.get('data') or []
    if dados:
        encontrado_id = dados[0]['id']
        _asaas_request('PUT', f'/customers/{encontrado_id}', json_data=payload)
        return encontrado_id

    return _asaas_request('POST', '/customers', json_data=payload)['id']


def _asaas_criar_assinatura(assinatura_id, customer_id, metodo, vencimento):
    billing = {'pix':'PIX'}[metodo]  # Somente PIX nesta integração; cartão usa checkout hospedado.
    return _asaas_request('POST', '/subscriptions', json_data={
        'customer': customer_id, 'billingType': billing, 'value': 39.90,
        'nextDueDate': vencimento, 'cycle': 'MONTHLY',
        'description': 'Plataforma Educacional - Plano Professor',
        'externalReference': f'arkedu-assinatura-{assinatura_id}',
    })


def _asaas_localizar_assinatura_pix(assinatura_id, customer_id):
    """Recupera recorrência remota criada antes de uma falha/timeout local.

    Evita uma segunda assinatura mensal ao repetir o envio do formulário.
    """
    ref = f'arkedu-assinatura-{assinatura_id}'
    result = _asaas_request('GET', '/subscriptions', params={
        'externalReference': ref, 'customer': customer_id, 'limit': 100})
    itens = [item for item in (result.get('data') or [])
             if item.get('externalReference') == ref and item.get('customer') == customer_id
             and item.get('status') not in ('INACTIVE', 'EXPIRED', 'DELETED')]
    if len(itens) > 1:
        raise AsaasApiError('Foram encontradas várias assinaturas vinculadas a esta conta no Asaas. Contate o suporte antes de tentar novamente.',
                            codigo='DUPLICIDADE')
    if itens:
        if itens[0].get('billingType') != 'PIX':
            raise AsaasApiError('Existe uma assinatura ativa com outra forma de pagamento. Contate o suporte para evitar cobranças duplicadas.',
                                codigo='METODO')
        return itens[0]
    return None


def _asaas_criar_checkout_cartao(assinatura_id, customer_id, vencimento, callback_urls):
    """Checkout hospedado: PAN, CVV e validade nunca chegam à Plataforma Educacional."""
    data = _asaas_request('POST', '/checkouts', json_data={
        'billingTypes': ['CREDIT_CARD'], 'chargeTypes': ['RECURRENT'],
        'customer': customer_id, 'minutesToExpire': 60,
        'externalReference': f'arkedu-assinatura-{assinatura_id}',
        'callback': callback_urls,
        'items': [{'name': 'Plataforma Educacional - Plano Professor',
                   'description': 'Assinatura mensal', 'quantity': 1, 'value': 39.90}],
        'subscription': {'cycle': 'MONTHLY', 'nextDueDate': (
            (datetime.now(timezone.utc) + timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M:%S')
            if vencimento <= date.today().isoformat() else vencimento + ' 12:00:00')},
    })
    if not data.get('id'):
        raise RuntimeError('O Asaas não retornou o identificador do checkout.')
    return data['id'], data.get('link') or f"https://asaas.com/checkoutSession/show?id={data['id']}"


def _asaas_primeiro_pagamento(subscription_id):
    data = _asaas_request('GET', f'/subscriptions/{subscription_id}/payments', params={'limit': 100})
    itens = data.get('data') or []
    itens.sort(key=lambda p: (p.get('dueDate') or '', p.get('id') or ''), reverse=True)
    return itens[0] if itens else None


def _registrar_pagamento(cur, aid, metodo, payment):
    if not payment or not payment.get('id'):
        return
    status = {'CONFIRMED':'pago','RECEIVED':'pago','OVERDUE':'vencido',
              'REFUNDED':'estornado','DELETED':'cancelado'}.get(
                  str(payment.get('status') or '').upper(), 'pendente')
    cur.execute("""INSERT INTO pagamentos_saas
        (assinatura_id,gateway,gateway_payment_id,forma_pagamento,valor,status,vencimento,invoice_url,bank_slip_url,pago_em)
        VALUES(?,?,?,?,?,?,?,?,?,CASE WHEN ?='pago' THEN CURRENT_TIMESTAMP ELSE NULL END)
        ON CONFLICT(gateway_payment_id) DO UPDATE SET
        status=excluded.status, vencimento=excluded.vencimento,
        invoice_url=excluded.invoice_url, bank_slip_url=excluded.bank_slip_url,
        pago_em=CASE WHEN excluded.status='pago' THEN COALESCE(pagamentos_saas.pago_em,CURRENT_TIMESTAMP)
                     ELSE NULL END""",
        (aid,'asaas',payment['id'],metodo,float(payment.get('value') or 39.90),status,
         payment.get('dueDate'),payment.get('invoiceUrl'),payment.get('bankSlipUrl'),status))

def init_saas(app, conectar_banco, sincronizar_ano_letivo_instituicao=None):
    migrar(conectar_banco)

    def csrf_token():
        if 'saas_csrf' not in session:
            session['saas_csrf'] = secrets.token_urlsafe(32)
        return session['saas_csrf']

    @app.before_request
    def proteger_operacoes_financeiras():
        protegidas = {
            'cadastro_professor_autonomo', 'checkout_aguardando',
            'configurar_forma_pagamento', 'cancelar_minha_assinatura',
            'gestao_cortesias', 'gestao_assinaturas', 'excluir_cortesia',
            'upgrade_plano_professor',
        }
        if request.method == 'POST' and request.endpoint in protegidas:
            correto = session.get('saas_csrf') or ''
            recebido = request.form.get('saas_csrf') or ''
            if not correto or not hmac.compare_digest(correto, recebido):
                return 'Formulário expirado. Atualize a página e tente novamente.', 400

    def atualizar_teste_expirado(usuario_id):
        """Converte automaticamente o teste vencido em Plano Gratuito."""
        if not usuario_id:
            return
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            row = cur.execute("""
                SELECT a.id, a.escola_id, a.status, a.teste_fim, COALESCE(a.isento,0) AS isento,
                       u.tipo_conta
                FROM assinaturas_saas a
                JOIN usuarios u ON u.id=a.usuario_id
                WHERE a.usuario_id=?
                ORDER BY a.id DESC LIMIT 1
            """, (usuario_id,)).fetchone()
            if not row or row['tipo_conta'] != 'autonomo' or row['status'] != 'trial' or row['isento']:
                return
            try:
                fim = datetime.fromisoformat(str(row['teste_fim']).replace('Z','+00:00'))
                if fim.tzinfo is None:
                    fim = fim.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                fim = datetime.now(timezone.utc)
            if datetime.now(timezone.utc) < fim.astimezone(timezone.utc):
                return
            destino = cur.execute("SELECT COALESCE(plano_pos_teste,'gratuito') FROM assinaturas_saas WHERE id=?", (row['id'],)).fetchone()[0]
            if destino == 'professor':
                cur.execute("""UPDATE assinaturas_saas
                    SET plano_codigo='professor', status='pendente', gateway=COALESCE(NULLIF(gateway,'trial'),'asaas'),
                        atualizado_em=CURRENT_TIMESTAMP WHERE id=?""", (row['id'],))
                cur.execute("UPDATE usuarios SET plano_codigo='professor', assinatura_status='pendente' WHERE id=?", (usuario_id,))
                if row['escola_id']:
                    cur.execute("UPDATE escolas SET plano_codigo='professor' WHERE id=?", (row['escola_id'],))
                if cur.execute("SELECT 1 FROM pagamentos_saas WHERE assinatura_id=? AND status='pago' LIMIT 1", (row['id'],)).fetchone():
                    reconcile(cur, row['id'])
            else:
                cur.execute("""UPDATE assinaturas_saas
                    SET plano_codigo='gratuito', status='gratuita', gateway='gratuito',
                        metodo_pagamento=NULL, proxima_cobranca=NULL, atualizado_em=CURRENT_TIMESTAMP
                    WHERE id=?""", (row['id'],))
                cur.execute("UPDATE usuarios SET plano_codigo='gratuito', assinatura_status='gratuita' WHERE id=?", (usuario_id,))
                if row['escola_id']:
                    cur.execute("UPDATE escolas SET plano_codigo='gratuito' WHERE id=?", (row['escola_id'],))
            db.commit()
        except Exception:
            db.rollback(); app.logger.exception('Erro ao encerrar teste gratuito')
        finally:
            db.close()

    def atualizar_cancelamento_agendado(usuario_id):
        """Finaliza cancelamentos no vencimento preservando o período já contratado."""
        if not usuario_id:
            return
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            row = cur.execute("""
                SELECT a.*, COALESCE(u.tipo_conta,'institucional') AS tipo_conta_atual
                FROM assinaturas_saas a JOIN usuarios u ON u.id=a.usuario_id
                WHERE a.usuario_id=? AND COALESCE(a.cancelamento_agendado,0)=1
                ORDER BY a.id DESC LIMIT 1
            """, (usuario_id,)).fetchone()
            if not row or not row['acesso_ate']:
                return
            try:
                limite = date.fromisoformat(str(row['acesso_ate'])[:10])
            except (TypeError, ValueError):
                limite = date.today()
            if date.today() < limite:
                return
            if row['tipo_conta_atual'] == 'autonomo':
                cur.execute("""UPDATE assinaturas_saas SET plano_codigo='gratuito',status='gratuita',
                    gateway='gratuito',gateway_subscription_id=NULL,gateway_checkout_id=NULL,
                    checkout_status=NULL,metodo_pagamento=NULL,
                    proxima_cobranca=NULL,cancelamento_agendado=0,atualizado_em=CURRENT_TIMESTAMP
                    WHERE id=?""", (row['id'],))
                cur.execute("UPDATE usuarios SET plano_codigo='gratuito',assinatura_status='gratuita' WHERE id=?", (row['usuario_id'],))
                if row['escola_id']:
                    cur.execute("UPDATE escolas SET plano_codigo='gratuito' WHERE id=?", (row['escola_id'],))
            else:
                cur.execute("""UPDATE assinaturas_saas SET status='cancelada',cancelamento_agendado=0,
                    atualizado_em=CURRENT_TIMESTAMP WHERE id=?""", (row['id'],))
                cur.execute("UPDATE usuarios SET assinatura_status='cancelada' WHERE escola_id=?", (row['escola_id'],))
            db.commit()
        except Exception:
            db.rollback(); app.logger.exception('Erro ao finalizar cancelamento agendado')
        finally:
            db.close()

    def atualizar_acesso_vencido(usuario_id):
        if not usuario_id:
            return
        db = conectar_banco(); db.row_factory = sqlite3.Row
        try:
            row = db.execute("""SELECT id, pago_ate FROM assinaturas_saas
                WHERE usuario_id=? AND gateway='asaas' AND status='ativa'
                    AND COALESCE(cancelamento_agendado,0)=0
                ORDER BY id DESC LIMIT 1""", (usuario_id,)).fetchone()
            if row:
                vencido = row['pago_ate'] and parse_date(row['pago_ate']) <= date.today()
                legado = not row['pago_ate'] and db.execute(
                    "SELECT 1 FROM pagamentos_saas WHERE assinatura_id=? AND status='pago' LIMIT 1",
                    (row['id'],)).fetchone()
                if vencido or legado:
                    reconcile(db.cursor(), row['id'])
                    db.commit()
        except Exception:
            db.rollback(); app.logger.exception('Erro ao conferir vencimento da assinatura')
        finally:
            db.close()

    def assinatura_usuario(usuario_id):
        atualizar_teste_expirado(usuario_id)
        atualizar_cancelamento_agendado(usuario_id)
        atualizar_acesso_vencido(usuario_id)
        return obter_conta(conectar_banco, usuario_id)

    def garantir_workspace_autonomo(usuario_id):
        """Garante um espaço escolar interno para o professor autônomo.

        Turmas, alunos, provas e anos letivos usam escola_id no modelo legado.
        Em vez de duplicar todas as rotas, cada autônomo recebe um workspace
        privado, invisível como instituição comercial. A rotina também repara
        contas antigas com escola removida, inativa ou sem ano letivo.
        """
        if not usuario_id:
            return None

        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            usuario = cur.execute("""
                SELECT u.id, u.nome, u.email, u.telefone, u.escola_id,
                       u.tipo_conta, u.plano_codigo, c.nome AS cargo
                FROM usuarios u
                LEFT JOIN cargos c ON c.id = u.cargo_id
                WHERE u.id = ?
                LIMIT 1
            """, (usuario_id,)).fetchone()

            if not usuario or not (usuario['cargo'] == 'Professor Autônomo' or usuario['tipo_conta'] == 'autonomo'):
                return usuario['escola_id'] if usuario else None

            # Corrige a classificação SaaS de cadastros anteriores.
            cur.execute("""
                UPDATE usuarios
                SET tipo_conta='autonomo', cadastro_autonomo=1,
                    plano_codigo=COALESCE(NULLIF(plano_codigo,''),'gratuito'),
                    assinatura_status=COALESCE(NULLIF(assinatura_status,''),'ativa')
                WHERE id=?
            """, (usuario_id,))

            escola_id = usuario['escola_id']
            escola = None
            if escola_id:
                escola = cur.execute("""SELECT e.id FROM escolas e
                    WHERE e.id=? AND COALESCE(e.workspace_autonomo,0)=1
                    AND lower(trim(COALESCE(e.tipo_instituicao,'')))='professor autônomo'
                    AND NOT EXISTS (
                        SELECT 1 FROM usuarios ui
                        LEFT JOIN cargos ci ON ci.id=ui.cargo_id
                        WHERE ui.escola_id=e.id AND ci.nome='Administrador da Instituição'
                    ) LIMIT 1""", (escola_id,)).fetchone()

            # Nunca transforma uma escola real no workspace de um autônomo:
            # cria um espaço separado e preserva os vínculos institucionais.
            if not escola:
                ano = datetime.now().year
                cur.execute("""
                    INSERT INTO escolas (nome_instituicao, email, telefone, tipo_instituicao,
                        ano_letivo, status, criado_em, workspace_autonomo, plano_codigo)
                    VALUES (?, ?, ?, 'Professor Autônomo', ?, 1, CURRENT_TIMESTAMP, 1, ?)
                """, (f"Espaço de {usuario['nome']}", usuario['email'], usuario['telefone'],
                      str(ano), usuario['plano_codigo'] or 'gratuito'))
                escola_id = cur.lastrowid
                cur.execute("UPDATE usuarios SET escola_id=? WHERE id=?", (escola_id, usuario_id))
            else:
                cur.execute("""
                    UPDATE escolas
                    SET status=1, workspace_autonomo=1,
                        plano_codigo=COALESCE(NULLIF(plano_codigo,''), ?),
                        tipo_instituicao=COALESCE(NULLIF(tipo_instituicao,''),'Professor Autônomo')
                    WHERE id=?
                """, (usuario['plano_codigo'] or 'gratuito', escola_id))

            ano = datetime.now().year
            if sincronizar_ano_letivo_instituicao:
                sincronizar_ano_letivo_instituicao(cur, escola_id, ano, tornar_ativo=True)
            else:
                existe = cur.execute("SELECT id FROM anos_letivos WHERE escola_id=? AND ano=? LIMIT 1", (escola_id, ano)).fetchone()
                if not existe:
                    cur.execute("INSERT INTO anos_letivos(escola_id,ano,ativo,encerrado) VALUES(?,?,1,0)", (escola_id, ano))

            # Cria uma assinatura gratuita legada quando ainda não existe.
            assinatura = cur.execute("SELECT id FROM assinaturas_saas WHERE usuario_id=? LIMIT 1", (usuario_id,)).fetchone()
            if not assinatura:
                plano = usuario['plano_codigo'] or 'gratuito'
                status = 'ativa' if plano == 'gratuito' else 'pendente'
                cur.execute("""INSERT INTO assinaturas_saas
                    (usuario_id, escola_id, plano_codigo, status, gateway)
                    VALUES(?,?,?,?,?)""",
                    (usuario_id, escola_id, plano, status, 'gratuito' if plano == 'gratuito' else 'manual'))

            db.commit()
            return int(escola_id)
        except Exception:
            db.rollback()
            app.logger.exception('Erro ao preparar workspace do professor autônomo')
            return None
        finally:
            db.close()

    # Repara automaticamente todos os professores autônomos já existentes.
    db_reparo = conectar_banco(); db_reparo.row_factory = sqlite3.Row
    try:
        ids_autonomos = [r['id'] for r in db_reparo.execute("""
            SELECT u.id FROM usuarios u LEFT JOIN cargos c ON c.id=u.cargo_id
            WHERE c.nome='Professor Autônomo' OR COALESCE(u.tipo_conta,'')='autonomo'
        """).fetchall()]
    finally:
        db_reparo.close()
    for _uid in ids_autonomos:
        garantir_workspace_autonomo(_uid)

    app.jinja_env.globals['planos_arkedu'] = PLANOS
    app.jinja_env.globals['tem_recurso_plano'] = lambda recurso: possui_recurso(
        assinatura_usuario(session.get('usuario_id')) if session.get('usuario_id') else None, recurso
    )

    @app.context_processor
    def contexto_saas():
        info = assinatura_usuario(session['usuario_id']) if session.get('usuario_id') else None
        usuario_logado = None
        if session.get('usuario_id'):
            db_usuario = conectar_banco(); db_usuario.row_factory = sqlite3.Row
            try:
                usuario_logado = db_usuario.execute("""
                    SELECT u.id, u.nome, u.email, u.escola_id, u.tipo_conta,
                           c.nome AS cargo
                    FROM usuarios u
                    LEFT JOIN cargos c ON c.id=u.cargo_id
                    WHERE u.id=? AND u.ativo=1
                    LIMIT 1
                """, (session['usuario_id'],)).fetchone()
            finally:
                db_usuario.close()
        return {
            'usuario_logado': usuario_logado,
            'conta_saas': info,
            'eh_professor_autonomo': bool(info and info['tipo_conta']=='autonomo'),
            'plano_tem_recurso': (lambda recurso: possui_recurso(info, recurso)),
            'exibir_marca_dagua_arkedu': usa_marca_dagua(info),
            'conta_isenta': isencao_vigente(info),
            'conta_em_teste': teste_vigente(info),
            'dias_teste_restantes': dias_restantes_teste(info),
            'saas_csrf': csrf_token(),
        }

    @app.route('/assinatura/planos')
    def pagina_planos():
        return render_template('site/planos.html', planos=PLANOS)

    @app.route('/cadastre-se', methods=['GET','POST'])
    def cadastro_professor_autonomo():
        if request.method=='GET':
            return render_template('saas/cadastro_professor.html', plano=request.args.get('plano','gratuito'))
        nome=request.form.get('nome','').strip(); email=request.form.get('email','').strip().lower()
        cpf=request.form.get('cpf','').strip(); telefone=request.form.get('telefone','').strip()
        senha=request.form.get('senha',''); confirmar=request.form.get('confirmar_senha','')
        plano=request.form.get('plano','gratuito').strip().lower()
        if plano not in ('gratuito','professor'): plano='gratuito'
        if not nome or not email or not senha:
            flash('Preencha nome, e-mail e senha.','erro'); return render_template('saas/cadastro_professor.html',plano=plano)
        if senha != confirmar:
            flash('As senhas não coincidem.','erro'); return render_template('saas/cadastro_professor.html',plano=plano)
        if len(senha)<6:
            flash('A senha deve ter pelo menos 6 caracteres.','erro'); return render_template('saas/cadastro_professor.html',plano=plano)
        db=conectar_banco(); db.row_factory=sqlite3.Row; cur=db.cursor()
        try:
            if cur.execute('SELECT 1 FROM usuarios WHERE lower(email)=?',(email,)).fetchone():
                flash('Já existe uma conta com esse e-mail.','erro'); return render_template('saas/cadastro_professor.html',plano=plano)
            ano=datetime.now().year
            # Todo novo professor autônomo começa com 7 dias do Plano Professor.
            plano_trial='professor'
            teste_inicio=datetime.now(timezone.utc)
            teste_fim=teste_inicio + timedelta(days=7)
            cur.execute("""INSERT INTO escolas(nome_instituicao,email,telefone,tipo_instituicao,
                ano_letivo,status,criado_em,workspace_autonomo,plano_codigo)
                VALUES(?,?,?,?,?,1,CURRENT_TIMESTAMP,1,?)""",
                (f'Espaço de {nome}',email,telefone,'Professor Autônomo',str(ano),plano_trial))
            escola_id=cur.lastrowid
            if sincronizar_ano_letivo_instituicao:
                sincronizar_ano_letivo_instituicao(cur, escola_id, ano, tornar_ativo=True)
            cargo=cur.execute("SELECT id FROM cargos WHERE nome='Professor Autônomo'").fetchone()
            cur.execute("""INSERT INTO usuarios(nome,email,senha,cargo_id,ativo,escola_id,cpf,telefone,
                tipo_conta,plano_codigo,assinatura_status,cadastro_autonomo)
                VALUES(?,?,?,?,1,?,?,?,?,?,?,1)""",
                (nome,email,generate_password_hash(senha),cargo['id'],escola_id,cpf,telefone,'autonomo',plano_trial,'trial'))
            usuario_id=cur.lastrowid
            cur.execute("""INSERT INTO assinaturas_saas
                (usuario_id,escola_id,plano_codigo,status,gateway,teste_inicio,teste_fim,plano_pos_teste,proxima_cobranca)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (usuario_id,escola_id,plano_trial,'trial','trial',
                 teste_inicio.isoformat(),teste_fim.isoformat(),plano,
                 teste_fim.date().isoformat() if plano == 'professor' else None))
            db.commit()

            # O cadastro pode ser aberto enquanto outra conta ainda está
            # autenticada no mesmo navegador. Limpa a sessão anterior para
            # impedir que o botão "Ir para o login" retorne ao dashboard do
            # usuário antigo (por exemplo, Luana). O novo professor deverá
            # autenticar-se normalmente com as credenciais recém-criadas.
            session.clear()
            if plano == 'professor':
                session['cadastro_pagamento_usuario_id'] = usuario_id
                return redirect(url_for('checkout_professor'))
            return redirect(url_for('cadastro_concluido'))
        except Exception as e:
            db.rollback(); app.logger.exception('Erro cadastro autônomo')
            flash(f'Não foi possível criar a conta: {e}','erro'); return render_template('saas/cadastro_professor.html',plano=plano)
        finally: db.close()

    @app.route('/cadastro-concluido')
    def cadastro_concluido():
        return render_template('saas/cadastro_concluido.html')

    @app.route('/checkout/professor')
    def checkout_professor():
        uid=session.get('cadastro_pagamento_usuario_id')
        if not uid: return redirect(url_for('cadastro_professor_autonomo',plano='professor'))
        return render_template('saas/checkout_professor.html', valor=39.90,
            asaas_configurado=_asaas_configurado(), asaas_sandbox=_asaas_base_url().startswith('https://api-sandbox.asaas.com'))

    @app.route('/checkout/professor/aguardando', methods=['POST'])
    def checkout_aguardando():
        uid = session.get('cadastro_pagamento_usuario_id')
        if not uid:
            return redirect(url_for('login'))
        metodo = (request.form.get('metodo_pagamento') or '').strip().lower()
        if metodo not in {'pix', 'credit_card'}:
            flash('Selecione uma forma de pagamento válida.', 'erro')
            return redirect(url_for('checkout_professor'))
        if not _asaas_configurado():
            flash('Pagamentos indisponíveis: a administração precisa configurar a chave do Asaas e o token do webhook.', 'erro')
            return redirect(url_for('checkout_professor'))
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            crypto = 'u.cpf_criptografado' if 'cpf_criptografado' in _cols(cur,'usuarios') else 'NULL'
            dados = cur.execute(f"""SELECT u.id AS usuario_id,u.nome,u.email,u.cpf,u.telefone,
                {crypto} AS cpf_criptografado,a.*
                FROM usuarios u JOIN assinaturas_saas a ON a.usuario_id=u.id
                WHERE u.id=? ORDER BY a.id DESC LIMIT 1""", (uid,)).fetchone()
            if not dados:
                raise RuntimeError('Assinatura não encontrada.')
            cpf_salvo = descriptografar_cpf(dados['cpf_criptografado']) if dados['cpf_criptografado'] else None
            cpf_cobranca = _somente_digitos(request.form.get('billing_cpf') or cpf_salvo or dados['cpf'])
            telefone_cobranca = _somente_digitos(request.form.get('billing_phone') or dados['telefone'])
            if not validar_cpf(cpf_cobranca) or len(telefone_cobranca) not in (10,11):
                flash('Informe CPF válido e telefone com DDD para configurar a cobrança.', 'erro')
                return redirect(url_for('checkout_professor'))
            cur.execute('UPDATE usuarios SET cpf=?,telefone=? WHERE id=?',
                        (cpf_cobranca,telefone_cobranca,uid))
            vencimento = str(dados['teste_fim'] or '')[:10]
            if not vencimento or vencimento < date.today().isoformat():
                vencimento = date.today().isoformat()
            customer_id = _asaas_obter_ou_criar_cliente(uid,dados['nome'],dados['email'],
                                                        cpf_cobranca,telefone_cobranca,dados['gateway_customer_id'])
            if metodo == 'credit_card':
                if dados['gateway_checkout_id'] and dados['checkout_status'] in ('aguardando','pago'):
                    # Reaproveita a jornada enquanto não expirada para evitar duplicidade.
                    expira = dados['checkout_expira_em'] or ''
                    if expira and expira > datetime.now(timezone.utc).isoformat():
                        db.commit()
                        return redirect(f"https://asaas.com/checkoutSession/show?id={dados['gateway_checkout_id']}")
                urls = {'successUrl': url_for('retorno_checkout_professor', situacao='sucesso', _external=True, _scheme='https'),
                        'cancelUrl': url_for('retorno_checkout_professor', situacao='cancelado', _external=True, _scheme='https'),
                        'expiredUrl': url_for('retorno_checkout_professor', situacao='expirado', _external=True, _scheme='https')}
                cid, link = _asaas_criar_checkout_cartao(dados['id'],customer_id,vencimento,urls)
                try:
                    if dados['gateway_subscription_id']:
                        _asaas_request('DELETE', f"/subscriptions/{dados['gateway_subscription_id']}")
                except Exception:
                    _asaas_request('POST', f'/checkouts/{cid}/cancel')
                    raise
                cur.execute("""UPDATE assinaturas_saas SET gateway='asaas',gateway_customer_id=?,
                    gateway_subscription_id=NULL,gateway_checkout_id=?,checkout_status='aguardando',checkout_expira_em=?,
                    metodo_pagamento='credit_card',plano_pos_teste='professor',proxima_cobranca=?,
                    atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                    (customer_id,cid,(datetime.now(timezone.utc)+timedelta(minutes=60)).isoformat(),vencimento,dados['id']))
                db.commit()
                return redirect(link)
            sub_id = dados['gateway_subscription_id']
            if sub_id:
                sub = _asaas_request('PUT', f'/subscriptions/{sub_id}', json_data={
                    'billingType': 'PIX', 'updatePendingPayments': True})
            else:
                sub = _asaas_localizar_assinatura_pix(dados['id'], customer_id)
                if not sub:
                    sub = _asaas_criar_assinatura(dados['id'], customer_id, metodo, vencimento)
                sub_id = sub.get('id')
            if not sub_id:
                raise AsaasApiError('O Asaas não confirmou o identificador da assinatura. Contate o suporte.', codigo='RESPOSTA')
            # Registre primeiro a recorrência: listar parcelas pode falhar quando
            # o Asaas ainda não as gerou; isso não deve disparar outra assinatura.
            cur.execute("""UPDATE assinaturas_saas SET gateway='asaas',gateway_customer_id=?,
                gateway_subscription_id=?,metodo_pagamento=?,renovacao_automatica=1,
                plano_pos_teste='professor',proxima_cobranca=?,gateway_checkout_id=NULL,
                checkout_status=NULL,atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                (customer_id,sub_id,metodo,sub.get('nextDueDate') or vencimento,dados['id']))
            db.commit()
            try:
                pagamento = _asaas_primeiro_pagamento(sub_id)
            except AsaasApiError:
                app.logger.warning('Assinatura PIX criada, mas consulta inicial de cobranças indisponível. assinatura_id=%s', dados['id'])
                pagamento = None
            _registrar_pagamento(cur,dados['id'],metodo,pagamento)
            reconcile(cur,dados['id'])
            db.commit()
            session.pop('cadastro_pagamento_usuario_id',None)
            flash('Teste gratuito ativo. A cobrança foi programada no Asaas.', 'sucesso')
            return redirect(url_for('login'))
        except AsaasApiError as exc:
            db.rollback()
            app.logger.warning('Falha Asaas no cadastro do professor: tipo=%s http=%s assinatura_usuario=%s',
                               exc.codigo, exc.http_status, uid)
            flash(str(exc), 'erro')
            return redirect(url_for('checkout_professor'))
        except Exception:
            db.rollback()
            referencia = uuid.uuid4().hex[:8].upper()
            app.logger.exception('Erro interno no checkout Professor. referencia=%s usuario_id=%s', referencia, uid)
            flash(f'Não foi possível concluir a configuração por erro interno. Informe o código {referencia} ao suporte.', 'erro')
            return redirect(url_for('checkout_professor'))
        finally:
            db.close()

    @app.route('/checkout/professor/retorno/<situacao>')
    def retorno_checkout_professor(situacao):
        # Redirect do navegador NÃO libera o plano. Somente o webhook do Asaas.
        return render_template('saas/retorno_checkout.html', situacao=situacao)

    @app.route('/api/asaas/webhook', methods=['POST'])
    def asaas_webhook():
        token = (os.environ.get('ASAAS_WEBHOOK_TOKEN') or '').strip()
        if not token:
            app.logger.error('ASAAS_WEBHOOK_TOKEN ausente')
            return jsonify({'erro':'webhook não configurado'}), 503
        if not hmac.compare_digest(request.headers.get('asaas-access-token',''), token):
            return jsonify({'erro':'não autorizado'}), 401
        if request.content_length and request.content_length > 200_000:
            return jsonify({'erro':'requisição excessiva'}), 413
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({'erro':'formato inválido'}), 400
        db = conectar_banco(); db.row_factory = sqlite3.Row
        try:
            conciliado = process_event(db, payload)
            return jsonify({'ok':True,'conciliado':conciliado})
        except ValueError:
            db.rollback()
            return jsonify({'erro':'evento inválido'}), 400
        except Exception:
            db.rollback(); app.logger.exception('Falha na conciliação de webhook Asaas')
            return jsonify({'erro':'falha ao processar o evento'}), 500
        finally:
            db.close()

    @app.route('/gestao/cortesias', methods=['GET', 'POST'])
    def gestao_cortesias():
        if session.get('usuario_cargo', '').strip() != 'Administrador Geral':
            flash('Apenas o Administrador Geral pode gerenciar cortesias e isenções.', 'erro')
            return redirect('/dashboard')

        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            if request.method == 'POST':
                tipo = (request.form.get('tipo_conta') or '').strip()
                registro_id = request.form.get('registro_id', type=int)
                plano = (request.form.get('plano_codigo') or '').strip().lower()
                isento = 1 if request.form.get('isento') == '1' else 0
                motivo = (request.form.get('motivo_isencao') or '').strip() or None
                inicio = (request.form.get('isencao_inicio') or '').strip() or date.today().isoformat()
                fim = (request.form.get('isencao_fim') or '').strip() or None

                if tipo not in {'professor', 'instituicao'} or not registro_id:
                    flash('Selecione uma conta válida.', 'erro')
                    return redirect(url_for('gestao_cortesias'))
                permitidos = {'professor'} if tipo == 'professor' else {'start', 'essencial'}
                if plano not in permitidos:
                    flash('Selecione um plano compatível com o tipo de conta.', 'erro')
                    return redirect(url_for('gestao_cortesias'))
                if fim and fim < inicio:
                    flash('A data final não pode ser anterior à data inicial.', 'erro')
                    return redirect(url_for('gestao_cortesias'))

                if tipo == 'professor':
                    alvo = cur.execute("""SELECT id, escola_id FROM usuarios
                        WHERE id=? AND COALESCE(tipo_conta,'institucional')='autonomo'""", (registro_id,)).fetchone()
                    if not alvo:
                        flash('Professor autônomo não encontrado.', 'erro')
                        return redirect(url_for('gestao_cortesias'))
                    usuario_id, escola_id = alvo['id'], alvo['escola_id']
                    cur.execute("UPDATE usuarios SET plano_codigo=?, assinatura_status=? WHERE id=?",
                                (plano, 'isenta' if isento else 'pendente', usuario_id))
                    cur.execute("UPDATE escolas SET plano_codigo=? WHERE id=?", (plano, escola_id))
                else:
                    escola_id = registro_id
                    # Não rejeita uma instituição real por um flag de workspace antigo
                    # marcado incorretamente. Exige administrador institucional nesses casos.
                    escola = cur.execute("""SELECT e.id FROM escolas e WHERE e.id=? AND (
                        COALESCE(e.workspace_autonomo,0)=0 OR EXISTS (
                            SELECT 1 FROM usuarios ux
                            LEFT JOIN cargos cx ON cx.id=ux.cargo_id
                            WHERE ux.escola_id=e.id AND cx.nome='Administrador da Instituição'
                        )
                    )""", (escola_id,)).fetchone()
                    if not escola:
                        flash('Instituição não encontrada.', 'erro')
                        return redirect(url_for('gestao_cortesias'))
                    admin = cur.execute("""SELECT u.id FROM usuarios u
                        LEFT JOIN cargos c ON c.id=u.cargo_id
                        WHERE u.escola_id=?
                        ORDER BY CASE WHEN c.nome='Administrador da Instituição' THEN 0 ELSE 1 END, u.id
                        LIMIT 1""", (escola_id,)).fetchone()
                    if not admin:
                        flash('A instituição precisa ter pelo menos um usuário para receber a assinatura.', 'erro')
                        return redirect(url_for('gestao_cortesias'))
                    usuario_id = admin['id']
                    cur.execute("UPDATE escolas SET plano_codigo=? WHERE id=?", (plano, escola_id))
                    cur.execute("UPDATE usuarios SET plano_codigo=?, assinatura_status=? WHERE escola_id=?",
                                (plano, 'isenta' if isento else 'pendente', escola_id))

                # A isenção da escola pertence à escola, não à conta pessoal
                # de quem for seu administrador naquele momento.
                if tipo == 'instituicao':
                    assinatura = cur.execute("SELECT id FROM assinaturas_saas WHERE escola_id=? ORDER BY id DESC LIMIT 1", (escola_id,)).fetchone()
                else:
                    assinatura = cur.execute("SELECT id FROM assinaturas_saas WHERE usuario_id=? AND (escola_id=? OR escola_id IS NULL) ORDER BY id DESC LIMIT 1", (usuario_id, escola_id)).fetchone()
                valores = (plano, 'isenta' if isento else 'pendente', isento, motivo, inicio, fim,
                           session.get('usuario_id'), usuario_id)
                if assinatura:
                    cur.execute("""UPDATE assinaturas_saas
                        SET plano_codigo=?, status=?, isento=?, motivo_isencao=?, isencao_inicio=?,
                            isencao_fim=?, concedida_por=?, atualizado_em=CURRENT_TIMESTAMP
                        WHERE id=?""", valores[:-1] + (assinatura['id'],))
                else:
                    cur.execute("""INSERT INTO assinaturas_saas
                        (usuario_id, escola_id, plano_codigo, status, gateway, isento,
                         motivo_isencao, isencao_inicio, isencao_fim, concedida_por)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (usuario_id, escola_id, plano, 'isenta' if isento else 'pendente',
                         'cortesia' if isento else 'manual', isento, motivo, inicio, fim,
                         session.get('usuario_id')))
                db.commit()
                flash('Cortesia/assinatura atualizada com sucesso.', 'sucesso')
                return redirect(url_for('gestao_cortesias'))

            professores = cur.execute("""SELECT u.id, u.nome, u.email, u.plano_codigo,
                    u.assinatura_status, e.nome_instituicao,
                    a.id assinatura_id, COALESCE(a.isento,0) isento, a.motivo_isencao, a.isencao_inicio, a.isencao_fim
                FROM usuarios u
                LEFT JOIN escolas e ON e.id=u.escola_id
                LEFT JOIN assinaturas_saas a ON a.id=(SELECT a2.id FROM assinaturas_saas a2 WHERE a2.usuario_id=u.id ORDER BY a2.id DESC LIMIT 1)
                WHERE COALESCE(u.tipo_conta,'institucional')='autonomo'
                ORDER BY u.nome""").fetchall()
            instituicoes = cur.execute("""SELECT e.id, e.nome_instituicao, e.plano_codigo,
                    u.id usuario_id, a.id assinatura_id, COALESCE(a.isento,0) isento, a.motivo_isencao,
                    a.isencao_inicio, a.isencao_fim
                FROM escolas e
                LEFT JOIN usuarios u ON u.id=(SELECT u2.id FROM usuarios u2 LEFT JOIN cargos c2 ON c2.id=u2.cargo_id
                    WHERE u2.escola_id=e.id ORDER BY CASE WHEN c2.nome='Administrador da Instituição' THEN 0 ELSE 1 END, u2.id LIMIT 1)
                LEFT JOIN assinaturas_saas a ON a.id=(SELECT a2.id FROM assinaturas_saas a2 WHERE a2.escola_id=e.id ORDER BY a2.id DESC LIMIT 1)
                WHERE COALESCE(e.workspace_autonomo,0)=0 OR EXISTS (
                    SELECT 1 FROM usuarios ux
                    LEFT JOIN cargos cx ON cx.id=ux.cargo_id
                    WHERE ux.escola_id=e.id AND cx.nome='Administrador da Instituição'
                )
                ORDER BY e.nome_instituicao COLLATE NOCASE""").fetchall()
            return render_template('saas/cortesias.html', professores=professores, instituicoes=instituicoes, hoje=date.today().isoformat())
        finally:
            db.close()

    @app.route('/gestao/assinaturas', methods=['GET', 'POST'])
    def gestao_assinaturas():
        """Painel central de assinaturas exclusivo do Administrador Geral."""
        if session.get('usuario_cargo', '').strip() != 'Administrador Geral':
            flash('Apenas o Administrador Geral pode administrar assinaturas.', 'erro')
            return redirect('/dashboard')

        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            if request.method == 'POST':
                assinatura_id = request.form.get('assinatura_id', type=int)
                acao = (request.form.get('acao') or '').strip().lower()
                if not assinatura_id:
                    flash('Assinatura inválida.', 'erro')
                    return redirect(url_for('gestao_assinaturas'))

                assinatura = cur.execute("""SELECT a.*, COALESCE(u.tipo_conta,'institucional') AS tipo_conta_atual
                    FROM assinaturas_saas a JOIN usuarios u ON u.id=a.usuario_id WHERE a.id=?""", (assinatura_id,)).fetchone()
                if not assinatura:
                    flash('Assinatura não encontrada.', 'erro')
                    return redirect(url_for('gestao_assinaturas'))

                if acao == 'ativar':
                    cur.execute("UPDATE assinaturas_saas SET status='ativa', atualizado_em=CURRENT_TIMESTAMP WHERE id=?", (assinatura_id,))
                    if assinatura['tipo_conta_atual'] == 'autonomo':
                        cur.execute("UPDATE usuarios SET assinatura_status='ativa' WHERE id=?", (assinatura['usuario_id'],))
                    else:
                        cur.execute("UPDATE usuarios SET assinatura_status='ativa' WHERE escola_id=?", (assinatura['escola_id'],))
                    flash('Acesso da assinatura ativado.', 'sucesso')

                elif acao == 'suspender':
                    # Suspensão administrativa não pode ser revertida por webhook.
                    cur.execute("UPDATE assinaturas_saas SET status='suspensa', atualizado_em=CURRENT_TIMESTAMP WHERE id=?", (assinatura_id,))
                    if assinatura['tipo_conta_atual'] == 'autonomo':
                        cur.execute("UPDATE usuarios SET assinatura_status='suspensa' WHERE id=?", (assinatura['usuario_id'],))
                    else:
                        cur.execute("UPDATE usuarios SET assinatura_status='suspensa' WHERE escola_id=?", (assinatura['escola_id'],))
                    flash('Acesso suspenso. A cobrança no gateway não foi cancelada.', 'sucesso')

                elif acao == 'cancelar':
                    checkout_id = (assinatura['gateway_checkout_id'] or '').strip()
                    if checkout_id and assinatura['checkout_status'] == 'aguardando':
                        try:
                            _asaas_request('POST', f'/checkouts/{checkout_id}/cancel')
                        except Exception:
                            db.rollback()
                            flash('Não foi possível cancelar o checkout no Asaas.', 'erro')
                            return redirect(url_for('gestao_assinaturas'))
                    gateway_subscription_id = (assinatura['gateway_subscription_id'] or '').strip()
                    if gateway_subscription_id and (assinatura['gateway'] or '').lower() == 'asaas':
                        try:
                            _asaas_request('DELETE', f'/subscriptions/{gateway_subscription_id}')
                        except Exception as e:
                            db.rollback()
                            flash(f'Não foi possível cancelar no Asaas: {e}', 'erro')
                            return redirect(url_for('gestao_assinaturas'))
                    cur.execute("""UPDATE assinaturas_saas
                        SET status='cancelada', renovacao_automatica=0, cancelada_em=CURRENT_TIMESTAMP,
                            atualizado_em=CURRENT_TIMESTAMP WHERE id=?""", (assinatura_id,))
                    if assinatura['tipo_conta_atual'] == 'autonomo':
                        cur.execute("UPDATE usuarios SET assinatura_status='cancelada' WHERE id=?", (assinatura['usuario_id'],))
                    else:
                        cur.execute("UPDATE usuarios SET assinatura_status='cancelada' WHERE escola_id=?", (assinatura['escola_id'],))
                    flash('Assinatura cancelada com sucesso.', 'sucesso')

                elif acao == 'alterar_plano':
                    novo_plano = (request.form.get('plano_codigo') or '').strip().lower()
                    if novo_plano not in PLANOS:
                        flash('Plano inválido.', 'erro')
                        return redirect(url_for('gestao_assinaturas'))
                    tipo_esperado = 'professor' if assinatura['tipo_conta_atual'] == 'autonomo' else 'instituicao'
                    if PLANOS[novo_plano]['tipo'] != tipo_esperado:
                        flash('Esse plano não é compatível com o tipo da conta.', 'erro')
                        return redirect(url_for('gestao_assinaturas'))

                    # Ao mover uma assinatura Asaas do Professor para o Gratuito,
                    # cancela também a recorrência para não continuar cobrando.
                    if novo_plano == 'gratuito' and (assinatura['gateway'] or '').lower() == 'asaas':
                        try:
                            if assinatura['gateway_checkout_id'] and assinatura['checkout_status'] == 'aguardando':
                                _asaas_request('POST', f"/checkouts/{assinatura['gateway_checkout_id']}/cancel")
                            if assinatura['gateway_subscription_id']:
                                _asaas_request('DELETE', f"/subscriptions/{assinatura['gateway_subscription_id']}")
                        except Exception as e:
                            db.rollback()
                            flash(f'Não foi possível cancelar a recorrência no Asaas: {e}', 'erro')
                            return redirect(url_for('gestao_assinaturas'))

                    novo_status = 'gratuita' if novo_plano == 'gratuito' else 'ativa'
                    cur.execute("""UPDATE assinaturas_saas
                        SET plano_codigo=?, status=?, renovacao_automatica=?,
                            cancelada_em=CASE WHEN ?='gratuito' THEN CURRENT_TIMESTAMP ELSE NULL END,
                            atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                        (novo_plano, novo_status, 0 if novo_plano == 'gratuito' else 1, novo_plano, assinatura_id))
                    if assinatura['tipo_conta_atual'] == 'autonomo':
                        cur.execute('UPDATE usuarios SET plano_codigo=?, assinatura_status=? WHERE id=?',
                                    (novo_plano, novo_status, assinatura['usuario_id']))
                        if assinatura['escola_id']:
                            cur.execute('UPDATE escolas SET plano_codigo=? WHERE id=?', (novo_plano, assinatura['escola_id']))
                    else:
                        cur.execute('UPDATE escolas SET plano_codigo=? WHERE id=?', (novo_plano, assinatura['escola_id']))
                        cur.execute('UPDATE usuarios SET plano_codigo=?, assinatura_status=? WHERE escola_id=?',
                                    (novo_plano, novo_status, assinatura['escola_id']))
                    flash('Plano da assinatura atualizado.', 'sucesso')
                else:
                    flash('Ação de assinatura inválida.', 'erro')
                    return redirect(url_for('gestao_assinaturas'))

                db.commit()
                return redirect(url_for('gestao_assinaturas'))

            q = (request.args.get('q') or '').strip()
            status = (request.args.get('status') or '').strip().lower()
            plano = (request.args.get('plano') or '').strip().lower()
            tipo = (request.args.get('tipo') or '').strip().lower()

            filtros = []
            params = []
            if q:
                filtros.append("(lower(COALESCE(u.nome,'')) LIKE ? OR lower(COALESCE(u.email,'')) LIKE ? OR lower(COALESCE(e.nome_instituicao,'')) LIKE ?)")
                termo = f"%{q.lower()}%"; params.extend([termo, termo, termo])
            if status:
                filtros.append("lower(COALESCE(a.status,'')) = ?"); params.append(status)
            if plano:
                filtros.append("lower(COALESCE(a.plano_codigo,'')) = ?"); params.append(plano)
            if tipo == 'professor':
                filtros.append("COALESCE(u.tipo_conta,'institucional')='autonomo'")
            elif tipo == 'instituicao':
                filtros.append("COALESCE(u.tipo_conta,'institucional')!='autonomo'")
            where = ('WHERE ' + ' AND '.join(filtros)) if filtros else ''

            assinaturas = cur.execute(f"""
                SELECT a.*, u.nome AS usuario_nome, u.email, u.tipo_conta,
                       e.nome_instituicao, p.nome AS plano_nome, p.valor_mensal,
                       pg.status AS pagamento_status, pg.valor AS pagamento_valor,
                       pg.vencimento AS pagamento_vencimento, pg.pago_em,
                       pg.forma_pagamento, pg.invoice_url, pg.bank_slip_url
                FROM assinaturas_saas a
                JOIN usuarios u ON u.id=a.usuario_id
                LEFT JOIN escolas e ON e.id=a.escola_id
                LEFT JOIN planos_saas p ON p.codigo=a.plano_codigo
                LEFT JOIN pagamentos_saas pg ON pg.id=(
                    SELECT pg2.id FROM pagamentos_saas pg2
                    WHERE pg2.assinatura_id=a.id ORDER BY pg2.id DESC LIMIT 1
                )
                {where}
                ORDER BY a.id DESC
            """, tuple(params)).fetchall()

            resumo = cur.execute("""
                SELECT COUNT(*) total,
                       SUM(CASE WHEN lower(COALESCE(status,'')) IN ('ativa','gratuita','trial','isenta') THEN 1 ELSE 0 END) liberadas,
                       SUM(CASE WHEN lower(COALESCE(status,'')) IN ('pendente','vencida','atrasada') THEN 1 ELSE 0 END) pendentes,
                       SUM(CASE WHEN lower(COALESCE(status,''))='cancelada' THEN 1 ELSE 0 END) canceladas
                FROM assinaturas_saas
            """).fetchone()
            receita = cur.execute("""
                SELECT COALESCE(SUM(p.valor_mensal),0)
                FROM assinaturas_saas a JOIN planos_saas p ON p.codigo=a.plano_codigo
                WHERE lower(COALESCE(a.status,'')) IN ('ativa','isenta') AND COALESCE(a.isento,0)=0
            """).fetchone()[0]

            return render_template('saas/assinaturas_admin.html', assinaturas=assinaturas,
                                   resumo=resumo, receita=receita, planos=PLANOS,
                                   filtros={'q':q, 'status':status, 'plano':plano, 'tipo':tipo})
        finally:
            db.close()

    @app.route('/minha-assinatura')
    def minha_assinatura():
        if not session.get('usuario_id'):
            return redirect(url_for('login'))

        # Usa exatamente a mesma conta efetiva aplicada pelo bloqueio SaaS.
        # Assim, um professor institucional coberto por cortesia da escola não
        # volta a enxergar uma assinatura individual pendente nesta página.
        info = assinatura_usuario(session['usuario_id'])
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            pagamentos = []
            assinatura_id = info['assinatura_id'] if info else None
            if assinatura_id:
                pagamentos = cur.execute("""SELECT * FROM pagamentos_saas
                    WHERE assinatura_id=? ORDER BY id DESC LIMIT 12""", (assinatura_id,)).fetchall()
            dados_cobranca = cur.execute(
                'SELECT cpf, telefone, email, nome FROM usuarios WHERE id=? LIMIT 1',
                (session['usuario_id'],)
            ).fetchone()
            return render_template('saas/minha_assinatura.html', assinatura=info, pagamentos=pagamentos,
                                   dados_cobranca=dados_cobranca,
                                   asaas_configurado=_asaas_configurado(),
                                   asaas_sandbox=_asaas_base_url().startswith('https://api-sandbox.asaas.com'))
        finally:
            db.close()

    @app.route('/minha-assinatura/cancelar', methods=['POST'])
    def cancelar_minha_assinatura():
        """Cancela a renovação e mantém acesso até o fim do período vigente."""
        uid = session.get('usuario_id')
        if not uid:
            return redirect(url_for('login'))
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            a = cur.execute("""SELECT a.*,COALESCE(u.tipo_conta,'institucional') tipo_conta_atual
                FROM assinaturas_saas a JOIN usuarios u ON u.id=a.usuario_id
                WHERE a.usuario_id=? ORDER BY a.id DESC LIMIT 1""", (uid,)).fetchone()
            if not a:
                flash('Assinatura não encontrada.', 'erro')
                return redirect(url_for('minha_assinatura'))
            if int(a['isento'] or 0)==1:
                flash('Contas com cortesia não possuem cobrança recorrente para cancelar.', 'aviso')
                return redirect(url_for('minha_assinatura'))
            if (a['plano_codigo'] or '').lower() == 'gratuito':
                flash('Você já está no Plano Gratuito.', 'aviso')
                return redirect(url_for('minha_assinatura'))
            if int(a['cancelamento_agendado'] or 0)==1:
                flash('O cancelamento desta assinatura já está agendado.', 'aviso')
                return redirect(url_for('minha_assinatura'))

            # O direito de acesso depende de dias comprovadamente pagos, não de
            # um vencimento desatualizado em proxima_cobranca.
            data_paga = paid_until(cur, a['id'])
            data_trial = parse_date(a['teste_fim']) if a['status'] == 'trial' else None
            direito = max((d for d in (data_paga, data_trial) if d), default=None)
            acesso_ate = direito.isoformat() if direito and direito > date.today() else date.today().isoformat()

            # Cancela também um Checkout ainda aberto: ele não poderá criar uma
            # assinatura nova depois da solicitação de cancelamento.
            checkout_id = (a['gateway_checkout_id'] or '').strip()
            if checkout_id and a['checkout_status'] == 'aguardando':
                try:
                    _asaas_request('POST', f'/checkouts/{checkout_id}/cancel')
                except Exception:
                    db.rollback()
                    flash('Não foi possível cancelar o checkout no Asaas.', 'erro')
                    return redirect(url_for('minha_assinatura'))
            sub_id = (a['gateway_subscription_id'] or '').strip()
            if sub_id and (a['gateway'] or '').lower() == 'asaas':
                try:
                    _asaas_request('DELETE', f'/subscriptions/{sub_id}')
                except Exception:
                    db.rollback()
                    flash('Não foi possível cancelar a renovação no Asaas.', 'erro')
                    return redirect(url_for('minha_assinatura'))

            cur.execute("""UPDATE assinaturas_saas SET renovacao_automatica=0,cancelamento_agendado=1,
                acesso_ate=?,cancelada_em=CURRENT_TIMESTAMP,
                observacao_cobranca=?,atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                (acesso_ate, f'Cancelamento solicitado pelo assinante. Acesso mantido até {acesso_ate}.', a['id']))
            db.commit()
            flash(f'Assinatura cancelada. Seu acesso continua normalmente até {acesso_ate}.', 'sucesso')
            return redirect(url_for('minha_assinatura'))
        except Exception as e:
            db.rollback(); app.logger.exception('Erro no cancelamento pelo assinante')
            flash(f'Não foi possível cancelar a assinatura: {e}', 'erro')
            return redirect(url_for('minha_assinatura'))
        finally:
            db.close()

    @app.route('/minha-assinatura/upgrade', methods=['POST'])
    def upgrade_plano_professor():
        uid = session.get('usuario_id')
        if not uid:
            return redirect(url_for('login'))
        db = conectar_banco(); db.row_factory = sqlite3.Row
        try:
            a = db.execute("""SELECT a.id,a.plano_codigo,u.tipo_conta
                FROM assinaturas_saas a JOIN usuarios u ON u.id=a.usuario_id
                WHERE u.id=? ORDER BY a.id DESC LIMIT 1""", (uid,)).fetchone()
            if not a or a['tipo_conta'] != 'autonomo':
                flash('Esta contratação é exclusiva de professores autônomos.', 'erro')
            elif a['plano_codigo'] == 'gratuito':
                db.execute("UPDATE assinaturas_saas SET plano_pos_teste='professor' WHERE id=?", (a['id'],))
                db.commit()
                flash('Escolha a forma de pagamento para contratar o Plano Professor.', 'sucesso')
            return redirect(url_for('minha_assinatura'))
        finally:
            db.close()

    @app.route('/minha-assinatura/forma-pagamento', methods=['POST'])
    def configurar_forma_pagamento():
        """Configura cobrança sem receber número, validade nem CVV do cartão."""
        uid = session.get('usuario_id')
        if not uid:
            return redirect(url_for('login'))
        metodo = (request.form.get('metodo_pagamento') or '').strip().lower()
        if metodo not in ('pix','credit_card'):
            flash('Escolha uma forma de pagamento válida.', 'erro')
            return redirect(url_for('minha_assinatura'))
        if not _asaas_configurado():
            flash('Pagamentos indisponíveis: a administração precisa configurar a chave do Asaas e o token do webhook.', 'erro')
            return redirect(url_for('minha_assinatura'))
        db = conectar_banco(); db.row_factory = sqlite3.Row; cur = db.cursor()
        try:
            crypto = 'u.cpf_criptografado' if 'cpf_criptografado' in _cols(cur,'usuarios') else 'NULL'
            dados = cur.execute(f"""SELECT u.id AS usuario_id,u.nome,u.email,u.cpf,u.telefone,
                {crypto} AS cpf_criptografado,a.*
                FROM usuarios u JOIN assinaturas_saas a ON a.usuario_id=u.id
                WHERE u.id=? ORDER BY a.id DESC LIMIT 1""", (uid,)).fetchone()
            if not dados:
                raise RuntimeError('Assinatura não encontrada.')
            if dados['isento'] or dados['cancelamento_agendado']:
                flash('A assinatura possui cortesia ou cancelamento agendado.', 'erro')
                return redirect(url_for('minha_assinatura'))
            if dados['plano_codigo'] != 'professor' and dados['plano_pos_teste'] != 'professor':
                flash('Selecione primeiro o Plano Professor.', 'aviso')
                return redirect(url_for('minha_assinatura'))
            cpf_form = _somente_digitos(request.form.get('billing_cpf'))
            telefone_form = _somente_digitos(request.form.get('billing_phone'))
            cpf_salvo = descriptografar_cpf(dados['cpf_criptografado']) if dados['cpf_criptografado'] else None
            cpf_cobranca = cpf_form or _somente_digitos(cpf_salvo or dados['cpf'])
            telefone_cobranca = telefone_form or _somente_digitos(dados['telefone'])
            if not validar_cpf(cpf_cobranca) or len(telefone_cobranca) not in (10,11):
                flash('Informe CPF válido e telefone com DDD.', 'erro')
                return redirect(url_for('minha_assinatura'))
            if cpf_form or telefone_form:
                cur.execute('UPDATE usuarios SET cpf=?,telefone=? WHERE id=?',
                            (cpf_cobranca,telefone_cobranca,uid))
            # Preserva a próxima data contratada em trocas de método. Usuários
            # que vêm do plano grátis devem iniciar a cobrança hoje.
            vencimento = (str(dados['teste_fim'] or '')[:10]
                          if dados['status']=='trial'
                          else str(dados['proxima_cobranca'] or '')[:10])
            if not vencimento or vencimento < date.today().isoformat():
                vencimento = date.today().isoformat()
            customer_id = _asaas_obter_ou_criar_cliente(uid,dados['nome'],dados['email'],
                cpf_cobranca,telefone_cobranca,dados['gateway_customer_id'])
            sub_id = (dados['gateway_subscription_id'] or '').strip()
            cid_atual = (dados['gateway_checkout_id'] or '').strip()
            if metodo == 'credit_card':
                # Se já houver checkout válido, não cria uma segunda assinatura.
                if cid_atual and dados['checkout_status']=='aguardando' and \
                        (dados['checkout_expira_em'] or '') > datetime.now(timezone.utc).isoformat():
                    db.commit()
                    return redirect(f'https://asaas.com/checkoutSession/show?id={cid_atual}')
                urls = {'successUrl':url_for('retorno_checkout_professor',situacao='sucesso',_external=True,_scheme='https'),
                        'cancelUrl':url_for('retorno_checkout_professor',situacao='cancelado',_external=True,_scheme='https'),
                        'expiredUrl':url_for('retorno_checkout_professor',situacao='expirado',_external=True,_scheme='https')}
                cid,link = _asaas_criar_checkout_cartao(dados['id'],customer_id,vencimento,urls)
                try:
                    if sub_id:
                        _asaas_request('DELETE',f'/subscriptions/{sub_id}')
                except Exception:
                    _asaas_request('POST',f'/checkouts/{cid}/cancel')
                    raise
                cur.execute("""UPDATE assinaturas_saas SET gateway='asaas',gateway_customer_id=?,
                    gateway_subscription_id=NULL,gateway_checkout_id=?,checkout_status='aguardando',
                    checkout_expira_em=?,metodo_pagamento='credit_card',renovacao_automatica=1,
                    plano_pos_teste='professor',proxima_cobranca=?,atualizado_em=CURRENT_TIMESTAMP
                    WHERE id=?""",
                    (customer_id,cid,(datetime.now(timezone.utc)+timedelta(minutes=60)).isoformat(),vencimento,dados['id']))
                db.commit()
                return redirect(link)
            # PIX utiliza assinatura mensal normal no Asaas. Cartão utiliza checkout hospedado.
            if cid_atual and dados['checkout_status']=='aguardando':
                _asaas_request('POST',f'/checkouts/{cid_atual}/cancel')
            if sub_id:
                sub = _asaas_request('PUT',f'/subscriptions/{sub_id}',json_data={
                    'billingType': 'PIX', 'updatePendingPayments': True})
            else:
                sub = _asaas_localizar_assinatura_pix(dados['id'],customer_id)
                if not sub:
                    sub = _asaas_criar_assinatura(dados['id'],customer_id,metodo,vencimento)
                sub_id = sub.get('id')
            if not sub_id:
                raise AsaasApiError('O Asaas não confirmou o identificador da assinatura. Contate o suporte.', codigo='RESPOSTA')
            cur.execute("""UPDATE assinaturas_saas SET gateway='asaas',gateway_customer_id=?,
                gateway_subscription_id=?,gateway_checkout_id=NULL,checkout_status=NULL,
                metodo_pagamento=?,renovacao_automatica=1,plano_pos_teste='professor',
                proxima_cobranca=?,atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                (customer_id,sub_id,metodo,sub.get('nextDueDate') or vencimento,dados['id']))
            db.commit()
            try:
                pg = _asaas_primeiro_pagamento(sub_id)
            except AsaasApiError:
                app.logger.warning('Consulta da primeira cobrança PIX indisponível. assinatura_id=%s', dados['id'])
                pg = None
            _registrar_pagamento(cur,dados['id'],metodo,pg)
            reconcile(cur,dados['id'])
            db.commit()
            flash('Forma de pagamento atualizada. O acesso pago depende da confirmação pelo Asaas.', 'sucesso')
            return redirect(url_for('minha_assinatura'))
        except AsaasApiError as exc:
            db.rollback()
            app.logger.warning('Falha Asaas na mudança de método: tipo=%s http=%s usuario_id=%s',
                               exc.codigo, exc.http_status, uid)
            flash(str(exc), 'erro')
            return redirect(url_for('minha_assinatura'))
        except Exception:
            db.rollback()
            referencia = uuid.uuid4().hex[:8].upper()
            app.logger.exception('Erro interno na forma de pagamento. referencia=%s usuario_id=%s', referencia, uid)
            flash(f'Não foi possível alterar a cobrança por erro interno. Informe o código {referencia} ao suporte.', 'erro')
            return redirect(url_for('minha_assinatura'))
        finally:
            db.close()

    @app.route('/gestao/cortesias/<int:assinatura_id>/excluir', methods=['POST'])
    def excluir_cortesia(assinatura_id):
        if session.get('usuario_cargo', '').strip() != 'Administrador Geral':
            flash('Apenas o Administrador Geral pode excluir cortesias.', 'erro')
            return redirect('/dashboard')
        db=conectar_banco(); db.row_factory=sqlite3.Row; cur=db.cursor()
        try:
            a=cur.execute('SELECT * FROM assinaturas_saas WHERE id=? AND COALESCE(isento,0)=1',(assinatura_id,)).fetchone()
            if not a:
                flash('Cortesia não encontrada.', 'erro')
                return redirect(url_for('gestao_cortesias'))
            status_padrao = 'ativa' if a['plano_codigo']=='gratuito' else 'pendente'
            cur.execute("""UPDATE assinaturas_saas SET isento=0, motivo_isencao=NULL,
                isencao_inicio=NULL, isencao_fim=NULL, status=?, gateway='manual', atualizado_em=CURRENT_TIMESTAMP
                WHERE id=?""", (status_padrao, assinatura_id))
            if a['escola_id']:
                cur.execute('UPDATE usuarios SET assinatura_status=? WHERE escola_id=?',(status_padrao,a['escola_id']))
            else:
                cur.execute('UPDATE usuarios SET assinatura_status=? WHERE id=?',(status_padrao,a['usuario_id']))
            db.commit(); flash('Cortesia excluída. A conta voltou para a cobrança normal.', 'sucesso')
        finally:
            db.close()
        return redirect(url_for('gestao_cortesias'))

    @app.before_request
    def proteger_saas_e_limites():
        # O logout precisa passar sem qualquer sincronização/recriação da sessão.
        # Essa verificação deve ocorrer antes de consultar usuario_id ou o banco.
        if request.endpoint == 'logout' or request.path.rstrip('/') in {'/logout', '/sair'}:
            return None

        if not session.get('usuario_id'):
            return None

        # Sincroniza a identidade da sessão com o registro atual do banco em
        # toda requisição autenticada. Assim, nome, cargo, tipo de conta e
        # escola nunca permanecem herdados de um login anterior.
        db_identidade = conectar_banco()
        db_identidade.row_factory = sqlite3.Row
        try:
            usuario_atual = db_identidade.execute("""
                SELECT u.id, u.nome, u.escola_id, u.tipo_conta, u.ativo,
                       c.nome AS cargo
                FROM usuarios u
                LEFT JOIN cargos c ON c.id = u.cargo_id
                WHERE u.id = ?
                LIMIT 1
            """, (session.get('usuario_id'),)).fetchone()
        finally:
            db_identidade.close()

        if not usuario_atual or int(usuario_atual['ativo'] or 0) != 1:
            session.clear()
            flash('Sua sessão expirou. Entre novamente.', 'aviso')
            return redirect(url_for('login'))

        tipo_conta_atual = (usuario_atual['tipo_conta'] or 'institucional').strip().lower()
        cargo_atual = (usuario_atual['cargo'] or '').strip()
        if tipo_conta_atual == 'autonomo':
            cargo_atual = 'Professor Autônomo'

        session['usuario_nome'] = usuario_atual['nome']
        session['usuario_cargo'] = cargo_atual
        session['tipo_conta'] = tipo_conta_atual
        session['escola_id'] = usuario_atual['escola_id']

        # Mantém o workspace do autônomo íntegro inclusive para contas antigas
        # e atualiza a sessão antes de qualquer rota de turma/aluno/prova.
        if session.get('usuario_cargo') == 'Professor Autônomo':
            workspace_id = garantir_workspace_autonomo(session['usuario_id'])
            if workspace_id:
                session['escola_id'] = workspace_id

        info = assinatura_usuario(session['usuario_id'])
        if not info:
            return None

        permitidos = {
            'login', 'logout', 'static', 'pagina_planos', 'site_planos',
            'cadastro_professor_autonomo', 'cadastro_concluido',
            'minha_assinatura', 'configurar_forma_pagamento', 'cancelar_minha_assinatura',
            'upgrade_plano_professor', 'retorno_checkout_professor', 'checkout_professor', 'checkout_aguardando',
            'asaas_webhook', 'site_inicio', 'site_recursos', 'site_professores',
            'site_instituicoes', 'site_contato', 'site_sobre', 'site_termos',
            'site_privacidade', 'gestao_cortesias', 'gestao_assinaturas', 'marca_publica', 'pwa_manifest', 'salvar_identidade_visual'
        }
        if not assinatura_ativa(info) and request.endpoint not in permitidos:
            flash('Sua assinatura não está ativa. Regularize o pagamento para liberar a plataforma.', 'erro')
            return redirect(url_for('minha_assinatura'))

        # O professor autônomo administra somente o próprio espaço.
        if info['tipo_conta'] == 'autonomo':
            path = request.path.rstrip('/')
            if path.startswith('/usuarios') or path.startswith('/gestao/instituicoes') or path.startswith('/permissoes'):
                flash('Essa área é exclusiva para contas institucionais.', 'erro')
                return redirect('/dashboard')

        if request.method != 'POST':
            # Recursos premium acessados por GET.
            if request.endpoint == 'corrigir_discursivas_aplicacao' and not possui_recurso(info, 'correcao_discursivas'):
                flash('A correção de discursivas está disponível no Plano Professor.', 'erro')
                return redirect(url_for('site_planos'))
            return None

        limites_por_endpoint = {
            'cadastrar_turma': 'turmas',
            'cadastrar_aluno': 'alunos',
            'gerar_prova': 'provas_mes',
            'gerar_prova_manual': 'provas_mes',
            'duplicar_prova': 'provas_mes',
        }
        tipo_limite = limites_por_endpoint.get(request.endpoint)
        if tipo_limite:
            permitido, mensagem = verificar_limite(conectar_banco, info, tipo_limite)
            if not permitido:
                flash(mensagem, 'erro')
                return redirect(url_for('site_planos'))

        # Impede criação/edição de questões discursivas no plano gratuito.
        if request.endpoint in {'cadastrar_questao', 'editar_questao'}:
            tipo_questao = (request.form.get('tipo_questao') or '').strip().lower()
            if tipo_questao in {'discursiva', 'resposta_curta', 'numerica'} and not possui_recurso(info, 'questoes_discursivas'):
                flash('Questões discursivas e abertas estão disponíveis no Plano Professor.', 'erro')
                return redirect(url_for('site_planos'))

        if request.endpoint == 'corrigir_discursivas_aplicacao' and not possui_recurso(info, 'correcao_discursivas'):
            flash('A correção de discursivas está disponível no Plano Professor.', 'erro')
            return redirect(url_for('site_planos'))

        return None
