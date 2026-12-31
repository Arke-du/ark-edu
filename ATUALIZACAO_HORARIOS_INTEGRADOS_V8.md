# Plataforma Educacional V8 — Instituições + Turnos + Planejador de Horários

Base: Plataforma Educacional V7 (Matriz Curricular em Lote). Esta atualização é incremental e **não altera os dados existentes** ao aplicar os arquivos.

## Novidades

1. Em **Instituições → Ver**, mostra componentes ativos, carga horária semanal e anual, turmas vinculadas com carga efetiva e resumo das turmas do ano ativo; turmas de anos anteriores em seção separada.
2. Em **Horários**, novo painel dark azul-marinho/turquesa ArkEdus. Permite cadastrar períodos de turnos existentes ou turnos-padrão e excluir somente a configuração dos períodos (não as turmas ou alunos). Modal de confirmação com EXCLUIR no cliente e no servidor, autenticação e token CSRF.
3. No **Editor**, grade semanal em cartões, visão por turma/professor, carga planejada, distribuída e pendente, aulas sem professor indicado como "A definir", edição manual, troca de professor e remoção segura de aula.
4. Em **Distribuição assistida**, algoritmo conservador preenche células livres conforme a carga semanal, sem sobrescrever aulas já lançadas; evita conflito de professor e informa pendências. **Não equivale ao gerador completo do aSc TimeTables**, que possui mecanismo de otimização e restrições avançadas.
5. A primeira consulta do editor importa apenas cargas **ainda ausentes** da matriz, respeitando etapa e vínculos de turmas; não altera carga já ajustada em lote ou individualmente.

## Como aplicar

**Antes de qualquer atualização, faça backup do projeto e do banco de dados do Render.**

### Opção A — patch sobre V7

Na pasta raiz do repositório (a que contém app.py), coloque `APLICAR_ATUALIZACAO_HORARIOS_V8.patch` e execute:

```bash
git apply --check APLICAR_ATUALIZACAO_HORARIOS_V8.patch
git apply APLICAR_ATUALIZACAO_HORARIOS_V8.patch
python -m py_compile app.py horarios_novo.py horarios_integracao_v8.py
python tests_horarios_integrados_v8.py
git add .
git commit -m "Integra horarios e matriz curricular V8"
git push origin main
```

Se `git apply --check` falhar, **não force**: o código do repositório divergiu da V7. Compare e aplique as alterações manualmente, sem sobrescrever versões mais novas.

### Opção B — plataforma completa

Use apenas se seu repositório ainda estiver na **mesma base V7**; substituição completa de código pode sobrescrever outras atualizações que você tiver feito. Preserve suas variáveis de ambiente, banco, mídias e configurações de produção.

## Checklist pós-deploy

- **Instituições → Ver:** conferir componentes, carga semanal e anual e turmas. Também testar uma instituição sem turmas.
- **Horários:** configurar Matutino e Vespertino; testar exclusão do turno sem aulas. A exclusão de turno com grade preenchida deve ser bloqueada.
- **Matriz curricular:** confirmar que um ajuste específico de uma turma foi preservado.
- **Editor:** selecionar turma e disciplina, alocar aula, tentar professor em duas turmas no mesmo horário (deve bloquear), remover com EXCLUIR.
- **Docente a definir:** criar aula sem vínculo de professor; após cadastrar vínculo, selecionar o cartão para atualizar professor na aula existente.
- **Distribuição assistida:** testar primeiro em instituição de testes e conferir o número de pendências.
- **Ano letivo:** confirmar que turmas de anos anteriores não foram modificadas.

## Observações técnicas

- O módulo usa as tabelas existentes: `componentes_curriculares`, `componente_turmas`, `turmas`, `anos_letivos`, `professor_vinculos`, `horario_matriz`, `horario_periodos`, `horario_grade`.
- `professor_id=0` em `horario_grade` indica "A definir"; o módulo não usa FK nessa coluna. Quando o professor for associado, a mesma célula pode ser atualizada sem perder o restante da grade.
- O gerador assistido não apaga registros existentes; usa transação de escrita no SQLite. Não oferece restrições avançadas como disponibilidade pessoal, salas e laboratórios, aulas duplas e preferências dos docentes.
- A exclusão de turno remove **somente períodos e intervalos de horário**, nunca registros de turmas, alunos, componentes ou professores.
- A soma de aulas semanais não é conversão automática da carga anual em horas-relógio.
- Testes automatizados simulam banco SQLite. Ainda é indispensável validar o deploy real do Render e a experiência no navegador de cada perfil administrativo.
