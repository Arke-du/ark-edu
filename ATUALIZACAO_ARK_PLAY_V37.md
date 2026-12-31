# Plataforma Educacional V37 — ARK PLAY – Jornada de Aprendizagem

Base: Plataforma Educacional V36 (pacote completo). Esta versão acrescenta trilhas, etapas e conquistas ao ARK PLAY já existente.

## Novidades

- Professor: **ARK PLAY > Trilhas de aprendizagem**. Criar trilhas, selecionar turma e componente autorizado, definir meta de acertos, cadastrar e reordenar etapas, associar missões já publicadas, publicar/ocultar e acompanhar a turma.
- Estudante: **ARK PLAY > Minhas trilhas**. Percurso de fases, barras de progresso, desbloqueio sequencial e visualização por matrícula/ano letivo.
- **Conquistas**: Bronze, Prata, Ouro, Diamante e medalha de trilha completa, armazenadas sem repetição; as conquistas anteriores permanecem preservadas.
- **Praticar novamente**: quem concluiu as missões sem alcançar a meta pode praticar, com tentativas gravadas separadamente. Isso não remove respostas originais nem acrescenta pontos por questões repetidas.
- **Painel de acompanhamento**: progresso por aluno e etapas com menor índice de conclusão, sem rankings públicos.
- O nível do aluno usa 5 faixas: 0, 100, 250, 500 e 900 pontos. Permanecem os mesmos 10 pontos por acerto nas missões originais.
- O status **Domínio consolidado** exige mais de uma evidência de acerto em missões ou dias diferentes; concluir uma etapa não equivale automaticamente a domínio consolidado.

## Dados, segurança e permissões

Todos os registros novos ficam no banco pedagógico SQLite já usado pelo ARK PLAY (`<DB_PATH>.ark-play-pedagogico.sqlite3`). São criadas apenas as seguintes tabelas auxiliares: `jornada_trilhas`, `jornada_etapas`, `jornada_etapa_missoes`, `jornada_praticas` e `jornada_medalhas`.

Os registros de notas, médias, boletins, matrículas e frequência oficiais não são alterados. O aluno visualiza somente trilhas da escola e turma/ano letivo selecionados; as rotas conferem essa permissão no servidor. Professores e gestores seguem as permissões de turmas e componentes existentes. A publicação é impedida se houver etapas vazias ou missões sem questões.

Para preservar os resultados, a edição de uma trilha após sua publicação e resposta dos alunos é bloqueada: o caminho indicado é criar uma nova versão. Missões concluídas antes da criação de uma trilha são reconhecidas, sem duplicar pontuação.

## Instalação

1. Faça **backup dos bancos oficial e pedagógico** antes de atualizar.
2. Extraia este ZIP sobre uma cópia do projeto/repositório.
3. Execute `git add .`, `git commit -m "V37 - Jornada de Aprendizagem com trilhas e conquistas"`, `git push origin main`.
4. Confirme o deploy no Render e teste uma turma de demonstração antes de liberar para todas as escolas.

## Testes disponíveis

`python testes_jornada_v37.py` — testes locais sem acessar a produção, cobrindo migração idempotente, bloqueios, avanço por meta, prática, permissão por escola/turma, medalhas e registro das rotas.

**Validação ainda necessária:** testes HTTP integrados com Flask em ambiente de homologação, restauração do backup, concorrência de alunos, acessibilidade e visualização de conteúdos reais com imagens/anexos.
