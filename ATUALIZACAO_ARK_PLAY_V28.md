# Plataforma Educacional V28 — ARK PLAY: filtros, imagens e usabilidade

## Alterações

1. Painel pedagógico do ARK PLAY: busca por título e filtros por turma, disciplina e situação (programada, em andamento e encerrada). Botão Limpar.
2. Cadastro de missão: seção de período separada com datas em `DD/MM/AAAA`, horários `HH:MM` (24h), limites validados no servidor em America/Sao_Paulo.
3. Banco de questões da missão: disponibiliza **todas as questões autorizadas ao usuário**, sem limitar a 500 registros ou à disciplina escolhida. Mostra também formatos incompatíveis para consulta, sem permitir publicá-los em tipo de jogo incompatível. Questões privadas de outra instituição não são exibidas.
4. Filtros de questão: pesquisa, origem, dificuldade, disciplina, assunto, habilidade BNCC, descritor SAEB e compatibilidade com o jogo. Prévia com enunciado, alternativas, gabarito e imagens.
5. Exibição de imagens: usa `enunciado_html`, `imagem` e imagem das alternativas em `alternativas_json`, tratando dados em base64 e uploads cadastrados. URLs e HTML continuam tratados pelo sanitizador já existente do portal do aluno.
6. Aluno: opção *Minhas turmas* lista professores vinculados em `professor_vinculos` e `professor_componentes`, juntamente com as disciplinas; consulta restrita às matrículas do aluno.
7. Celular: a caixa de resposta mostra só um marcador de seleção visível; o input radio nativo permanece acessível para leitores de tela e teclado.
8. Padronização visual das telas do ARK PLAY com cartões, espaços, hierarquia e filtros responsivos.

## Observações

- A lista pode ficar lenta em instituições com acervos muito grandes, porque esta versão recupera todo o catálogo autorizado. Se necessário, uma evolução futura poderá trazer paginação e busca no servidor.
- Questões discursivas e questões com mais de uma alternativa correta aparecem para consulta, mas não podem ser usadas em jogos que exijam resposta única; isso impede um gabarito incorreto na missão.
- As imagens são carregadas dos uploads persistentes existentes. Arquivos que já tenham sido apagados do armazenamento não podem ser recuperados pelo layout.
- A atualização **não altera notas, matrículas, resultados ou pontuação já registrada no banco pedagógico**.
- Preserve `DATABASE_PATH`, `UPLOAD_FOLDER` e a persistência no Render; faça backup antes do deploy.

## Verificações locais

- `python tests_ark_play_v27.py`
- `python tests_ark_play_v28.py`
- `python -m py_compile app.py portal_aluno.py ark_play_pedagogico.py`
- `node --check static/js/ark-play-v28.js`
- Chromium: filtros das missões, seleção com filtros de questões, botão Limpar, marcação única no celular.

A integração completa com a conta real de cada perfil, imagens reais armazenadas no Render e o banco de produção deve ser homologada após o deploy.
