# Plataforma Educacional V32 — Progressão resumida e ano letivo vigente do estudante

## Alterações

1. O cabeçalho do Portal do Aluno mantém a identificação da escola à esquerda; ano letivo e estudante passam a ficar agrupados à direita no computador, com layout responsivo no celular.
2. O Portal do Aluno reconhece a matrícula no ano letivo **ativo** da escola. Quando a escola ativa outro ano e o estudante recebe matrícula nele, a seleção muda automaticamente para o ano recém-ativado. A consulta manual a um ano anterior continua disponível até uma nova ativação. Não há atualização automática de matrícula com base apenas no calendário; ela continua dependendo da progressão oficial e da ativação do ano.
3. Na configuração de progressão existe uma visualização **Resumida por turma** e outra **Detalhada por estudante**. A resumida permite selecionar uma decisão coletiva, abrir exceções individualmente e salvar todas as turmas em uma transação.
4. A ação **Salvar todas as turmas** grava apenas o planejamento (tabelas ano_progressao_*). A matrícula e a situação acadêmica só mudam quando o gestor confirma e ativa o ano letivo segundo o fluxo já existente.

## Cuidados

- Faça backup do banco principal e dos bancos pedagógicos antes do deploy.
- Confira especialmente turmas terminais, alunos transferidos, repetentes e decisões excepcionais.
- A ativação programada de um ano segue o calendário definido pelo gestor. O processamento depende do fluxo de sincronização de anos letivos já existente.
- Nenhuma migração de banco nova é necessária; as tabelas de planejamento já existem desde versões anteriores.

## Validações locais

- Sintaxe Python e template Jinja.
- Troca automática de contexto quando abre ano letivo ativo e há matrícula no novo ano; preservação de consulta histórica e isolamento de escola.
- Teste de interface com Chromium: resumo, modo detalhado, decisões coletivas, payload de salvamento, prévias computador e celular.
- Teste SQLite simulado: salvamento atômico de várias turmas, não alteração de matrícula oficial e rollback ao faltar uma decisão.

**Pendente**: teste integrado com conta real de aluno/gestor e banco de produção no Render após deploy.
