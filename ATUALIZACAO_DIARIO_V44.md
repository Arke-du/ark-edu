# Plataforma Educacional V44 — Relatórios, aulas manuais e frequência consolidada

Esta versão é um pacote completo baseado no ZIP V43. O Diário continua experimental e grava seus dados no banco separado `<BANCO_PRINCIPAL>.diario-beta.sqlite3`, sem lançar matrículas, notas nem frequências no banco oficial.

## Novidades

1. **Relatórios do Diário**: filtros de instituição, turma, disciplina, período e tipo com atualização assíncrona da prévia, sem recarregar a página inteira. A impressão usa layout A4 paisagem, cabeçalho com logo cadastrada (ou Plataforma Educacional, quando ausente), turma, disciplina, docentes, período, matrizes de frequência com legenda e totais P/F/J, tabelas de conteúdo, notas e recuperação, além de campos para assinaturas.
2. **Regras de avaliação**: visual simplificado, por grupos recolhíveis com resumo do número de vínculos, quantidade de turmas/disciplinas e busca localizada. As fórmulas e médias da V43 foram preservadas.
3. **Aula manual**: novo formulário recolhível nas telas de Frequência e Conteúdos. Permite definir data, período, hora inicial/final opcionais e professor autorizado. A data precisa estar no bimestre e não estar bloqueada como sem aula no calendário experimental. A aula manual aparece nos registros, nos resumos e nos relatórios. É gravada em `aulas_manuais` na base experimental, sem alterar o quadro de horários oficial.
4. **Frequência por disciplina e consolidada**: a tela mantém a opção individual e ganha o modo "Consolidada por data". Nesse modo, marca-se cada estudante uma vez, seleciona-se a data e o professor, e o sistema replica os registros exclusivamente para as aulas que esse professor leciona nessa turma/data. O servidor valida cada disciplina, período, vínculo, bimestre e prazo. Aulas de outros docentes, turmas e datas não recebem o lançamento. Quando existirem marcações diferentes, o sistema bloqueia a atualização até que o usuário marque a confirmação de substituição.
5. **Seleções globais**: aparência visual dos `select` nativos padronizada com bordas arredondadas, foco acessível e seta consistente com o design da ArkEdus. A lista de opções aberta continua sob controle do navegador/sistema operacional.
6. **Ícones**: uniformização da aparência dos ícones lineares nas configurações do Diário.

## Banco de dados

A tabela `aulas_manuais` é criada automaticamente na primeira chamada da função `beta()` após o deploy. Ela tem escopo por escola, ano, turma, disciplina, professor e data. Nenhum SQL precisa ser executado manualmente. **Faça backup do banco principal e do banco experimental antes do deploy.**

## Testes realizados

- `python tests_diario_v44_standalone.py`: passou. Inclui os cenários da V43, registro manual, relatório HTML, propagação para duas disciplinas do mesmo docente, autorização de professor e confirmação para sobrescrever lançamentos.
- Compilação de `diario_experimental.py`: passou.
- Compilação dos templates principais com Jinja2: passou.
- Verificação de sintaxe JS das duas rotinas novas: passou.
- A geração final de PDF pelo Chromium local **não pôde ser concluída neste ambiente**. Teste a prévia de impressão e o resultado A4 no navegador usado em produção antes de disponibilizar os relatórios como definitivos.
- O servidor Flask/ambiente de produção e a persistência real em hospedagem não foram executados aqui.

## Deploy e git

Extraia todo o ZIP sobre a pasta do repositório, preservando a estrutura. No terminal da pasta:

```bash
git add .
git commit -m "V44 - relatorios, aulas manuais, frequencia consolidada e interface"
git push origin main
```

Verifique as contas de Administrador Geral, gestão da instituição e Professor. Faça uma chamada por disciplina; depois faça uma chamada consolidada em uma turma onde o mesmo professor lecione duas disciplinas na mesma data e confira os resultados e a impressão do PDF.
