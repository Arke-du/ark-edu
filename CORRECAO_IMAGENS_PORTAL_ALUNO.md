# Correção de imagens nas questões do Portal do Aluno — V3

## Erro confirmado
O editor das questões armazena imagens inseridas dentro de `enunciado_html`, mas a tela de revisão e a prova digital utilizavam apenas `enunciado`, o texto sem figuras. Isso deixava o aluno sem a imagem mesmo quando o arquivo existia.

## Alterações
- `portal_aluno.py`: inclui `enunciado_html` nos dados das questões usadas pelo aluno, com sanitização de HTML antes da entrega.
- `templates/aluno/revisao.html`: mostra o enunciado formatado com imagens, usando texto simples como alternativa.
- `templates/aluno/realizar.html`: renderiza o HTML seguro também durante a prova digital.
- `static/css/aluno-portal.css`: ajusta responsividade de figuras e imagens sem esticar o cartão.
- `static/js/aluno-imagens.js`: avisa quando um arquivo de imagem não carrega em vez de deixar área vazia.
- `templates/aluno/base.html`: carrega o JavaScript e renova a versão do CSS.

**Não foram modificadas** questões existentes, gabaritos, notas, correções, banco de dados, nem rotas administrativas.

## Importante sobre o Render
Se uma imagem estiver fisicamente ausente do diretório de uploads no servidor, nenhum ajuste de interface recupera o arquivo. Verifique no log do Render a pasta de uploads, se existe disco persistente montado e se `/uploads/<nome>` retorna HTTP 200. Se retornar 404, restaure o arquivo de backup ou reinsira a imagem na questão. Garanta `UPLOAD_FOLDER=/var/data/uploads` e, para o banco, `DATABASE_PATH=/var/data/plataforma.db` quando usar disco em `/var/data` — confira a configuração real antes de alterar.

## Como instalar
Envie os seis arquivos alterados para o mesmo caminho do projeto no GitHub e faça deploy. Depois reabra o Portal do Aluno e verifique uma prova com imagem no enunciado e nas alternativas. Se o navegador estiver usando um CSS antigo, atualize a página.
