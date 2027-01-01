# Atualização visual — Plataforma Educacional (2027)

A plataforma passou a usar a identidade visual da logo enviada pelo proprietário.

## Paleta oficial
- Azul-marinho: `#012456`
- Verde principal: `#1BCB32`
- Verde-lima: `#A8E91D`
- Fundo claro: `#F5F8FC`
- Superfície: `#FFFFFF`

## Arquivos principais
- `static/css/identidade-educacional.css`: tema central, carregado ao final do `<head>` em todos os layouts HTML completos (incluindo telas independentes).
- `static/img/plataforma-educacional-logo.png`: logo horizontal original, preservada com fundo branco.
- `static/img/plataforma-educacional-icone.png`: símbolo quadrado original com fundo branco.
- `static/img/plataforma-app-*.png`: novos ícones PWA (compatibilidade mantida para nomes legados).
- `static/manifest.webmanifest`: cores e ícones atualizados.

## Notas técnicas
- As rotas, o backend, as tabelas de banco de dados, os fluxos de avaliação, diário e pagamentos foram preservados.
- Cores azuis e cianas antigas de CSS e estilos embutidos foram alinhadas à identidade oficial, mantendo alertas de erro e aviso.
- O novo CSS contém aliases de variáveis antigas; telas novas devem preferir variáveis `--pe-*`.
- Aplique o ZIP ao repositório, faça deploy no Render e force a atualização do navegador (Ctrl+F5) para carregar os estilos.
- Recomenda-se homologar visualmente telas autenticadas com perfis de administrador, professor e aluno antes da implantação em produção.
