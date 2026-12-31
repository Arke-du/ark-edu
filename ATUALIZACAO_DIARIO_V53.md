# Plataforma Educacional V53 — Correção da substituição pela recuperação

## Regra de cálculo

A nota de recuperação **não é dividida** pelo número de avaliações nem convertida em outra escala.
A avaliação que pode ser substituída continua definida no cadastro das **Regras de avaliação**, em cada vínculo de escola, turma, disciplina e bimestre.

1. Compare a recuperação R diretamente com a nota original da avaliação-alvo N.
2. Se R > N, utilize R no lugar de N **somente para calcular** o resultado da fórmula configurada.
3. Se R <= N, mantenha N sem substituição.
4. A nota original e a recuperação continuam armazenadas separadamente.
5. O resultado não ultrapassa a nota máxima configurada pela instituição (geralmente 10,0), mesmo em fórmulas somatórias.
6. A situação Aprovado/Reprovado é atualizada imediatamente após a gravação. Quando faltam avaliações exigidas na fórmula, a situação permanece Pendente.

### Exemplo solicitado

Fórmula: `N1+N2+N3+N4+N5` com `N1=2`, `N2=2`, `N3=0`, `N4=0`, `N5=2`, recuperação R=5 e avaliação-alvo N1:

- Antes: 2+2+0+0+2 = **6,0**.
- Como 5 > 2, a nota usada na posição N1 passa a ser 5: 5+2+0+0+2 = **9,0**.
- Se a recuperação fosse 2 ou 1, a média continuaria **6,0**.
- A N1 original, de valor 2, continua disponível no banco; não é sobrescrita.

O cálculo anterior da V52 (R/quantidade para somas) foi removido. O sistema preserva a configuração do alvo e os registros existentes: **as médias exibidas são recalculadas usando a regra corrigida**, sem migração destrutiva de notas.

## Arquivos principais modificados

- `diario_experimental.py`: regra central de comparação e cálculo em tela, API individual, lote e relatórios, incluindo respeito ao teto institucional.
- `templates/diario_beta.html` e `templates/diario_relatorios.html`: explicações consistentes com a nova regra.
- `static/js/diario-v53.js` e `static/css/diario-v53.css`: cópias versionadas para evitar cache antigo do navegador.
- `tests_diario_v53_standalone.py`: testes automatizados com banco temporário incluindo substituição por valor maior, manutenção por valor menor ou igual, limites, lançamento individual/lote e relatório.

## Publicação

1. Faça backup do banco principal e do banco experimental `*.diario-beta.sqlite3`.
2. Descompacte a V53 e substitua os arquivos do projeto; **não substitua bancos persistentes nem variáveis de ambiente**.
3. Atualize a hospedagem e force uma atualização da página (`Ctrl+F5`).
4. Valide com uma turma de testes, conferindo a recuperação maior, menor, igual, e o limite de nota máxima.

```bash
git add .
git commit -m "V53 - corrigir substituicao direta da recuperacao"
git push origin main
```

Não foi realizado teste integrado em produção. A versão inclui testes locais e não altera os boletins oficiais.
