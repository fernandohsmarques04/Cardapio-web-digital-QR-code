# Estado da entrega em 07/12/2026

Candidato em revisão na branch codex/instalacao-igor. A base operacional é o repositório fernandohsmarques04/Cardapio-web-digital-QR-code. Ainda não há homologação no restaurante nem autorização de release ou merge.

## Arquitetura e dados

O monólito modular reaproveita os servidores Waitress, Flask/Jinja, o catálogo SQLite, Pillow, QRCode e o agente de impressão do Windows. A alternativa FastAPI/React/PostgreSQL local continha apenas a fundação. Manter a aplicação de salão evita um segundo banco, uma conversão de fotos e credenciais e novas dependências de operação. Nenhum código privado do outro projeto foi publicado.

- db.py, service.py e staff.py mantêm o formato de catálogo 1 e a migração transacional de salão 1. Novas instalações recebem dez mesas. As já existentes mantêm identificadores, tokens e estados.
- orders.py valida o vínculo ao atendimento aberto, os preços em centavos, as opções, a disponibilidade dos produtos e a chave de reenvio. A conexão de consulta é somente leitura. Escritas de pedido usam BEGIN IMMEDIATE.
- order_admin.py, operations.py e admin.py organizam atendimento, equipe, catálogo, relatórios e caixa. Os registros financeiros usam contas encerradas e preços históricos. printing.py e print_history.py acompanham as transições da fila.
- A proteção pré-migração fica em backups/antes-da-integracao. As cópias diárias e manuais ficam na máquina do operador. Contagens e evidências privadas de instalação são mantidas fora do repositório.
- O retorno ao esquema anterior requer uma cópia compatível. Não descarte vendas ou históricos recentes. Use o roteiro do README.

## Evidências locais

- Suíte de referência com 42 testes. Suíte ampliada com 57 testes aprovados no Windows com Python 3.15.0. Inclui simultaneidade, idempotência, preços, permissões, cancelamento, impressão simulada, recuperação e pagamentos combinados.
- Banco de teste migrado duas vezes e restaurado com conferência das tabelas de origem e das referências. Dez QR decodificados com domínio fictício.
- Edge Chromium 158 via Playwright. Fluxo do QR até a liberação da mesa e consulta do relatório. Cinco telas em oito larguras, de 320 a 1920 px. Verificação de teclado no cardápio. Axe-core 4.10.3 sem violações detectadas nas cinco verificações automatizadas. Não equivale a certificação integral de acessibilidade.
- Instalação limpa, atualização de dependências, retomada de instalação interrompida e início manual e automático sem acesso externo. Testes de rede pelo IP da própria máquina. A porta pública não atende rotas do painel e o painel recusou conexão pela interface LAN.
- pip check sem inconsistências e pip-audit sem vulnerabilidades conhecidas nas 11 dependências instaladas na data de execução.

## Continuidade

Use a lista em docs/HOMOLOGACAO.md. Antes da publicação, revise o PR e confira o resultado dos jobs remotos. Não trate ensaios locais como homologação de impressão, rede, DNS, TLS ou telefone físico. A equipe de desenvolvimento usou GPT-6.2 Astra high para atendimento, GPT-6.2 Sol high para cliente e GPT-6.2 Astra xhigh para segurança. O coordenador concluiu a integração e os testes após interrupção dos especialistas.

## Aplicação local e revisão

- A pasta operacional recebeu 60 arquivos alterados. A migração em uma cópia restaurada preservou os registros originais. A migração local confirmou 206 produtos, 24 categorias, 163 produtos públicos, dez mesas e zero pedidos preexistentes.
- A cópia verificada antes de migrar está em backups/antes-da-integracao. A relação de arquivos substituídos e a cópia do código anterior estão em work/rollback-integracao no espaço deste chat.
- A suíte executada na pasta operacional após a atualização aprovou 57 testes com Python 3.15.0. A pasta de entrega foi montada com 94 arquivos versionados, sem dados de produção.
- O PR nº 2 está em rascunho. O GitHub Actions aprovou a execução nº 33 da branch. O merge, a release e a homologação no restaurante seguem pendentes.
Atalho Abrir-Cardapio-Cliente.cmd e acesso por mesa no painel adicionados. Testar-Pedidos.cmd passou a usar 8180/8181. Em Windows, o teste isolado abriu o carrinho e recusou uma segunda instância nas mesmas portas. Quatro testes do salão aprovados. CI do PR nº 2 aprovado antes deste ajuste.

Entrada por QR sem digitação de código na rede local. Cinco testes de salão e jornada Playwright com impressão simulada aprovados. A equipe abre a mesa no painel.
QR com vínculo automático. Jornada no Edge aprovada com mesa inicialmente fechada, abertura posterior, envio, impressão simulada e fechamento. Cinco telas em oito larguras.
Entrega Windows. Acesso local abre Atendimento. Demonstração identificada no painel. 58 testes aprovados e jornada Edge em oito larguras, com impressão simulada.
