# Checklist de homologação presencial

Registre data, operador, commit, URL da execução da CI, ID do artefato,
versão do Python, versão do Windows e resultado por item. Use dados de
demonstração nos ensaios ou autorização do responsável para usar o catálogo
real. Registre evidências sem senhas, cookies ou arquivos de backup.

| Verificação | Critério de aceite | Resultado |
| --- | --- | --- |
| Instalação | Extrair todo o ZIP em pasta gravável e abrir `Iniciar-Temakeria.cmd`. O cardápio responde e o iniciador abre o painel local sem pedir senha. Em uma atualização, confirmar que os dados do catálogo continuam funcionando. | Pendente |
| Início automático | Ativar na conta responsável, sair e entrar no Windows e abrir o cardápio. Conferir a tentativa correspondente no log local. | Pendente |
| Catálogo | O responsável confirma nomes, fotos, preços e disponibilidade, incluindo o valor inicial da Surpresa do Cheff. Uma edição de teste aparece após recarregar o cardápio. | Pendente |
| Catálogo do Delivery | Confirmar que os itens da cópia e suas fotos aparecem no painel após importar. Conferir os preços-base e as 230 opções dos 38 produtos no painel. Aprovar somente os preços válidos para o salão e conferir a exibição no cardápio pelo QR. Se a versão anterior já foi usada, conferir itens renomeados ou movidos. | Pendente |
| Backup e restauração | Gerar backup e restaurar em uma pasta de teste, com o servidor original parado se forem usadas as mesmas portas. Conferir login, um preço e uma foto. Reiniciar a instância definitiva ao terminar. | Pendente |
| Rede e painel | O Wi-Fi escolhido alcança o catálogo pela URL definitiva. O painel funciona no PC e a porta administrativa permanece inacessível a partir do celular. | Pendente |
| QR impresso | Escanear uma prova impressa e conferir o endereço e o cardápio em celular real. Repetir com Wi-Fi desligado se o acesso por dados móveis fizer parte da operação. | Pendente |

Um QR com IPv4 privado é destinado à rede local. Se o restaurante precisar
atender também via dados móveis, use a URL pública HTTPS definitiva e
direcione o túnel exclusivamente para a porta pública. Registre a modalidade
acordada antes de imprimir as etiquetas. As instruções estão no
[README](../README.md).
