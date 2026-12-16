# Atualização — anos letivos, progressão e transferências

- A abertura manual do novo ano agora possui opção de progressão explícita.
- A tela principal mostra o agendamento automático dentro de configurações avançadas.
- Anos ativos já abertos exibem o botão **Fazer progressão**, que evita repetir matrículas já existentes.
- A regra de progressão usa a situação da matrícula do ano anterior: reprovados ficam na mesma série, aprovados seguem para a próxima e a 3ª série do Médio não é transferida automaticamente. Antes de usar, confira se as situações foram corretamente lançadas.
- Na página de cada turma de ano ativo, gestores autorizados podem transferir estudantes para outra turma da mesma escola e ano, com registro na tabela `aluno_transferencias`.
- Histórico de matrículas de anos anteriores é preservado.
- Turmas de destino podem ser criadas automaticamente durante a progressão se ainda não existirem.

## Como usar
1. Antes de criar novo ano, confira os resultados finais.
2. Em **Anos Letivos**, preencha novo ano, marque **Copiar turmas** e **Fazer progressão dos estudantes** e abra o ano.
3. Se o ano já estiver aberto, use **Fazer progressão** na sua linha da tabela.
4. Em **Turmas → Abrir turma**, encontre o estudante e use **Transferir** para mudar de turma.
5. Faça backup do banco antes de qualquer operação de virada de ano.

## Validação
- Python compilado; Jinja da tela de anos letivos e de turma analisados sem erro.
- 3 testes unitários da progressão e transferência passaram em banco SQLite em memória.
- Não foram executados testes integrados com o banco em produção nem interface navegada.
