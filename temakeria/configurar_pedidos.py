"""Configuração local da rede e da impressora para pedidos pelo QR."""

import json
import secrets
import subprocess
from contextlib import closing
from ipaddress import IPv4Address
from pathlib import Path
from tempfile import TemporaryDirectory

from .db import connect

WINDOWS_DEVICES = """
$ErrorActionPreference = 'Stop'
$WarningPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$addresses = @(Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' } |
    Sort-Object -Property @{Expression = { [bool]$_.IPv4DefaultGateway }; Descending = $true } |
    ForEach-Object { foreach ($address in $_.IPv4Address) { $address.IPAddress } })
try {
    Add-Type -AssemblyName System.Drawing
    $printers = @([System.Drawing.Printing.PrinterSettings]::InstalledPrinters | Sort-Object -Unique)
} catch {
    $printers = @()
}
@{addresses = $addresses; printers = $printers} | ConvertTo-Json -Compress
"""


def detect_windows_devices():
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_DEVICES],
        check=True, capture_output=True, encoding="utf-8", timeout=20,
    )
    devices = json.loads(result.stdout)
    addresses = []
    for value in devices["addresses"]:
        address = IPv4Address(value)
        if not (address.is_loopback or address.is_link_local or address.is_unspecified):
            addresses.append(str(address))
    return list(dict.fromkeys(addresses)), devices["printers"]


def choose(label, choices, current, *, initial_choice=None):
    print(label)
    if current:
        print(f"Configuração atual: {current}")
    if not choices:
        print("Nenhuma opção encontrada. A configuração atual será mantida.")
        return None
    for index, choice in enumerate(choices, 1):
        print(f"  {index}. {choice}")
    default = initial_choice if not current and initial_choice else 0
    while True:
        answer = input(f"Digite o número da opção ou 0 para manter como está [{default}]: ").strip()
        if not answer:
            answer = str(default)
        if answer.isdecimal() and len(answer) <= 5 and 0 <= int(answer) <= len(choices):
            index = int(answer)
            return choices[index - 1] if index else None
        print("Escolha um número da lista.")


def configure(root, addresses, printers):
    url_file = root / "endereco-cardapio.txt"
    printer_file = root / "impressora-comandas.txt"
    urls = [f"http://{address}:8080/cardapio" for address in addresses]
    old_url = url_file.read_text(encoding="utf-8-sig").strip() if url_file.exists() else ""
    old_printer = printer_file.read_text(encoding="utf-8-sig").strip() if printer_file.exists() else ""
    url = choose("Endereço do cardápio para o QR", urls, old_url,
                 initial_choice=1 if len(urls) == 1 else None)
    printer = choose("Impressora de comandas instalada no Windows", printers, old_printer)

    for path, value in ((url_file, url), (printer_file, printer)):
        if value:
            with TemporaryDirectory(dir=root, prefix=".configurar-") as directory:
                temporary = Path(directory) / path.name
                temporary.write_text(value + "\n", encoding="utf-8")
                temporary.replace(path)
    if not (printer or old_printer):
        print("O painel vai receber pedidos e aguardar a configuração da impressora.")
    if not (url or old_url):
        print("Conecte o PC à rede local e selecione um endereço para gerar os códigos QR.")
    print("Configuração concluída. Abra Testar-Pedidos.cmd para testar a Mesa 1.")


def prepare_demo(database):
    """Inclui uma mesa e um produto no banco exclusivo de demonstração."""
    with closing(connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        table = db.execute("SELECT token FROM dining_tables WHERE number = 1").fetchone()
        if table:
            return
        category = db.execute("INSERT INTO categories (name, visible) VALUES ('Demonstração', 1)").lastrowid
        product = db.execute(
            """INSERT INTO products (category_id, name, price_cents, available)
               VALUES (?, 'Temaki de demonstração', 1250, 1)""", (category,)
        ).lastrowid
        db.execute("INSERT INTO order_products VALUES (?)", (product,))
        db.execute("INSERT INTO dining_tables (number, token) VALUES (1, ?)", (secrets.token_urlsafe(24),))
