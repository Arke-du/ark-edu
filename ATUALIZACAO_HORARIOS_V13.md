# V13 — Disponibilidade e bandeja
- Disponibilidade por professor e período, persistida em nova tabela criada automaticamente, sem apagar horários existentes.
- Disponível por padrão; condicional tem prioridade inferior; indisponível bloqueia novas alocações e movimentos.
- Distribuição assistida continua incremental por turno e não rearranja aulas existentes. Se bloquear uma aula existente, retire-a manualmente e gere novamente.
- Arrastar da grade para a bandeja remove somente a alocação, preservando a matriz e atualizando a turma selecionada e contadores.
- Testes locais: sintaxe Python/JS e regressões V8/V9/V10. Não testado no Render nem em navegador real.
