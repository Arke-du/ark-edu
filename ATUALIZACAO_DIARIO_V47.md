# Plataforma Educacional V47 — Frequência consolidada em grade de alunos × datas

## Objetivo

A chamada consolidada agora utiliza a mesma visualização contínua do modo **Por disciplina**: alunos nas linhas, **datas das aulas** nas colunas e ícones de Presente (✓), Falta (F), Falta Justificada (FJ) e Sem registro (·). A diferença é que **cada célula corresponde à presença de um aluno em TODAS as disciplinas/aulas do professor naquela data e turma**, em vez de corresponder a uma única aula.

## Fluxo

1. Diário de Classe > Frequência > escolha **Consolidada por data** no filtro superior.
2. Escolha a escola/turma (conforme o perfil). A plataforma identifica o professor vinculado; a secretaria/administração pode escolher o professor quando necessário.
3. Escolha o bimestre e o mês. A tabela mostra **oito datas por página**, com setas para as datas anteriores ou seguintes.
4. Clique nas células de cada estudante para alternar entre Presente, Falta, Justificada (quando permitida) e sem registro. O botão **Preencher vazios** alcança apenas a página visível, sem alterar presenças já informadas.
5. Use **Salvar frequência**. O servidor grava **somente as células alteradas** na base experimental, aplicando cada uma às aulas das disciplinas do mesmo professor na turma/data.
6. Para conferir quais disciplinas e períodos estão incluídos, clique no cabeçalho de uma data.

O modo **Por disciplina** não foi alterado.

## Proteções

- `!` (Divergente): o estudante tem marcações diferentes entre disciplinas/períodos da mesma data, ou há presença em algumas aulas e ausência de registro em outras. O sistema não escolhe um resultado automaticamente. O professor precisa clicar para uniformizar, e confirmar se a gravação substituir marcações anteriores.
- Alterações em células previamente preenchidas são confirmadas antes de sobrescrever. Nenhum registro de outro professor/turma/data pode ser modificado através desse fluxo.
- Vínculos, alunos matriculados, ano, bimestre, datas de aula e prazos são revalidados no backend. O servidor rejeita tentativas de enviar dados de outro professor, datas sem aulas e tokens de sessão incorretos.
- A gravação de múltiplas datas é transacional: nenhum registro é modificado se houver um conflito ou data inválida no lote. A nota/conteúdo e os registros oficiais da escola não são afetados.
- Ao tentar sair da página com alterações não salvas, há aviso de confirmação.

## Arquivos principais

- `diario_experimental.py`: carrega os estados da grade consolidada, diferencia inconsistências e adiciona o endpoint POST `/diario-experimental/api/frequencia-consolidada/grade`.
- `templates/diario_beta.html`: substitui o fluxo consolidado em três etapas pela matriz mensal de frequência.
- `static/js/diario-v47.js`: navegação por mês e blocos de oito datas, edição das células, conferência de aulas e salvamento em lote via AJAX.
- `static/css/diario-v47.css`: visual do quadro, mantendo o padrão ArkEdus.
- `tests_diario_v47_standalone.py`: testes isolados de múltiplas datas, múltiplas disciplinas, conflito, segurança e renderização.

## Atualização

1. Faça backup do banco principal e do banco experimental (`*.diario-beta.sqlite3`).
2. Extraia o ZIP completo sobre o projeto, mantendo arquivos de configuração do ambiente e dados persistentes fora da área substituída.
3. Instale/deploy no seu ambiente habitual e abra Diário de Classe > Frequência > Consolidada por data.
4. Teste com professor e administrador antes de liberar para todas as escolas.

Não há migração de esquema de banco de dados exigida especificamente pela V47. A versão foi verificada em testes isolados, não em produção.

## Git

```bash
git add .
git commit -m "V47 - frequencia consolidada em grade por datas"
git push origin main
```
