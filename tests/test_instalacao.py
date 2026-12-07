"""Verificações operacionais com catálogo e diretórios descartáveis."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import sysconfig
import tempfile
import unittest
import venv
from contextlib import closing
from pathlib import Path

from temakeria import create_app
from temakeria.db import connect, initialize

ROOT = Path(__file__).resolve().parents[1]


class RestauracaoTests(unittest.TestCase):
    def test_restauracao_em_outra_pasta_com_foto_e_painel(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = root / "instalacao original" / "temakeria.sqlite3"
            initialize(original)
            photo = (ROOT / "assets" / "logo.webp").read_bytes()
            with closing(connect(original)) as db, db:
                db.execute("INSERT INTO administrator VALUES (1, 'hash-de-teste', 'chave-de-teste')")
                product_id = db.execute("SELECT id FROM products WHERE available = 1").fetchone()[0]
                db.execute(
                    "UPDATE products SET name = 'Prato restaurado', photo = ?, asset = NULL WHERE id = ?",
                    (photo, product_id),
                )
            backups = root / "copias"
            subprocess.run(
                [sys.executable, "-m", "temakeria", "--database", str(original),
                 "backup", "--destino", str(backups)],
                cwd=ROOT, check=True, capture_output=True, timeout=30,
            )
            snapshot, = backups.glob("*.sqlite3")
            restore = root / "instalacao restaurada" / "data" / "temakeria.sqlite3"
            restore.parent.mkdir(parents=True)
            shutil.copyfile(snapshot, restore)
            initialize(restore)
            with closing(sqlite3.connect(restore)) as db:
                self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(
                    db.execute("SELECT password_hash, session_key FROM administrator").fetchone(),
                    ("hash-de-teste", "chave-de-teste"),
                )
            public = create_app(restore).test_client()
            self.assertIn("Prato restaurado", public.get("/cardapio").get_data(as_text=True))
            self.assertEqual(public.get(f"/cardapio/fotos/{product_id}").data, photo)


@unittest.skipUnless(os.name == "nt", "Os iniciadores usam cmd.exe e Windows PowerShell")
class IniciadoresWindowsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Temakeria de teste"
        self.root.mkdir()
        shutil.copytree(ROOT / "temakeria", self.root / "temakeria")
        shutil.copyfile(ROOT / "requirements.txt", self.root / "requirements.txt")
        for script in ROOT.glob("*.cmd"):
            shutil.copyfile(script, self.root / script.name)
        venv.EnvBuilder().create(self.root / ".venv")
        self.env = os.environ.copy()
        self.env["PYTHONPATH"] = sysconfig.get_path("purelib")
        self.db_path = self.root / "data" / "temakeria.sqlite3"

    def batch(self, *arguments):
        return subprocess.run(
            ["cmd.exe", "/d", "/c", *arguments], cwd=self.root,
            input=b"\r\n", capture_output=True, timeout=45, env=self.env,
        )

    def test_iniciador_aberto_sozinho_orienta_extrair_zip(self):
        with tempfile.TemporaryDirectory() as incompleta:
            pasta = Path(incompleta)
            shutil.copyfile(ROOT / "Iniciar-Temakeria.cmd", pasta / "Iniciar-Temakeria.cmd")
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", "Iniciar-Temakeria.cmd"], cwd=pasta,
                input=b"\r\n", capture_output=True, timeout=15,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Extrair Tudo", result.stdout)
            self.assertFalse((pasta / ".venv").exists())

    def test_log_do_inicio_automatico_sem_catalogo(self):
        result = self.batch("Iniciar-Temakeria.cmd", "--automatico")
        self.assertNotEqual(result.returncode, 0)
        log = (self.root / "data" / "inicio-automatico.log").read_bytes()
        self.assertIn(b"Iniciando Temakeria", log)
        self.assertIn(b"Recuperar-Catalogo.cmd", log)
        self.assertIn(b"Processo encerrado com codigo", log)
        self.assertFalse(self.db_path.exists())

    def test_automatico_bloqueia_versao_antiga_antes_de_abrir_catalogo(self):
        (self.root / "requirements.txt").write_text("Pillow==0.0.1\n", encoding="utf-8")
        self.env["PIP_NO_INDEX"] = "1"
        result = self.batch("Iniciar-Temakeria.cmd", "--automatico")
        self.assertNotEqual(result.returncode, 0)
        log = (self.root / "data" / "inicio-automatico.log").read_bytes()
        self.assertIn(b"Pillow", log)
        self.assertIn(b"0.0.1", log)
        self.assertIn(b"Iniciar-Temakeria.cmd manualmente", log)
        self.assertFalse(self.db_path.exists())

    def test_atalho_isolado_e_backup(self):
        initialize(self.db_path)
        result = self.batch("Ativar-Inicio-Automatico.cmd", "--destino", "atalhos")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "atalhos").exists())
        with closing(connect(self.db_path)) as db, db:
            db.execute("INSERT INTO administrator VALUES (1, 'teste', 'teste')")
        result = self.batch("Ativar-Inicio-Automatico.cmd", "--destino", "atalhos")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        shortcut = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "$ErrorActionPreference='Stop'; "
             "$link=(New-Object -ComObject WScript.Shell).CreateShortcut("
             "(Join-Path $PWD 'atalhos/Temakeria.lnk')); "
             "$link | Select-Object TargetPath,Arguments,WindowStyle,WorkingDirectory "
             "| ConvertTo-Json -Compress"],
            cwd=self.root, check=True, capture_output=True, text=True, timeout=30,
        )
        fields = json.loads(shortcut.stdout)
        self.assertTrue(Path(fields["TargetPath"]).samefile(self.root / "Iniciar-Temakeria.cmd"), fields)
        self.assertTrue(Path(fields["WorkingDirectory"]).samefile(self.root), fields)
        self.assertEqual(fields["Arguments"], "--automatico")
        self.assertEqual(fields["WindowStyle"], 7)
        result = self.batch("Fazer-Backup.cmd")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        snapshot, = (self.root / "backups").glob("*.sqlite3")
        with closing(sqlite3.connect(snapshot)) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
