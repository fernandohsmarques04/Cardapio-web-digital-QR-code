# Histórico de alterações

## Em revisão no PR nº 1
- Cópia de produtos, descrições, preços e fotos do Delivery In Box para revisão no painel, com backup antes da importação.
- Validação dos preços e fotos do catálogo de origem e proteção contra
  duplicação após edição local com o identificador do Delivery.

- Cardápio público responsivo com busca sem acentos e filtro por categoria.
- Painel local com busca, filtros e controle de disponibilidade na lista de produtos.
- SQLite em modo somente leitura no catálogo. A inicialização preserva bancos
  incompatíveis e retoma o esquema legado conhecido quando está vazio.
- Backup com verificação de esquema, referências e integridade. Testes de
  restauração incluem fotos, preços e credencial administrativa.
- Iniciadores Windows com orientação para extração do ZIP e com registro do
  início automático. Pillow 13.0.0 inclui binário Windows x64 para Python 3.15.
- CI em Ubuntu e Windows com Python 3.11, 3.12 e 3.15. O ZIP é testado em uma
  primeira instalação Windows e a montagem verifica que a regressão deixa
  intacta a lista de arquivos entregues.
- Relatório de auditoria, índice de evidências e checklist presencial.

[Histórico do PR nº 1](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/pull/1/commits)
