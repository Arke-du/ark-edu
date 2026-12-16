# Correção do erro de configuração de pagamento — Arquedus (16/12/2026)

## O que foi identificado na imagem

A mensagem genérica **“Não foi possível concluir a configuração. Confira seus dados ou tente novamente.”** era exibida quando qualquer exceção ocorria ao configurar uma assinatura do Professor. A mensagem não informava se a origem era credencial inválida, CPF/telefone rejeitado, permissão negada, rede, API indisponível ou banco de dados. A imagem, isoladamente, **não permite identificar a causa exata**.

## Ajustes realizados

1. O sistema mostra mensagens específicas para API Key inválida (401), permissão negada (403), cadastro/assinatura não encontrado (404), limite de requisições (429), dados recusados (400/422) e falhas do Asaas (5xx). Não mostra tokens, payloads, dados do cartão nem textos arbitrários da API.
2. Falhas de comunicação e timeout são tratadas separadamente, com orientação para evitar novos pagamentos até verificar o status.
3. Exceções locais geram código de referência curto, identificado também nos logs do Render, para permitir investigação sem expor detalhes internos ao assinante.
4. Antes de oferecer pagamentos, a aplicação verifica **ASAAS_API_KEY** e **ASAAS_WEBHOOK_TOKEN**.
5. Em PIX, quando o identificador da assinatura ainda não foi gravado localmente, consulta a API por `externalReference` **e cliente** antes de criar outra recorrência. Se houver múltiplas assinaturas ativas, interrompe e solicita revisão manual. Isso reduz risco de duplicidade após erros ou retentativas, mas não substitui testes end-to-end nem garante proteção contra envios simultâneos concorrentes.
6. A assinatura PIX é vinculada ao banco local *antes* de consultar a primeira cobrança. A falha isolada dessa consulta não provoca recriação automática da assinatura.
7. CPF e telefone ficaram obrigatórios no formulário de ativação do professor. PIX e cartão continuam habilitados; **boleto permanece indisponível para novas contratações**. Cartão continua usando o checkout hospedado pelo Asaas.

## Como encontrar a causa real do erro mostrado na imagem

1. No **Render** da aplicação, abra **Logs** e filtre por `Falha Asaas no cadastro do professor` ou `Erro interno no checkout Professor`.
2. Se ocorrer um novo erro, a interface exibirá mensagem específica ou um código de referência que pode ser procurado nos logs.
3. Confirme em **Environment**: `ASAAS_ENV=sandbox` acompanhado de uma `ASAAS_API_KEY` do Sandbox, ou `ASAAS_ENV=production` com a chave real de produção. Configure `ASAAS_WEBHOOK_TOKEN` no Render e a mesma string no webhook do painel Asaas. Nunca compartilhe as chaves ou tokens.
4. Confirme no painel Asaas se a assinatura foi criada antes de tentar novamente. Verifique por CPF do cliente / `externalReference` quando necessário. A aplicação tenta aproveitar uma assinatura existente, mas a conferência no painel continua recomendada após erros de rede.
5. Configure no painel Asaas o webhook HTTPS para `https://SEU-DOMINIO/api/asaas/webhook`, habilitando eventos de assinaturas, pagamentos e checkout.
6. Confira as permissões da chave de API para consultar/criar/alterar clientes, assinaturas e checkout.

## Testes

- `python tests_diagnostico_checkout_sem_flask.py` executa cenários isolados de respostas HTTP e prevenção de duplicidade (sem Flask).
- `python tests_conciliacao_asaas_sem_flask.py` exercita a conciliação local de pagamentos.
- A execução integral de `tests_pagamentos_saas.py` requer Flask e as demais dependências de `requirements.txt`.
- **Testes com credenciais reais, Render e Asaas Sandbox ainda são necessários**. Este pacote não confirma a causa do erro original sem o log correspondente, nem garante que as cobranças reais estão funcionando.

Documentação de referência:
- https://docs.asaas.com/reference/listar-assinaturas
- https://docs.asaas.com/docs/criando-uma-assinatura
- https://docs.asaas.com/docs/checkout-com-assinatura-recorrente
