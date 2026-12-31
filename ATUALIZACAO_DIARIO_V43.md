# Plataforma Educacional V43 — Diário mensal, recuperação e permissões institucionais

Atualização incremental da V42, mantendo as bases e lançamentos anteriores.

## Funcionalidades

1. **Conteúdos:** o seletor de **Disciplina** permanece visível, mesmo com apenas uma disciplina disponível; ano letivo é derivado da seleção geral do sistema. Registros são agrupados por mês com seletor Janeiro–Dezembro, limitado aos meses do bimestre, com navegação assíncrona.
2. **Frequência e notas:** a tabela vertical expande para mostrar todos os estudantes; a rolagem horizontal fica disponível para datas/avaliações.
3. **Instituições:** na criação e edição, o Administrador Geral habilita/desabilita Horários, Diário de Classe e Avaliações/Provas. O banco principal recebe a tabela aditiva `instituicao_modulos`. Para não bloquear escolas existentes, ausência de registro mantém o comportamento anterior (permitido).
4. **Configuração do Diário:** média mínima de aprovação bimestral configurável por escola/ano e validada dentro da escala cadastrada.
5. **Bimestre:** seleção padrão baseada na data vigente em America/Sao_Paulo e nas datas definidas nos períodos; caso não corresponda a período atual, considera o último bimestre já iniciado. A seleção explícita dos botões do bimestre continua disponível.
6. **Notas:** cálculo segue exclusivamente a fórmula cadastrada. Quando faltam notas, mostra prévia com `*`, calculada pela fórmula com lacunas temporariamente iguais a zero, **não** média aritmética improvisada; situação permanece **Pendente**. Após todas as avaliações necessárias, indica **Aprovado**/**Reprovado** de acordo com a média mínima configurada.
7. **Recuperação:** coluna específica. Uma recuperação registrada pode substituir a **única avaliação** cuja troca mais melhore o resultado final segundo a fórmula. Mantém a nota original salva; não gera substituição se a nota não melhorar o resultado. Quando a regra está incompleta, a recuperação não libera a média final. Se a fórmula resultante ultrapassar a escala de nota permitida, o backend recusa o lançamento. A coluna de recuperação e o resultado constam dos relatórios do Diário.

### Exemplo de cálculo

Fórmula `N1+N2+N3+N4+N5`, com `2,0 + 1,5 + 2,0 + (em branco) + 2,0`: mostra **7,50*** (prévia) e situação **Pendente**, nunca **1,88**. Quando `N4=0`, o total final passa a **7,50**. Com recuperação `R=2,0`, o sistema substitui `N4=0` e mostra **9,50**; o zero original continua disponível no histórico de notas.

### Banco de dados e compatibilidade

- `app.py` cria `instituicao_modulos` em migração idempotente no banco principal.
- `diario_experimental.py` cria `avaliacao_recuperacoes` somente no arquivo de dados experimental, sem alterar notas oficiais.
- As tabelas existentes e dados das versões anteriores são preservados.
- Não há alteração de boletins oficiais: o módulo continua identificado como **Ambiente de testes**.

### Publicação

1. Faça backup dos bancos principal e experimental (`.diario-beta.sqlite3`) antes do deploy.
2. Substitua os arquivos da V42 pelos arquivos deste ZIP e instale/recarregue a aplicação conforme a configuração atual de hospedagem.
3. Faça testes de permissão com Administrador Geral, Administrador da Instituição, Coordenador e Professor, em duas instituições com módulos diferentes.
4. Configure a média mínima em Diário de Classe → Configurações, confira as datas de início e fim dos bimestres e a fórmula de cada disciplina.
5. Teste gravação automática, recuperação e relatório usando dados fictícios antes da produção.

### Testes automatizados desta versão

`python tests_diario_v43_standalone.py` (validação isolada, sem conexão a banco de produção). Checagem de sintaxe Python, JS e templates Jinja realizada durante a geração. **Não substitui testes integrados de produção nem validação pedagógica dos critérios de recuperação da rede escolar.**
