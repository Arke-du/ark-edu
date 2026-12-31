# Plataforma Educacional V21 — Diário de Classe por perfil e vínculos

Base: Plataforma Educacional V20 (Diário experimental).

## Funcionalidades

- Menu Diário de Classe aparece aos cargos **Administrador Geral**, **Administrador da Instituição**, **Secretaria**, **Coordenador**, **Professor** e **Professor Autônomo**, exceto se houver negativa explícita individual para `Diário de Classe` em `usuario_permissoes`.
- Administrador Geral: consulta todas as escolas ativas.
- Administrador da Instituição / Secretaria: consulta somente a escola vinculada, de acordo com o cadastro real `usuarios.escola_id`.
- Coordenador: consulta somente turmas vinculadas por `coordenador_turmas` da própria escola.
- Professor (inclusive autônomo quando tiver vínculos escolares): consulta somente turmas/disciplinas em `professor_vinculos` ou `professor_componentes`.
- Estudantes NÃO acessam o diário de classe de terceiros.
- Professores não têm acesso à aba de simulação de situação dos estudantes, nem à configuração ou limpeza de registros.
- Gestores e Secretaria podem configurar datas de início/fim dos 4 bimestres, teto de notas experimental, falta justificada e restrição de datas, por escola e ano letivo.
- Layout reformulado com cartões, progresso, filtros, área de busca e registros compactos. Setinhas dos campos numéricos ocultadas nos principais layouts da plataforma.

## Proteção dos registros oficiais

- Banco principal aberto via SQLite **somente leitura** no módulo.
- Registros de teste e configurações salvos somente em `<DATABASE_PATH>.diario-beta.sqlite3`.
- Não existe rotina de promoção/conclusão/reprovação oficial no módulo. A aba `Situação simulada` não grava na tabela oficial `aluno_matriculas`.
- Rotina de transições automáticas de anos letivos é ignorada em rotas `/diario-experimental`, para não desencadear alteração oficial durante os testes.
- Validação de acesso no **servidor** por escola, ano, turma e componente; alterar URL ou formulário não amplia o acesso.

## Avisos

- O módulo **continua experimental** para TODOS os usuários elegíveis. As notas e frequências registradas não alimentam boletins, históricos, aprovação, situação final ou relatórios oficiais.
- É necessário que os vínculos dos docentes e coordenadores estejam corretos no cadastro para que vejam suas turmas e disciplinas.
- Efetue backup do banco antes do deploy e teste com contas de cada perfil no ambiente de homologação.
- Os testes locais de integridade, sintaxe e escopo foram realizados sem executar a plataforma no Render; é preciso validar o comportamento completo após a implantação.
