# Plataforma Educacional V34 — correção definitiva do erro de finalização do ano letivo

## Causa identificada no código da V33

A rota POST `/anos-letivos/<id>/finalizar` e o sincronizador automático de anos letivos chamavam `agora_sistema()`, mas essa função não existia em `app.py`. O resultado era um `NameError` capturado como erro genérico, exibindo “Não foi possível finalizar o planejamento. Nenhuma alteração foi confirmada. Consulte os logs do Render.”.

## Correção

- Criada a função `agora_sistema()` em `app.py`, baseada em `datetime.now(ZoneInfo('America/Sao_Paulo'))`.
- Tanto a finalização de 2027 quanto o sincronizador por agendamento usam a mesma data civil de Brasília.
- Preservados os bloqueios de acesso, CSRF, isolamento por instituição e a transação SQLite com rollback em caso de falha.
- Não altera o esquema do banco nem exige migração.

## Como validar

1. Faça um backup do banco de dados do Render e dos arquivos persistentes.
2. Substitua os arquivos do projeto pelo conteúdo do ZIP V34 e publique o commit.
3. No menu **Anos Letivos**, **retome o planejamento existente de 2027** (não crie novamente o ano).
4. Confirme que todas as turmas estão com o status **Salvo**; clique em **Concluir planejamento**.
5. Se abrir apenas em 2027, mantenha desmarcada a opção **Abrir agora**.
6. Confira o status de 2027 na lista de anos. A matrícula real muda só na ativação do novo ano.

## Testes locais

`python tests_ano_letivo_v34.py` — cinco cenários: horário de Brasília; conclusão agendada; ativação imediata isolada; rollback em planejamento incompleto; sincronização após data prevista.

`python tests_ano_letivo_fluxo_v4.py` — cinco cenários adicionais já existentes de progressão e transições.

A validação completa com Flask e o banco real deve ser feita no Render, após o deploy.
