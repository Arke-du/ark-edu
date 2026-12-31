# Plataforma Educacional — Gestão de Ano Letivo V4

## Instalação segura

1. Faça **backup do banco de dados e dos uploads** e mantenha uma cópia da versão anterior do código.
2. Atualize o projeto a partir do ZIP completo ou mescle **apenas os arquivos modificados** do ZIP de atualização.
3. Não transfira a pasta `plataforma.db` do computador para o Render. A atualização cria **novas tabelas e colunas de forma aditiva** na inicialização.
4. No Git Bash, na pasta do projeto: `git add . && git commit -m "Fluxo ano letivo, progressao e seguranca" && git push origin main`.
5. Aguarde a publicação no Render, entre em **Anos Letivos** e teste primeiro com uma instituição de teste.

## Fluxo do gestor

- **1 — Abrir novo ano letivo:** escolha instituição, ano, data de início e data de fim. A operação cria um **planejamento**, sem encerrar o ano atual.
- **2 — Organizar turmas e estudantes:** abre a página própria de progressão. Edite o **nome, turno, série e etapa** da turma; escolha um por um os alunos ou use os botões para selecionar todos; marque **Turma concluída** quando a escola não oferece a série seguinte. **Salve todas as turmas**, uma de cada vez.
- **3 — Finalizar planejamento:** confira o resumo e marque **Abrir agora** ou deixe desmarcado para abrir no início programado. O início imediato ajusta `data_inicio` para a data corrente. O fim do ano é inclusivo (é encerrado no dia seguinte à data final).
- **Professores:** os vínculos **não são copiados** nem agendados. Cadastre depois pelo menu usual.
- **Histórico:** matrículas antigas são preservadas; no momento da ativação, a situação anual muda para **Aprovado**, **Reprovado** ou **Concluído**, de acordo com a decisão do gestor; as matrículas criadas no destino recebem **Cursando**. Quem estiver como transferido/cancelado não é promovido.
- **Exclusão de ano letivo:** só planejamento **sem** turmas, matrículas, alunos e avaliações pode ser excluído. Anos ativos, encerrados ou com registros ficam protegidos. As confirmações exigem digitar **EXCLUIR** no perfil de Administrador Geral e Administrador da Instituição.

## Agendamento e fuso

A plataforma verifica automaticamente no **primeiro acesso após a data** e periodicamente enquanto há acessos. Para executar **sem visitas ao sistema**, configure a tarefa diária incluída em `.github/workflows/sincronizar-ano-letivo.yml`:

1. No Render, adicione uma variável de ambiente `ARKEDUS_CRON_SECRET` com um valor aleatório longo e privado (não coloque o valor no código).
2. No GitHub do projeto, abra **Settings → Secrets and variables → Actions** e crie:
   - `ARKEDUS_URL` com a URL HTTPS pública, por exemplo `https://seu-projeto.onrender.com`.
   - `ARKEDUS_CRON_SECRET` com **o mesmo valor** definido no Render.
3. Habilite o GitHub Actions na branch principal e confira a execução no separador **Actions**. O agendamento padrão roda diariamente próximo de 00h10 em Tocantins (03h10 UTC). O GitHub pode atrasar execuções; ele não garante abertura no minuto exato.
4. Opcional: execute manualmente o workflow depois de implantar para testar. O endpoint `/interno/anos-letivos/sincronizar` exige token e não é público.

**Importante:** evite combinar o agendamento antigo com o novo. As antigas configurações avançadas saíram da interface; o novo calendário oficial é o `data_inicio`/`data_fim` cadastrado na abertura do ano.

## Testes automatizados

O script `tests_ano_letivo_fluxo_v4.py` usa apenas a biblioteca-padrão Python e SQLite temporário. Execute `python tests_ano_letivo_fluxo_v4.py`. Exercita agendamento futuro, promoção, repetência, conclusão, idempotência, fim de ano e escola que para no 5º ano.

## Cuidados de produção

- Faça primeiro backup. Não execute exclusões em lote sem verificar os vínculos de dados e as restrições LGPD.
- A confirmação **EXCLUIR** reduz exclusões acidentais, mas não substitui autenticação, autorização e backups.
- A regra de conclusão automática para o 5º ano depende das etapas cadastradas na instituição. O gestor pode alterar a decisão em cada turma antes de confirmar.
- O app Android/PWA acessa o mesmo backend e usará as novas telas quando a plataforma for atualizada.
