# Plataforma Educacional V25 — ARK PLAY Pedagógico

Base: V24, preservando o ARK PLAY de salas e jogos ao vivo.

## Novas experiências

- Portal do estudante (`/aluno/ark-play`): missões criadas para a turma matriculada, progresso de respostas, feedback após a resposta e um Laboratório de Revisões.
- Laboratório dos erros: agenda exercícios de recuperação (erro inicial: próximo dia; acerto inicial: três dias; revisões seguintes: intervalos progressivos de 1, 3, 7, 14 e 30 dias conforme o histórico). Quando houver uma segunda questão com a mesma habilidade na missão, ela é usada para revisar um erro.
- Painel pedagógico (`/ark-play/pedagogico`): professor ou gestor escolhe a turma e disciplina, cria uma missão com 1 a 12 questões objetivas válidas do banco, pode escrever explicações e acompanha acertos iniciais por habilidade e revisões consolidadas.
- Visibilidade: estudantes consultam **somente as missões de sua escola e turma**; docentes dependem dos vínculos em `professor_vinculos` / `professor_componentes`; coordenação depende de `coordenador_turmas`; gestores permanecem limitados à instituição, exceto o administrador geral.
- Proteção: questionário corrigido no servidor e token CSRF nos formulários. Não há gabarito antes do envio da resposta, nem ranking público.

## Persistência e segurança

- Resultados e missões em arquivo independente no mesmo diretório persistente do banco principal: `<DB_PATH>.ark-play-pedagogico.sqlite3`.
- Tabelas criadas automaticamente: `missoes`, `itens`, `respostas`, `revisoes`, `revisao_respostas`.
- A integração escolar/banco de questões é **somente para leitura**. Não altera notas, matrículas, status do aluno ou avaliações oficiais.
- Faça backup dos dois bancos antes do deploy. Garanta que o diretório do DB_PATH está no disco persistente Render.

## Como usar

1. Faça deploy da V25, sem substituir o banco escolar já existente.
2. Cadastre/vincule professores, turmas, componentes curriculares e questões de múltipla escolha com gabarito correto e disciplina correspondente.
3. Entre com professor/coordenador/gestor, selecione **ARK PLAY Pedagógico**, depois **Nova missão**.
4. Escolha turma e disciplina, selecione questões, escreva orientações e feedbacks e publique.
5. O aluno verá **ARK PLAY** no portal. Após responder, o laboratório programará revisões.
6. Abra **Painel pedagógico** na missão para analisar participação, habilidades e oportunidades de intervenção.

## Limites desta primeira etapa

- As missões são publicadas manualmente pelos professores a partir do banco existente. **Não** há ainda criação automática de missões a partir dos erros de provas tradicionais/digitais (integração futura, sujeita à política de liberação dos resultados).
- Ainda não há geração automática de explicações por IA, nem recomendação baseada em modelo probabilístico de proficiência. As revisões seguem regras pedagógicas simples e transparentes.
- O painel mede os acertos na primeira tentativa por habilidade; isto **não é** uma nota e não equivale a domínio comprovado.
- Não suporta questões discursivas, com múltiplas respostas corretas, nem imagens externas com renderização garantida nesta etapa.
- A primeira versão requer teste integrado em servidor Flask e navegador após instalação: o ambiente de desenvolvimento offline não contém Flask; testes de lógica foram simulados com as rotas registradas em um aplicativo de teste e verificações de sintaxe/Jinja realizadas.
