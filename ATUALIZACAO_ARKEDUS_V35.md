# Plataforma Educacional V35 — Visibilidade da exclusão de anos letivos

## Mudança
A opção **Excluir ano** aparece na lista de anos letivos, mesmo quando o ano possui dados. Ao clicar em um ano com alunos ou avaliações, a plataforma explica o motivo do bloqueio e não apresenta o formulário de confirmação. Não foi alterada a regra de exclusão do servidor.

**Importante:** anos ativos com estudantes e históricos reais **não são excluíveis por esta opção**. Uma abertura equivocada exige procedimento de reversão auditado e backup; não apague registros de matrícula para forçar a exclusão.

Os anos sem alunos/provas continuam sujeitos à verificação detalhada de dependências pelo servidor, incluindo vínculos de outras tabelas; se houver dependência, a transação é revertida.

## Instalação
Substitua os arquivos no repositório e execute os comandos Git habituais. Faça backup antes de alterações nos anos letivos.
