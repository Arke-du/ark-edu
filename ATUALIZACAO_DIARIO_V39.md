# Plataforma Educacional V39 — Diário de Classe (sobre V38)

## O que mudou

- Menu lateral com **Diário de Classe** expansível e links diretos para **Frequência**, **Notas**, **Conteúdos** e **Configurações** (esta última somente para perfis de gestão).
- Novo visual do Diário e das configurações seguindo as cores e os ícones do padrão ArkEdus.
- Seleção de **1º a 4º bimestre** nas três telas; Notas usa a regra de avaliação do bimestre e Frequência/Conteúdos projetam apenas aulas de datas pertencentes ao bimestre selecionado.
- **Calendário letivo experimental por escola e ano**: dias da semana, férias/recessos/feriados (data isolada ou intervalo de até 62 dias), sábados e aulas de reposição com grade de dia de referência. As datas não são preenchidas automaticamente: cada instituição deve configurar e conferir seus calendários.
- Novas utilidades de notas: preencher campos vazios de uma avaliação em lote e copiar notas de uma avaliação para outra, sem substituir notas existentes. O salvamento continua explícito por **Salvar notas**.
- Mantidas a grade horizontal de frequência, registro de conteúdo por aula e histórico de lançamentos da V24/V38.

## Banco de dados

**Nenhuma tabela do banco acadêmico oficial é modificada pelo Diário.** O módulo segue usando o arquivo independente `*.diario-beta.sqlite3`.

A única tabela nova é `dias_letivos_excecoes` (`escola`, `ano`, `data`, `tipo`, `dia_referencia`), criada automaticamente no banco experimental ao abrir o Diário. O campo `dias_semana` é guardado no JSON de configurações experimentais, de forma retrocompatível com registros existentes. Nenhuma frequência, conteúdo ou nota experimental é apagada pela atualização.

**Atenção:** se existirem aulas e registros experimentais em uma data que passar a ser marcada como sem aula, os registros continuam armazenados para auditoria/recuperação, mas essa data deixa de aparecer na agenda padrão da nova configuração. Confira as datas antes de salvar e faça backup dos bancos **oficial e experimental**.

## Guia rápido

1. Atualize a plataforma com o conteúdo completo do ZIP e faça deploy.
2. Acesse **Diário de Classe → Configurações** com perfil de gestão.
3. Selecione a escola e o ano letivo; informe início e término de cada bimestre, bem como os prazos de notas, conteúdos e frequência.
4. Escolha os dias da semana letivos. Adicione manualmente feriados, recessos ou datas de reposição; reposição pode usar a grade semanal de outro dia.
5. Salve. Acesse **Frequência** ou **Conteúdos**, selecione o bimestre e confira as aulas projetadas. A projeção lê a grade de horários da turma; **não cria alterações na grade oficial**.
6. Acesse **Notas** para lançar as avaliações do bimestre selecionado, conforme as fórmulas em **Configurações → Configurar avaliações**.

## Restrições e validação

- Perfis de professor continuam limitados aos vínculos de turma, disciplina e horários cadastrados. Configurações gerais ficam limitadas à gestão; validações ocorrem no servidor.
- Inclusões por data são validadas no servidor contra grade, exceções e bimestre; mudança de bimestre não pode acessar aulas de outro período.
- O prazo final cadastrado bloqueia lançamentos após sua data, mantendo consulta aos registros anteriores.
- Dados do Diário seguem **experimentais**, separados de notas e situação oficial dos estudantes.
- Nenhum calendário oficial de feriados é importado automaticamente; também não há alteração automática dos dados existentes quando se modifica um dia letivo.

## Verificações realizadas localmente

- Compilação do Python e templates Jinja.
- Testes de criação e leitura do calendário experimental, exclusão de feriados da projeção, reposição aos sábados e preservação por escola e bimestre.
- Testes simulados de gravação de frequência, registro de conteúdo, notas, permissões e rollback de configurações inválidas.
- Renderização visual das telas Notas e Configurações no Chromium com JavaScript sem erros. A prévia usa dados fictícios, não o banco real.

**Pendente:** homologação do deploy, login por perfis e integração com grade e banco reais no Render antes de liberar o uso institucional.
