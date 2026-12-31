# Plataforma Educacional V31 — Ajustes do portal e histórico de estudantes

## Melhorias
- Reorganizado o cabeçalho do portal: nome da área, seletor do ano letivo e identificação do aluno em colunas independentes; responsividade revisada.
- Na tela de histórico do estudante, o login cadastrado é exibido para Administrador Geral, Administrador da Instituição e Secretaria. Professores continuam sem ver credenciais. Senhas não são exibidas.
- Removido o botão **Gerar logins pendentes** da página de alunos. A remoção não desativa a geração automática de logins em novas matrículas nem altera contas existentes.
- A rota administrativa interna de provisionamento foi preservada para compatibilidade; não há botão exposto na listagem.

## Deploy
1. Fazer backup do banco oficial.
2. Substituir os arquivos da V30 pelos da V31 no repositório e fazer deploy.
3. Verificar o cabeçalho do portal em desktop e celular, o histórico de um aluno com login e a ausência do botão na listagem.

Nenhuma alteração de esquema nem migração do banco é exigida nesta atualização.
