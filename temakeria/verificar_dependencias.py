"""Verificação local executada antes de importar a aplicação no Windows."""
import sys
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def verificar():
    if sys.version_info < (3, 11) or sys.prefix == sys.base_prefix:
        raise RuntimeError("Use o ambiente virtual da Temakeria com Python 3.11 ou superior.")
    requisitos = Path(__file__).resolve().parents[1] / "requirements.txt"
    for linha in requisitos.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.partition("#")[0].strip()
        if not linha:
            continue
        pacote, exigida = linha.split("==")
        instalada = version(pacote)
        if instalada != exigida:
            raise RuntimeError(f"{pacote} {instalada} instalado. Versão exigida: {exigida}.")

    # Uma instalação interrompida pode deixar metadados sem os módulos.
    for modulo in ("flask", "qrcode", "waitress", "PIL.ImageOps"):
        import_module(modulo)
    from PIL import features
    if not features.check("webp"):
        raise RuntimeError("O Pillow instalado precisa de suporte a WebP.")


if __name__ == "__main__":
    try:
        verificar()
    except (ImportError, PackageNotFoundError, OSError, RuntimeError, ValueError) as erro:
        sys.exit(f"Falha ao verificar a instalação: {erro}")
