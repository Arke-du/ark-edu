# Plataforma Educacional V50 — Frequência consolidada por mês com barra horizontal e rolagem interna

## O que mudou

1. **Navegação por mês no cabeçalho:** a chamada consolidada agora mostra o seletor de mês, setas anterior/próximo e a quantidade de datas com aula **no canto direito do cabeçalho**, em vez de um período de datas. O seletor duplicado do painel de filtros foi removido.
2. **Mês completo em uma só grade:** todas as datas que têm aulas vinculadas ao professor no mês aparecem como colunas de uma tabela contínua; não há paginação de oito datas. Se houver mais colunas do que cabem na largura, elas são acessadas horizontalmente.
3. **Barra horizontal sempre visível:** o controle acima da grade permanece visível mesmo quando o navegador ou o sistema operacional ocultam as barras de rolagem nativas. Arrastar a barra desloca as colunas. A barra vertical da tabela também está ativa.
4. **Rolagem com o mouse:** com o cursor sobre a grade, a roda do mouse rola **as linhas da tabela** em vez de deslocar a página inteira. Com **Shift + roda**, a tabela navega pelas datas na horizontal. Trackpads também podem rolar horizontalmente.
5. **Cabeçalhos fixos:** os nomes dos estudantes permanecem visíveis à esquerda ao mover as datas, e o cabeçalho das datas permanece visível ao rolar os estudantes.
6. **Sem alterações na persistência:** salvar, editar células, alternar entre P/F/FJ, verificar disciplinas do professor e exigir confirmação antes de sobrescrever registros incompatíveis seguem as regras de segurança da V49.

## Arquivos alterados

- `templates/diario_beta.html`: seletor e setas do mês no cabeçalho, controles horizontais e descrições de acessibilidade; referências ao CSS/JS V50.
- `static/css/diario-v50.css`: componentes novos mantendo os estilos herdados da V49.
- `static/js/diario-v50.js`: navegação mensal, sincronização do deslizador, rolagem vertical interna, Shift + roda para eixo horizontal.
- `tests_diario_v50_browser.py`: teste isolado em navegador, sem acessar dados reais.

## Validação local

- Análise da sintaxe JS (Node.js).
- Compilação Python dos módulos principais.
- Análise dos templates Jinja do Diário.
- Testes isolados V47/V48 de segurança/consolidação.
- Teste de navegador V50 com 30 estudantes, 23 datas em dezembro e 5 em novembro: todas as colunas do mês, navegação, barra sincronizada, rolagem interna sem mover a página, e ciclo P/F/FJ.

**Limitação:** não foi feito teste integrado com a hospedagem ou com os bancos de dados reais.

## Publicação

1. Faça backup do banco principal e do experimental.
2. Extraia este ZIP na raiz do repositório da Plataforma Educacional e revise as diferenças.
3. Execute na raiz do projeto:

```bash
git add .
git commit -m "V50 - frequencia mensal com barra horizontal e rolagem interna"
git push origin main
```

4. Reinicie a aplicação conforme a hospedagem e atualize a página com Ctrl+F5 (ou cache limpo) para carregar `diario-v50.css` e `diario-v50.js`.
5. Verifique a chamada consolidada com uma turma real: filtro consolidada, mudança entre meses, rolagem dos 30 alunos, arraste horizontal e gravação das alterações. Não altere marcas já lançadas sem verificar os avisos de confirmação.
