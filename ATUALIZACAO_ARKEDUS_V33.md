# Plataforma Educacional V33 — correção na conclusão do ano letivo

- Conclusão de ano **agendado** agora salva e confirma apenas o planejamento; não varre todas as escolas.
- Conclusão com **abertura imediata** sincroniza apenas a instituição selecionada.
- Erros de SQLite ou de integridade fornecem mensagem orientativa e traceback nos logs do Render, sem expor dados internos ao usuário.
- Transação protegida por `BEGIN IMMEDIATE` e rollback em caso de falha. Dados do ano anterior não são comprometidos se a conclusão falhar.
- O cron de anos letivos mantém a sincronização global, sem mudança de comportamento.

## Instalação
Substitua os arquivos do projeto pela nova versão, preserve o banco de dados e a pasta de uploads, faça backup e publique o novo commit. Não é preciso executar migração de tabelas.

## Caso o erro persista
Abra Render > Logs, repita a conclusão e pesquise `Erro SQLite na finalização` ou `Falha ao finalizar planejamento`. Envie o trecho do traceback sem dados pessoais.
