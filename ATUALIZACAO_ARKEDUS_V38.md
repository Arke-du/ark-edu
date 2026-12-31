# Plataforma Educacional V38 — Retirada da Jornada V37, correções e gestão de missões

## Base da atualização

A V38 usa o código funcional da V36, antes da criação do módulo **ARK PLAY — Jornada de Aprendizagem** da V37. Mantém o ARK PLAY de missões tradicional, conquistas já existentes nas versões anteriores, anos letivos, diário e demais recursos.

**Não incluídos na V38:** `ark_play_jornada.py`, rotas e modelos de trilhas, `ark-play-jornada.css`, `ark-play-jornada.js`, templates da Jornada e testes próprios da V37.

Se a V37 foi instalada anteriormente, as tabelas SQLite criadas por ela podem permanecer no banco. **Não apagá-las automaticamente:** são dados históricos que somente devem ser removidos após auditoria e backup. A V38 não consulta nem altera essas tabelas.

## Alterações

1. **Contraste da progressão:** título e subtítulo da tela de organização do ano letivo passam a ter cores claras explícitas, que prevalecem sobre o CSS global.
2. **Editar missão:** botão na lista pedagógica. Podem ser alterados título, orientação e período. Enquanto não houver resposta, também é possível selecionar e reorganizar as questões da missão (mesma turma, disciplina e formato). Após a primeira resposta, as questões, turma, disciplina e tipo ficam protegidos.
3. **Excluir missão:** botão na lista pedagógica com confirmação digitando `EXCLUIR`. A missão é retirada das listas e dos links de acesso, preservando respostas e pontos já registrados. É uma exclusão lógica, para evitar perdas no histórico estudantil.
4. **Permissões:** edição e exclusão exigem login autorizado, vínculo com turma/disciplina e token CSRF; o servidor valida os IDs das questões.
5. **Limpeza do ZIP:** retiradas as páginas de prévia HTML antigas (`preview-v26-*`) e os resíduos de verificação. Foram preservados os testes de regressão, documentos funcionais e arquivos necessários à execução.

## Banco de dados

Migração não destrutiva de `missoes` no banco separado do ARK PLAY:

- `excluida_em TEXT`
- `excluida_por INTEGER`

As colunas são adicionadas quando ausentes. A migração ocorre na inicialização do módulo; nenhuma tabela de notas, matrículas ou avaliação oficial é modificada.

## Como instalar

1. Faça backup dos bancos da plataforma e do ARK PLAY.
2. Substitua os arquivos do repositório local pelos arquivos da V38, removendo os antigos da V37 (não apenas copiando por cima). Evite conservar `ark_play_jornada.py` e as rotas/templates de trilhas.
3. Confirme que os arquivos da V37 foram removidos do Git com `git status`.
4. Execute `git add -A`, `git commit -m "V38 - Retirar Jornada, corrigir contraste e gerenciar missoes"` e `git push origin main`.
5. Teste com professor e administrador em ambiente de homologação, com dados copiados e não produção.

## Testes locais

- `python tests_ark_play_v38.py`
- `python tests_ark_play_v28.py`

Ambos passaram na preparação da V38. A cor calculada do título foi validada no navegador Chromium. Não houve teste HTTP completo com Flask, nem deploy no Render.

## Atenção

A exclusão lógica oculta uma missão, mas preserva os pontos ganhos. Se uma missão for excluída em produção por engano, sua reativação deverá ser realizada por um administrador técnico com auditoria, e não por exclusão direta de dados.
