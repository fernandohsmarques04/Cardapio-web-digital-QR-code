# Estado da entrega

## Diagnóstico

O repositório oficial tinha dois commits e uma branch, main. A versão
`c430cf3` já continha o cardápio Flask, as fotos, o painel, os comandos de
backup, os iniciadores Windows e os testes. O workspace desta sessão foi
entregue sem checkout anterior ou arquivos locais do projeto.

## Validação inicial

Os sete testes da suíte original passaram em Linux com Python 3.12. Em um
banco de demonstração, o Waitress serviu o catálogo em 3000 e o painel em
loopback na porta 3001. Foram exercitados por HTTP login, QR PNG, edição de
categoria e produto, publicação e retirada de foto. A cópia restaurada do
backup passou no quick_check do SQLite.

## Resultado das fases

| Fase | Entrega e verificação |
| --- | --- |
| Backend | SQLite em modo somente leitura no catálogo público, inicialização transacional, preservação de bancos incompatíveis, verificação do backup e da URL do QR. Testes cobrem reinício, recuperação de falha, senha, sessão, integridade e restauração. |
| Cardápio | Interface azul-marinho e dourada, categorias e busca sem acentos. Catálogo, filtro combinado e estado vazio passaram em Chromium. |
| Painel | Busca e filtros de categoria e estado, pausa e publicação rápida. O teste de navegador confirmou as mudanças de preço, foto, disponibilidade e visibilidade no cardápio público. O painel permaneceu em loopback. |
| Instalação | Iniciadores Windows com verificação de pré-requisitos e log do início automático. Os testes de CI exercitaram o atalho em pasta temporária, suas propriedades, o log e o backup. O teste de restauração conferiu credencial, produto e foto. |
| Homologação técnica | Suíte inicial de 26 testes. Os 26 passaram em Windows e 24 em Linux, com duas verificações exclusivas de Windows. A matriz cobriu Python 3.11 e 3.12. A suíte executada no ZIP extraído passou em Linux. |

A primeira execução da CI encontrou fotos WebP servidas com tipo genérico no
Windows. O servidor agora envia explicitamente o tipo da imagem. A
verificação do atalho passou a comparar os destinos no sistema de arquivos.
[Matriz após as correções](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/actions/runs/47150900373).

As quatro capturas de navegador e o roteiro reproduzível ficam em
`docs/evidencias/` no repositório. O workflow gera o ZIP **Temakeria-Windows**
depois de testar a pasta de entrega. A revisão humana ocorre no
[PR nº 1](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/pull/1).

## Correção após revisão

Uma instalação interrompida na versão anterior podia deixar o esquema vazio
gravado no disco antes da carga inicial do catálogo. A inicialização agora
retoma esse caso dentro da transação quando o esquema corresponde ao esperado
e as três tabelas estão vazias. A suíte inclui testes para essa retomada e
para a preservação de bancos sem versão que já contêm dados.

## Abertura pelo Explorador do Windows

O iniciador aberto diretamente no ZIP pode ser copiado sozinho para uma pasta
temporária do Windows. Ele agora confere os arquivos da aplicação antes de
criar o ambiente Python e orienta usar **Extrair Tudo** se a pasta estiver
incompleta. A CI cobre a execução isolada do iniciador e o primeiro uso do
pacote extraído em Windows, incluindo cadastro da senha e resposta HTTP
dos dois serviços.

O log da instalação em Windows x64 com Python 3.15 mostrou que o pip tentou
compilar o Pillow 12.2.0. A distribuição agora usa Pillow 13.0.0, que publica
o wheel para essa combinação. A matriz de regressão inclui Python 3.15.

## Auditoria técnica e homologação presencial

A referência `f9ade38` teve oito jobs aprovados em cada uma das execuções
[15](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/actions/runs/47155770272)
e [16](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/actions/runs/47155785922).
A revisão técnica repetiu a suíte em Linux (26 aprovações, três casos
exclusivos de Windows) e o E2E em Chromium nos dois formatos. O ZIP de
referência foi comparado com o código versionado. O workflow agora evita
os três arquivos de cache observados no pacote anterior.

O [relatório](docs/AUDITORIA.md) documenta verificações e riscos residuais.
O [PR nº 1](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/pull/1)
reúne os links para a revisão e o ZIP atualizado. A aprovação humana do PR
e os itens dependentes do PC, do catálogo real e da rede permanecem no
[checklist presencial](docs/HOMOLOGACAO.md).

## Cópia do cardápio do Delivery In Box

A cópia de 4 de dezembro de 2026 inclui 198 produtos ativos da Temakeria e
107 fotos distintas obtidas do catálogo público. O importador é executado no
Windows pelo arquivo `Importar-Delivery.cmd`, cria backup e acrescenta os
itens como indisponíveis para conferência dos preços. O catálogo real do
restaurante só é alterado após a confirmação do operador no próprio PC.

### Auditoria da importação

A revisão corrigiu a aceitação de preço em texto e foto inválida e a
duplicação depois de renomear item ou categoria. A série do PR inclui
verificação do arquivo WebP e do catálogo antes da escrita e associação
transacional do identificador do Delivery ao produto local. O ensaio em
banco de teste importou 198 registros e uma repetição acrescentou zero.

A suíte local executou 31 casos, com 28 aprovações e três casos exclusivos
de Windows ignorados. A matriz da revisão e o ZIP correspondente são
vinculados na descrição do PR. A verificação do catálogo real, dos preços
do salão, do QR e da rede do restaurante segue no checklist presencial.

### Recuperação das opções comerciais

A auditoria confirmou que as opções estavam no JSON, mas ficavam fora do
SQLite e do painel. A reimportação recupera os 38 conjuntos, com 230 opções
na ordem de origem, pelos vínculos já cadastrados. O ensaio em SQLite
temporário preservou os registros de produtos, incluindo um item renomeado
e publicado, e acrescentou zero produtos nas duas reimportações. A cópia
de segurança preservou os dados e as opções.

O painel exige aprovação explícita para exibir as opções. O catálogo
público respeita a disponibilidade do produto e a visibilidade da categoria.
A aprovação dos valores do salão e a instalação definitiva seguem no
[checklist presencial](docs/HOMOLOGACAO.md).

A suíte em Linux com Python 3.12 executou 33 casos, com 30 aprovações e
três casos exclusivos do Windows ignorados. A regressão de navegador e o
fluxo de aprovação e consulta das opções passaram em Chromium no desktop
e no celular simulado.

## Pedidos das mesas e comandas

A branch de desenvolvimento `codex/pedidos-mesa-termica` adiciona um QR
por mesa, envio pelo celular e fila de impressão no painel. Os pedidos
e os estados da fila entram na cópia de segurança. Os cadastros locais
são preservados e a aceitação de pedidos é ativada por produto.

A suíte local em Linux executou 37 casos, com 33 aprovações e quatro casos
exclusivos de Windows ignorados. O Chromium confirmou cadastro de mesa,
geração do QR, envio em tela de celular e atualização da lista no painel.
O ensaio de recuperação usou uma impressora simulada. A impressão em
papel depende da térmica, do driver e da largura a serem usados no salão.

O pacote de teste inclui assistente para selecionar a rede IPv4 e a fila
de impressão do Windows. A demonstração cria a Mesa 1 e um produto em
SQLite isolado. A suíte Linux executou 40 casos, com 36 aprovações e quatro
casos exclusivos de Windows ignorados. A CI exercita os dois novos
iniciadores no ZIP extraído e compara o banco normal durante o ensaio.

A liberação em lote fica em **Pedidos de mesa** e considera os mesmos
critérios de preço e visibilidade do pedido. A suíte local executou
41 casos, com 37 aprovações e quatro casos exclusivos de Windows ignorados.

O recuperador copia um banco escolhido pelo operador para uma instalação
sem catálogo. A suíte Linux executou 42 casos, com 38 aprovações e quatro
casos exclusivos de Windows ignorados. O teste de recuperação confere
catálogo, credencial, configurações e bloqueio de sobrescrita. A CI
exercita o comando de recuperação a partir do ZIP extraído.

## Acesso local pelo iniciador do Windows

O iniciador abre o painel pela sessão normal do navegador, com autorização
de uso único válida por até 60 segundos. O painel continua em loopback.
O assistente preserva o catálogo e a credencial do banco recuperado.
A suíte Linux executou 44 casos, com 40 aprovações e quatro casos
exclusivos de Windows ignorados. A CI verifica o primeiro início sem
digitação de senha e recusa a repetição do acesso.

## Conferência dos pedidos e limites de escolha

A recuperação agora coloca comandas pendentes e em envio na conferência
manual. O painel mostra todas as pendências antes das últimas 100
comandas já enviadas. Produtos com preço-base e opções só entram no
pedido depois de configurar os limites por grupo no painel.

A suíte Linux executou 47 casos, com 43 aprovações e quatro casos exclusivos
de Windows ignorados. A regressão cobre recuperação após impressão,
visibilidade de uma pendência antiga e validação dos limites de escolha.
A conferência final em papel exige a térmica do salão.
