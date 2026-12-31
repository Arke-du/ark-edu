# Plataforma Educacional — Login integrado e Portal do Aluno (dezembro de 2026)

## O que mudou

- Tela de login única, conservando a autenticação de alunos e funcionários.
- Matrícula em **Alunos** e dentro da turma: checkbox opcional de criação de acesso, login e senha no mesmo formulário. Sem campos fora do rodapé ou páginas adicionais.
- Edição de cadastro: layout padrão da aplicação, gerenciamento de login, ativação/bloqueio e redefinição de senha no próprio formulário.
- Página anterior `/alunos/<id>/acesso` deixa de ser necessária e a tela isolada antiga não é mais utilizada.
- Portal Estudantil com Início, Avaliações, Resultados, Materiais e Minhas turmas, usando a paleta, menu e componentes visuais da Arkedus.
- Ao criar a aplicação de uma prova, é possível escolher **Impressa** (fluxo anterior) ou **Digital**. Na opção digital, informar início, fim, duração e liberação dos resultados.
- Avaliação digital: início controlado, cronômetro, questões objetivas e discursivas, mapa, revisão, salvamento automático e entrega.
- Resultados de objetivas calculados no servidor, com proteção do gabarito; discursivas entram no fluxo de correção do professor, incluindo leitura da resposta digitada.
- Materiais: os professores e a coordenação podem publicar título, descrição e link na página de turma; o estudante visualiza os conteúdos no portal.

## Banco de dados

Migrações não destrutivas em `aplicacoes`, `respostas_discursivas_aplicacao` e criação das tabelas `avaliacoes_digitais_tentativas`, `avaliacoes_digitais_respostas`, `materiais_alunos`. As tabelas são inicializadas pelo módulo já existente de aplicações.

## Recomendações antes de publicar

1. Faça backup do banco SQLite persistente (`/var/data` no Render, caso seja essa a configuração ativa) e dos uploads.
2. Publique os arquivos via Git, confirme que o Render executou o deploy sem erros e teste a plataforma com contas de demonstração.
3. Verifique cadastro de aluno, troca de senha, login único, criação da aplicação digital, período de disponibilidade, respostas com e sem conexão, esgotamento do tempo, entrega e divulgação de notas.
4. Teste também aplicações impressas já existentes; elas continuam com tipo `impressa` por padrão.

## Limitações desta validação

Foi realizada verificação estática de sintaxe Python e análise dos templates Jinja, além de checagem de sintaxe do JavaScript de prova. Não foi possível executar o Flask com as dependências de produção no ambiente de edição, e os fluxos reais de navegação e persistência devem ser testados no ambiente de implantação antes de disponibilizar aos alunos.
