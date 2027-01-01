# Nova identidade visual · Plataforma Educacional (2027)

## Alterações
- Nova paleta roxo #140175, laranja #FF7900, verde #62F50B e ciano #00C7FA, com logo anexada pelo proprietário.
- Páginas, painel, site público, login, relatórios e portal do aluno com cores e marcas atualizadas.
- Cabeçalhos dos cartões-resposta e páginas discursivas: **Plataforma Educacional** no lugar de ARK EDUS. QR, marcações e códigos preservados.
- Perfil do **Administrador Geral** `/meu-perfil#marca-plataforma`: upload independente para logo interna, logo do site público e ícone do aplicativo.
- Nova rota pública `/marca/<tipo>` e manifesto PWA dinâmico em `/manifest.webmanifest`.
- Migração SQLite aditiva: cria **somente** `identidade_marca`; não edita tabelas de usuários, instituições, anos letivos ou assinaturas.

## Como publicar no Render com GitHub
1. Faça backup do banco de dados e do diretório de uploads persistentes.
2. Atualize os arquivos do repositório mantendo a configuração atual do banco e os arquivos `.env` fora do Git.
3. Confirme que `DATABASE_PATH` e `UPLOAD_FOLDER` apontam para o disco persistente montado no Render (por exemplo `/var/data/plataforma.db` e `/var/data/uploads`).
4. Faça commit e push para a branch que o serviço Render usa.
5. Acesse o perfil de Administrador Geral e teste cada um dos três uploads.
6. Verifique a página de login, a página do site público, o PDF de cartões-resposta e o manifesto do aplicativo.
7. Ícones de aplicativos PWA já instalados podem exigir remoção/reinstalação do atalho no celular.

## Segurança
- A alteração de imagens exige sessão de Administrador Geral e token CSRF.
- Extensões PNG, JPG, WEBP, limite de 5 MB e validação da imagem no servidor.
- Os arquivos são convertidos para PNG e os uploads não sobrescrevem arquivos do repositório.
- A logomarca de uma escola é independente da marca global da plataforma.

## Testes efetuados
- Sintaxe Python e parse de todos os 141 templates Jinja.
- Testes isolados da lógica de marca (autorização, CSRF, upload válido e inválido, atualização de logo e metadados PWA).
- Não houve execução ponta a ponta com a aplicação Flask no navegador neste ambiente.
