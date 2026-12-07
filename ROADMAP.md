# Roteiro de entrega

## Concluído e testado localmente

- Migração do catálogo sem substituição de produtos, fotos ou credenciais. Configuração inicial idempotente de mesas.
- Catálogo, carrinho persistente, validação comercial no servidor, pedidos simultâneos, conta e acompanhamento por código do atendimento.
- Atendimento, histórico e impressão simulada. Revisão manual obrigatória após envio incerto. Cozinha exclusivamente por papel.
- Caixa presencial, pagamentos mistos, descontos e cancelamentos autorizados, relatórios sobre vendas concluídas.
- Perfis, sessões revogáveis, limites de requisições, auditoria e operação independente após a instalação inicial.
- Instalação, testes de inicialização e recuperação no Windows. Regressão e jornada visual configuradas no GitHub Actions.

## Antes de liberar

1. Revisar as mudanças na branch de integração e os resultados do CI. Exigir aprovação para o merge e a publicação.
2. Conferir no destino o catálogo selecionado, os valores de opções sem preço e os grupos de escolha antes de habilitar novos itens para pedidos.
3. Em etapa autorizada, executar docs/HOMOLOGACAO.md no computador do restaurante. Validar impressora térmica, IP, QR em celular, rotina de backup e contingência.
4. Configurar HTTPS e acesso por dados móveis apenas se houver autorização, domínio e infraestrutura adequados.

A landing page, pagamentos online e emissão fiscal permanecem fora desta entrega.
