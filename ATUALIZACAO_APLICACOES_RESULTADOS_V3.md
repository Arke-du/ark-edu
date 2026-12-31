# Plataforma Educacional — Aplicações, publicação de resultados e histórico do aluno (V3)

## Alterações incluídas

- **Nova aplicação e edição:** data e hora em campos separados para início e término. Configuração disponível apenas ao selecionar aplicação digital; duração em minutos.
- **Divulgação de resultados digitais:** três escolhas: na entrega, após o término do período de aplicação ou não divulgar. Regras validadas no servidor — o HTML do aluno jamais recebe gabarito antes da liberação.
- **Correção:** após a entrega, as objetivas são corrigidas pelo sistema. Quando há discursivas pendentes, o resultado completo aguarda a correção do professor. Resultado de avaliação sem nota numérica é indicado sem inventar pontuação.
- **Edição de aplicações:** link **Editar aplicação** na lista de aplicações; nome, data, tipo, período, duração, divulgação, observações e participantes são editáveis. É vedado remover alunos com tentativas ou correções e trocar tipo quando há respostas/avaliações iniciadas.
- **Portal do Aluno:** a listagem de avaliações inclui também as aplicações impressas vinculadas ao aluno, com informações da situação, notas quando disponíveis e links para detalhes.
- **Revisão:** avaliações digitais entregues permitem consultar respostas registradas, com destaque da alternativa marcada. A alternativa correta e a nota só são apresentadas quando a política definida pelo professor permitir e a correção estiver completa. Avaliações impressas mostram respostas quando já houver registro de correção no banco; provas impressas ainda não corrigidas não exibem enunciados.

## Banco de dados e compatibilidade

A migração é **não destrutiva**. Uma coluna `politica_resultados` é adicionada a `aplicacoes` e inicializada usando a escolha anterior `divulgar_resultados` para aplicações digitais antigas. A coluna original é preservada para compatibilidade. Nenhuma alteração estrutural das tabelas de respostas ou notas já existentes é necessária.

A data e a hora são armazenadas em conjunto nas colunas `inicio_em` e `fim_em` já existentes, permitindo que provas criadas na versão anterior continuem sendo editadas.

## Instalação e validação

1. Faça backup do banco de dados persistente e dos uploads antes de atualizar o projeto.
2. Descompacte o ZIP, publique a versão no repositório e aguarde o deploy no Render.
3. Teste a criação e a edição de uma prova digital, incluindo todos os campos de data/hora.
4. Teste as três regras de resultado com uma conta de aluno de demonstração.
5. Teste uma avaliação impressa com nota e uma sem nota, além de correção discursiva.
6. Certifique-se de que a data/hora do servidor esteja coerente com o fuso da escola (America/Araguaina).

## Verificações realizadas

- Compilação Python de `app.py` e `portal_aluno.py`.
- Parsing Jinja dos modelos HTML.
- Testes com SQLite da migração antiga, da persistência da política de resultados e da edição que preserva notas.
- Testes com banco SQLite de exemplo para histórico impresso/digital, revisão, bloqueio de gabarito e liberação automática por período.

**Pendente:** teste ponta a ponta no Flask/Render com as dependências de produção e navegação real do usuário. Não publique sem backup e validação com contas fictícias.
