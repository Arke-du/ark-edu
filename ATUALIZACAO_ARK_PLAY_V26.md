# Plataforma Educacional V26 — ARK PLAY intuitivo, conquistas e criação de questões

Base: V25, preservando os recursos das versões anteriores. **Não substitua nem envie arquivos SQLite em produção.**

## Novidades

- Correção do contraste do banner (texto branco em fundo azul/verde), redução de espaços vazios e cartões mais claros no portal do estudante e na área do professor.
- Missão com etapas, indicador visual de progresso, alternativas em cartões, resultado e explicação em uma tela separada antes da próxima pergunta.
- Três tipos de missão: quiz clássico, verdadeiro ou falso e associação de conceitos (arrastar no computador ou usar seleção/toque no celular).
- Criação de questões durante o fluxo de criação da missão, com enunciado, assunto, habilidade, gabarito e **explicação obrigatória**. Questões armazenadas na biblioteca pedagógica própria, sem alterar o banco de provas.
- Conquistas individuais por primeira missão, sequência de acertos, persistência, participação em três missões, revisão, superação e etapas de consolidação. Pontos: 10 por acerto inicial, 2 por tentativa errada, 5 por acerto de revisão, 1 por tentativa de revisão errada. Nível: 1 + pontos acumulados / 100 (parte inteira). Sem ranking público.
- Proteção de permissões por instituição, turma e disciplina; correção dos três formatos no servidor e proteção CSRF; conquistas concedidas uma única vez.

## Dados e atualização

- Banco oficial (`plataforma.db` etc.) apenas para leitura pelas rotas do módulo.
- Banco independente: `<CAMINHO_BANCO_ESCOLAR>.ark-play-pedagogico.sqlite3`.
- Migração automática não destrutiva: acrescenta `modo` às missões existentes (classica como padrão) e cria `questoes_play` e `conquistas`.
- Missões antigas continuam como quiz clássico. Os resultados oficiais, matrículas, boletins e situação dos alunos não são modificados.
- Para publicar uma nova questão, acesse ARK PLAY Pedagógico > Criar missão > Turma e Disciplina > Formato > Criar nova questão. As questões criadas reaparecem no seletor da mesma disciplina/formato.

## Arquivos alterados

- `ark_play_pedagogico.py`
- `static/css/ark-play-pedagogico.css`
- `static/js/ark-play-v26.js` (novo)
- `templates/ark_play/{estudante,missao,criar,professor,revisoes,relatorio}.html`
- `templates/ark_play/questao_nova.html` (novo)

## Implantação / cuidados

1. Faça backup tanto do banco escolar quanto do banco pedagógico V25.
2. Atualize somente arquivos da aplicação e faça o deploy normalmente.
3. Teste com uma conta de professor vinculada, outra de aluno da turma e outra conta não autorizada.
4. Confira criação, publicação, correção de questões, pontos, revisão e concessão de medalhas, inclusive no celular.
5. Os testes locais utilizaram simulação das rotas, sintaxe Python/JS, compilação Jinja e prévia visual Chromium. A execução Flask integrada no Render ainda exige homologação.

## Limitações nesta versão

- Os três modos usam questões de resposta objetiva; não há avaliação discursiva nem upload de imagem na criação de questões do ARK PLAY.
- A biblioteca pedagógica do ARK PLAY é separada do banco oficial de questões; não copia questões automaticamente para provas.
- Não gera questões por IA nem a partir dos erros de provas oficiais.
- Os pontos representam a prática e o progresso, não proficiência estatisticamente estimada.
