"""Teste de primeira execução do ZIP entregue, em um runner Windows descartável."""
from pathlib import Path
from queue import Empty, Queue
from secrets import token_urlsafe
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from winpty import PtyProcess


def verificar(pasta):
    if (pasta / ".venv").exists() or (pasta / "data").exists():
        raise RuntimeError("O teste exige uma extração nova.")
    processo = PtyProcess.spawn("cmd.exe /d /c Iniciar-Temakeria.cmd", cwd=str(pasta))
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
        assert (pasta / "data" / "temakeria.sqlite3").is_file()
        print("Primeira instalação, senha, banco, cardápio e painel verificados.")
    finally:
        if processo.isalive():
            subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"], check=False)


if __name__ == "__main__":
    verificar(Path(sys.argv[1]).resolve())
