"""Teste de primeira execução do ZIP entregue, em um runner Windows descartável."""
from contextlib import closing
from pathlib import Path
from queue import Empty, Queue
from secrets import token_urlsafe
import sqlite3
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from winpty import PtyProcess


def verificar(pasta, *, demo=False):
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
    saida = Queue()

    def ler_console():
        try:
            while True:
                trecho = processo.read()
                if not trecho:
                    break
                saida.put(trecho)
        except EOFError:
            pass

    Thread(target=ler_console, daemon=True).start()
    senha = token_urlsafe(20)
    try:
        for prompt in ("Senha do painel", "Repita a senha"):
            texto = ""
            prazo = monotonic() + 150
            while prompt not in texto:
                try:
                    texto = (texto + saida.get(timeout=1))[-3000:]
                except Empty:
                    if not processo.isalive() or monotonic() >= prazo:
                        raise RuntimeError(f"O iniciador parou antes de '{prompt}'. Saída: {texto.replace(senha, '***')}")
            processo.write(senha + "\r")

        for rota, esperado in (
            ("http://127.0.0.1:8080/cardapio", "Surpresa do Cheff"),
            ("http://127.0.0.1:8081/admin", 'name="password"'),
        ):
            prazo = monotonic() + 30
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
        if demo:
            with closing(sqlite3.connect(database)) as db:
                token = db.execute("SELECT token FROM dining_tables WHERE number = 1").fetchone()[0]
            with urlopen(f"http://127.0.0.1:8080/mesa/{token}", timeout=2) as response:
                assert "Temaki de demonstração" in response.read().decode("utf-8")
            assert normal_db.read_bytes() == original_data
            print("Assistente de configuração e Mesa 1 no catálogo isolado verificados.")
        else:
            print("Primeira instalação, senha, banco, cardápio e painel verificados.")
    finally:
        if processo.isalive():
            subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"], check=False)


if __name__ == "__main__":
    verificar(Path(sys.argv[1]).resolve(), demo="--pedidos" in sys.argv[2:])
