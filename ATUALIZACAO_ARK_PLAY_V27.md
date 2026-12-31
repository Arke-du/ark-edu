# Plataforma Educacional V27 — Missões, pontos e agenda do estudante

## Alterações entregues

- O ARK PLAY do estudante apresenta **Pendentes**, **Concluídas** e **Perdidas**. Missões futuras aparecem em Pendentes com aviso de abertura; missões expiradas e não concluídas ficam em Perdidas.
- Acesso à missão e envio de respostas bloqueados no servidor antes da abertura e após o encerramento. Missões concluídas podem ser consultadas depois do prazo.
- Data e hora de abertura e encerramento configuradas durante a criação da missão, no formato brasileiro `DD/MM/AAAA HH:MM`, com validação no servidor e referência ao fuso `America/Sao_Paulo`.
- Pontos: **10 por resposta correta na missão, zero por resposta incorreta**. Reenvio não duplica pontuação. O total é mostrado na página inicial e no ARK PLAY.
- As revisões e o Laboratório dos Erros deixam de estar disponíveis: sem novos registros. O histórico anterior permanece no banco pedagógico para integridade e eventual auditoria.
- No portal inicial do aluno não aparece mais a listagem completa das avaliações; aparece o quadro com pontos, missões concluídas e **atividades pendentes** (missões + avaliações digitais ainda não enviadas, e avaliações impressas futuras programadas).
- O menu lateral do aluno deixa de ter a opção Resultados. A rota antiga continua acessível para compatibilidade; as consultas ficam em Avaliações.
- Os nomes das provas passam a texto, sem links. Botões de ação continuam disponíveis. Datas das avaliações passam a formato brasileiro e a informação duplicada do título foi removida.
- Cadastro de missão: filtros por palavra-chave, origem, dificuldade e assunto; prévia do enunciado integral e alternativas, com gabarito visível somente ao professor autenticado.
- O menu da equipe diferencia Jogos ao vivo de Missões de aprendizagem para reduzir repetição.
- Conquistas de revisão foram descontinuadas para novos lançamentos e substituídas por conquistas por acertos e missões sem erros. Conquistas já registradas no banco não são apagadas.

## Persistência e compatibilidade

- Banco acadêmico permanece somente leitura nas rotas novas do ARK PLAY. Pontos, missões e registros são armazenados no banco pedagógico separado `<DB_PATH>.ark-play-pedagogico.sqlite3`.
- As colunas opcionais `inicio_em` e `fim_em` são adicionadas automaticamente à tabela de missões, sem apagar dados. Missões antigas sem prazo continuam liberadas até serem concluídas.
- Os pontos históricos da V26 serão recalculados no padrão V27: **somente acertos iniciais** passam a contar. Isso pode diminuir a pontuação exibida em relação à V26, que também dava pontos por erro e revisão.
- Missões e conquistas antigas não são excluídas. Não apagar SQLite na implantação.
- A classificação depende da data e hora do servidor no fuso de Brasília.
- As listas de questões do banco oficial mantêm o limite existente de até 500 questões recentes por disciplina, além das questões criadas no ARK PLAY.

## Validação realizada

- Compilação Python dos arquivos alterados; validação de sintaxe JavaScript.
- Testes isolados de SQLite: estrutura de banco, migração, classificação temporal, soma de pontos, isolamento de alunos por instituição, criação com datas e resposta fora do prazo.
- Compilação dos templates Jinja, inclusive o portal e a interface de missão.
- Teste de interface em Chromium isolado: abas, busca, filtros vazios e seleção de questões.
- **Pendente**: testes HTTP reais na aplicação Flask e homologação no Render com contas reais de aluno e professor, em desktop e celular. O ambiente local não tinha a biblioteca Flask instalável.

## Implantação recomendada

1. Faça backup do banco acadêmico **e** do banco pedagógico antes do deploy.
2. Atualize os arquivos de aplicação usando o ZIP completo da V27. Não sobrescreva o banco de dados de produção.
3. Teste uma missão nova com janela de acesso, respostas corretas e incorretas, fechamento de prazo e aluno vinculado a outra turma.
4. Confira a página inicial do aluno e o cadastro com questões do banco e questões criadas no ARK PLAY.
