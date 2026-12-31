# Plataforma Educacional V24 — Frequência horizontal e conteúdos por data

- Base: versão completa V23. Mantidos vínculos e privilégios por usuário.
- Frequência exibe até três semanas de aulas programadas, com estudantes nas linhas e datas/períodos nas colunas. Aulas duplas no mesmo dia aparecem em colunas separadas.
- Marcação rápida de presente (P), falta (F), falta justificada (J) e sem lançamento; células bloqueadas pelo prazo permanecem somente leitura.
- Botão Preencher vazios marca como presentes somente células vazias e não substitui faltas existentes.
- Salvamento em lote transacional; cada aula é validada no servidor contra a grade e o vínculo do usuário e o prazo individual.
- Conteúdos agrupados por data: painel lateral com completos e pendentes; painel direito com campos de cada aula daquele dia; copiar texto para campos ainda vazios e consultar histórico.
- Os registros mantêm as chaves de aula do V23 e são salvos somente em SQLite experimental separado; nada é escrito no banco oficial.
- Os dias são projetados da grade semanal e ainda não consideram feriados, recesso ou mudanças históricas da grade.
- A navegação mostra janelas de três semanas; utilize as setas para consultar outras datas. Faça backup dos dois bancos antes do deploy.
