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

## Em andamento

A branch `codex/validacao-cardapio-qr` concentra o desenvolvimento e a
validação. As prioridades após o diagnóstico são reforçar o backend e os
testes, concluir a busca e os filtros nas duas interfaces e validar a
entrega Windows. A homologação final depende do PC e da rede do restaurante,
da URL definitiva e da confirmação do catálogo e dos preços.
