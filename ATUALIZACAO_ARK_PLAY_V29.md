# Plataforma Educacional V29 — ARK PLAY, perfis e primeiro acesso do estudante

## O que mudou

1. **Administrador Geral**: filtro por instituição na lista de missões e no cadastro; as turmas exibem instituição para evitar confusão entre nomes iguais. Professores e gestores institucionais continuam limitados às suas vinculações.
2. **Relatório da missão**: botão **Ver respostas** ao lado de cada aluno participante. Lista enunciado, resposta registrada, gabarito e resultado. A autorização é conferida no servidor por instituição, turma, disciplina e perfil.
3. **Cadastro de missão**: preservada a disciplina no filtro de questões, os filtros BNCC/SAEB e a data brasileira implementados na V28.
4. **Portal do estudante**: abas Pendentes, Programadas, Concluídas e Perdidas; ícones vetoriais; subtítulos duplicados removidos; barra e medalhas de conquistas atualizadas.
5. **Cabeçalho do aluno**: identifica o perfil como `Estudante · Turma`.
6. **Minhas turmas**: agrupa os componentes curriculares após o nome de cada professor.
7. **Login mobile**: somente no celular são ocultadas as opções de criar conta de professor e conhecer planos.
8. **Matrícula**: novos estudantes matriculados manualmente ou importados por PDF recebem login e senha provisória quando não têm acesso. Nomes: `primeiro.ultimo`, `primeiro.penultimoultimo` quando necessário e, por último, sufixo numérico único global. Contas existentes não são sobrescritas.
9. **Primeiro acesso**: confirmação de matrícula, troca obrigatória da senha provisória, termos e política de privacidade específicos para estudantes, registro auditável e limitação de tentativas de identificação.
10. **Alunos já matriculados**: botão administrativo `Gerar logins pendentes` (50 contas por acionamento) e script CLI idempotente de migração integral.
11. **Documentos legais**: informações adicionais sobre o ECA Digital (Lei 15.211/2025), o ECA (Lei 8.069/1990) e o art. 14 da LGPD.

## Conta de estudante

- Login exemplificativo: `pedro.pessoa`. Para nomes duplicados a geração amplia sobrenomes e depois adiciona número.
- Senha **provisória solicitada**: `12345678`. É armazenada somente como hash com salt, nunca em texto puro no banco.
- **Atenção**: uma senha comum para todos os estudantes é vulnerável, mesmo com troca obrigatória e conferência de matrícula. Recomenda-se substituí-la futuramente por credenciais únicas de ativação entregues pela escola/responsável. Não divulgar logins em listas públicas.
- No primeiro acesso o estudante confirma sua matrícula e escolhe uma nova senha com pelo menos 10 caracteres, letras e números. Somente depois de preencher o aceite de uso e privacidade o portal se torna acessível.
- A confirmação dos termos pelo estudante **não substitui** eventual consentimento ou obrigação legal dos responsáveis. A instituição deve validar suas políticas de tratamento de dados de menores com assessoria jurídica/encarregado.

## Atualizar no Render

1. Realize backup do banco de dados oficial, backups da aplicação e banco ARK PLAY.
2. Atualize o repositório e aguarde o deploy.
3. Para as novas matrículas, nenhuma ação adicional é necessária.
4. Para contas antigas, abra **Alunos e Matrículas > Gerar logins pendentes**, para gerar as próximas 50 contas sem alterar as existentes; repita até concluir. Administrador da Instituição gera somente para sua escola, Administrador Geral para todas.
5. Alternativamente, se houver muitos alunos, execute uma única vez **após backup** no ambiente com acesso ao banco:
   `python scripts/v29_provisionar_existentes.py --db /var/data/plataforma.db`
   (adapte o caminho `--db` ao `DB_PATH` real; não use caminhos presumidos em produção).
6. Teste o login provisório e a troca de senha com uma conta de estudante de teste. Valide os vínculos de escola, ano letivo e turma.
7. Teste missões programadas e o novo relatório com um usuário de cada perfil. O aluno não deve conseguir ver respostas de colegas ou outra escola.

## Segurança

A migração é não destrutiva e não redefine senhas existentes, notas, matrículas ou resultados. Acesso ao relatório individual exige vínculo validado no backend. Os aceites têm versão e data armazenadas. Contas provisórias com muitas tentativas de identificação incorreta são bloqueadas por 15 minutos.

## Limitações e homologação

A implementação foi submetida a testes estáticos de Python/JS, compilação Jinja, testes isolados de migração/permissões e prévia visual simulada. **Ainda não foi executada com o banco real nem homologada no Render.** A adequação integral à LGPD/ECA Digital requer avaliação jurídica e procedimentos institucionais adicionais, inclusive verificação das hipóteses em que se exige participação/consentimento de responsável.
