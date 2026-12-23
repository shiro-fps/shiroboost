# Launcher (vai dentro do .exe). Carrega app\shiro_app.py a cada abertura:
# editar os arquivos da pasta "app" muda o programa, sem recompilar.
# Os imports abaixo incluem modulos usados pelos arquivos de app\: como eles sao
# carregados de fora do .exe, e aqui que o PyInstaller descobre o que incluir.
import os, sys, runpy, traceback, ctypes, datetime
import ctypes.wintypes, json, re, glob, time, shutil, struct, base64, platform, tempfile, threading, queue, html
import subprocess, unicodedata, winreg, dataclasses, types, stat, typing
import hashlib, urllib.error, urllib.parse, urllib.request
import PySide6.QtCore, PySide6.QtGui, PySide6.QtWidgets, PySide6.QtSvg

def pasta():
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))

def erro(txt):
    try:
        d = os.path.join(os.environ.get("LOCALAPPDATA", pasta()), "ShiroBoost", "logs"); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "erro_inicializacao.txt"), "a", encoding="utf-8").write(f"\n[{datetime.datetime.now()}]\n{txt}\n")
    except Exception: pass
    ctypes.windll.user32.MessageBoxW(0, "O Shiro Boost não abriu.\n\n" + txt[-900:] +
        "\n\n(Detalhes em %LOCALAPPDATA%\\ShiroBoost\\logs\\erro_inicializacao.txt)", "Shiro Boost", 0x10)

if __name__ == "__main__":
    cands = [os.path.join(pasta(), "app"), os.path.join(pasta(), "_internal", "app"),
             os.path.join(os.path.dirname(pasta()), "app"), os.path.join(os.getcwd(), "app")]
    app_dir = next((d for d in cands if os.path.isfile(os.path.join(d, "shiro_app.py"))), None)
    try:
        if not app_dir:
            raise FileNotFoundError("shiro_app.py nao encontrado. Procurei em:\n" + "\n".join(cands))
        sys.path.insert(0, app_dir)
        runpy.run_path(os.path.join(app_dir, "shiro_app.py"), run_name="__main__")
    except SystemExit:
        raise
    except Exception:
        erro(traceback.format_exc())
