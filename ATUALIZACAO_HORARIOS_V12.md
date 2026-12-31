# Plataforma Educacional V12 — Quadro semanal compacto, dois turnos e tela ampliada

## Mudanças

- Uma única tabela para **Matutino + Vespertino** ao escolher **Todos os turnos**.
- Dias de segunda a sexta lado a lado, com os períodos ordenados e agrupados por turno.
- "X" nas células das turmas que não têm aula naquele turno.
- Visual claro, colunas compactas e paleta fixa por componente curricular (sem cores aleatórias por ID).
- Visão por professor: nome reduzido apenas na grade, com nome completo no tooltip; cada aula mostra abreviação da disciplina e da turma.
- **Ajustar à tela**: calcula automaticamente a largura das células para mostrar a semana inteira em telas desktop quando fisicamente possível. Em telas pequenas, mantém rolagem interna para preservar legibilidade.
- **Tela ampliada**: rota `?escola_id=...&turno=todos&janela=1`, sem menu lateral nem cabeçalho global, e botões de abertura do editor em nova aba pela tela de configuração.
- Impressão por professor ou turma, com logo e uma folha por pessoa/turma, preservada da V10.

## Arquivos alterados
- `horarios_novo.py`
- `templates/horarios_novo/editor.html`
- `static/js/ark-horarios-editor-v9.js`
- `static/css/ark-horarios-fit-v12.css` (novo)
- `ATUALIZACAO_HORARIOS_V12.md` (novo)

## Testes realizados
- `node --check` sem erro de sintaxe.
- `python3 -m py_compile` sem erro de sintaxe.
- Teste com navegador Chromium e dados simulados: 55 colunas, 12 turmas, 330 células bloqueadas, sem exceções JavaScript.
- Em telas de 1680 px e 1366 px de largura, a tabela coube integralmente no viewport da demonstração; na tela de 390 px de largura, houve rolagem interna esperada.
- Alternância para visualização de professores no navegador sem erros de execução.

## Importante
- Esses testes não foram feitos no banco de dados nem na hospedagem real da instituição. É necessário validar a integração em uma instituição de teste após deploy.
- Para aplicar, use um backup do repositório que esteja na **base V11**. Execute `git apply --check` antes de aplicar o patch.
- A grade mantém as regras de alocação e validações do backend existentes. Ela não é um otimizador automático equivalente ao aSc Timetables.
