# Evidências de validação

## CI e pacote

| Execução | Revisão | Evidência |
| --- | --- | --- |
| [15 — push](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/actions/runs/47155770272) | `f9ade38` | Oito jobs aprovados. Artefato Windows `15750038904`. |
| [16 — PR nº 1](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/actions/runs/47155785922) | `f9ade38` | Oito jobs aprovados. Artefato Windows `15751344177`, baixado e inspecionado na auditoria. |

A matriz inclui Ubuntu e Windows com Python 3.11, 3.12 e 3.15. Os outros
jobs geram o pacote e testam seu primeiro início em Windows. A
[descrição do PR](https://github.com/fernandohsmarques04/Cardapio-web-digital-QR-code/pull/1)
vincula a revisão da auditoria à respectiva execução e ao pacote atualizado.

## Navegador

Chromium 156.0.8078.79, controlado por Playwright 1.65.3, executou os fluxos
com duas instâncias Flask/Waitress em loopback e um banco SQLite temporário
por formato de tela. As capturas versionadas foram incluídas em `7a151c7`
e usam produtos de demonstração. A auditoria repetiu o roteiro nos dois
formatos sobre `f9ade38`.

| Interface | Desktop 1440 × 960 | Celular simulado 390 × 844 |
| --- | --- | --- |
| Cardápio público | [Desktop](cardapio-desktop.webp) | [Celular](cardapio-mobile.webp) |
| Painel local | [Desktop](painel-desktop.webp) | [Celular](painel-mobile.webp) |

Em ambos os formatos passaram a busca sem acentos, a seleção de categoria, o
estado sem resultados e a limpeza dos filtros. O fluxo do painel incluiu
login, filtros combinados, download do QR em PNG, cadastro de categoria e
produto com foto, pausa e reativação, mudança de preço, remoção da foto,
ocultação da categoria e logout. As leituras do catálogo público confirmaram
as alterações. A verificação de largura passou nos dois formatos.

Para repetir, instale as dependências do projeto e execute no ambiente de testes:

```sh
python -m pip install playwright==1.65.3
python -m playwright install chromium
python scripts/validar_navegador.py --saida docs/evidencias
```

Se o Chromium já estiver instalado, use a opção `--chromium` com o caminho
do executável. A verificação em celular físico e na rede do restaurante
faz parte da homologação presencial.
