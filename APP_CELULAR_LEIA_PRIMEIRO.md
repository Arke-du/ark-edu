# Plataforma Educacional — aplicativo instalável para celular (versão PWA 1)

## O que foi implementado
- Ícone da marca Plataforma Educacional e nome próprio na tela inicial.
- Modo de exibição sem barra de endereço quando instalado como PWA.
- Manifest e service worker, com rota pública raiz.
- Convite para instalar no Android e instrução no iPhone (Safari).
- Tela amigável quando não houver internet.
- Mesmos cadastros, professores, alunos, avaliações e banco da plataforma web.
- Sem cache de páginas de usuários, provas, notas, PDFs ou dados pessoais.
- A câmera continua usando as permissões da página HTTPS do scanner.

## Como colocar no ar
1. Faça backup do banco de dados atual no Render (ou o backup habitual).
2. Extraia o ZIP e substitua os arquivos do projeto Git com cuidado, preservando variáveis de ambiente e arquivos persistentes.
3. Faça o commit/push no repositório conectado ao Render e aguarde o deploy *seu processo normal*.
4. Abra o endereço HTTPS da Plataforma Educacional no Chrome Android ou Safari iPhone.
5. Android: no aviso, toque em **Instalar app**, ou use o menu do Chrome > Instalar aplicativo.
6. iPhone: no Safari, use Compartilhar > Adicionar à Tela de Início.
7. Confirme ícone, login, fluxo do aluno, abertura de provas, câmera e logout.

## Observações e limitações
- A versão PWA é um app instalado pela web: **não é APK/IPA** e não está publicada nas lojas.
- O site precisa de HTTPS e de conexão para acessar os dados.
- Para Play Store e App Store, uma fase posterior pode criar apps com interfaces e integrações nativas (Capacitor, Flutter ou outras), observando requisitos de revisão. Empacotar apenas a página web não garante aprovação.
- Testes no celular real e deploy de produção ainda são necessários.
- Sem mudanças no banco. Sem instalação de dependências Python adicionais.
- Para atualizar o logo do ícone, edite as imagens `static/img/arkedus-app-*` (não alteramos as logos originais).
- IMPORTANTE: não pré-cachear URLs autenticadas como `/login`, `/dashboard`, `/aluno`, `/api` ou PDFs.

## Checagens de manutenção
- Endpoints: `/manifest.webmanifest`, `/service-worker.js`, `/offline`.
- Verifique o service worker pelo DevTools > Application > Service Workers.
- Em caso de mudança futura no offline ou nos ícones, aumente `CACHE_NAME` em `static/js/arkedus-sw.js`.
