# Plataforma Educacional — Remoção de anos de teste e confirmação visual

## Situação observada
A Escola Municipal Nossa Senhora Aparecida exibe 2028 ativo e 2027 em planejamento, ambos com 16 turmas e 0 alunos / 0 provas (2027 possui 16 vínculos docentes). O ano 2026 tem dados acadêmicos e não pode ser excluído.

## Correção
A página `/anos-letivos` agora mostra **Excluir ano** para anos sem estudantes ou provas. Ao clicar, aparece uma janela Plataforma Educacional (azul-marinho/turquesa), com detalhes da escola, ano e quantidades, campo para digitar `EXCLUIR` e botão inicialmente bloqueado. A validação continua obrigatória no servidor.

A exclusão transacional aceita turmas realmente vazias e remove exclusivamente seus vínculos docentes. Se qualquer aluno, matrícula, prova, aplicação ou outro registro dependente estiver associado ao período ou às suas turmas, a exclusão será BLOQUEADA. Planos de progressão não aplicados do ano são removidos. O sistema mantém logs e recupera o ano anterior com dados, quando o ano ativo errado é removido.

## Caminho recomendado na interface
1. **Faça um backup do banco** no Render.
2. Publique os arquivos atualizados e aguarde o deploy.
3. Abra **Anos Letivos** da instituição em questão.
4. Clique **Excluir ano** em **2028**, digite `EXCLUIR`, confirme. Confirme que 2026 voltou a ficar ativo.
5. Clique **Excluir ano** em **2027**, repita a confirmação.
6. Verifique que os 401 alunos e 75 provas de 2026 continuam disponíveis (números vistos na captura de tela; o banco real pode ter sido atualizado).

## Opção via Render Shell (ambos numa transação)
Apenas para quem administra o servidor. Este script não roda automaticamente ao publicar.

```bash
python limpar_anos_teste_2027_2028.py --listar
python limpar_anos_teste_2027_2028.py --escola-id ID_DA_ESCOLA
python limpar_anos_teste_2027_2028.py --escola-id ID_DA_ESCOLA --executar --confirmar EXCLUIR
```

Substitua `ID_DA_ESCOLA` pelo ID real obtido no primeiro comando. O segundo comando é uma prévia sem alterações. O último cria backup SQLite no diretório de backups antes da transação, verifica vínculos e, se estiver seguro, remove **exclusivamente 2028 e 2027 dessa escola**. Se uma validação falhar, ocorre rollback. Baixe e guarde o backup.

## Importante
- Não existe acesso direto ao Render, à sua conta administrativa ou ao banco nesta conversa. Os anos só desaparecerão da sua plataforma depois da publicação e da operação autorizada.
- Nenhuma exclusão será executada automaticamente ao atualizar os arquivos.
- O comando e a tela **não forçam** a exclusão de turmas com registros reais, mesmo que pareçam vazias no resumo.
- Faça o teste em uma cópia do banco antes de executar no banco de produção.
