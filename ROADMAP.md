# Roteiro de entrega

| Fase | Critérios de aceitação |
| --- | --- |
| 1. Diagnóstico | Conferir histórico, refs, alterações locais e suíte existente. Registrar a revisão de partida e as limitações de recuperação. |
| 2. Backend | Exercitar autenticação, CSRF, persistência SQLite, fotos, geração do QR e backup com dados fictícios. Verificar que o painel atende somente em loopback e que o catálogo não registra rotas administrativas. |
| 3. Cardápio público | Oferecer busca e navegação por categorias com identidade azul-marinho e dourada. Validar catálogo, preços, imagens, ausência de resultados e navegação em navegador de celular simulado e desktop. |
| 4. Painel | Validar login, edição de produtos e categorias, preços e fotos. Permitir busca, filtro e alteração rápida de disponibilidade. Confirmar o efeito das mudanças no cardápio público. |
| 5. Instalação | Documentar instalação Windows, inicialização automática, localização de logs, backup e restauração. Fornecer instruções de Wi-Fi e acesso móvel que preservem o painel local. |
| 6. Homologação | Executar suíte e fluxos entre painel e catálogo. Revisar evidências, produzir ZIP de entrega sem dados locais, configurar CI e abrir PR. Registrar o que exige a rede, o PC e a aprovação do restaurante. |

Para o catálogo Delivery In Box, a aceitação exige recuperar as 230 opções
dos 38 produtos sem duplicar registros ou alterar os cadastros locais.
O painel deve exibir grupos e preços para revisão e o cardápio só deve
mostrar as opções aprovadas de itens publicados.

Consulte STATUS.md para os resultados observados e README.md para instalação.

## Pedidos das mesas

O QR identifica uma mesa ativa. O cliente monta e envia a comanda pelo
celular, e o painel mostra o número do pedido, a mesa e os itens. Repetir o
mesmo envio deve devolver o número original. O preço é conferido no servidor
e preservado na comanda. A impressão usa a fila do Windows e permite
reimpressão manual após conferência. A aceitação operacional exige verificar
o papel com a impressora e o QR com a rede do salão.

Na entrega Windows, o assistente deve selecionar o endereço da rede e
a fila instalada sem edição manual. O iniciador de demonstração deve
oferecer uma mesa e um produto fictícios em um banco separado.

O iniciador do Windows deve abrir o painel sem digitação de senha. O acesso
local exige uma autorização de uso único e mantém as sessões e a proteção
dos formulários administrativos.

Na operação da cozinha, toda pendência deve ficar acessível mesmo quando
o histórico crescer. Comandas pendentes recuperadas de outro banco
devem ficar disponíveis para conferência antes de serem reenviadas.
O painel e o pedido devem aplicar os limites de escolha confirmados para
cada grupo do catálogo.
