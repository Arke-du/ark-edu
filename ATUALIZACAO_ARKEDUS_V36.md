# Plataforma Educacional V36 — Exclusão com confirmação e retorno ao ano anterior

O administrador precisa digitar `EXCLUIR` para solicitar a exclusão.

- Ano vazio: continua o fluxo de exclusão segura da V35.
- Ano ativo com matrículas **exclusivamente criadas pelo assistente de progressão**: reversão transacional; restaura os ponteiros dos alunos para suas matrículas anteriores, remove apenas os vínculos do ano novo, suas turmas e seu planejamento e torna ativo o ano anterior.
- Ano com avaliações, diário, frequência, matrículas criadas/alteradas manualmente, ou outros registros vinculados: **bloqueio obrigatório** e rollback integral. Não há exclusão em cascata de dados pedagógicos.
- Os status finais já existentes no histórico da matrícula de origem são preservados, sem reconstrução arbitrária.
- Os relatórios de auditoria são preservados. Não se apagam os cadastros dos estudantes.

**Antes de executar em produção:** faça backup completo do banco oficial e do banco experimental, e teste a reversão em cópia dos dados. Não é um substituto para backup. Ao terminar a exclusão, a sessão passa a consultar o ano anterior.

## Instalação
Extraia o ZIP, substitua os arquivos do projeto e execute seus comandos Git. A atualização não altera os dados até o administrador clicar para excluir com a confirmação EXCLUIR.
