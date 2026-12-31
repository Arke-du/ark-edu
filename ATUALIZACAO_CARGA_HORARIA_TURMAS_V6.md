# Plataforma Educacional V6 — Carga horária e vínculo de turmas por componente

## Novidades

- Cadastro de instituições: escolher etapas/componentes; informar aulas semanais e horas anuais de cada disciplina; opcionalmente criar turmas iniciais com nome, série, etapa e turno, vinculando-as antes de salvar a instituição.
- Edição de instituições: cadastrar/alterar carga horária de cada disciplina e marcar individualmente as turmas do ano letivo ativo em que cada componente é ofertado, com opção de selecionar todas as turmas compatíveis da etapa.
- A alteração de disciplinas foi convertida em **atualização por ID**: não apaga e recria mais todos os componentes. Componentes desmarcados são desativados (`ativo=0`), preservando os relacionamentos históricos.
- As cargas e os vínculos são persistidos nas tabelas `componentes_curriculares` (novas colunas `carga_horaria_semanal` e `carga_horaria_anual`) e `componente_turmas` (nova tabela), criadas automaticamente sem apagamento.
- Para novos vínculos com carga semanal positiva, a matriz de horários ganha automaticamente o valor inicial **somente se não houver uma configuração anterior**. Matriz de horários existente é mantida sem sobrescrita.
- O formulário de edição mostra apenas turmas do ano letivo ativo, preservando vínculos históricos de outros anos.

## Instalação

1. Faça backup do banco de dados SQLite e dos arquivos do projeto.
2. Na raiz do repositório da Plataforma Educacional, copie os arquivos do pacote `ArkEdus_V6_Carga_Horaria_Turmas_Atualizacao.zip`, respeitando as pastas. Ou aplique `APLICAR_ATUALIZACAO_V6.patch` com `git apply --check` e depois `git apply`.
3. Revise o `git diff` antes de enviar.
4. Execute `git add . && git commit -m "Adiciona carga horária e turmas nos componentes" && git push origin main`.
5. Aguarde o deploy no Render; abra a edição de uma instituição de **teste** para conferir os dados e a migração.

## Informações importantes

- Carga semanal: **aulas por semana**, número inteiro de 0 a 40. Carga anual: **horas totais anuais**, número inteiro de 0 a 5000. O valor 0 significa ainda não definido.
- São dados de planejamento. As telas de lançamento de notas não são alteradas nesta versão.
- Para uma turma já cadastrada, acesse a edição da instituição e marque suas disciplinas. Para instituição nova, a criação de turmas iniciais é opcional; outras turmas podem ser criadas no módulo Turmas depois.
- Cada turma só pode ser vinculada a um componente da mesma etapa e da mesma escola. A verificação ocorre também no servidor.
- Para alterar a carga de uma matriz de horários **já configurada**, mantenha o procedimento do editor de horários. Esta versão não apaga nem altera o horário em uso.
- O sistema atual somente permite o cadastro/edição dessas instituições ao Administrador Geral; este pacote preserva essa regra de permissão.
- Testes locais: 9 testes unitários SQLite, sintaxe Python/JavaScript/Jinja e layout em 360, 390, 768 e 1366 px. Não foi realizado deploy nem teste integrado no Render ou no banco de produção.
