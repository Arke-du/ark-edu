# Plataforma Educacional V9 — Editor de horários em grade completa

## Referência visual

Esta versão substitui o quadro anterior por uma matriz compacta **inspirada na organização visual do aSc Timetables**: uma linha por turma ou professor, dias da semana agrupados no cabeçalho e períodos em colunas. Usa a identidade própria Plataforma Educacional, sem copiar ícones nem código do programa de referência.

## O que foi alterado

- **Acesso direto**: quando o turno já está configurado e existe turma ativa, abrir **Horários** mostra diretamente a grade. A configuração de turnos permanece em **⚙ Turnos** ou `?configurar=1`.
- **Grade por turmas**: uma linha para cada turma do turno ativo, aulas em cartões coloridos por componente, períodos numerados e intervalos marcados.
- **Grade por professores**: uma linha para cada professor com vínculo; aulas indicam em qual turma ele está. Esta visão é de consulta, para evitar ambiguidade ao editar várias turmas.
- **Bandeja inferior de disciplinas**: escolha a turma e veja as aulas semanais já distribuídas e pendentes por componente, conforme a matriz existente.
- **Distribuição manual**: clique em um cartão da bandeja e depois em um horário na linha da turma, ou arraste o cartão para a célula vazia.
- **Mover aula**: arraste uma aula ocupada para uma célula livre da *mesma turma*. Uma nova rota POST `/horarios/mover-aula` faz a operação atomicamente, impedindo perdas de aula por falha entre a exclusão e reinserção.
- **Segurança**: escopo da instituição, ano ativo, CSRF, compatibilidade de turno, conflito de professor e carga semanal continuam validados pelo servidor. Para remover uma aula, digitar **EXCLUIR**.
- **Filtros e zoom**: busca de turmas/professores, escolha de turno, ajuste do tamanho dos quadrinhos e impressão.
- **Celular**: não aumenta a largura da página; a grade possui rolagem horizontal própria e a primeira coluna permanece visível.

## O que esta versão NÃO faz

- Não é uma cópia nem uma integração com o software aSc Timetables.
- A distribuição assistida existente **não** é um otimizador completo de restrições (salas, indisponibilidades de professores, blocos pedagógicos etc.).
- Não modifica cargas horárias, disciplinas, turmas ou notas. O agendamento é salvo na mesma `horario_grade` da V8.
- Não permite arrastar aulas entre turmas (essa ação exigiria critérios adicionais de vínculo e de carga).

## Instalação a partir da V8

1. **Faça backup** do repositório e do banco antes de publicar.
2. Extraia `APLICAR_ATUALIZACAO_EDITOR_GRADE_V9.patch` na raiz do repositório atual (onde está `app.py`).
3. Execute o teste de compatibilidade:

```bash
git apply --check APLICAR_ATUALIZACAO_EDITOR_GRADE_V9.patch
```

4. Se não houver erros, aplique e publique:

```bash
git apply APLICAR_ATUALIZACAO_EDITOR_GRADE_V9.patch
git add .
git commit -m "Redesenha grade de horarios Plataforma Educacional V9"
git push origin main
```

5. Confirme que o Render publicou a revisão. Abra **Horários → Abrir editor de horários**. Faça primeiro um teste em uma instituição de demonstração, depois teste em navegador desktop e celular.

**Se o primeiro comando apresentar conflito, não aplique o patch.** Ele foi criado sobre a **V8** exata entregue anteriormente. Para quem instalou alterações adicionais, usar os arquivos em `arquivos_alterados/` somente após comparar diferenças, especialmente em `horarios_novo.py`.

## Verificações locais

- `python -m py_compile horarios_novo.py`
- `node --check static/js/ark-horarios-editor-v9.js`
- `python tests_horarios_integrados_v8.py`
- `python tests_horarios_grade_v9.py`
- Testes automatizados em navegador Chromium (390 e 1440 px): criação, arraste, remoção EXCLUIR, busca, visão de professor, sem rolagem horizontal da página.

**Integração com o Render e com o banco de produção não foi testada aqui.** Não aplique uma migração manual de dados: as tabelas existentes são reutilizadas.
