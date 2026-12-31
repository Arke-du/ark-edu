# Plataforma Educacional V51 — Frequência consolidada com grade totalmente expandida

## Mudanças em relação à V50

1. **Todas as datas do mês na mesma largura do painel:** as colunas são compactadas dinamicamente conforme a quantidade de dias com aulas previstas naquele mês. No cabeçalho de cada coluna aparecem o dia da semana, o número do dia e a quantidade de aulas (`4a`). O cabeçalho continua clicável para consultar os detalhes das disciplinas e períodos da data.
2. **Sem barra de rolagem horizontal interna:** foram removidos o controle deslizante “Datas do mês” e a rolagem horizontal da matriz consolidada. Em telas de desktop, o mês fica inteiro visível lado a lado.
3. **Todos os estudantes expandidos:** a tabela não possui altura máxima nem barra vertical própria. A lista completa de alunos integra a página, sem cortes de linhas ou janela de rolagem.
4. **Roda do mouse passa a rolar a página:** a matriz deixa de interceptar os eventos de rolagem, eliminando a necessidade de buscar uma barra vertical dentro da frequência.
5. **Estilos e recursos anteriores preservados:** seleção de mês/bimestre, pesquisa de estudantes, ciclo Presente → Falta → Justificada, prévia de aulas, envio consolidado para as disciplinas do professor e confirmações de segurança existentes não foram alterados.

### Arquivos alterados

- `templates/diario_beta.html`: referências V51, remoção do controle horizontal, colunas com datas compactas e largura inicial do mês.
- `static/css/diario-v51.css`: sobreposições de estilo para expandir a tabela e compactar as datas sem rolagens internas.
- `static/js/diario-v51.js`: cálculo da quantidade de datas exibidas para ajustar proporcionalmente a largura de cada coluna; removida a rolagem customizada.
- `tests_diario_v51_browser.py`: teste em Chromium que verifica mês inteiro, 30 estudantes, ausência de rolagem interna, rolagem normal da página e alternância de presença.

## Validação local

- Template do Diário compilado em Jinja2.
- Sintaxe JavaScript conferida com Node.js.
- Sintaxe Python conferida nos arquivos `app.py` e `diario_experimental.py`.
- Testes V46, V47 e V48 executados com sucesso.
- Teste visual em Chromium (janela de 1250 px): foram avaliados cenários com **23 e 30 datas** e **30 estudantes**. A tabela não gerou scroll interno; a rolagem vertical aconteceu na página. Troca de mês e clique nas marcações continuaram funcionando.

## Observação sobre telas pequenas

Em celulares muito estreitos, exibir até 30 datas e todos os nomes sem qualquer rolagem ou abreviação implica colunas pequenas. Por isso, a V51 prioriza o uso em desktop e reduz também a largura dos nomes em tablets. O nome completo do estudante continua disponível no atributo `title` da célula. No desktop, as colunas são dimensionadas para caber no espaço disponível.

## Instalação

1. Faça backup do banco principal e do banco experimental.
2. Extraia o ZIP na raiz do repositório, substituindo os arquivos antigos.
3. Confira as alterações com `git diff` e publique:

```bash
git add .
git commit -m "V51 - frequencia consolidada com mes e alunos expandidos"
git push origin main
```

4. No navegador, atualize com `Ctrl + F5` para evitar cache da V50.
5. Verifique o modo **Consolidada por data** em uma turma com diversos dias com aula, confira os nomes e datas e faça um teste de lançamento sem sobrescrever chamadas de outros professores.

**Nenhuma alteração de schema do banco foi necessária.** Os testes locais não substituem a validação na hospedagem.
