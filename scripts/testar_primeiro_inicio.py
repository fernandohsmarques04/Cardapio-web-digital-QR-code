"""Teste de primeira execução do ZIP entregue, em um runner Windows descartável."""
from contextlib import closing
from pathlib import Path
from http.cookiejar import CookieJar
import re
import sqlite3
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, build_opener, urlopen

from winpty import PtyProcess


def verificar(pasta, *, demo=False):
    public, panel = (8180, 8181) if demo else (8080, 8081)
    if demo:
        launcher = "Testar-Pedidos.cmd"
        database = pasta / "data" / "teste-pedidos.sqlite3"
        assert not database.exists()
        wizard = subprocess.run(
            ["cmd.exe", "/d", "/c", "Configurar-Pedidos.cmd"], cwd=pasta,
            input=b"0\r\n0\r\n\r\n", capture_output=True, timeout=60,
        )
        assert wizard.returncode == 0, (wizard.stdout, wizard.stderr)
        assert b"Abra Testar-Pedidos.cmd" in wizard.stdout, wizard.stdout
        normal_db = pasta / "data" / "temakeria.sqlite3"
        original_data = normal_db.read_bytes()
    else:
        if (pasta / ".venv").exists() or (pasta / "data").exists():
            raise RuntimeError("O teste exige uma extração nova.")
        launcher = "Iniciar-Temakeria.cmd"
        database = pasta / "data" / "temakeria.sqlite3"
    processo = PtyProcess.spawn(f"cmd.exe /d /c {launcher}", cwd=str(pasta))

    def drenar_console():
        try:
            while processo.read():
                pass
        except EOFError:
            pass

    Thread(target=drenar_console, daemon=True).start()
    try:
        for rota, esperado in (
            (f"http://127.0.0.1:{public}/cardapio", "Surpresa do Cheff"),
            (f"http://127.0.0.1:{panel}/admin", "Abrir-Painel.cmd"),
        ):
            prazo = monotonic() + 150
            while True:
                try:
                    with urlopen(rota, timeout=2) as resposta:
                        assert esperado in resposta.read().decode("utf-8"), rota
                    break
                except URLError:
                    if monotonic() >= prazo or not processo.isalive():
                        raise
                    sleep(.2)
        assert database.is_file()
        verificar_acesso_local(pasta, database, panel)
        if demo:
            with closing(sqlite3.connect(database)) as db:
                token = db.execute("SELECT token FROM dining_tables WHERE number = 1").fetchone()[0]
            with urlopen(f"http://127.0.0.1:{public}/mesa/{token}", timeout=2) as response:
                assert "Temaki de demonstração" in response.read().decode("utf-8")
            assert normal_db.read_bytes() == original_data
            print("Assistente de configuração e Mesa 1 no catálogo isolado verificados.")
        else:
            print("Primeira instalação, banco, cardápio e acesso sem digitação de senha verificados.")
    finally:
        if processo.isalive():
            subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"], check=False)


def verificar_acesso_local(pasta, database, panel):
    ticket_url = subprocess.check_output(
        [str(pasta / ".venv/Scripts/python.exe"), "-c",
         "from pathlib import Path; from sys import argv; from temakeria.local_access import panel_access_url; "
         "print(panel_access_url(Path(argv[1]), int(argv[2])))", str(database), str(panel)],
        cwd=pasta, text=True, timeout=15,
    ).strip()
    parsed = urlsplit(ticket_url)
    endpoint = parsed._replace(fragment="").geturl()
    browser = build_opener(HTTPCookieProcessor(CookieJar()))
    with browser.open(endpoint, timeout=3) as response:
        html = response.read().decode("utf-8")
    csrf = re.search(r'name="csrf" value="([A-Za-z0-9_-]+)"', html).group(1)
    data = urlencode({"csrf": csrf, "ticket": parsed.fragment}).encode()
    with browser.open(endpoint, data=data, timeout=3) as response:
        assert urlsplit(response.url).path == "/admin/pedidos"
        assert "Atendimento" in response.read().decode("utf-8")
    second_browser = build_opener(HTTPCookieProcessor(CookieJar()))
    with second_browser.open(endpoint, timeout=3) as response:
        csrf = re.search(r'name="csrf" value="([A-Za-z0-9_-]+)"', response.read().decode("utf-8")).group(1)
    try:
        second_browser.open(endpoint, data=urlencode({"csrf": csrf, "ticket": parsed.fragment}).encode(), timeout=3)
    except HTTPError as error:
        assert error.code == 401
    else:
        raise AssertionError("O acesso foi aceito mais de uma vez.")


if __name__ == "__main__":
    verificar(Path(sys.argv[1]).resolve(), demo="--pedidos" in sys.argv[2:])
