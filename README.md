# Cardápio Digital — Temakeria do Igor

Aplicação web independente para consulta de cardápio por QR Code e administração local de produtos, categorias, preços, fotos e disponibilidade. Desenvolvida com Python, Flask, SQLite e Waitress.

## Estado do projeto

O catálogo público atende em `/cardapio` na porta 8080. O painel autenticado
atende no próprio computador, em `127.0.0.1:8081/admin`. Os dois serviços
usam o SQLite local. Acompanhe as verificações já executadas em [STATUS.md](STATUS.md)
e os critérios de homologação em [ROADMAP.md](ROADMAP.md).

## Funcionalidades

- Busca de pratos e navegação por categoria no celular e no computador.
- Cadastro e edição de produtos e categorias, com fotos, preços e visibilidade.
- Busca, filtros e alteração de disponibilidade diretamente na lista do painel.
- QR Code para endereço configurado, login administrativo, backup SQLite e inicialização automática no Windows.

### Instalação no Windows

No GitHub Actions, abra a execução aprovada da versão desejada e baixe o
artefato **Temakeria-Windows** na seção **Artifacts**.

1. Instale o Python 3.11 ou mais recente com o comando `py` habilitado.
2. No Explorador do Windows, clique com o botão direito no ZIP e escolha **Extrair Tudo**. Abra a pasta extraída e confira se `Iniciar-Temakeria.cmd` e `requirements.txt` aparecem lado a lado. Escolha uma pasta permanente, com permissão de escrita para a conta que operará o painel. Se estiver mudando de computador, encerre o servidor antigo
   e copie a pasta `data/` para a pasta extraída antes de iniciar.
3. Dê dois cliques em `Iniciar-Temakeria.cmd`. Na primeira execução, o
   iniciador precisa de acesso à internet para instalar as dependências. Ele
   abre o painel local sem pedir que você digite uma senha. Use a conta do
   Windows responsável pelo cardápio.
4. O painel abre no navegador. Mantenha a janela do iniciador aberta enquanto
   o cardápio estiver em uso.

Para instalar manualmente, rode os comandos abaixo no PowerShell, na pasta
do projeto:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m temakeria init-admin
.\.venv\Scripts\python.exe -m temakeria serve
```

No Linux ou macOS, use `python3 -m venv .venv` e substitua
`.\.venv\Scripts\python.exe` por `.venv/bin/python` nos demais comandos.

- No Windows, use `Abrir-Painel.cmd` na mesma pasta com o servidor em execução.
  O atalho abre o painel local com uma autorização de uso único.
- Cardápio no PC em <http://127.0.0.1:8080/cardapio>.
- Na instalação manual, para trocar a senha, pare o servidor com Ctrl+C, rode `init-admin` e
  inicie o servidor novamente. Isso encerra as sessões anteriores.

A primeira inicialização importa o catálogo de exemplo e suas fotos. A **Surpresa do Cheff** vem com o valor inicial de **R$ 150,00** (valor inicial a confirmar com o cliente). Os demais pratos entram como
indisponíveis e sem preço. Confira o catálogo no painel antes de imprimir o QR.

### Copiar o catálogo do Delivery In Box

O pacote traz uma cópia do catálogo de 4 de dezembro de 2026 com 198 produtos
ativos na origem e 107 fotos distintas, baixadas das miniaturas públicas.
O arquivo `catalogo_delivery/catalogo.json` guarda as descrições e os preços
das opções quando informados pelo delivery.

1. Configure o painel e feche a janela do sistema.
2. Dê dois cliques em `Importar-Delivery.cmd` e confirme. O programa cria um
   backup e acrescenta os produtos como indisponíveis. Se já existir um
   produto com o mesmo nome na mesma categoria, o cadastro local é preservado.
   O identificador do Delivery evita duplicação nas próximas importações,
   mesmo se você renomear o item no painel.
3. Abra `Iniciar-Temakeria.cmd`. Confira nomes, fotos, descrições e preços
   do restaurante antes de disponibilizar cada item no painel. Em **Editar**,
   compare as opções e os preços importados com os do salão. Marque
   **Aprovar estas opções e preços para exibição no cardápio** e salve.
   As opções aprovadas aparecem somente enquanto o produto estiver disponível
   em uma categoria visível. Desmarque a aprovação para retirar as opções.

O painel usa uma foto por produto. A importação usa a primeira foto da lista.
A cópia traz 230 opções em 38 produtos. A reimportação recupera as opções
pelos vínculos existentes sem alterar os produtos ou desfazer aprovações.
Quando o preço total depende da opção, o painel usa o menor preço como
**A partir de** ao aprovar com o preço do produto em branco. Para produtos
com preço-base na origem, os valores das opções aparecem com um sinal de
adição. Opções sem valor informado aparecem só pelo nome.
Se os preços importados divergirem dos praticados no salão, deixe a
aprovação desmarcada. Confirme os horários antes de disponibilizar itens do Almoço.

Se um item importado por um pacote antigo já foi renomeado ou movido,
confira o catálogo antes de rodar a nova importação. Essa versão antiga não
gravava o identificador de origem. A primeira execução com o pacote atual
só consegue reconhecer esses cadastros antigos pelo nome e pela categoria.

### Iniciar ao entrar no Windows

Depois do primeiro início, abra `Ativar-Inicio-Automatico.cmd` na pasta
definitiva do projeto. Na próxima vez que o Igor entrar na mesma conta do
Windows, o sistema será iniciado em uma janela minimizada. Para abrir o
painel, execute `Abrir-Painel.cmd`. Mensagens da inicialização ficam
em `data/inicio-automatico.log`.

Para desligar a inicialização automática, pressione Win+R, digite
`shell:startup` e exclua o atalho **Temakeria**. Se mover a pasta do projeto,
abra novamente `Ativar-Inicio-Automatico.cmd` no novo local para atualizar o
atalho. Mantenha o PC ligado durante o atendimento.

### Fazer backup e restaurar

Abra `Fazer-Backup.cmd` para criar uma cópia datada do SQLite na pasta
`backups/`. O cardápio pode continuar em uso durante a cópia. O arquivo
inclui categorias, produtos, fotos enviadas, preços, disponibilidade e a
credencial do painel. Guarde uma cópia em outro disco ou numa pasta privada.

Para restaurar, pare o sistema, extraia o mesmo pacote em uma pasta nova
e use **Recuperar-Catalogo.cmd** com o backup escolhido. Abra
**Iniciar-Temakeria.cmd** na pasta recuperada e confira os dados no painel.

Ao trocar de computador, você pode restaurar por esse procedimento ou copiar
a pasta `data/` inteira com o servidor parado. O endereço do QR está no
arquivo separado `endereco-cardapio.txt`. Se for um IP da rede local, use o
IP do PC novo.

### Acesso pelo Wi-Fi

1. Com o PC ligado à rede do restaurante, rode `ipconfig` e identifique o
   endereço IPv4 do adaptador conectado. Reserve esse endereço no roteador
   se for imprimir um QR para uso na rede local.
2. Libere a porta TCP **8080** no Firewall do Windows para o perfil privado e a
   rede local. Se a rede de visitantes isolar os dispositivos do PC, use o
   endereço público descrito abaixo.
3. Na pasta do projeto, crie um arquivo de texto chamado
   `endereco-cardapio.txt` contendo apenas a URL do cardápio.
   Exemplo para `192.168.1.50`: `http://192.168.1.50:8080/cardapio`.
   Salve e abra novamente `Iniciar-Temakeria.cmd`.

4. No painel, baixe o QR Code. Escaneie com um celular conectado ao Wi-Fi.

### Um QR para Wi-Fi e dados móveis

Use um endereço público HTTPS estável ligado ao PC por um túnel. Com um
Cloudflare Tunnel nomeado, por exemplo, instale o `cloudflared` no PC,
crie o túnel no painel da Cloudflare e associe um hostname de um domínio
gerenciado nessa conta. Configure o serviço de origem como
`http://127.0.0.1:8080`. Essa porta serve somente o cardápio e suas fotos. O painel atende exclusivamente em `127.0.0.1:8081`.

Com o túnel ativo, salve o endereço HTTPS real em `endereco-cardapio.txt`
e abra novamente `Iniciar-Temakeria.cmd`. O argumento `serve --menu-url`
também permite especificar o endereço em uma inicialização pelo terminal.

O painel gera o PNG com a URL completa do cardápio. Para imprimir um único
QR, teste esse endereço em um celular no Wi-Fi e depois com o Wi-Fi desligado.
O banco permanece no PC. Não publique a porta administrativa nem arquivos de dados, backups ou credenciais.


### Diagnóstico de instalação e acesso

| Sintoma | Como verificar |
| --- | --- |
| O serviço parou após o login no Windows | Leia as últimas linhas de `data/inicio-automatico.log` com `Get-Content .\data\inicio-automatico.log -Tail 30`. O iniciador registra a hora da tentativa e, em caso de encerramento normal ou erro, o código de saída. |
| O log informa porta em uso | Rode `Get-NetTCPConnection -State Listen -LocalPort 8080,8081` e verifique o processo pelo `OwningProcess`. Se a própria Temakeria já estiver aberta, use a instância existente. |
| O cardápio abre no PC, mas o celular não conecta | Abra a URL do QR diretamente no navegador do celular. Confira o IPv4 atual do PC, o perfil privado do firewall e se o Wi-Fi de visitantes permite alcançar o PC. |
| O QR abre no Wi-Fi e falha nos dados móveis | Confira se o QR usa o domínio HTTPS definitivo e se o túnel está conectado ao serviço público na porta 8080. |
| O painel não oferece um QR para download | Confira o conteúdo de `endereco-cardapio.txt`, encerre e reinicie a aplicação e faça login novamente. |

Para ensaiar a criação do atalho em uma pasta comum, execute, no PowerShell
da instalação, `.\Ativar-Inicio-Automatico.cmd --destino ".\teste-atalho"`.
Confira nas propriedades do atalho o caminho de `Iniciar-Temakeria.cmd`, o
argumento `--automatico` e a pasta da instalação. Para ativar no login, abra o
mesmo iniciador de configuração sem argumentos.

### Atualizar ou voltar à versão anterior

1. Gere um backup e confira se o arquivo datado apareceu em `backups/`.
2. Encerre o servidor e extraia a nova versão em outra pasta. Copie `data/`
   e, se existir, `endereco-cardapio.txt` para a nova pasta.
3. Execute `Iniciar-Temakeria.cmd`. Confira o login, um preço, uma fotografia e
   a URL do QR. Ative o início automático na nova pasta.
4. Para reverter logo após o teste, encerre a nova instância e inicie a
   anterior. Se o restaurante já cadastrou dados na nova versão, preserve esse
   banco e seu backup antes de voltar ao catálogo anterior.

## Testes de regressão

Após instalar as dependências, execute `python -m unittest discover -s tests -v`. A suíte usa um banco temporário, sem alterar o catálogo real.

## Validação local

Os testes cobrem o catálogo público, o painel, fotos, preços, disponibilidade,
autenticação, CSRF, QR e restauração do catálogo. No Windows a suíte também
exercita o iniciador automático, o log, a criação de atalho em pasta temporária
e o comando de backup. Consulte os resultados por plataforma em [STATUS.md](STATUS.md).

Com os dois servidores Waitress em execução, foram verificados por HTTP o
login, o download do QR, o cadastro e a edição de categoria e produto, a
publicação com preço e foto, a remoção da foto e a ocultação do produto ao
desativar sua categoria. Uma cópia do backup foi restaurada em outro arquivo
SQLite e passou no teste de integridade.

## Homologação no restaurante

Use o [checklist presencial](docs/HOMOLOGACAO.md) para registrar a versão
instalada e validar catálogo, backup, rede e leitura do QR antes da impressão.
Os resultados técnicos estão no [relatório de auditoria](docs/AUDITORIA.md).

## Origem do código

Importação seletiva do código existente no commit `17f08fbad587a66f2f0d976211df1238993ee737`. O histórico anterior permanece no repositório de origem. O projeto atual tem seu próprio histórico.

## Receber pedidos das mesas e imprimir comandas

Para testar no seu PC, extraia o ZIP em uma pasta nova. Encerre qualquer
instância anterior e abra **Configurar-Pedidos.cmd**. O assistente lista os
endereços IPv4 e as impressoras instaladas no Windows. Escolha o endereço
da rede usada pelo celular e a fila com o nome da sua térmica. Use a opção
`0` para testar sem selecionar uma impressora nova. A conexão pode ser
USB ou de rede, desde que a fila apareça no Windows com o driver instalado.

Abra **Testar-Pedidos.cmd**. O iniciador abre o painel automaticamente.
A **Mesa 1** e o **Temaki de demonstração** já estarão ativos. Abra
**Pedidos de mesa → Configurar mesas e QR**, escaneie o QR com o celular
no mesmo Wi-Fi e envie um pedido. O teste usa `data/teste-pedidos.sqlite3`.
O botão de envio usa a impressora escolhida no assistente, quando houver.
A versão de uso do salão é aberta por **Iniciar-Temakeria.cmd**.

Depois de conferir o catálogo, use **Pedidos de mesa → Liberar produtos
aptos** para ativar em lote. A liberação torna os itens elegíveis disponíveis
no cardápio e para pedidos pelo QR. Produtos de categorias ocultas, sem
preço definido, com opções pendentes ou com adicionais sem valor informado
exigem revisão individual. Use **Produtos → Editar** para ajustar a
disponibilidade depois da liberação.

1. No painel, confira as opções e marque **Disponível no cardápio** e **Aceitar
   pedidos da mesa para este produto** nos itens que podem ser vendidos. Para
   itens com preço-base, aprove as opções sem preço informado apenas se elas
   estiverem incluídas. O pedido aceita uma variante para itens com preço por
   tamanho ou quantidade. Para itens com preço-base e opções, defina o
   mínimo e o máximo por grupo em **Limites de escolha para pedidos da mesa**.
   Use 1 e 1 quando o responsável confirmar que a escolha é obrigatória e única.
   Itens com grupos sem regras continuam no catálogo conforme a disponibilidade,
   mas só entram no pedido pelo QR depois de configurar os limites.
2. Configure em `endereco-cardapio.txt` o endereço acessível pelo celular na
   rede do restaurante e reinicie o sistema. Em **Pedidos de mesa → Configurar
   mesas e QR**, cadastre as mesas e imprima o código correspondente a cada uma.
   Pause a mesa no painel se precisar desativar o recebimento pelo QR.
3. No Windows, instale a térmica, teste a impressão pelo driver e configure a
   largura do papel nas propriedades da fila. Crie `impressora-comandas.txt`
   na pasta da instalação com o nome exato da impressora que aparece em
   **Impressoras e scanners**. Salve apenas o nome, em UTF-8. A primeira
   configuração pode imprimir as comandas ainda pendentes.
4. Faça um pedido fictício pelo QR. Confira mesa, itens, opções, quantidades,
   observação e total em **Pedidos de mesa** e no papel.

O pedido é salvo antes do envio ao Windows. O estado **Enviado à fila do
Windows** confirma a entrega ao spooler. Se a impressão ficar com estado de
conferência, verifique o papel e a fila do Windows antes de clicar em
**Reimprimir**, para evitar duas vias. Sem impressora configurada, os pedidos
continuam disponíveis no painel e aguardam impressão.

O painel mantém todas as comandas aguardando impressão ou conferência à vista,
além das 100 mais recentes já enviadas. Os pedidos, vínculos das mesas e
estados de impressão fazem parte do backup.
Se a configuração for movida para outro PC, confira o endereço do QR e o
nome da impressora na nova máquina. Use os QR de pedido no Wi-Fi do salão.

### Recuperar o catálogo de uma pasta anterior

Se a instalação nova só mostrar os pratos de exemplo, feche os servidores
e extraia o ZIP em outra pasta. Antes de abrir o cardápio nessa pasta,
execute **Recuperar-Catalogo.cmd**. Selecione o arquivo
`data/temakeria.sqlite3` da pasta anterior ou uma cópia em `backups/`.
O assistente informa quantos produtos estão no arquivo. Confirme se for o
catálogo esperado, depois abra **Iniciar-Temakeria.cmd** na pasta nova.

A recuperação usa uma cópia verificada do SQLite. Ela mantém a senha,
preços, fotos, aprovações e os pedidos que constarem no arquivo escolhido.
Ao recuperar com **Recuperar-Catalogo.cmd**, as comandas pendentes ou em
envio passam para conferência. Confira se já saíram na instalação anterior
antes de usar **Reimprimir**. Quando o arquivo vem de `data/` ou `backups/`,
o assistente também tenta levar o endereço do QR e o nome da impressora. Se o arquivo escolhido
contiver só o catálogo de exemplo, cancele e procure a pasta anterior.
