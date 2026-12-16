# Arquedus – correções do módulo de pagamentos (16/12/2026)

## Alterações aplicadas

- Checkout seguro para **cartão de crédito** na página hospedada pelo Asaas. O número, CVV e vencimento do cartão deixam de passar pelo servidor da Arquedus. Não há salvamento desses dados no banco local.
- Mantidas assinaturas recorrentes via **PIX** pelo Asaas. **Boleto foi retirado como opção de pagamento**; cartão utiliza checkout hospedado.
- Assinatura com cartão criada via `POST /v3/checkouts` (`chargeTypes: ["RECURRENT"]`); vinculação de sua assinatura pelos eventos `SUBSCRIPTION_CREATED` e `PAYMENT_*`.
- Eventos de webhook autenticados com `ASAAS_WEBHOOK_TOKEN`, com identificador único persistido para impedir efeitos duplicados.
- Cobrança conciliada pelo ID da assinatura e do pagamento, impedindo que um pagamento de outro cliente libere o plano errado.
- Tratamento de estornos, vencimentos, pagamentos confirmados, cancelamentos, chargebacks e eventos fora de ordem.
- Prazo pago (`pago_ate`) calculado a partir dos vencimentos efetivamente pagos, sem confiar apenas em uma data de próxima cobrança potencialmente desatualizada.
- Cancelamento da assinatura recorrente e de checkouts pendentes, sem apagar dados do aluno, turma ou prova.
- Bloqueio de requisições financeiras sem token CSRF válido.
- Correção da identificação da assinatura no cadastro (evita confundir ID do usuário com o ID da assinatura).
- O usuário do Plano Gratuito pode selecionar o Plano Professor em `Minha Assinatura`, sem novo cadastro.
- CPF e telefone de cobrança podem ser fornecidos/atualizados na hora do checkout, sem obrigá-los no primeiro cadastro gratuito.
- Suspensão administrativa não é desfeita automaticamente por webhooks de pagamentos.

## Configuração necessária no Render / Asaas

1. **Faça backup do banco SQLite persistente** ANTES da implantação. A migração criará colunas e índices e consolidará registros duplicados de cobranças usando o mesmo `gateway_payment_id`.
2. Defina `ASAAS_ENV=sandbox` durante os testes, com a **chave correspondente ao Sandbox** em `ASAAS_API_KEY`.
3. Gere um token secreto forte, distinto da API Key, e informe o mesmo valor em `ASAAS_WEBHOOK_TOKEN` no Render e no campo `authToken` do webhook Asaas.
4. Cadastre como destino do webhook `https://SEU-DOMINIO/api/asaas/webhook` (HTTPS). Habilite os eventos: `PAYMENT_CREATED`, `PAYMENT_UPDATED`, `PAYMENT_CONFIRMED`, `PAYMENT_RECEIVED`, `PAYMENT_OVERDUE`, `PAYMENT_DELETED`, `PAYMENT_REFUNDED`, `PAYMENT_PARTIALLY_REFUNDED`, `PAYMENT_CHARGEBACK_REQUESTED`, `PAYMENT_CHARGEBACK_DISPUTE`, `PAYMENT_CHARGEBACK_REVERSED`, `CHECKOUT_PAID`, `CHECKOUT_CANCELED`, `CHECKOUT_EXPIRED`, `SUBSCRIPTION_CREATED`, `SUBSCRIPTION_UPDATED`, `SUBSCRIPTION_INACTIVATED`, `SUBSCRIPTION_DELETED`. Eventos não tratados são descartados com segurança.
5. Verifique se seu domínio público serve a Arquedus via HTTPS, porque os retornos de checkout apontam para ele.
6. Teste no Sandbox: novo cadastro, PIX, cartão, recusa de boleto em formulários, renovação, abandono do checkout, alteração da forma de pagamento, cancelamento, estorno e reenvio do mesmo evento. **Não ative produção antes de conferir esses casos no próprio Asaas.**
7. Depois dos testes, configure `ASAAS_ENV=production` e a chave de produção correspondente. **Não copie dados de clientes/assinaturas entre os dois ambientes.**

## Verificações locais desta entrega

- Compilação Python de todos os arquivos `.py` concluída sem erro.
- Templates Jinja dos formulários de pagamento validados sintaticamente.
- 7 testes locais da conciliação passaram (pagamento, duplicidade, período pago, estorno, evento atrasado, isolamento de assinatura, checkout).
- Migração SQLite e inclusão/atualização idempotente de cobrança testadas sem erro.
- **Ainda não foi possível executar a aplicação Flask inteira** neste ambiente de edição porque o pacote Flask não está instalado aqui, e não há acesso às credenciais reais do Asaas. Os testes integrados (`tests_pagamentos_saas.py`) podem ser executados em um ambiente com as dependências de `requirements.txt` instaladas.

## Arquivos principais alterados

`saas_arkedu.py`, `services/asaas_billing.py`, `templates/saas/checkout_professor.html`, `templates/saas/minha_assinatura.html`, `templates/saas/retorno_checkout.html`, `templates/saas/cadastro_professor.html`, `templates/saas/assinaturas_admin.html`, `templates/saas/cortesias.html`.

Documentação consultada: https://docs.asaas.com/docs/checkout-com-assinatura-recorrente e https://docs.asaas.com/docs/receba-eventos-do-asaas-no-seu-endpoint-de-webhook

## Atualização: boleto removido (16/12/2026)

- Boleto não aparece mais no cadastro/checkout do Professor, na alteração da forma de pagamento, nem no cadastro administrativo de instituição.
- O servidor rejeita `metodo_pagamento=boleto`, mesmo quando enviado manualmente ao endpoint. Somente **PIX e cartão de crédito** são aceitos para assinatura do professor; para cadastro institucional, o método interno **manual** continua disponível.
- A criação e a atualização de assinaturas no Asaas não solicitam mais `billingType=BOLETO`.
- Registros históricos e webhooks de boletos **continuam sendo reconhecidos** para preservar conciliação, histórico e auditoria; não são apagados do banco de dados.
- **Assinaturas antigas em boleto já criadas no Asaas não são canceladas ou convertidas automaticamente por esta atualização.** É necessário revisar e migrar essas assinaturas no Asaas ou solicitar que seus titulares selecionem PIX ou cartão na plataforma, validando a alteração.
- Antes da implantação em produção, testar PIX, cartão, tentativas de POST forjado com boleto e assinaturas legadas que ainda usam boleto.
