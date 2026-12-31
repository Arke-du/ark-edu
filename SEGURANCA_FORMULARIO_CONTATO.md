# Proteção antispam do contato — Plataforma Educacional

## O que mudou
- Proteção integrada à rota pública `/contato`, preservando módulos escolares.
- Token CSRF baseado na sessão (gerado na visita ao formulário).
- Campo honeypot invisível para robôs, validado exclusivamente pelo servidor.
- Limitação persistente em SQLite: 8 tentativas/10 minutos por IP, 50/dia por IP e 4/hora por e-mail. Tentativas inválidas também contam; o IP é obtido pelo proxy confiável do Render se `CONTACT_TRUST_PROXY=true`.
- Nome, e-mail, telefone, assunto e mensagem são validados no backend; mensagens com links são rejeitadas.
- Resumo de bloqueios agregado por dia e IP pseudonimizado (HMAC, sem armazenar IP nem e-mail em texto puro), apagado após 30 dias. Contadores de limite duram até 3 dias.
- Cloudflare Turnstile opcional até configurar chaves; ao ativar `TURNSTILE_REQUIRED=true`, qualquer falha bloqueia envios. O token é validado pela API Siteverify no backend (inclusive `action` e `hostname` quando configurado).
- Respostas de erro de envio de e-mail agora não afirmam falsamente que foram recebidas.

## ATIVAÇÃO NO RENDER (IMPORTANTE)
1. Abra https://dash.cloudflare.com/ e crie um widget Turnstile, com hostname `arkedus.com.br` e `www.arkedus.com.br` (apenas se esse domínio também for usado). Copie **Site Key** e **Secret Key**.
2. No painel Render > serviço Plataforma Educacional > Environment, adicione:
   - `TURNSTILE_SITE_KEY` = chave pública
   - `TURNSTILE_SECRET_KEY` = chave secreta
   - `TURNSTILE_ALLOWED_HOSTNAMES` = `arkedus.com.br,www.arkedus.com.br` (ajuste se o contato usar outro domínio)
   - `CONTACT_TRUST_PROXY` = `true` para Render, que fica atrás de proxy. Não habilite indiscriminadamente fora de um proxy confiável.
   - `TURNSTILE_REQUIRED` = `true` **somente quando as duas chaves já estiverem presentes**.
3. Publique a atualização no Render e acesse `/contato`. Envie uma mensagem normal; confirme o recebimento. Tente preencher o honeypot, enviar link, omitir CSRF e reutilizar o token Turnstile; todas devem ser bloqueadas.
4. NÃO coloque chaves secretas diretamente no HTML, GitHub, ZIP ou `.env.example`.

### Se as chaves ainda não estiverem configuradas
O formulário continua operacional com CSRF, honeypot, validação e rate limit. Isso **não equivale** à proteção completa por Turnstile; complete a ativação o quanto antes.

### Observações
- O limite usa o banco SQLite da plataforma (`DATABASE_PATH`), preferencialmente persistente (`/var/data/plataforma.db`). O backup da aplicação poderá incluir essas pequenas tabelas de auditoria.
- O e-mail continua sendo enviado pelo SMTP atual (`MAIL_USERNAME`, `MAIL_PASSWORD`, `EMAIL_COMERCIAL`).
- `CONTACT_TRUST_PROXY=true` confia em **um** proxy reverso; deve coincidir com a topologia real da hospedagem para evitar que um usuário falsifique o IP. 
- Uma configuração com múltiplos servidores atrás de um banco não compartilhado exigiria centralizar os contadores (por exemplo, Redis). No Render atual, o SQLite persistente é compartilhado pelos workers da mesma instância.
- Não se trata de uma auditoria completa de segurança, e sim de reforço específico do formulário de contato.

## Reversão
Restaure o ZIP anterior. As tabelas `contato_rate_limits` e `contato_bloqueios_resumo` são independentes e não interferem nos dados escolares.
