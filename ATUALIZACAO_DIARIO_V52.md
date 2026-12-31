# Plataforma Educacional V52 — Recuperação configurada nas regras de avaliação

## Alterações

- A **avaliação substituída pela recuperação** é definida uma única vez em **Diário de Classe → Configurações → Regras de avaliação**. Cada regra é específica de escola, ano, turma, disciplina e bimestre. Pode-se configurar **Sem recuperação** ou **N1...N8**, limitado à quantidade de notas.
- A configuração pode ser feita na **criação**, **edição individual** ou **edição em grupo** das regras. Grupos são distinguidos também pela avaliação-alvo.
- A tela **Notas** não possui mais a coluna individual "Substitui". Mostra a nota de recuperação e indica no cabeçalho qual avaliação será substituída.
- Os endpoints de salvamento individual e em lote usam **exclusivamente o alvo da regra** (e ignoram parâmetros `substituir` enviados por navegadores antigos). Uma nova recuperação só pode ser registrada quando a regra estiver configurada.
- Recuperações existentes e notas originais são mantidas. A configuração central passa a orientar os próximos cálculos e pode recalcular médias antigas, somente mediante confirmação ao alterar a regra com lançamentos.
- A coluna `avaliacao_regras.recuperacao_substitui` é acrescentada automaticamente no banco experimental existente ao conectar. `NULL` identifica uma regra antiga ainda não migrada: até sua configuração, o cálculo de recuperações existentes preserva o alvo individual legado quando houver. `0` = recuperação desativada; `1..8` = avaliação-alvo.
- As notas originais e as notas de recuperação não são apagadas pela edição da regra; exclusão de regras com notas continua bloqueada.

## Como funciona a recuperação na fórmula somatória

Com a fórmula `N1+N2+N3+N4+N5`, cada parcela normalmente vale até 2 pontos, totalizando 10. Uma recuperação lançada na escala de 0 a 10 é convertida para a escala daquela parcela (`R/5`). Se N3=0 e R=5,0, N3 passa a equivaler a 1,0 no cálculo, sem apagar a N3 original. Uma média original 6,0 passa a 7,0. Se o alvo escolhido for N1=2,0, o cálculo permanece 6,0 porque a recuperação equivalente a 1,0 não melhora N1. Isso é explicado pelo título de média ao passar o mouse.

A recuperação não diminui a média do estudante; avaliações com notas pendentes permanecem pendentes até que a fórmula possa ser completada. **As regras de cálculo devem ser validadas pela escola**, especialmente quando há fórmulas diferentes da soma simples.

## Implantação

1. Fazer backup do banco oficial e de `*.diario-beta.sqlite3` e manter uma cópia da versão anterior.
2. Extrair este ZIP e atualizar o projeto, sem substituir o volume persistente de dados.
3. Após iniciar a aplicação, entrar nas Regras de avaliação e escolher a nota-alvo nos vínculos pertinentes. Regras antigas estão inicialmente **pendentes de configuração**.
4. Se já houver recuperações, autorizar conscientemente o recálculo quando necessário e conferir resultados de alguns estudantes antes de liberar aos professores.
5. Conferir tanto a tela Notas quanto os Relatórios; usar atualização forçada de cache (`Ctrl+F5`).

### Git

```bash
git add .
git commit -m "V52 - recuperacao configurada por regra de avaliacao"
git push origin main
```

## Verificação local

Executados testes isolados V43–V48 e V52, compilação Python e JS e compilação dos templates Jinja. Não foi executado teste integrado na hospedagem de produção.
