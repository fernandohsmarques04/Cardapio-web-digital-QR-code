# Sistema integrado da Temakeria do Igor

- Consulte STATUS.md antes de retomar. A aplicação usa Flask, Jinja e SQLite. O fluxo é mesa, atendimento, pedido, impressão e caixa. Mantenha a cozinha exclusivamente em papel.
- Para trabalho paralelo, use até três especialistas nos arquivos de .codex/agents. Atribua um responsável por arquivo. O coordenador revisa diffs, integra e testa. Não mude configurações globais.
- Use migrações transacionais, preços em centavos e reenvio idempotente. Não altere preços ou marque adicionais sem preço como gratuitos sem decisão do responsável.
- Valide a jornada com scripts/validar_salao.py nas larguras de 320, 360, 390, 430, 768, 1024, 1440 e 1920 px. Nunca direcione ensaios para uma impressora instalada.

- Trabalhe neste repositório e preserve os dados de instalações existentes. Use uma branch de desenvolvimento e envie as mudanças para revisão humana antes do merge.
- Mantenha o catálogo público separado do painel. O painel deve escutar somente em loopback. Preserve autenticação, controles de sessão, validação de formulários e proteção CSRF em todas as operações de escrita.
- Use dados fictícios e bancos SQLite temporários nos testes. Nunca versione senhas, sessões, endereços privados, bancos locais, backups, logs de clientes ou ambientes virtuais.
- Mantenha o cardápio legível e navegável no celular e no desktop. Valide alterações de interface em navegador real com os dados de demonstração.
- Execute `python -m unittest discover -s tests -v` após cada etapa. Para mudanças no instalador, verifique também o resultado em Windows. Registre quais verificações dependem de equipamento físico.
- Faça commits pequenos e descritivos. Atualize STATUS.md com os testes executados e impedimentos reais. Mantenha os critérios de aceitação em ROADMAP.md e as instruções do operador em README.md.
