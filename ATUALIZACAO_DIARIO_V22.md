# Plataforma Educacional V22 — Refinamento visual do Diário de Classe

Base: Plataforma Educacional V21 — Diário por perfil, experimental.

## Novidades de interface

- Reorganização completa do Diário de Classe para seguir o design visual da ArkEdus.
- Cabeçalho compacto, com título, aviso de testes e atalho de configurações.
- Filtros em linha (escola, ano, turma, disciplina), com adaptação responsiva.
- Indicadores de docentes, matrículas, etapa e porcentagem de lançamentos.
- Abas de Frequência, Conteúdos, Notas e Situação simulada com ícones SVG consistentes.
- Tabela de registros com cabeçalho fixo, busca de estudantes, estados de preenchimento e campos sem setas numéricas.
- Botão de impressão do diário atualmente consultado.
- Barra de gravação fixa durante a navegação do painel de notas, sem salvar automaticamente.
- Interface para celular com lista de alunos em cartões, sem rolagem horizontal da página.
- Tela de configurações reformulada para utilizar a mesma linguagem visual.

## Compatibilidade e dados

- Permissões e vínculos de acesso continuam iguais à V21.
- O banco de dados experimental e suas regras de isolamento não foram alterados.
- A situação oficial dos estudantes e registros acadêmicos permanecem inalterados.
- Nenhuma alteração em rotas, tabelas ou formatos de dados; apenas HTML/CSS/JS da interface.

## Validação

- Teste existente `tests_diario_v21_standalone.py` aprovado (autorização, escopo e isolamento do banco oficial).
- Templates Jinja compilam sem erros.
- Layout renderizado em Chromium em desktop e mobile (com dados demonstrativos).
- Busca de aluno e atualização do indicador de nota testadas na prévia.
- Não foi executado deploy no Render nem verificado o resultado com contas reais.
