# Plataforma Educacional V7 — Matriz curricular em lote

## O que mudou

- A página **Horários > Matriz curricular** agora utiliza a identidade visual Plataforma Educacional (cabeçalho azul/turquesa, cartões, filtros e botões padronizados).
- Escolha **várias turmas** em uma única operação, com filtros por etapa e turno, seleção da etapa inteira e seleção das turmas visíveis.
- Preencha **somente os componentes** cuja carga semanal você deseja aplicar; campo vazio significa **não alterar**.
- Botão **Usar cargas cadastradas na instituição** reaproveita as cargas semanais positivas já registradas nos componentes da instituição.
- Política recomendada: **preencher apenas cargas não configuradas**. Alternativamente, **substituir** as cargas existentes mediante confirmação visual.
- Turmas recebem cargas apenas dos componentes da **mesma etapa de ensino**, mesmo em seleção de várias etapas.
- Se a carga nova for menor que as aulas já distribuídas no editor de horários, a atualização é rejeitada sem salvar parcialmente.
- A tela só edita turmas do **ano letivo ativo** da instituição. Anos encerrados ou futuros planejados não são alterados.
- Continua disponível um painel expansível para ajustes **individuais**, quando necessário.
- Vincula automaticamente cada componente à turma configurada em `componente_turmas`, sem apagar vínculos anteriores.

## Como atualizar

**Antes:** faça backup do banco de dados e do repositório. Teste primeiro em uma cópia da instituição.

### Opção 1 — Patch (recomendado)

1. Extraia `APLICAR_ATUALIZACAO_MATRIZ_V7.patch` para a **raiz do repositório** Plataforma Educacional (a pasta onde estão `app.py` e `horarios_novo.py`).
2. Em Git Bash, execute:

```bash
git apply --check APLICAR_ATUALIZACAO_MATRIZ_V7.patch
git apply APLICAR_ATUALIZACAO_MATRIZ_V7.patch
git add .
git commit -m "Padroniza matriz curricular e configura turmas em lote"
git push origin main
```

3. Confira o deploy no Render e abra **Horários > Matriz curricular**.

### Opção 2 — Arquivos alterados

Substitua apenas os arquivos listados no ZIP de atualização, respeitando os caminhos. Não misture versões mais antigas do projeto com arquivos V7 sem revisar as diferenças.

## Testes realizados

- 11 cenários de gravação SQLite passaram (incluindo múltiplas turmas, preservação, substituição, etapa, outra escola, ano histórico e carga inferior à grade).
- A página renderizou em Jinja2 com dados de exemplo.
- Testes de navegador nas larguras 320, 390, 768 e 1440 pixels: sem transbordamento horizontal; filtros, seleção múltipla e janela de confirmação operacionais.
- Não foi feito deploy nem teste integrado na base de produção / Render. Os testes de UI utilizaram dados simulados.

## Observações

- "Carga horária" nesta tela significa **aulas semanais** para a matriz de horários. As **horas anuais** dos componentes continuam configuráveis no cadastro/edição da instituição.
- A atualização não altera aulas já distribuídas no quadro de horários, não altera notas ou provas e não copia matrizes de anos anteriores.
- Não há novas migrações obrigatórias. É utilizada a estrutura SQLite já existente na V6.
