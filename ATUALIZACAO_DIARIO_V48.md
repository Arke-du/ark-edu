# Plataforma Educacional V48 — Correção de divergências indevidas na frequência consolidada

## Problema encontrado
Na V47, a comparação utilizava todas as marcações, inclusive as vazias. Portanto, um aluno presente em uma disciplina e sem registro em outra aparecia como `! Divergente`, mesmo sem informações contraditórias.

## Alterações
- `✓/F/FJ` identifica o único status efetivamente preenchido na data.
- **Parcial** (pequeno ponto no canto do ícone) indica que ainda há aulas sem marcação; ao passar o mouse, vê-se quantas foram registradas.
- `!` fica reservado a **divergências reais** entre Presente, Falta e Justificada.
- O primeiro clique em um registro parcial solicita completar as aulas vazias **mantendo o status já registrado**. Clique em Salvar frequência para confirmar a alteração.
- Os botões alterados continuam exigindo confirmação caso haja estado conflitante já gravado.
- Nenhum dado existente foi migrado, apagado ou reescrito pelo carregamento da tela.
- Não é necessário modificar o esquema de banco de dados para esta correção.

## Arquivos alterados
- `diario_experimental.py` — distinção de dados incompletos e contraditórios.
- `templates/diario_beta.html` — legenda e marcadores parciais.
- `static/js/diario-v48.js` — sincronização explícita do registro parcial.
- `static/css/diario-v48.css` — indicador parcial discreto.
- `tests_diario_v48_standalone.py` — testes do novo tratamento de registros.

## Testes
Testes automatizados isolados, não constituem validação do deploy de produção. Faça backup do banco antes de publicar.

## Git
```bash
git add .
git commit -m "V48 - corrigir divergencias falsas na frequencia consolidada"
git push origin main
```
