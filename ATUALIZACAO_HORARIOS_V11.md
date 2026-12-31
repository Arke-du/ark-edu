# Plataforma Educacional V11 — Ajustes visuais e funcionais da grade de horários

## Melhorias entregues

1. **Visual mais claro e alinhado ao padrão Plataforma Educacional**
   - Redução do aspecto escuro na tela da grade.
   - Cores dos cartões ajustadas para uma paleta mais escolar e mais fácil de ler.
   - Painéis, tabela e controles com visual semelhante às outras páginas da plataforma.

2. **Quadro unificado com múltiplos turnos**
   - Quando o filtro estiver em **Todos os turnos**, o quadro mostra **Matutino + Vespertino** no mesmo painel.
   - Para turmas que não possuem aula em determinado turno, os espaços aparecem com **X**, como solicitado.

3. **Melhoria na visualização por professor**
   - Cada célula agora mostra a **disciplina** e, abaixo, a **turma atendida**.
   - Nome do professor exibido de forma mais limpa no lado esquerdo da grade.

4. **Tela ampliada para abrir a grade**
   - Os botões de abrir grade/editor agora podem abrir em **nova aba/tela**.
   - Na tela ampliada, a navegação lateral é ocultada para ganhar espaço horizontal.

5. **Semana mais visível sem depender de zoom do navegador**
   - O quadro ficou mais compacto.
   - As células foram reduzidas para facilitar a visualização da semana completa.
   - O controle de tamanho da grade continua disponível.

6. **Impressão preservada**
   - Mantido o fluxo de impressão em páginas separadas por turma ou por professor.
   - Continua com logo da instituição e organização pronta para PDF.

## Arquivos alterados
- `horarios_novo.py`
- `templates/horarios_novo/index.html`
- `templates/horarios_novo/editor.html`
- `static/js/ark-horarios-editor-v9.js`
- `static/css/ark-horarios-light-v10.css`
