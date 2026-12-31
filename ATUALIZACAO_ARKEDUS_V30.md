# Plataforma Educacional V30 — Portal por ano letivo e primeiro acesso simplificado

**Base:** Plataforma Educacional V29. **Não executar migração destrutiva.**

## Implementado

1. Jogos ao vivo removidos do menu e indisponíveis em `/jogos` e `/jogar` (inclusive links antigos e métodos POST). Não foram apagadas as tabelas `jogos_*` para preservar histórico e permitir backup.
2. Primeiro acesso do estudante pede apenas aceite dos Termos de Uso e da Política de Privacidade, em uma checkbox. **Não exige matrícula e não exige redefinição de senha.** A senha (hash) e a versão da sessão do aluno não mudam ao aceitar. O aceite é auditado com data e versão.
3. Estudante passa a ter seletor de **Ano letivo** no cabeçalho, contendo exclusivamente os anos com matrícula válida vinculada à própria escola e conta. Padrão: ano ativo em que está matriculado; na ausência, matrícula mais recente.
4. Seleção determina a turma, os professores vinculados, avaliações, notas divulgadas, materiais, missões e pontos do ARK PLAY mostrados. URLs diretas de provas digitais e revisões de outro ano são bloqueadas. O servidor valida o vínculo e o ano escolhido, independentemente da interface.
5. A troca de ano usa `POST` protegido por token CSRF. Não altera `alunos.turma_id`, matrícula, histórico, resultado ou nota. Conquistas/medalhas antigas continuam cumulativas na conta (histórico global), enquanto pontos e missões são calculados para a turma/ano selecionado.
6. Aplicações antigas sem ano explícito: a consulta usa, nessa ordem, ano da aplicação, ano da prova ou ano da turma; para registros totalmente legados, aceita o vínculo registrado da mesma turma. Necessita validação com a base real para identificar dados antigos reutilizados de forma ambígua.

## Segurança

**Atenção:** a senha inicial compartilhada `12345678` é insegura para dados escolares de menores. A V30 conserva essa senha por solicitação e elimina a troca obrigatória, mas **isso não é recomendável para implantação definitiva**. Planeje ativação com senhas individuais (ou mecanismos de autenticação mais fortes) e troca de senha opcional. O aceite de termos pelo aluno não substitui autorização de responsáveis quando legalmente exigida.

## Verificação

- `python tests_v30_ano_letivo.py`
- `python -m compileall -q app.py portal_aluno.py portal_ano_letivo.py ark_play_pedagogico.py`
- Publicar primeiro em homologação e testar contas reais matriculadas em um e mais de um ano, aplicativos digitais/impressos, e tentativas de links antigos.

## Deploy

Faça backup completo de bancos e mídias. Extraia o ZIP e substitua os arquivos no projeto. Execute `git add . && git commit -m "V30 - Portal do aluno por ano letivo e aceite simplificado" && git push origin main`. Nenhum banco real foi modificado durante a preparação da atualização.
