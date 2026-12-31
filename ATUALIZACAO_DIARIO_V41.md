# Plataforma Educacional V41 — Diário de Classe com salvamento automático

**Base utilizada:** V40 (`ArkEdus_V40_Diario_Filtros_Progresso_Pendencias.zip`).

## Alterações

1. **Notas:** cada nota é gravada no banco experimental automaticamente, após breve pausa na digitação ou ao sair do campo. A resposta do servidor atualiza a média e o progresso do bimestre. Enquanto não houver todas as notas exigidas pela fórmula, é exibida uma **média parcial ilustrativa das notas já registradas**, identificada como `Parcial` (não substitui a média final). O botão “Salvar notas” foi retirado.
2. **Lançamento em lote e cópia de avaliação:** passam a utilizar uma gravação atômica de até 500 células, preservando notas que já existiam.
3. **Conteúdos:** registro em uma lista organizada por **data / aula / conteúdo / situação**. Uma linha corresponde a um período real do horário. O conteúdo é salvo automaticamente; o histórico permanece visível na própria lista. Há filtro para listar somente pendências e navegação por intervalo.
4. **Filtros:** escola, ano, turma e disciplina no Diário continuam sem seleção inicial. A mudança dos filtros consulta a página via `fetch`, atualizando somente o conteúdo do Diário, sem recarregar o navegador. A navegação de bimestres e de intervalos na lista de conteúdos também é assíncrona.
5. **Configurações:** os filtros de escola e ano não vêm mais preenchidos. Para cada bimestre, o formulário apresenta **um único prazo final de lançamento** aplicado simultaneamente a notas, frequência e conteúdo; os três campos antigos permanecem no banco por compatibilidade. Se havia prazos diferentes, o formulário propõe o mais tardio dos três; confirme antes de salvar.
6. **Regras de avaliação:** página mais compacta, busca de turmas e disciplinas e geração automática de fórmula padrão ao mudar a quantidade de notas (se o professor não editou manualmente a fórmula).
7. **Preservação:** nenhuma operação do módulo escreve no banco acadêmico oficial. As novas rotas conferem perfil, vínculo, bimestre, escala de notas, aula da grade, calendário, prazo de lançamento e token CSRF.

## Novas rotas internas

- `POST /diario-experimental/api/salvar-nota`
- `POST /diario-experimental/api/salvar-notas-lote`
- `POST /diario-experimental/api/salvar-conteudo`

São usadas pela interface; não se destinam ao acesso direto sem sessão autenticada.

## Implantação

1. **Faça backup** do banco principal e de `*.diario-beta.sqlite3`.
2. Substitua a plataforma pelos arquivos da V41 e realize o deploy.
3. Acesse **Diário de Classe → Configurações**, selecione a escola e o ano e revise os quatro bimestres, especialmente o prazo único de cada um.
4. Em **Notas**, digite uma nota e verifique a confirmação de salvamento, recálculo da média, recarga da tela e persistência.
5. Em **Conteúdos**, digite um texto, altere a data/intervalo e retorne para confirmar que ficou gravado.
6. Teste com professor, secretaria e administração e confira as permissões por escola.
7. Teste o funcionamento completo no Render com o banco real **antes de habilitar uso generalizado**.

## Testes executados neste pacote

- 21 verificações isoladas de Python/SQLite: configuração de prazo único, notas individuais e em lote, fórmula, acesso por vínculo, bloqueios, conteúdo por aula e integridade do banco oficial.
- Compilação dos templates Jinja e sintaxe Python/JavaScript.
- Prévia de Notas, Conteúdos e Configurações no Chromium em larguras de computador e celular, sem erros de execução e sem rolagem horizontal indevida.
- Simulação no navegador de salvamento automático de uma nota e de um conteúdo com resposta JSON controlada.

**Limitação:** o ambiente local não disponibiliza Flask instalado. Os testes foram feitos de forma isolada e com uma interface renderizada para prévia, não substituindo a validação integrada com Flask, banco e autenticação reais no Render.
