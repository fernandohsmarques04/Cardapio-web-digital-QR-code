# Auditoria técnica do cardápio digital

Revisão de 4 de dezembro de 2026. Escopo limitado ao PR nº 1, branch
`codex/validacao-cardapio-qr`, sobre a referência
`f9ade38a82630e04cb3dfe362fde1db518479f80`. A análise combinou leitura do
código, testes com dados descartáveis, inspeção do artefato e consulta à CI.
O parecer técnico é favorável à revisão humana. A instalação no restaurante
segue sujeita ao [checklist presencial](HOMOLOGACAO.md).

| Área | Controle e evidência |
| --- | --- |
| Autenticação e sessão | O painel exige senha com hash scrypt. O login limpa a sessão anterior. O cookie tem HttpOnly e SameSite Strict. A troca de senha gera nova chave de assinatura, efetiva após reiniciar. Suíte, fluxo de navegador e inspeção dos cabeçalhos em cliente de teste. |
| CSRF | Requisições POST ao painel passam por comparação de token de sessão, inclusive login e logout. O painel exige sessão para escrita. A suíte verificou ausência de token e a auditoria confirmou HTTP 400 com token inválido. |
| Isolamento | Waitress vincula o painel a `127.0.0.1:8081`. A aplicação administrativa restringe hosts e usa CSP e no-store. O servidor público não registra rotas do painel, do banco, do backup ou da configuração local. Seis URLs desses grupos retornaram HTTP 404 no cliente público de teste. Um host externo foi rejeitado pelo cliente administrativo. |
| Persistência SQLite | Catálogo público usa conexão somente leitura. A escrita administrativa usa transações, parâmetros SQL e chaves estrangeiras. Testes cobrem reinício, retomada de inicialização interrompida e preservação de bancos incompatíveis ou sem versão com dados. |
| Backup e restauração | A API de backup do SQLite copia o catálogo para arquivo temporário e publica a cópia após verificar esquema, referências e integridade. Os testes restauram uma cópia em outra pasta, conferem foto e preço e verificam acesso com a senha original. |
| Instalação Windows | A CI verificou a pasta extraída, a criação de atalho em pasta temporária, o log de início automático, o primeiro cadastro da senha e a resposta HTTP dos dois serviços. O ensaio usa um runner descartável. |
| Dependências | `pip check` passou. O pip-audit 2.10.1 consultou as dez distribuições de execução do ambiente Python 3.12.14 por versão instalada e não retornou avisos conhecidos. A consulta vale para esse conjunto resolvido e para os avisos disponíveis na data. |

## Achados e correções

- **Baixa — três arquivos de cache no ZIP.** A comparação do artefato da
  execução 16 com `git archive` revelou três arquivos `.pyc`. Os testes do
  pacote chamam Python em subprocesso, e o argumento `-B` só atendia ao
  processo principal. O workflow agora usa `PYTHONDONTWRITEBYTECODE` e
  compara o inventário de arquivos antes e depois da regressão.
- **Documentação — conteúdo do arquivo de URL.** A instrução mencionava a
  primeira linha, enquanto a aplicação valida todo o conteúdo. O README
  agora orienta manter apenas a URL no arquivo.

## ZIP e evidências

O ZIP da execução 16, artefato `15751344177`, passou na verificação CRC e
produziu o SHA-256
`1ad22a2a426f1c481c069d0e2c787720f68bad55d61864d61ba61c479718f8f1`,
igual ao registrado pelo GitHub. Os 37 arquivos previstos coincidiram byte
a byte com o commit de referência. Os três arquivos adicionais eram cache
Python. A inspeção dos nomes e do conteúdo textual não encontrou banco
local, backup, ambiente virtual, configuração real do QR, logs do operador
ou sinais de chaves privadas e tokens do GitHub. Os valores de teste são
fictícios. As oito imagens WebP não continham blocos EXIF/XMP reconhecidos
pelo Pillow.

As execuções 15 e 16 tiveram oito jobs aprovados cada. Na repetição local
em Linux, foram 26 testes aprovados e três exclusivos do Windows pulados.
O E2E passou em Chromium 156 nos dois tamanhos de tela com dados fictícios.
Consulte o [índice de evidências](evidencias/README.md) para execuções,
capturas e reprodução. O PR registra o resultado e o pacote do commit de
auditoria.

## Riscos residuais

- O isolamento administrativo depende do PC e da configuração de rede.
  Mantenha o painel em loopback e, se houver túnel, configure só a porta
  pública como origem. A revisão não incluiu a rede ou o firewall do restaurante.
- O banco e as cópias armazenam o hash da senha e a chave de assinatura.
  Restrinja o acesso à pasta de instalação e aos backups pelo Windows.
- A interface é operada por uma única credencial local. O logout limpa o
  cookie do navegador. A revogação geral das sessões usa troca de senha e
  reinício do servidor.
- O acesso por QR depende da estabilidade do host, da URL e da rede escolhida.
  O teste em Chromium simulado não substitui o escaneamento da prova impressa
  no local.

Nesta revisão não foi identificada falha crítica em aberto dentro do escopo
testado. A revisão humana do PR e a validação presencial continuam registradas
no [checklist](HOMOLOGACAO.md).

## Auditoria da importação Delivery In Box

A cópia contém 198 produtos de cinco seções e referências para 107 fotos
WebP distintas. Cada registro recebeu o identificador público do Delivery.
A comparação com a cópia anterior confirmou que preços, opções, textos e
referências de fotos foram preservados.

A revisão reproduziu dois defeitos em SQLite temporário. Um preço em texto
e um arquivo inválido podiam ser gravados como preço e foto. Um produto
editado era recriado porque a busca de duplicidades usava nome e categoria.

O importador agora valida os tipos e limites usados no painel, confere o
formato e a dimensão das fotos antes da escrita e associa cada identificador
do Delivery ao produto local em transação SQLite. Importações futuras
preservam preços, disponibilidade, fotos e nomes alterados no painel. A
primeira execução associa cadastros anteriores com o mesmo nome e categoria.
Se um item de uma versão anterior já foi renomeado ou movido antes de
receber essa associação, a identificação ainda depende de conferência manual.

Foi repetida a importação da cópia inteira em banco descartável. Foram
inseridos 198 novos itens na primeira execução e zero na segunda. Os casos
automatizados também verificam recusa de preço em texto e imagem inválida,
preservação de produto existente e repetição após renomear item e categoria.

Na auditoria das opções, a comparação entre o JSON e o banco identificou
230 opções que o importador mantinha apenas no arquivo, afetando 38 produtos.
A correção recupera esses dados pelo vínculo do Delivery. As opções ficam
pendentes no painel, inclusive para produtos que já estavam disponíveis.
A suíte compara cada grupo, nome, preço e posição do SQLite com a origem
depois da reimportação e da cópia de segurança.
