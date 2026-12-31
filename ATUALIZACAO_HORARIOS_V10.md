# Plataforma Educacional V10 — Horários no padrão visual da plataforma

## O que muda

1. **Editor da grade** agora usa o `layout/base.html` da plataforma, mantendo o menu e o cabeçalho, em tema claro. Os componentes continuam diferenciados por cor.
2. **Todos os turnos**: o seletor acima da grade permite ver Matutino e Vespertino juntos, cada um com tabela própria e rolagem horizontal independente. Pode-se alternar entre *Turmas* e *Professores*.
3. **Editar turno**: acesse `Horários > Turnos`, clique em **Editar turno**, altere início/duração/intervalo e salve. Com aulas já distribuídas, a quantidade de aulas e a posição do intervalo não podem ser alteradas, mas os horários podem, preservando o ID dos períodos. O servidor impede colisões de professores entre turnos.
4. **Imprimir/PDF**: na grade, clique **Imprimir horários / PDF**; selecione Turmas ou Professores e um turno ou Todos. Abre uma prévia em A4 paisagem com o nome e a logo da instituição cadastrados, e **uma página por turma ou por professor**. Para professores que atuam em dois turnos, os dois quadros são mostrados juntos na mesma página. Clique em **Imprimir / Salvar PDF**.
5. Não altera o banco de dados, notas, matrículas ou a matriz curricular. Não reordena aulas já salvas.

## Instalação segura

Faça backup do código e banco de dados antes de aplicar. Com o repositório na V9 original, execute na pasta raiz:

```bash
git apply --check APLICAR_ATUALIZACAO_HORARIOS_V10.patch
git apply APLICAR_ATUALIZACAO_HORARIOS_V10.patch
python -m py_compile horarios_novo.py
python tests_horarios_v10.py
git add .
git commit -m "Visual claro, ambos os turnos e impressão individual V10"
git push origin main
```

Caso a primeira instrução apresente conflito, **não aplique a segunda**. Aplique manualmente sobre a versão mais recente revisando as diferenças.

## Verificação pós-deploy

- Abrir a grade em `?escola_id=<id>` e verificar visualização de todas as turmas.
- Escolher "Todos os turnos", verificar que horários existentes aparecem sem duplicação.
- Na visão Professores, verificar os dois turnos e conflitos conhecidos.
- Editar horários de um turno que já tenha alocações, mantendo mesma estrutura. Conferir que aulas antigas continuam alocadas.
- Imprimir uma escola que já tenha logo cadastrada (a função `upload_url` precisa conseguir carregar a imagem no servidor); checar A4 paisagem e 1 página por turma/professor no navegador usado.
- Não usar imagens ou nomes reais de estudantes para testar o módulo; a prévia entregue contém apenas dados ilustrativos.

Observação: o código foi testado localmente sem servidor Flask completo, mas a aplicação publicada precisa ser validada com login e dados reais em ambiente de testes.
