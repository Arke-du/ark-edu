# Plataforma Educacional — correção do Portal do Aluno no celular

## Erros corrigidos
1. **Questões cortadas para a direita:** textos longos, inclusive URLs e alternativas, passam a quebrar linha dentro dos cartões, sem alterar enunciados ou respostas.
2. **Menu empurrando a página para baixo:** conflito com `static/css/menu.css` removido no Portal do Aluno. O menu lateral passa a ser fixo e sobreposto, sem ocupar espaço no documento.
3. **Menu aberto:** fundo escurecido, botão de fechar, toque fora e tecla Esc; a rolagem da página é bloqueada enquanto o menu estiver aberto.
4. **Telas pequenas:** títulos, cartões, botões, informações do aluno e provas digitais agora respeitam a largura da tela.

## Arquivos modificados
- `static/css/aluno-portal.css`
- `templates/aluno/base.html`

As demais telas, banco de dados, lógica das provas e integrações foram preservadas. As melhorias PWA existentes no pacote anterior também foram mantidas.

## Publicação e verificação
1. Faça backup e atualize os dois arquivos (ou substitua o projeto pela versão ZIP, se ela ainda for sua base atual).
2. Faça `git add .`, `git commit -m "Corrige responsividade portal do aluno"`, `git push origin main`.
3. Aguarde a conclusão do deploy no Render, se configurado com publicação automática.
4. No celular, reabra o site e recarregue a página. Se persistir a versão antiga, limpe o cache da página ou reinicie o aplicativo instalado.
5. Teste: abrir/fechar o menu, revisar uma prova com texto extenso, ler alternativas e executar uma avaliação digital.

Não foi compilado APK; esta correção é do portal web/PWA, que também será exibido em um futuro APK baseado no site.
