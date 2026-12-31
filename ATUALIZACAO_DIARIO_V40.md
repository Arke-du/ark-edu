# Plataforma Educacional V40 — Diário de Classe: filtros, progresso e pendências

**Base:** V39 (`ArkEdus_V39_Diario_Classe_Redesign_Calendario.zip`).

## Melhorias

- **Frequência, Notas e Conteúdos:** filtros de Escola, Ano letivo, Turma e Disciplina começam vazios ao abrir cada uma das telas pelo menu lateral. Cada seleção libera a seguinte e preserva as seleções anteriores enquanto se completa a consulta. A troca de área pelo submenu recomeça os filtros, conforme solicitado.
- **Navegação lateral:** a seção Diário de Classe continua expansível, mas seu título não fica permanentemente selecionado; apenas a subcategoria atual é destacada.
- **Configurações:** retirada a ação de configuração do cabeçalho das três áreas e o atalho redundante de configuração das avaliações da tela Notas. A gestão continua pelo submenu **Diário de Classe → Configurações**.
- **Visual:** retirado o aviso grande de testes, simplificadas mensagens repetidas, espaçamentos e seções. O aviso discreto de ambiente experimental permanece no topo por transparência.
- **Progresso por bimestre:** cada uma das três telas mostra o percentual de conclusão, o número esperado de registros, o preenchido e as pendências do **bimestre inteiro**, mesmo quando a tabela/agenda exibe somente uma janela de semanas.
  - Frequência: uma marcação esperada por estudante matriculado e por período/aula realmente previsto na grade durante o bimestre. Registros P, F e FJ são considerados preenchidos.
  - Conteúdos: um registro de conteúdo esperado por aula prevista. Só é considerado preenchido se houver texto.
  - Notas: uma nota esperada por estudante e por avaliação configurada na regra daquele bimestre.
- **Calendário:** feriados/dias sem aula ficam fora dos totais. Reposições válidas entram na contagem. Se faltarem datas do bimestre, é exibida uma orientação em vez de uma porcentagem enganosa.
- **Dados:** mantém os lançamentos no banco experimental, sem alterar matrículas, notas oficiais ou situação acadêmica.

## Testes locais executados

- Filtros vazios no acesso inicial e carregamento progressivo, inclusive restrição de instituição.
- Cálculo de frequência, conteúdo e notas em bimestre completo, incluindo feriado, sábado de reposição e isolamento por escola.
- Compilação dos três templates Jinja; renderização dos três tipos de diário sem erros.
- Renderização visual representativa da tela de Notas em Chromium (desktop e celular), sem erros JavaScript ou rolagem horizontal na página.
- Compilação de `diario_experimental.py` e integridade do ZIP.

## Implantação

1. Faça backup do banco oficial e do banco experimental.
2. Extraia o ZIP e substitua o código do projeto. Realize o deploy como de costume.
3. Abra cada tela pelo submenu do Diário e confira a seleção progressiva de escola, ano, turma e disciplina.
4. Confira os bimestres e o calendário letivo nas configurações; os indicadores dependem das datas e das aulas distribuídas.
5. Valide com contas reais no Render. Os testes locais não substituem a homologação em produção.

**Nota:** não existe sincronização com as notas oficiais; o Diário permanece experimental.
