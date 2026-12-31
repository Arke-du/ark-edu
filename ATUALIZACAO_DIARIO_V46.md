# Plataforma Educacional V46 — Filtro de frequência por modo e datas da chamada consolidada

Esta versão atualiza a V45, preservando as funções anteriores e o banco experimental do Diário de Classe.

## Mudança de fluxo

1. Na tela **Diário de Classe → Frequência**, o filtro superior apresenta **Tipo de frequência** com as opções **Por disciplina** e **Consolidada por data**.
2. Em **Por disciplina**, o filtro de **Disciplina** aparece e o lançamento tradicional por aula/período permanece disponível.
3. Em **Consolidada por data**, o filtro de Disciplina é ocultado. Para administradores/gestores com mais de um docente vinculado à turma, aparece a seleção de **Professor responsável**; no perfil Professor, o sistema usa automaticamente o docente autenticado. A seleção de modo, escola, turma ou professor atualiza o conteúdo sem recarregar a página inteira (AJAX, como o restante do Diário).
4. Abaixo do bimestre, a tela mostra **Datas das aulas geradas**, extraídas da grade real do professor e do calendário letivo, com filtro mensal, quantidade de aulas e disciplinas por data. O sistema já seleciona uma data válida; ao clicar numa data, apresenta automaticamente a prévia das aulas (disciplina e período) que serão atingidas.
5. O usuário marca presença/falta/falta justificada uma vez por estudante e confirma a gravação. A frequência é aplicada a **todas as aulas vinculadas ao professor naquela turma e naquela data**, não somente à disciplina que estivesse selecionada anteriormente.
6. O modo é preservado no link ao trocar o bimestre e após salvar. O segundo seletor de modo que ficava no meio da página foi removido.

## Integridade e acesso

- A rotina de consolidação verifica, no servidor, o professor, seus vínculos na turma, a grade, o bimestre, o calendário e os prazos antes de escrever no banco experimental.
- Uma chamada não atinge aulas de outros docentes ou turmas. O sistema bloqueia substituição de registros diferentes, salvo se houver autorização explícita.
- A disciplina não é obrigatória para consultar ou gravar no modo consolidado; a checagem de vínculos usa a **turma** e o **professor**. No modo individual continua obrigatória.
- Os dados oficiais do boletim permanecem isolados do Diário experimental.

## Testes locais

- `python tests_diario_v46_standalone.py`
- `python tests_diario_v45_standalone.py`
- `python tests_diario_v44_standalone.py`
- `python tests_diario_v43_standalone.py`
- `python -m compileall -q .`
- `node --check static/js/diario-v46.js`

Os testes locais usam banco temporário e verificam o calendário gerado com duas disciplinas do mesmo professor, prévia sem filtro de componente, gravação e permissões de outro docente. Não incluem teste end-to-end no servidor publicado.

## Instalação e Git

Faça backup do banco principal e de `<BANCO_PRINCIPAL>.diario-beta.sqlite3` antes de atualizar. Extraia o ZIP na raiz de seu repositório e substitua os arquivos existentes. Depois execute:

```bash
git add .
git commit -m "V46 - filtro de frequencia e datas da consolidada"
git push origin main
```

A atualização só será publicada automaticamente se a hospedagem estiver conectada ao repositório e configurada para realizar o deploy após `git push`. Nenhum push nem alteração no servidor de produção foi executado por este pacote.
