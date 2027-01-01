# Plataforma Educacional — personalização de cores (2027)

## Onde configurar

Entre com o perfil **Administrador Geral** → **Meu Perfil** → **Cores do sistema**. 
As configurações da **plataforma** e do **site institucional** são independentes.
Em cada área, selecione a cor **principal**, a **secundária** e a de **destaque**, confira a prévia e clique em **Salvar cores**. Use **Restaurar padrão** para voltar às cores originais apenas naquela área.

## Padrão

- Principal: `#140175` (roxo)
- Secundária: `#FF7900` (laranja)
- Destaque: `#62F50B` (verde)

## Persistência

As cores são armazenadas na tabela `identidade_cores` do **mesmo banco SQLite** já configurado pela aplicação (`DATABASE_PATH`). A tabela é criada automaticamente se não existir. A migração é aditiva e não modifica usuários, instituições, avaliações ou assinaturas.

No Render, mantenha um **Persistent Disk** e garanta que `DATABASE_PATH` aponte para o banco nesse disco. Faça backup do banco antes da publicação. Não substitua o banco de produção pelos arquivos do ZIP (o pacote não contém nenhum `.db`).

A página pública `/identidade/cores/<ambito>.css` aplica as paletas, com `ambito` igual a `plataforma` ou `site`. A edição exige login como Administrador Geral e token CSRF válido. O CSS usa somente cores validadas no formato `#RRGGBB`.

Os ícones do PWA e as logos continuam configuráveis separadamente na seção **Marca da plataforma**. A cor principal da plataforma também passa a ser usada no manifesto do aplicativo. Para alterações dos ícones na tela inicial do celular, pode ser necessário reinstalar o atalho.

## Pacote de produção enxuto

Este arquivo ZIP contém o código e os recursos necessários à execução. Não inclui bancos locais, uploads, caches, históricos de versões, testes de desenvolvimento, imagens legadas sem referências ou prévias antigas. Os arquivos do repositório que já existam no GitHub não são excluídos automaticamente ao copiar este ZIP: revise as alterações de remoção antes de enviar um commit.

**Validação:** análises de sintaxe do Python e Jinja, regras de salvamento, restauração, autorização, proteção CSRF e persistência testadas isoladamente. A aplicação Flask completa e as telas reais no Render devem ser verificadas após a publicação.
