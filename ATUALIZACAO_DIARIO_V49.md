# Plataforma Educacional V49 — Frequência consolidada mensal

## Alterações
- Retirados os dois indicadores de intervalo de datas no canto direito da consolidada.
- Mês completo disponível na matriz com rolagem horizontal; sem paginação de 8 datas.
- Cabeçalho da data abre painel flutuante com os períodos/disciplinas vinculados ao docente (prévia consultada no servidor).
- Clique nas células alterna: Sem registro → Presente → Falta → Falta Justificada → Presente (se FJ habilitada). Tecla Delete limpa marcação.
- A rolagem vertical com o cursor sobre a matriz rola a página inteira.
- Retirados os badges de Parcial e Divergente na consolidada; uma célula com frequências conflitantes aparece como não definida até o professor escolher o estado.
- O backend ainda **protege** registros anteriores divergentes: qualquer tentativa de substituir uma frequência existente por outra exige confirmação explícita e revalidação no servidor.
- Na ação Preencher vazios, presenças parcialmente registradas podem ser completadas sem mudar estados já salvos; células conflitantes ficam de fora do preenchimento em lote.
- Corrigida a dupla associação dos cliques da grade consolidada e do modo tradicional.

## Publicação
Faça backup dos bancos principal e experimental antes do deploy. Extraia o ZIP sobre o repositório Plataforma Educacional, revise as diferenças e publique. Reinicie o serviço conforme seu provedor. Os arquivos HTML/JS/CSS podem precisar de atualização forçada (Ctrl+F5).

## Verificações
Testes isolados e compilação dos templates não substituem a validação com dados reais na hospedagem.
