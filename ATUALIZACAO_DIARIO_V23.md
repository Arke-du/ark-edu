# Plataforma Educacional V23 — Diário por aula e avaliações configuráveis

Base: ZIP completo da V22. Esta entrega preserva as rotas e permissões por vínculo da V21/V22.

## Visual e navegação

- Novo layout **Diário de Classe**, com filtros compactos e agenda semanal lateral.
- Cada aula prevista é derivada **em tempo de consulta** das tabelas oficiais `horario_grade` e `horario_periodos` (somente leitura), por escola, turma e disciplina. Para professores, exige ainda `horario_grade.professor_id` correspondente ao usuário logado.
- O usuário escolhe a aula já distribuída na grade e lança a frequência ou o conteúdo. Cada registro usa chave `AAAA-MM-DD@periodo_id`, permitindo várias aulas da mesma disciplina no mesmo dia.
- Lista semanal com indicação de preenchimento e histórico de aulas preenchidas. A navegação histórica só exibe os períodos atualmente autorizados ao usuário.
- Caso não exista aula distribuída para a semana, **não é possível lançar conteúdo ou frequência fora da grade**. O usuário pode navegar para outra semana.
- Aba de notas apresenta N1 a N8 (conforme regra configurada), média calculada no servidor e resultados já lançados.

## Configurações experimentais

- Cada bimestre tem **data de início**, **término** e prazos independentes para lançar **notas**, **conteúdos** e **frequência**.
- Ao passar o prazo, lançamentos são recusados no servidor; consultas continuam disponíveis. A data-limite vale até o final do dia, conforme a data do servidor.
- Configuração de regra de avaliação: bimestre, **quantidade de notas (1 a 8)**, fórmula e seleção de turmas/disciplinas.
- Fórmulas aceitas: `N1`, `N2`..., operadores `+ - * /`, parênteses e funções `MEDIA()`, `MIN()`, `MAX()`. Implementadas com interpretação de AST restrita; não há `eval()`.
- As regras são aplicadas às combinações válidas de turma e disciplina da instituição. Regras conflitantes com notas já lançadas em colunas eliminadas são recusadas.
- Sem regra específica, o padrão é uma nota N1 (mantendo compatibilidade conceitual com a V22).

## Segurança e estrutura

- O SQLite acadêmico original é aberto via `mode=ro` e `PRAGMA query_only=ON`.
- Todos os registros experimentais são salvos no arquivo SQLite separado `<banco_oficial>.diario-beta.sqlite3`.
- Novas tabelas desse arquivo: `avaliacao_regras`, `avaliacao_notas`. A tabela `periodos` ganha colunas `prazo_notas`, `prazo_conteudo` e `prazo_frequencia` automaticamente, sem sobrescrever dados anteriores.
- Os registros experimentais antigos continuam armazenados na tabela `registros` e não são apagados na atualização.
- Os perfis continuam restritos aos vínculos de escola, turma e componente, com autorização validada no servidor.
- **Nenhuma nota, presença, recuperação, aprovação ou situação oficial é alterada.**

## Observações importantes

1. **As aulas futuras são projetadas a partir do horário semanal, não de um calendário letivo com feriados/recessos.** Não presumir que todo dia da semana seja letivo. O calendário de exceções é uma integração futura.
2. O histórico mostra registros associados aos horários atualmente vinculados. Alterações posteriores na grade podem exigir uma ferramenta de auditoria para recuperar registros de aulas antigas que perderam o vínculo atual.
3. Lançamentos de frequência/conteúdo antigos da V22 agrupados apenas por data são preservados, mas não atribuídos automaticamente a uma aula específica. Para evitar ambiguidades, não há migração automática silenciosa.
4. Os testes são locais e isolados; a execução completa no Render e no navegador com contas reais deve ser homologada antes de uso em produção.
5. Faça backup do banco principal **e do banco experimental** antes do deploy. O ambiente experimental continua separado dos boletins e relatórios oficiais.

## Verificações realizadas

- `python -m py_compile diario_experimental.py app.py`
- `python tests_diario_v23_standalone.py` (fixture SQLite e Flask simulado)
- Renderização Jinja das páginas Diário, Configurações e Regras de Avaliação
- Pré-visualização visual com Chromium em páginas HTML estáticas
