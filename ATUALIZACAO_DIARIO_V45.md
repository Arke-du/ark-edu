# Plataforma Educacional V45 — Regras editáveis, recuperação por avaliação e frequência consolidada revisada

Esta versão é **um ZIP completo baseado na V44**. O módulo Diário de Classe segue experimental e seus registros ficam no banco separado `<BANCO_PRINCIPAL>.diario-beta.sqlite3`, sem atualização direta de boletins oficiais.

## Implementações

1. **Frequência**: removido o formulário de aula manual da tela de Frequência (permanece disponível em Conteúdos). A chamada consolidada foi reorganizada em três etapas: selecionar data/professor, consultar **prévia de disciplinas e períodos** que receberão a chamada e marcar a frequência dos estudantes. Há marcações individuais Presente, Falta e Falta justificada (quando habilitada), com botões para marcar presentes e limpar. O botão de aplicação só é liberado após conferir as aulas e preencher todos os estudantes. O servidor reconfirma grade, vínculos e calendário no salvamento; não replica para outros professores ou turmas e protege contra sobrescrita sem confirmação.
2. **Notas e recuperação**: removido o botão **Copiar avaliação**. O professor escolhe explicitamente N1, N2, N3 etc. ao lançar a recuperação. A escolha (`substituir`) é salva separadamente da nota de recuperação, e **a nota original não é apagada**. Quando a recuperação melhora o resultado, a fórmula é recalculada considerando somente a avaliação escolhida. Os registros legados sem alvo continuam com a lógica automática anterior até serem atualizados. Para regras que são somas simples de notas (`N1+N2+...`), a recuperação registrada na escala 0–10 é convertida proporcionalmente para a parcela de uma avaliação, evitando somas artificiais superiores à média máxima; nas demais fórmulas, a recuperação substitui diretamente o valor da avaliação escolhida.
3. **Regras de avaliação**: novo visual dos bimestres em seletores horizontais responsivos. Cada vínculo pode ser editado/excluído individualmente e cada grupo pode ter seus parâmetros editados ou ser excluído. O backend verifica permissões de gestão e de vínculo. Excluir regra com notas existentes é bloqueado. Alterar fórmula/quantidade de regra com notas existentes exige confirmação explícita de recálculo; a redução que apagaria avaliações ou recuperações é impedida. Edição de grupo afeta apenas os vínculos efetivamente pertencentes ao grupo, não todo o produto cartesiano de turmas e disciplinas.
4. **Relatórios**: melhorada a pré-visualização com um resumo de estudantes, aulas, conteúdos e marcações. Impressão conserva layout A4 paisagem, cabeçalho institucional, separação por período, tabelas e assinaturas. O relatório de notas agora identifica a avaliação escolhida para a recuperação.
5. **Botões e design**: estilos harmonizados com o padrão da Plataforma Educacional em Frequência, Notas, Conteúdos, Configurações e Relatórios, com foco visível e versão responsiva.

## Banco e migração

A tabela experimental `avaliacao_recuperacoes` recebe automaticamente uma nova coluna opcional `substituir INTEGER` na abertura inicial do banco após o deploy. Para um registro antigo ela permanece nula; as notas existentes não são apagadas. Faça **backup do banco oficial e do banco experimental** antes de publicar.

## Testes realizados neste ambiente

- `python tests_diario_v43_standalone.py`: passou.
- `python tests_diario_v44_standalone.py`: passou.
- `python tests_diario_v45_standalone.py`: passou. Inclui checagem de prévia de aulas para professor correto, impedimento de consulta para docente não autorizado, escolha do alvo da recuperação, nota original preservada, edição individual com confirmação, exclusão bloqueada se há notas, edição e exclusão de grupo sem notas.
- `python -m compileall -q .`: passou.
- `node --check static/js/diario-v45.js`: passou.
- Compilação dos templates Jinja2 de Diário, Regras, Configurações e Relatórios: passou.

**Não foi realizada validação end-to-end em produção**, nem teste final de paginação em PDF no navegador do usuário. Conferir visualmente as telas em desktop/mobile, testar a impressão A4 e fazer uma cópia de segurança antes da atualização.

## Git

Extraia o ZIP na pasta do repositório local (substituindo arquivos do projeto, mantendo a estrutura da raiz), confira as mudanças e execute:

```bash
git add .
git commit -m "V45 - regras editaveis, recuperacao por nota e frequencia consolidada"
git push origin main
```

Deploy automático só ocorrerá se sua hospedagem estiver configurada para atualizar a partir do push. **Nenhum arquivo foi enviado automaticamente ao GitHub ou ao servidor.**
