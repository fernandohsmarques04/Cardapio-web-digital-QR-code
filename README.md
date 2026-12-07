# Sistema integrado da Temakeria do Igor

Uma instalação Windows atende o salão, o catálogo público e o caixa. O painel fica em 127.0.0.1. A cozinha recebe somente comandas físicas. Não há integração bancária, pagamento online ou emissão fiscal.

## Instalação no Windows

1. Instale Python 3.15.0 de 64 bits com o comando `py`. Use uma pasta gravável no disco local. Copie a pasta de entrega inteira, sem trazer ambientes virtuais de outro PC.
2. Execute `Instalar-Temakeria.cmd` com internet para preparar o ambiente. Essa etapa não cria um catálogo. Se já existir um banco, preserve a pasta anterior e confirme qual catálogo usar.
3. Para transferir dados, gere uma cópia com `Fazer-Backup.cmd` no computador de origem. Transporte o arquivo SQLite por meio privado. **Antes de iniciar a pasta nova**, execute `Recuperar-Catalogo.cmd`, escolha o backup e confirme a contagem. A ferramenta recusa sobrescrever dados. O catálogo inicial de uma pasta vazia contém apenas exemplos.
4. Execute `Configurar-Pedidos.cmd` para selecionar IP e térmica. Inicie com `Iniciar-Temakeria.cmd`. Mantenha a janela aberta. Após preparar as dependências, a operação local dispensa internet. O iniciador também prepara o ambiente na primeira execução.
5. Para iniciar ao entrar no Windows, execute `Ativar-Inicio-Automatico.cmd` uma vez. Abra a aba Atendimento do painel normal com `Abrir-Painel.cmd`. O painel normal usa 8081 e a demonstração usa 8181. Para desativar, retire apenas o atalho Temakeria.lnk de `shell:startup`.

## Acesso e rotina do salão

- Até o primeiro cadastro de equipe, o iniciador abre o painel sem digitar senha. Ele usa uma autorização de uso único de 60 segundos. Qualquer pessoa com acesso à conta do Windows e à pasta pode abrir o painel. Bloqueie o computador ao se afastar.
- Antes de compartilhar o PC, cadastre o primeiro **gerente** em Equipe. Essa ação encerra o acesso automático e as sessões locais. A partir daí todos entram com login individual e senha de 12 a 128 caracteres. Cadastre outro gerente de confiança para recuperação. As sessões duram até oito horas. Use Sair ao trocar de operador.
- Gerente controla equipe, catálogo, QR, configurações, relatórios, cancelamentos e descontos. Caixa pode receber e consultar o histórico. Atendentes operam mesas, pedidos e reimpressões. Use a aba Atendimento e selecione Ativar som para habilitar avisos.
- Em Cardápio, edite produtos, fotos, preços e disponibilidade. Adicionais somam ao preço-base. Variações substituem o preço-base e exigem uma escolha. Confira os limites por grupo e as opções sem valor. Só autorize pedidos quando os itens incluídos no preço e os valores finais estiverem claros. Alterar opções pausa novos pedidos do produto até a revisão.
- Em Mesas e QR, baixe ou imprima os códigos individuais ou em conjunto. Abra a mesa no painel. No Wi-Fi do restaurante, o QR conecta os celulares automaticamente ao atendimento aberto. Quem possui o link na rede local pode consultar a conta e pedir enquanto a mesa estiver aberta. O cardápio geral em /cardapio serve para consulta.
- Avance os pedidos de Recebido até Entregue. O painel também aceita pedidos manuais. Em cancelamento, avise a cozinha se a comanda já saiu. Confira o papel antes de reenviar uma impressão incerta. O envio ao Windows não comprova saída física.
- Registre apenas valores efetivamente recebidos. Combine dinheiro, Pix presencial, débito e crédito. Informe o motivo dos descontos. O fechamento exige a soma exata e pedidos entregues ou cancelados. A mesa é liberada e o acesso ao atendimento expira. Vendas usa a data local do fechamento e o valor líquido por conta.
- `Testar-Pedidos.cmd` usa data/teste-pedidos.sqlite3 e impressão simulada. A demonstração usa as portas 8180 e 8181. Em Mesas e QR, clique em Abrir cardápio com carrinho. Para ver a Mesa 01 do catálogo normal, use Abrir-Cardapio-Cliente.cmd com o sistema iniciado. Para reabrir o painel de demonstração, use `Abrir-Painel.cmd --teste`. Nunca restaure a demonstração na produção.

## Rede

Reserve o IPv4 do PC no roteador. Libere somente TCP 8080 na rede privada do restaurante e confirme que os celulares alcançam o PC. Guarde em endereco-cardapio.txt a URL completa, por exemplo `http://IP-RESERVADO:8080/cardapio`. Você também pode usar Configurações. Reinicie e confira os códigos. Mudanças de endereço exigem revisar as impressões. As variáveis TEMAKERIA_PUBLIC_PORT e TEMAKERIA_ADMIN_PORT permitem trocar as portas antes de iniciar. TEMAKERIA_MENU_URL tem precedência sobre o arquivo.

Nunca encaminhe a porta administrativa 8081. Para dados móveis, só depois de autorização, use domínio HTTPS estável com TLS, proxy ou túnel que publique **apenas** o servidor público. Permita /cardapio, /mesa, /assets e /static e redirecione / para /cardapio. Não publique pastas do disco. Domínio, provedor e acesso à internet podem ter custos. Use DNS local e terminação TLS local para manter o mesmo endereço numa queda externa ou deixe um acesso alternativo por IP local. Apenas o endereço LAN funciona por padrão. Não há serviço externo contratado.

## Backup, atualização e retorno

- O banco de produção é data/temakeria.sqlite3. Proteja a pasta, fotos, backups, identificação das mesas e arquivos de configuração com permissões do Windows. Use disco local, fora de sincronização em nuvem.
- A aplicação verifica o backup diário em backups/diarios enquanto está ligada. O painel também cria backups/manuais e o atalho Fazer-Backup.cmd grava em backups. Monitore espaço em disco, pois não há exclusão automática. Mantenha cópia externa protegida e teste recuperação em pasta nova.
- Antes de atualizar, pare o atendimento e faça backup. Guarde a pasta completa anterior. Atualize o código sem substituir data, backups, impressora-comandas.txt e endereco-cardapio.txt. Execute o instalador e inicie manualmente antes de reativar o início automático. A primeira migração de salão guarda a cópia anterior em backups/antes-da-integracao.
- Se houver falha, interrompa a versão nova e preserve o banco atualizado. Restaure uma cópia compatível em outra pasta, sem sobrescrever o original. Confira os totais, mesas abertas e impressões antes de retomar. Não volte a um backup antigo se já houve vendas novas sem antes reconciliá-las. Nunca opere duas instalações simultâneas.
- A recuperação remove sessões do painel e tickets. Comandas pendentes e em envio ficam em conferência. Para falha de inicialização, confira data/inicio-automatico.log e data/operacao.log. Abra Iniciar-Temakeria.cmd manualmente com internet para reparar dependências. O início automático recusa versões divergentes. Não importe novamente o Delivery para restaurar o banco.

## Desenvolvimento

Execute `python -m unittest discover -s tests -v` no ambiente preparado. Para o teste completo, instale Playwright e zxing-cpp em ambiente de testes, instale o Chromium do Playwright e rode `python scripts/validar_salao.py --saida evidencias`. O argumento opcional `--axe` recebe um arquivo local axe.min.js. Consulte STATUS.md, ROADMAP.md e docs/HOMOLOGACAO.md.
