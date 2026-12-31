#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Shiro Boost
===========
(antes chamado "Manutenção do Windows")
Limpeza + verificação + reparo + desempenho do Windows em uma interface simples,
com relatório (o que deu certo / aviso / falha) e logs salvos em disco.

Requisitos: Windows 10/11 e Python 3.8+ (só biblioteca padrão, nada para instalar).
Versão instalada: gere o programa e o instalador com GERAR_PROGRAMA.bat. O .exe pede administrador.
Opções de linha de comando: --dev (versão de teste, com dados separados e sem agendamentos),
--auto[=Perfil] (manutenção agendada, sem janela), --no-toast, --no-elevate (só na versão em script).

Segurança (resumo):
  * Só apaga dentro de pastas conhecidas (Windows\\Temp, %TEMP%, caches etc.).
  * Recusa qualquer alvo que não esteja dentro de Windows / ProgramData / perfil do usuário.
  * Nunca segue atalhos/junções (reparse points) ao apagar.
  * Arquivos em uso são simplesmente ignorados.
  * Comandos externos rodam sem shell, com argumentos fixos.
  * A medição da Limpeza mostra o que seria apagado, sem apagar nada.
"""
import os
import re
import sys
import base64
import glob
import json
import stat
import time
import queue
import shutil
import struct
import ctypes
import platform
import tempfile
import dataclasses
import types
import threading
import traceback
import subprocess
import unicodedata
import datetime as dt
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, List, Tuple


# ---- Modo de execução: script (.pyw) ou programa empacotado (.exe do PyInstaller) ----------------------------
FROZEN = bool(getattr(sys, "frozen", False))
DEV = "--dev" in sys.argv[1:]           # versão de teste: dados separados (ShiroBoost-dev) e sem agendamentos
for _fluxo in ("stdout", "stderr"):     # no .exe sem console esses fluxos são None: evita erro se algo escrever neles
    if getattr(sys, _fluxo, None) is None:
        try:
            setattr(sys, _fluxo, open(os.devnull, "w", encoding="utf-8"))
        except OSError:
            pass


def run_mode_label():
    base = "programa instalado (.exe)" if FROZEN else "script Python (.pyw)"
    return base + (" · modo de teste (--dev)" if DEV else "")


def app_user_model_id():
    """Identificador da janela na barra de tarefas (o modo de teste não se mistura com o app estável)."""
    return "Pessoal.ShiroBoost" + (".dev" if DEV else "")


APP_NAME = "Shiro Boost"
APP_TITLE = APP_NAME + (" (teste)" if DEV else "")
APP_VERSION = "1.5.0"
RISK_LEVELS = {       # nível: (nome, cor da bolinha, significado)
    "green": ("Tranquilo", "#22c55e", "Seguro: arquivos que o Windows recria ou ajuste fácil de reverter."),
    "yellow": ("Intermediário", "#eab308", "Tem efeito perceptível, demora ou altera configurações. Leia a descrição."),
    "red": ("Crítico", "#ef4444", "Mexe em algo sensível do sistema ou é difícil de desfazer. Marque só se souber o que faz."),
}
IS_WIN = os.name == "nt"
IS_ADMIN = False

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
STATUS_LABEL = {OK: "✔ OK", WARN: "⚠ Aviso", FAIL: "✖ Falhou", SKIP: "– Ignorado"}
LABEL_PENDING, LABEL_RUNNING = "· Aguardando", "▶ Executando"

REPARSE_FLAG = 0x400                # FILE_ATTRIBUTE_REPARSE_POINT (atalhos/junções)
CREATE_NO_WINDOW = 0x08000000


# ----------------------------------------------------------------------------
# Caminhos e utilidades
# ----------------------------------------------------------------------------
def env(name, default=""):
    return os.environ.get(name, default)


SYSDRIVE = env("SystemDrive", "C:")
WINDIR = env("SystemRoot", r"C:\Windows")
PROGRAMDATA = env("ProgramData", r"C:\ProgramData")
LOCALAPPDATA = env("LOCALAPPDATA", "")
APPDATA = env("APPDATA", "")
USERPROFILE = env("USERPROFILE", os.path.expanduser("~"))
TEMP = env("TEMP", os.path.join(LOCALAPPDATA, "Temp") if LOCALAPPDATA else "")
DATA_DIRNAME = "ShiroBoost-dev" if DEV else "ShiroBoost"
LEGACY_DIRNAMES = ("ManutencaoWindows",)           # nome antigo do programa: lemos o histórico de lá
LOG_DIR = os.path.join(LOCALAPPDATA or os.path.expanduser("~"), DATA_DIRNAME, "logs")
CONFIG_PATH = os.path.join(os.path.dirname(LOG_DIR), "config.json")


def _is_store_python():
    exe = (sys.executable or "").lower()
    return "windowsapps" in exe or "pythonsoftwarefoundation" in exe


def log_dir_candidates():
    """Pastas possíveis para os logs, da preferida para a alternativa.
    O Python da Microsoft Store virtualiza %LOCALAPPDATA% (o app grava numa pasta que o Explorer não enxerga);
    nesse caso começamos pela pasta do perfil do usuário."""
    here = _app_dir()
    appdata = os.path.join(LOCALAPPDATA or os.path.expanduser("~"), DATA_DIRNAME, "logs")
    perfil = os.path.join(os.path.expanduser("~"), DATA_DIRNAME, "logs")
    ao_lado = os.path.join(here, "logs")
    temp = os.path.join(tempfile.gettempdir(), DATA_DIRNAME, "logs")
    ordem = [perfil, appdata, ao_lado, temp] if _is_store_python() else [appdata, perfil, ao_lado, temp]
    out = []
    for p in ordem:
        if p not in out:
            out.append(p)
    return out


def ensure_log_dir():
    """Garante que a pasta de logs exista e aceite escrita; se não der, usa uma alternativa.
    Atualiza LOG_DIR e CONFIG_PATH e devolve o caminho em uso."""
    global LOG_DIR, CONFIG_PATH
    for pasta in log_dir_candidates():
        try:
            os.makedirs(pasta, exist_ok=True)
            teste = os.path.join(pasta, ".teste_escrita")
            with open(teste, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(teste)
        except OSError:
            continue
        LOG_DIR = pasta
        CONFIG_PATH = os.path.join(os.path.dirname(pasta), "config.json")
        _migrate_legacy_config(pasta)
        return pasta
    return LOG_DIR


def legacy_log_dirs():
    """Pastas de log do nome antigo do programa (para o Histórico continuar mostrando as execuções antigas)."""
    out = []
    for p in log_dir_candidates():
        base = os.path.dirname(os.path.dirname(p))
        for old in LEGACY_DIRNAMES:
            q = os.path.join(base, old, "logs")
            if q not in out:
                out.append(q)
    return out


def _migrate_legacy_config(pasta):
    """Primeira vez com o novo nome: traz o config.json (perfis, ISO, tema...) da pasta antiga."""
    if os.path.exists(CONFIG_PATH):
        return
    base = os.path.dirname(os.path.dirname(pasta))
    for old in LEGACY_DIRNAMES:
        src = os.path.join(base, old, "config.json")
        if os.path.isfile(src):
            try:
                shutil.copy2(src, CONFIG_PATH)
            except OSError:
                pass
            return


def all_log_dirs():
    """Todas as pastas de log que existem (para o Histórico achar relatórios de versões/locais anteriores)."""
    out = [LOG_DIR] + log_dir_candidates() + legacy_log_dirs()
    res = []
    for p in out:
        if p and os.path.isdir(p) and os.path.normcase(os.path.abspath(p)) not in [os.path.normcase(os.path.abspath(x)) for x in res]:
            res.append(p)
    return res


def open_folder(path):
    """Abre uma pasta no Explorer. Devolve (True/False, texto do que foi tentado)."""
    if not IS_WIN:
        return False, "disponível só no Windows"
    if not os.path.isdir(path):
        return False, f"a pasta não existe: {path}"
    try:        # deixa o Explorer trazer a janela para frente (o app roda como administrador)
        ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
    except Exception:
        pass
    erros = []
    try:
        r = ctypes.windll.shell32.ShellExecuteW(None, "explore", path, None, None, 1)
        if r > 32:
            return True, "ShellExecute"
        erros.append(f"ShellExecute código {r}")
    except Exception as e:
        erros.append(f"ShellExecute: {e}")
    try:
        os.startfile(path)
        return True, "startfile"
    except Exception as e:
        erros.append(f"startfile: {e}")
    try:
        subprocess.Popen(["explorer.exe", os.path.normpath(path)], creationflags=CREATE_NO_WINDOW)
        return True, "explorer.exe"
    except Exception as e:
        erros.append(f"explorer.exe: {e}")
    return False, "; ".join(erros)


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        return {}


def save_config(cfg):
    """Grava a configuração de forma atômica: escreve num temporário e troca pelo oficial,
    para um fechamento no meio da gravação não corromper o config.json."""
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
        return True
    except Exception:
        return False


def P(base, *rest):
    """Monta um padrão glob escapando a parte base (nomes com [ ] etc.)."""
    if not base:
        return ""
    return os.path.join(glob.escape(base), *rest)


def fmt_size(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def fmt_time(sec):
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    if h:
        return f"{h}h{m:02d}m{s:02d}s"
    if m:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def disk_info():
    try:
        u = shutil.disk_usage(SYSDRIVE + "\\")
        return u.free, u.total
    except Exception:
        return 0, 0


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def self_command(extra_args=(), script=None):
    """(executável, lista de argumentos) para abrir ESTE programa de novo.
    Empacotado (.exe): o próprio .exe. Em script: pythonw.exe (sem console) + o arquivo .pyw."""
    if FROZEN:
        return sys.executable, list(extra_args)
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    return exe, [os.path.abspath(script or sys.argv[0])] + list(extra_args)


def relaunch_as_admin():
    """Reabre o programa pedindo permissão de administrador (UAC).
    (O .exe já é gerado com manifesto de administrador: o Windows pede a permissão ao abrir e isto nem é usado.)"""
    try:
        exe, parts = self_command(sys.argv[1:])
        params = subprocess.list2cmdline(parts)
        return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1) > 32
    except Exception:
        return False


def pending_reboot():
    if not IS_WIN:
        return False
    try:
        import winreg
        hklm = winreg.HKEY_LOCAL_MACHINE
        for sub in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"):
            try:
                winreg.CloseKey(winreg.OpenKey(hklm, sub))
                return True
            except OSError:
                pass
        try:
            with winreg.OpenKey(hklm, r"SYSTEM\CurrentControlSet\Control\Session Manager") as k:
                val, _ = winreg.QueryValueEx(k, "PendingFileRenameOperations")
                return bool(val)
        except OSError:
            pass
    except Exception:
        pass
    return False


# ----------------------------------------------------------------------------
# Contexto de execução (log + fila para a interface)
# ----------------------------------------------------------------------------
@dataclass
class Result:
    status: str
    detail: str = ""
    freed: int = 0
    full: str = ""
    seconds: float = 0.0
    scan_bytes: int = 0          # medido pela análise (nada é apagado): tamanho encontrado
    scan_files: int = 0          # arquivos encontrados (-1 = não se aplica / não contado)
    scan_locked: int = 0         # itens em uso/protegidos
    scan_skipped: int = 0        # poupados (recentes/atalhos)


class _StopFlag:
    """Tem is_set(): vale para 'cancelar tudo' OU 'pular a tarefa atual'."""
    def __init__(self, ctx):
        self.ctx = ctx

    def is_set(self):
        return self.ctx.stopped()


class Ctx:
    def __init__(self, q, dry, cancel, log_path):
        self.q = q
        self.skip = threading.Event()      # pedido para pular só a tarefa atual
        self.skip_hooks = []               # extras ao pular (ex.: cancelar o scan do Defender)
        self.stop_flag = _StopFlag(self)
        self.dry = dry
        self.cancel = cancel
        self.proc = None
        self.current_name = ""
        self.opts = {}
        self.choice = 0                # índice da opção escolhida na tarefa atual
        self.choice_text = ""
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self.log_path = log_path
        self._f = open(log_path, "a", encoding="utf-8")

    def log(self, level, text):
        line = "[{}] {}".format(dt.datetime.now().strftime("%H:%M:%S"), text)
        try:
            self._f.write(line + "\n")
            self._f.flush()
        except Exception:
            pass
        self.q.put(("log", level, line))

    def status(self, text):
        self.q.put(("status", text))

    def stopped(self):
        return self.cancel.is_set() or self.skip.is_set()

    def _run_hooks(self):
        for hook in list(self.skip_hooks):
            try:
                hook()
            except Exception:
                pass

    def request_skip(self):
        """Pula a tarefa atual: marca o pedido, derruba o comando em execução e roda os hooks."""
        self.skip.set()
        self.kill()
        if self.skip_hooks:
            threading.Thread(target=self._run_hooks, daemon=True).start()

    def kill(self):
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def close(self):
        try:
            self._f.close()
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Execução de comandos externos (sem shell, com saída em tempo real)
# ----------------------------------------------------------------------------
def _oem_codec():
    try:
        "x".encode("oem")
        return "oem"
    except LookupError:
        return "cp850"


OEM = _oem_codec()


def decode_line(raw, encoding=None):
    if encoding:
        try:
            return raw.decode(encoding).strip()
        except UnicodeDecodeError:
            pass
    if b"\x00" in raw:                      # sfc.exe imprime em UTF-16
        raw = raw.replace(b"\x00", b"")
        return raw.decode("cp1252", "replace").strip().lstrip("ÿþ").strip()
    return raw.decode(OEM, "replace").strip()


def run_cmd(ctx, args, quiet=False, env=None, encoding=None, noise=None, force=False):
    """Roda um comando e devolve (codigo_saida, linhas). Log em tempo real."""
    skip = getattr(ctx, "skip", None)
    if skip is not None and skip.is_set() and not force:
        return None, ["Pulado pelo usuário"]
    if not quiet:
        ctx.log("info", "$ " + " ".join(args))
    try:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env,
                                creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
    except (FileNotFoundError, OSError) as e:
        return None, [f"Não foi possível executar {args[0]}: {e}"]

    ctx.proc = proc
    if skip is not None and skip.is_set() and not force:        # pedido chegou entre o Popen e aqui
        ctx.kill()
    lines, seen = [], set()

    def handle(raw):
        text = decode_line(raw, encoding)
        if not text:
            return
        m = re.search(r"(\d{1,3})(?:[.,]\d+)?\s*%", text)
        if m and len(text) < 100:           # linha de progresso: não polui o log
            pct = int(m.group(1))
            ctx.status(f"{ctx.current_name}: {pct}%")
            if pct // 10 in seen:
                return
            seen.add(pct // 10)
        if noise and noise(text):           # barras/spinners que só poluem o log
            return
        lines.append(text)
        if not quiet:
            ctx.log("info", "    " + text)

    buf = b""
    try:
        while True:
            chunk = proc.stdout.read1(4096)
            if not chunk:
                break
            buf += chunk
            parts = re.split(rb"[\r\n]+", buf)
            buf = parts.pop()
            for raw in parts:
                handle(raw)
        if buf:
            handle(buf)
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        rc = proc.wait()
        ctx.proc = None
    return rc, lines


def tail(lines, n=3):
    useful = [l for l in lines if l.strip()]
    return " | ".join(useful[-n:]) if useful else ""


# ----------------------------------------------------------------------------
# Serviços do Windows
# ----------------------------------------------------------------------------
def service_state(ctx, name):
    rc, lines = run_cmd(ctx, ["sc.exe", "query", name], quiet=True)
    m = re.search(r":\s*\d+\s+([A-Z_]+)", " ".join(lines))
    return m.group(1) if m else None


def stop_service(ctx, name):
    run_cmd(ctx, ["sc.exe", "stop", name], quiet=True)
    for _ in range(40):
        if service_state(ctx, name) == "STOPPED":
            ctx.log("info", f"  serviço {name} parado")
            return True
        time.sleep(1)
    ctx.log("warn", f"  não consegui parar o serviço {name}")
    return False


def start_service(ctx, name):
    run_cmd(ctx, ["sc.exe", "start", name], quiet=True, force=True)     # religa mesmo se a tarefa foi pulada
    ctx.log("info", f"  serviço {name} religado")


# ----------------------------------------------------------------------------
# Limpeza segura de arquivos
# ----------------------------------------------------------------------------
@dataclass
class Stats:
    files: int = 0
    bytes: int = 0
    locked: int = 0
    skipped: int = 0
    errors: List[str] = field(default_factory=list)

    def err(self, msg):
        if len(self.errors) < 8:
            self.errors.append(msg)


def _norm(p):
    return os.path.normcase(os.path.realpath(p))


def is_safe_target(path):
    """Só aceita alvos dentro do Windows, ProgramData ou perfil do usuário."""
    try:
        n = _norm(path)
    except Exception:
        return False
    parts = [x for x in os.path.splitdrive(n)[1].split(os.sep) if x]
    if len(parts) < 2:
        return False
    forbidden = set()
    for x in (WINDIR, PROGRAMDATA, USERPROFILE, LOCALAPPDATA, APPDATA, os.path.join(WINDIR, "System32")):
        if x:
            forbidden.add(_norm(x))
    if n in forbidden:
        return False
    roots = [_norm(r) for r in (WINDIR, PROGRAMDATA, USERPROFILE) if r]
    return any(n.startswith(r + os.sep) for r in roots)


def _attr_reparse(st):
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE_FLAG) or stat.S_ISLNK(st.st_mode)


def is_reparse_path(p):
    try:
        return _attr_reparse(os.lstat(p))
    except OSError:
        return False


def _remove_file(path, size, mtime, st, dry, cutoff):
    if cutoff is not None and mtime > cutoff:
        st.skipped += 1
        return
    if dry:
        st.files += 1
        st.bytes += size
        return
    try:
        try:
            os.unlink(path)
        except PermissionError:
            os.chmod(path, stat.S_IWRITE)       # arquivo somente-leitura
            os.unlink(path)
        st.files += 1
        st.bytes += size
    except OSError as e:
        st.locked += 1
        st.err(f"{os.path.basename(path)}: {getattr(e, 'strerror', e)}")


def clean_dir(path, st, dry, cutoff, cancel):
    """Apaga o CONTEÚDO de uma pasta (a pasta em si fica)."""
    try:
        with os.scandir(path) as it:
            entries = list(it)
    except OSError as e:
        st.err(f"{path}: {getattr(e, 'strerror', e)}")
        return
    for e in entries:
        if cancel.is_set():
            return
        try:
            lst = e.stat(follow_symlinks=False)
            if _attr_reparse(lst):              # nunca segue atalhos/junções
                st.skipped += 1
                continue
            if e.is_dir(follow_symlinks=False):
                clean_dir(e.path, st, dry, cutoff, cancel)
                if not dry:
                    try:
                        os.rmdir(e.path)        # só remove se ficou vazia
                    except OSError:
                        pass
            else:
                _remove_file(e.path, lst.st_size, lst.st_mtime, st, dry, cutoff)
        except OSError as ex:
            st.locked += 1
            st.err(f"{e.name}: {getattr(ex, 'strerror', ex)}")


def dir_size(path):
    total = 0
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    lst = e.stat(follow_symlinks=False)
                    if _attr_reparse(lst):
                        continue
                    total += dir_size(e.path) if e.is_dir(follow_symlinks=False) else lst.st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def expand(pattern, mode):
    if not pattern:
        return []
    out = []
    for p in glob.glob(pattern):
        if (mode == "dir" and os.path.isdir(p)) or (mode == "files" and os.path.isfile(p)):
            out.append(p)
    return out


def clean_targets(ctx, targets):
    """targets: lista de (padrão, 'dir'|'files', idade_mínima_em_dias)."""
    st = Stats()
    for pattern, mode, age in targets:
        cutoff = (time.time() - age * 86400) if age else None
        paths = expand(pattern, mode)
        if not paths:
            ctx.log("info", f"  (não encontrado: {pattern})")
            continue
        for p in paths:
            if ctx.stopped():
                return st
            if not is_safe_target(p):
                ctx.log("warn", f"  ignorado por segurança: {p}")
                st.skipped += 1
                continue
            if is_reparse_path(p):
                ctx.log("warn", f"  ignorado (atalho/junção): {p}")
                st.skipped += 1
                continue
            f0, b0 = st.files, st.bytes
            if mode == "dir":
                clean_dir(p, st, ctx.dry, cutoff, ctx.stop_flag)
            else:
                try:
                    s = os.lstat(p)
                    _remove_file(p, s.st_size, s.st_mtime, st, ctx.dry, cutoff)
                except OSError as e:
                    st.locked += 1
                    st.err(f"{os.path.basename(p)}: {getattr(e, 'strerror', e)}")
            ctx.log("info", "  {}: {} arquivo(s), {}".format(p, st.files - f0, fmt_size(st.bytes - b0)))
    return st


def summarize(st, dry):
    verb = "Seria liberado" if dry else "Liberado"
    detail = f"{verb}: {fmt_size(st.bytes)} ({st.files} arquivo(s))"
    if st.locked:
        detail += f" · {st.locked} item(ns) em uso/protegido(s) ignorado(s)"
    if st.skipped:
        detail += f" · {st.skipped} poupado(s) (recentes/atalhos)"
    full = "\n".join(st.errors) if st.errors else ""
    return Result(OK, detail, freed=0 if dry else st.bytes, full=full,
                  scan_bytes=st.bytes, scan_files=st.files, scan_locked=st.locked, scan_skipped=st.skipped)


def make_clean_run(targets, services=()):
    def run(ctx):
        stopped = []
        try:
            if not ctx.dry:
                for s in services:
                    if service_state(ctx, s) == "RUNNING" and stop_service(ctx, s):
                        stopped.append(s)
            st = clean_targets(ctx, targets)
        finally:
            for s in stopped:
                start_service(ctx, s)
        return summarize(st, ctx.dry)
    return run


def process_running(ctx, image):
    rc, lines = run_cmd(ctx, ["tasklist", "/FI", f"IMAGENAME eq {image}"], quiet=True)
    return any(image.lower() in l.lower() for l in lines)


def run_browsers(ctx):
    open_ = [n for n in ("brave.exe", "chrome.exe", "msedge.exe", "firefox.exe")
             if not ctx.dry and process_running(ctx, n)]
    res = make_clean_run([
        (P(LOCALAPPDATA, "BraveSoftware", "Brave-Browser", "User Data", "*", "Cache", "Cache_Data"), "dir", 0),
        (P(LOCALAPPDATA, "BraveSoftware", "Brave-Browser", "User Data", "*", "Code Cache"), "dir", 0),
        (P(LOCALAPPDATA, "BraveSoftware", "Brave-Browser", "User Data", "*", "GPUCache"), "dir", 0),
        (P(LOCALAPPDATA, "Google", "Chrome", "User Data", "*", "Cache", "Cache_Data"), "dir", 0),
        (P(LOCALAPPDATA, "Google", "Chrome", "User Data", "*", "Code Cache"), "dir", 0),
        (P(LOCALAPPDATA, "Google", "Chrome", "User Data", "*", "GPUCache"), "dir", 0),
        (P(LOCALAPPDATA, "Microsoft", "Edge", "User Data", "*", "Cache", "Cache_Data"), "dir", 0),
        (P(LOCALAPPDATA, "Microsoft", "Edge", "User Data", "*", "Code Cache"), "dir", 0),
        (P(LOCALAPPDATA, "Microsoft", "Edge", "User Data", "*", "GPUCache"), "dir", 0),
        (P(LOCALAPPDATA, "Mozilla", "Firefox", "Profiles", "*", "cache2"), "dir", 0),
    ])(ctx)
    if open_:
        res.status = WARN
        res.detail += " · navegador aberto ({}): parte do cache foi mantida".format(", ".join(open_))
    return res


def make_app_cache_run(images, targets):
    """Limpa o cache de um aplicativo; avisa se ele estiver aberto (parte do cache fica em uso)."""
    def run(ctx):
        open_ = [n for n in images if not ctx.dry and process_running(ctx, n)]
        res = make_clean_run(targets)(ctx)
        if open_:
            res.status = WARN
            res.detail += " · aplicativo aberto ({}): parte do cache foi mantida".format(", ".join(open_))
        return res
    return run


# ---- Memória: o "Empty" do RAMMap (Working Sets / Standby List) -------------------
MEM_EMPTY_WORKING_SETS, MEM_FLUSH_MODIFIED, MEM_PURGE_STANDBY = 2, 3, 4
SYS_INFO_MEMORY_LIST = 80                    # SystemMemoryListInformation
MEM_PAGE = 4096


class _MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def ram_status():
    """(RAM disponível, RAM total) em bytes."""
    ms = _MEMSTAT()
    ms.dwLength = ctypes.sizeof(ms)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    return ms.ullAvailPhys, ms.ullTotalPhys


def _enable_privilege(name):
    """Liga um privilégio no token do processo (exige administrador). Devolve True/False."""
    from ctypes import wintypes

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class LAA(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

    class TOKPRIV(ctypes.Structure):
        _fields_ = [("Count", wintypes.DWORD), ("Priv", LAA * 1)]

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    krn = ctypes.WinDLL("kernel32", use_last_error=True)
    krn.GetCurrentProcess.restype = wintypes.HANDLE
    krn.CloseHandle.argtypes = [wintypes.HANDLE]
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
    adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(TOKPRIV), wintypes.DWORD,
                                          ctypes.c_void_p, ctypes.c_void_p]
    tok = wintypes.HANDLE()
    if not adv.OpenProcessToken(krn.GetCurrentProcess(), 0x0020 | 0x0008, ctypes.byref(tok)):
        return False
    try:
        luid = LUID()
        if not adv.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
            return False
        tp = TOKPRIV(1, (LAA * 1)(LAA(luid, 2)))                 # 2 = SE_PRIVILEGE_ENABLED
        ctypes.set_last_error(0)
        adv.AdjustTokenPrivileges(tok, False, ctypes.byref(tp), 0, None, None)
        return ctypes.get_last_error() == 0                      # 1300 = ERROR_NOT_ALL_ASSIGNED
    finally:
        krn.CloseHandle(tok)


def memory_command(cmd):
    """NtSetSystemInformation(SystemMemoryListInformation, cmd), como o RAMMap. Devolve (ok, texto)."""
    if not _enable_privilege("SeProfileSingleProcessPrivilege"):
        return False, "sem o privilégio SeProfileSingleProcessPrivilege (abra o app como administrador)"
    nt = ctypes.WinDLL("ntdll")
    nt.NtSetSystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    nt.NtSetSystemInformation.restype = ctypes.c_long
    c = ctypes.c_int(cmd)
    st = nt.NtSetSystemInformation(SYS_INFO_MEMORY_LIST, ctypes.byref(c), ctypes.sizeof(c)) & 0xFFFFFFFF
    return st == 0, f"NTSTATUS 0x{st:08X}"


def memory_lists():
    """Tamanho das listas de memória (como a aba Use Counts do RAMMap): {'free','standby','modified'} em bytes, ou None."""
    try:
        if not _enable_privilege("SeProfileSingleProcessPrivilege"):
            return None
        nt = ctypes.WinDLL("ntdll")
        nt.NtQuerySystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        nt.NtQuerySystemInformation.restype = ctypes.c_long
        buf = (ctypes.c_size_t * 22)()          # SYSTEM_MEMORY_LIST_INFORMATION: 5 contadores + 8 + 8 + 1
        ret = ctypes.c_ulong(0)
        st = nt.NtQuerySystemInformation(SYS_INFO_MEMORY_LIST, ctypes.byref(buf), ctypes.sizeof(buf),
                                         ctypes.byref(ret)) & 0xFFFFFFFF
        if st != 0:
            return None
        zero, free, modified, modified_nw = buf[0], buf[1], buf[2], buf[3]
        standby = sum(buf[5:13])
        return {"free": (zero + free) * MEM_PAGE, "standby": standby * MEM_PAGE,
                "modified": (modified + modified_nw) * MEM_PAGE}
    except Exception:
        return None


def make_ram_run(steps, done_text):
    """steps: lista de (comando, nome). Mostra standby/livre/disponível antes e depois."""
    def run(ctx):
        before = memory_lists()
        avail0, _total = ram_status()
        for cmd, nome in steps:
            ok, info = memory_command(cmd)
            ctx.log("info" if ok else "err", f"  {nome}: {'ok' if ok else 'falhou'} ({info})")
            if not ok:
                return Result(FAIL, f"Não foi possível: {nome} ({info})")
        time.sleep(1.0)
        after = memory_lists()
        avail1, _ = ram_status()
        parts = [done_text]
        if before and after:
            parts.append(f"Standby {fmt_size(before['standby'])} → {fmt_size(after['standby'])}")
            parts.append(f"Livre {fmt_size(before['free'])} → {fmt_size(after['free'])}")
        parts.append(f"RAM disponível {fmt_size(avail0)} → {fmt_size(avail1)}")
        return Result(OK, " · ".join(parts))
    return run


# ----------------------------------------------------------------------------
# Tarefas específicas
# ----------------------------------------------------------------------------
def recycle_size():
    if not IS_WIN:
        return 0
    total = 0
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:      # discos fixos
                total += dir_size(os.path.join(root, "$Recycle.Bin"))
    return total


def run_recycle(ctx):
    size = recycle_size()
    if ctx.dry:
        return Result(OK, f"Seria liberado: {fmt_size(size)}", scan_bytes=size, scan_files=-1)
    hr = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7) & 0xFFFFFFFF   # sem confirmação/som/UI
    if hr in (0, 0x8000FFFF):               # OK / já estava vazia
        return Result(OK, f"Lixeira esvaziada ({fmt_size(size)})", freed=size)
    return Result(WARN, f"A Lixeira retornou o código 0x{hr:08X}")


def run_dns(ctx):
    rc, lines = run_cmd(ctx, ["ipconfig.exe", "/flushdns"])
    return Result(OK, "Cache de DNS limpo") if rc == 0 else Result(FAIL, f"ipconfig retornou {rc}", full=tail(lines, 5))


def find_mpcmdrun():
    base = os.path.join(PROGRAMDATA, "Microsoft", "Windows Defender", "Platform")
    cands = glob.glob(os.path.join(glob.escape(base), "*", "MpCmdRun.exe"))
    if cands:
        cands.sort(key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(os.path.dirname(p)))])
        return cands[-1]
    fallback = os.path.join(env("ProgramFiles", r"C:\Program Files"), "Windows Defender", "MpCmdRun.exe")
    return fallback if os.path.exists(fallback) else None


def defender_task(args, ok_msg, warn_msg):
    def run(ctx):
        exe = find_mpcmdrun()
        if not exe:
            return Result(WARN, "Microsoft Defender não encontrado (talvez outro antivírus esteja em uso)")
        if "-Scan" in args:
            def _cancel_scan(exe=exe):
                subprocess.run([exe, "-Scan", "-Cancel"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=30)
            ctx.skip_hooks.append(_cancel_scan)
        rc, lines = run_cmd(ctx, [exe] + args)
        if rc == 0:
            return Result(OK, ok_msg, full=tail(lines, 6))
        return Result(WARN, f"{warn_msg} (código {rc})", full="\n".join(lines[-10:]))
    return run


def run_restore_point(ctx):
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
           "Checkpoint-Computer -Description 'Manutencao Windows (app)' "
           "-RestorePointType MODIFY_SETTINGS -ErrorAction Stop"]
    rc, lines = run_cmd(ctx, cmd)
    if rc == 0:
        return Result(OK, "Ponto de restauração criado")
    return Result(WARN, "Não foi possível criar (proteção do sistema desativada ou ponto recente já existe)",
                  full="\n".join(lines[-8:]))


# Ponto de restauração VERIFICADO (lote "Otimizações recomendadas").
# O Checkpoint-Computer pode terminar sem erro e mesmo assim não criar nada (limite de 1 ponto por 24 h
# gera só um aviso). Por isso aqui o resultado só é OK se um ponto NOVO, com a nossa descrição, aparecer
# na lista do Windows. Este fluxo NÃO altera SystemRestorePointCreationFrequency nem liga a Proteção do Sistema.
PS_RESTORE_VERIFY = r"""
$ErrorActionPreference='SilentlyContinue'
function MaxSeq { $m = 0; foreach($p in @(Get-ComputerRestorePoint)){ if([int]$p.SequenceNumber -gt $m){ $m = [int]$p.SequenceNumber } }; $m }
$before = MaxSeq
Write-Output ('MWBEFORE=' + $before)
$wv = $null
try { Checkpoint-Computer -Description $env:MW_DESC -RestorePointType MODIFY_SETTINGS -ErrorAction Stop -WarningVariable wv -WarningAction SilentlyContinue }
catch { Write-Output ('MWERR=' + ($_.Exception.Message -replace '\s+', ' ')) }
if($wv){ Write-Output ('MWWARN=' + ((($wv | ForEach-Object { [string]$_ }) -join ' ') -replace '\s+', ' ')) }
$new = @(Get-ComputerRestorePoint | Where-Object { [int]$_.SequenceNumber -gt $before -and $_.Description -eq $env:MW_DESC })
if($new.Count -gt 0){ Write-Output ('MWNEW=' + [int]$new[-1].SequenceNumber) } else { Write-Output 'MWNEW=0' }
$last = @(Get-ComputerRestorePoint | Sort-Object SequenceNumber) | Select-Object -Last 1
if($last){ Write-Output ('MWLAST=' + ([Management.ManagementDateTimeConverter]::ToDateTime($last.CreationTime)).ToString('dd/MM/yyyy HH:mm') + ' - ' + $last.Description) }
"""


def run_restore_point_verified(ctx):
    desc = "Shiro Boost - antes das otimizacoes recomendadas " + dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    rc, lines = run_ps(ctx, PS_RESTORE_VERIFY, {"MW_DESC": desc})
    info = {}
    for l in lines or []:
        m = re.match(r"^(MW[A-Z]+)=(.*)$", l.strip())
        if m:
            info[m.group(1)] = m.group(2).strip()
    try:
        new = int(info.get("MWNEW", "0") or 0)
        before = int(info.get("MWBEFORE", "0") or 0)
    except ValueError:
        new, before = 0, 0
    full = "\n".join((lines or [])[-10:])
    if new > 0 and new > before:
        return Result(OK, f"Ponto de restauração criado e confirmado na lista do Windows (nº {new})", full=full)
    if rc is None:
        why = "o comando não chegou a rodar (execução interrompida)"
    elif info.get("MWERR"):
        why = "o Windows informou: " + info["MWERR"]
    elif info.get("MWWARN"):
        why = "o Windows avisou: " + info["MWWARN"]
    else:
        why = "o ponto novo não apareceu na lista (Proteção do Sistema desligada para o disco C: ou limite de 1 ponto a cada 24 horas)"
    last = info.get("MWLAST")
    extra = f" Último ponto existente: {last}." if last else ""
    return Result(FAIL, "Ponto de restauração NÃO confirmado: " + why + "." + extra, full=full)


def dism_task(args, ok_msg):
    def run(ctx):
        rc, lines = run_cmd(ctx, ["dism.exe", "/Online", "/Cleanup-Image"] + args)
        if rc == 0:
            return Result(OK, ok_msg, full=tail(lines, 4))
        if rc == 3010:
            return Result(WARN, "Concluído, mas é preciso reiniciar o PC", full=tail(lines, 4))
        return Result(FAIL, f"DISM terminou com código {rc}", full="\n".join(lines[-12:]))
    return run


def run_sfc(ctx):
    rc, lines = run_cmd(ctx, ["sfc.exe", "/scannow"])
    txt = strip_accents(" ".join(lines))
    log_hint = r"Detalhes: C:\Windows\Logs\CBS\CBS.log"
    if "nao pode corrigir" in txt or "unable to fix" in txt:
        return Result(FAIL, "Há arquivos corrompidos que o SFC não conseguiu corrigir (rode o DISM e tente de novo)",
                      full=tail(lines, 6) + "\n" + log_hint)
    if "reparou" in txt or "successfully repaired" in txt:
        return Result(WARN, "Havia arquivos corrompidos e eles foram reparados (reinicie o PC)",
                      full=tail(lines, 6) + "\n" + log_hint)
    if ("nao encontrou" in txt and "violac" in txt) or "did not find any integrity" in txt:
        return Result(OK, "Nenhuma violação de integridade encontrada")
    if "nao pode executar" in txt or "could not perform" in txt or "repair pending" in txt:
        return Result(FAIL, "O SFC não conseguiu rodar (reparo pendente? reinicie e tente de novo)",
                      full=tail(lines, 6))
    if rc == 0:
        return Result(OK, "SFC concluído", full=tail(lines, 4))
    return Result(WARN, "Resultado do SFC não reconhecido; veja o log", full=tail(lines, 8) + "\n" + log_hint)


def run_chkdsk(ctx):
    rc, lines = run_cmd(ctx, ["chkdsk.exe", SYSDRIVE, "/scan"])
    if rc == 0:
        return Result(OK, "Nenhum erro encontrado no disco", full=tail(lines, 4))
    return Result(WARN, f"chkdsk retornou {rc}: pode haver erros. Rode 'chkdsk {SYSDRIVE} /f' (exige reinício)",
                  full="\n".join(lines[-10:]))


def run_optimize(ctx):
    rc, lines = run_cmd(ctx, ["defrag.exe", SYSDRIVE, "/O"])
    if rc == 0:
        return Result(OK, "Unidade otimizada (TRIM no SSD / desfragmentação no HD)", full=tail(lines, 4))
    return Result(WARN, f"defrag retornou {rc}", full="\n".join(lines[-8:]))


# ---- MRT (Ferramenta de Remoção de Software Mal-Intencionado) ----------------
def _decode_log_bytes(data):
    if b"\x00" in data:
        data = data.replace(b"\x00", b"")
    return data.decode("cp1252", "replace")


def run_mrt(ctx):
    exe = os.path.join(WINDIR, "System32", "MRT.exe")
    if not os.path.exists(exe):
        return Result(WARN, "MRT.exe não encontrado neste Windows (a ferramenta é entregue via Windows Update)")
    log = os.path.join(WINDIR, "debug", "mrt.log")
    offset = os.path.getsize(log) if os.path.exists(log) else 0
    ctx.log("info", "  MRT: verificação completa com remoção automática (/F:Y). Pode demorar bastante.")
    rc, lines = run_cmd(ctx, [exe, "/Q", "/F:Y"])
    if rc is None:
        return Result(FAIL, "Não foi possível executar o MRT", full=tail(lines, 3))
    time.sleep(2)
    while process_running(ctx, "mrt.exe"):          # garante que terminou de fato
        if ctx.stopped():
            run_cmd(ctx, ["taskkill", "/F", "/IM", "mrt.exe"], quiet=True, force=True)
            return Result(SKIP, "Interrompido pelo usuário")
        ctx.status("MRT: verificando o computador … (pode levar bastante tempo)")
        time.sleep(5)
    text = ""
    try:
        with open(log, "rb") as f:
            f.seek(offset)
            text = _decode_log_bytes(f.read())
    except OSError:
        pass
    summary = "\n".join([l.strip() for l in text.splitlines() if l.strip()][-12:])
    norm = strip_accents(text)
    if "no infection found" in norm:
        return Result(OK, "MRT: nenhuma infecção encontrada", full=summary)
    if any(w in norm for w in ("detected", "infect", "threat", "remov")):
        return Result(WARN, "MRT reportou ameaças/ações: confira o resumo e o arquivo C:\\Windows\\debug\\mrt.log",
                      full=summary)
    if rc != 0:
        return Result(WARN, f"MRT terminou com código {rc}; veja C:\\Windows\\debug\\mrt.log", full=summary)
    return Result(WARN, "MRT terminou, mas não consegui ler o resultado; veja C:\\Windows\\debug\\mrt.log",
                  full=summary)


# ---- DISM /RestoreHealth usando uma ISO do Windows como fonte ------------------
PS_BASE = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"]
PS_MOUNT = ("$p=$env:MW_ISO; $d=Get-DiskImage -ImagePath $p; $was=[bool]$d.Attached; "
            "if(-not $was){Mount-DiskImage -ImagePath $p | Out-Null}; "
            "$d=Get-DiskImage -ImagePath $p; $l=(Get-Volume -DiskImage $d).DriveLetter; "
            "Write-Output ('MWDRIVE=' + $l + ';MWWAS=' + $was)")
PS_DISMOUNT = "Dismount-DiskImage -ImagePath $env:MW_ISO | Out-Null"

EDITION_SUFFIX = {
    "Core": "home", "CoreN": "home n", "CoreSingleLanguage": "home single language",
    "Professional": "pro", "ProfessionalN": "pro n", "ProfessionalWorkstation": "pro for workstations",
    "ProfessionalEducation": "pro education", "Education": "education", "EducationN": "education n",
    "Enterprise": "enterprise", "EnterpriseN": "enterprise n",
}


def current_edition_id():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            return winreg.QueryValueEx(k, "EditionID")[0]
    except Exception:
        return ""


def wim_images(ctx, wim):
    rc, lines = run_cmd(ctx, ["dism.exe", "/Get-WimInfo", f"/WimFile:{wim}"], quiet=True)
    images, cur = [], None
    for l in lines:
        n = strip_accents(l).strip()
        m = re.match(r"^(?:index|indice)\s*:\s*(\d+)\s*$", n)
        if m:
            cur = {"index": int(m.group(1)), "name": ""}
            images.append(cur)
            continue
        m = re.match(r"^(?:name|nome)\s*:\s*(.+)$", n)
        if m and cur is not None and not cur["name"]:
            # usa a linha original para manter a capitalização
            cur["name"] = l.split(":", 1)[1].strip()
    return images


def wim_build(ctx, wim, index):
    rc, lines = run_cmd(ctx, ["dism.exe", "/Get-WimInfo", f"/WimFile:{wim}", f"/Index:{index}"], quiet=True)
    for l in lines:
        m = re.match(r"^\s*(?:version|versao)\s*:\s*\d+\.\d+\.(\d+)", strip_accents(l))
        if m:
            return int(m.group(1))
    return None


def pick_image(images, edition_id):
    def short(n):
        return re.sub(r"^windows\s+(?:server\s+)?\d+(?:\.\d+)?\s*", "", strip_accents(n).strip())
    want = EDITION_SUFFIX.get(edition_id)
    if want:
        for im in images:
            if short(im["name"]) == want:
                return im
    if len(images) == 1:
        return images[0]
    return None


def run_dism_iso(ctx):
    src = (ctx.opts.get("iso") or "").strip().strip('"')
    if not src or not os.path.isfile(src):
        return Result(FAIL, "Nenhuma ISO/WIM/ESD válida foi selecionada")
    ext = os.path.splitext(src)[1].lower()
    env_iso = dict(os.environ, MW_ISO=src)
    mounted_here, wim = False, None
    try:
        if ext == ".iso":
            rc, lines = run_cmd(ctx, PS_BASE + [PS_MOUNT], env=env_iso)
            m = re.search(r"MWDRIVE=([A-Za-z]);MWWAS=(\w+)", " ".join(lines))
            if not m:
                return Result(FAIL, "Não consegui montar a ISO (arquivo corrompido ou bloqueado?)",
                              full="\n".join(lines[-8:]))
            drive, was = m.group(1), m.group(2).lower() == "true"
            mounted_here = not was
            ctx.log("info", f"  ISO montada em {drive}:")
            for name in ("install.wim", "install.esd"):
                cand = f"{drive}:\\sources\\{name}"
                if os.path.exists(cand):
                    wim = cand
                    break
            if not wim:
                return Result(FAIL, "Não achei sources\\install.wim/.esd na ISO (é uma ISO de instalação do Windows?)")
        elif ext in (".wim", ".esd"):
            wim = src
        else:
            return Result(FAIL, "Formato não suportado: use .iso, .wim ou .esd")

        kind = "ESD" if wim.lower().endswith(".esd") else "WIM"
        images = wim_images(ctx, wim)
        if not images:
            return Result(FAIL, "Não consegui ler as edições dentro do arquivo de instalação")
        edition = current_edition_id()
        ctx.log("info", "  Edições na ISO: " + "; ".join(f"{i['index']}={i['name']}" for i in images))
        ctx.log("info", f"  Edição instalada: {edition or 'desconhecida'}")
        img = pick_image(images, edition)
        if not img:
            return Result(FAIL, f"Não achei na ISO a edição instalada ({edition or '?'}). Use uma ISO da mesma edição.",
                          full="Disponíveis: " + "; ".join(f"{i['index']}={i['name']}" for i in images))

        note = ""
        b_iso = wim_build(ctx, wim, img["index"])
        b_pc = sys.getwindowsversion().build if IS_WIN else None
        if b_iso and b_pc and b_iso != b_pc:
            note = f" (aviso: ISO build {b_iso} ≠ Windows instalado build {b_pc})"
            ctx.log("warn", "  A versão da ISO é diferente da instalada; o DISM pode recusar." + note)

        ctx.log("info", f"  Usando edição: {img['name']} (índice {img['index']})")
        rc, lines = run_cmd(ctx, ["dism.exe", "/Online", "/Cleanup-Image", "/RestoreHealth",
                                  f"/Source:{kind}:{wim}:{img['index']}", "/LimitAccess"])
        joined = strip_accents(" ".join(lines))
        if rc == 0:
            return Result(OK, f"Imagem reparada usando a ISO ({img['name']})" + note, full=tail(lines, 4))
        if rc == 3010:
            return Result(WARN, "Reparo concluído, mas é preciso reiniciar o PC", full=tail(lines, 4))
        hint = ""
        if "0x800f081f" in joined or "0x800f0950" in joined or "source files could not be found" in joined:
            hint = " · A ISO não bate com a versão/idioma/edição instalada: baixe a ISO da mesma build do seu Windows."
        return Result(FAIL, f"DISM terminou com código {rc}" + hint + note, full="\n".join(lines[-12:]))
    finally:
        if mounted_here:
            run_cmd(ctx, PS_BASE + [PS_DISMOUNT], quiet=True, env=env_iso, force=True)
            ctx.log("info", "  ISO desmontada")


# ---- Registro do Windows (sempre na visão de 64 bits) -------------------------
CU, LM = "HKCU", "HKLM"


def _hive(name):
    import winreg
    return winreg.HKEY_CURRENT_USER if name == CU else winreg.HKEY_LOCAL_MACHINE


def reg_set(root, path, name, value):
    import winreg
    typ = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ
    with winreg.CreateKeyEx(_hive(root), path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def reg_delete(root, path, name):
    import winreg
    try:
        with winreg.OpenKey(_hive(root), path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def broadcast_settings():
    """Avisa o Windows/Explorer de que configurações mudaram."""
    try:
        res = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 2, 3000, ctypes.byref(res))
    except Exception:
        pass


def reg_get(root, path, name):
    """Valor atual do registro, ou None se não existir."""
    import winreg
    try:
        with winreg.OpenKey(_hive(root), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


_MISSING = "__ausente__"


def _backup_path():
    return os.path.join(os.path.dirname(LOG_DIR), "backups", "tweaks.json")


def backup_load():
    try:
        with open(_backup_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def backup_save(data):
    try:
        os.makedirs(os.path.dirname(_backup_path()), exist_ok=True)
        with open(_backup_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def make_reg_run(entries, min_build=0, need_existing=False):
    """entries: (raiz, caminho, nome, valor_aplicar, valor_reverter|None=apagar).
    Antes de aplicar, guarda o valor anterior (backups/tweaks.json); ao reverter, restaura o que o usuário tinha.
    run.detect() lê o estado atual sem alterar nada: 'on' | 'off' | 'partial' | 'unknown'."""
    def _unsupported():
        return bool(min_build) and (not IS_WIN or sys.getwindowsversion().build < min_build)

    def run(ctx):
        if _unsupported():
            return Result(SKIP, "Não se aplica a esta versão do Windows")
        if need_existing and all(reg_get(r, p, n) is None for r, p, n, _a, _v in entries):
            return Result(SKIP, "Este PC não expõe essa configuração (hardware/driver sem suporte)")
        revert = ctx.choice != 0
        key = run.tweak_key
        saved = backup_load() if key else {}
        mine = dict(saved.get(key, {})) if key else {}
        ok, errs = 0, []
        for root, path, name, a, r in entries:
            ident = f"{root}\\{path}\\{name}"
            try:
                if not revert:
                    if key and ident not in mine:
                        cur = reg_get(root, path, name)
                        mine[ident] = _MISSING if cur is None else cur
                    reg_set(root, path, name, a)
                    ctx.log("info", "  {}\\{} : {} = {}".format(root, path, name, a))
                else:
                    prev = mine.get(ident, None)
                    if prev is not None and str(prev) != str(a):        # restaura o valor que o usuário tinha
                        if prev == _MISSING:
                            reg_delete(root, path, name)
                            ctx.log("info", "  {}\\{} : {} apagado (como antes)".format(root, path, name))
                        else:
                            reg_set(root, path, name, prev)
                            ctx.log("info", "  {}\\{} : {} = {} (valor anterior)".format(root, path, name, prev))
                    elif r is None:
                        reg_delete(root, path, name)
                        ctx.log("info", "  {}\\{} : {} apagado".format(root, path, name))
                    else:
                        reg_set(root, path, name, r)
                        ctx.log("info", "  {}\\{} : {} = {}".format(root, path, name, r))
                ok += 1
            except OSError as e:
                errs.append("{}\\{}\\{}: {}".format(root, path, name, getattr(e, "strerror", e)))
        if key and not errs:
            if revert:
                saved.pop(key, None)
            else:
                saved[key] = mine
            backup_save(saved)
        broadcast_settings()
        verb = "revertido(s)" if revert else "ajustado(s)"
        if errs and not ok:
            return Result(FAIL, "Não consegui alterar o registro", full="\n".join(errs))
        if errs:
            return Result(WARN, f"{ok} valor(es) {verb}, {len(errs)} com erro", full="\n".join(errs))
        return Result(OK, f"{ok} valor(es) de registro {verb}")

    def detect(cache=None):
        if _unsupported():
            return "unknown"
        vals = [reg_get(rt, p, n) for rt, p, n, _a, _r in entries]
        if need_existing and all(v is None for v in vals):
            return "unknown"
        hits = [v is not None and str(v) == str(e[3]) for v, e in zip(vals, entries)]
        return "on" if all(hits) else ("off" if not any(hits) else "partial")

    run.detect, run.entries, run.tweak_key = detect, entries, None
    return run


def run_ps(ctx, script, extra_env=None):
    env_ = dict(os.environ)
    env_.update(extra_env or {})
    return run_cmd(ctx, PS_BASE + [script], env=env_)


# ---- Atualizar programas (winget) ----------------------------------------------
def _winget_noise(text):
    t = text.strip()
    return (not t) or bool(re.fullmatch(r"[-\\|/]+", t)) or bool(re.search(r"[█▒░▓]", t))


def run_winget(ctx):
    exe = shutil.which("winget") or os.path.join(LOCALAPPDATA, "Microsoft", "WindowsApps", "winget.exe")
    if not exe or not os.path.exists(exe):
        return Result(WARN, "winget não encontrado (instale/atualize o 'Instalador de Aplicativo' na Microsoft Store)")
    rc, lines = run_cmd(ctx, [exe, "upgrade", "--all", "--silent", "--accept-package-agreements",
                              "--accept-source-agreements"], encoding="utf-8", noise=_winget_noise)
    if rc is None:
        return Result(FAIL, "Não foi possível executar o winget", full=tail(lines, 3))
    txt = strip_accents(" ".join(lines))
    done = len(re.findall(r"successfully installed|instalado com exito", txt))
    if (rc & 0xFFFFFFFF) == 0x8A15002B or "no installed package found" in txt:
        return Result(OK, "Todos os programas já estão atualizados")
    if rc == 0:
        return Result(OK, f"Atualização concluída ({done} pacote(s) atualizado(s))", full=tail(lines, 8))
    return Result(WARN, f"winget terminou com código 0x{rc & 0xFFFFFFFF:08X}: algum programa pode não ter atualizado "
                        f"({done} atualizado(s)). Feche os programas abertos e rode de novo.",
                  full="\n".join(lines[-15:]))


# ---- Limpeza de Disco do Windows (cleanmgr) com escolha da unidade --------------
CLEANMGR_HANDLERS = (            # só categorias seguras (nada de Windows.old, Downloads, drivers ou idiomas)
    "Active Setup Temp Folders", "D3D Shader Cache", "Delivery Optimization Files",
    "Diagnostic Data Viewer database files", "Downloaded Program Files", "Internet Cache Files",
    "Old ChkDsk Files", "Recycle Bin", "Setup Log Files", "System error memory dump files",
    "System error minidump files", "Temporary Files", "Temporary Setup Files", "Thumbnail Cache",
    "Update Cleanup", "Windows Defender", "Windows Error Reporting Files", "Windows Upgrade Log Files",
)
VOLCACHES = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VolumeCaches"
SAGE_NUM = 99


def fixed_drives():
    out = []
    if IS_WIN:
        try:
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            for i in range(26):
                if mask & (1 << i) and ctypes.windll.kernel32.GetDriveTypeW(f"{chr(65 + i)}:\\") == 3:
                    out.append(chr(65 + i))
        except Exception:
            pass
    return out


def drive_choices():
    sysl = SYSDRIVE[:1].upper()
    drives = sorted(fixed_drives(), key=lambda l: (l != sysl, l))
    return tuple(f"{l}:  (disco do sistema)" if l == sysl else f"{l}:" for l in drives)


def cleanmgr_flags(enable):
    import winreg
    n = 0
    name = "StateFlags%04d" % SAGE_NUM
    for h in CLEANMGR_HANDLERS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, VOLCACHES + "\\" + h, 0,
                                winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                if enable:
                    winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 2)
                else:
                    try:
                        winreg.DeleteValue(k, name)
                    except FileNotFoundError:
                        pass
                n += 1
        except OSError:
            pass
    return n


def run_cleanmgr(ctx):
    letter = (ctx.choice_text[:1] or SYSDRIVE[:1]).upper()
    root = f"{letter}:\\"
    exe = os.path.join(WINDIR, "System32", "cleanmgr.exe")
    if not os.path.exists(exe):
        return Result(WARN, "cleanmgr.exe não encontrado neste Windows")
    try:
        free0 = shutil.disk_usage(root).free
    except OSError:
        return Result(FAIL, f"Não consegui acessar o disco {letter}:")
    ctx.log("info", f"  Disco escolhido: {letter}:")
    hr = ctypes.windll.shell32.SHEmptyRecycleBinW(None, root, 0x7) & 0xFFFFFFFF      # Lixeira só desse disco
    if hr not in (0, 0x8000FFFF):
        ctx.log("warn", f"  Lixeira de {letter}: retornou 0x{hr:08X}")
    n = cleanmgr_flags(True)
    ctx.log("info", f"  {n} categoria(s) seguras marcadas na Limpeza de Disco")
    try:
        ctx.status("Limpeza de Disco do Windows em andamento … (uma janela de progresso pode aparecer)")
        rc, lines = run_cmd(ctx, [exe, "/d", letter, f"/sagerun:{SAGE_NUM}"])
    finally:
        cleanmgr_flags(False)                   # deixa o registro como estava
    if rc is None:
        return Result(FAIL, "Não foi possível executar o cleanmgr", full=tail(lines, 3))
    freed = max(0, shutil.disk_usage(root).free - free0)
    msg = f"Disco {letter}: {fmt_size(freed)} liberado(s)"
    if rc != 0:
        return Result(WARN, msg + f" (cleanmgr retornou {rc})", freed=freed)
    return Result(OK, msg, freed=freed)


# ---- Energia ---------------------------------------------------------------------
GUID_RE = re.compile(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})")
POWER_PLANS = (("e9a42b02-d5df-448d-aa00-03f14749eb61", "Desempenho máximo"),
               ("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "Alto desempenho"),
               ("381b4222-f694-41f0-9685-ff5bb260df2e", "Equilibrado"))
SUB_USB, USB_SELSUSP = "2a737441-1930-4402-8d77-b2bebba308a3", "48e6b7a6-50f5-4782-a5d4-53bb8f07e226"
SUB_PCIE, PCIE_ASPM = "501a4d13-42af-4429-9fd1-a8218c268e20", "ee12f906-d277-404b-b6da-e5fa1a576df5"


def _ensure_plan(ctx, guid):
    rc, lines = run_cmd(ctx, ["powercfg.exe", "/list"], quiet=True)
    if guid in " ".join(lines).lower():
        return guid
    rc, lines = run_cmd(ctx, ["powercfg.exe", "/duplicatescheme", guid, guid])
    if rc == 0:
        return guid
    rc, lines = run_cmd(ctx, ["powercfg.exe", "/duplicatescheme", guid])
    m = GUID_RE.search(" ".join(lines))
    return m.group(1) if rc == 0 and m else None


def _powercfg_current(sub, setting):
    """Valor atual (CA) de uma configuração do plano de energia ativo, ou None."""
    try:
        r = subprocess.run(["powercfg.exe", "/query", "SCHEME_CURRENT", sub, setting], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=20)
        hexes = re.findall(r"0x[0-9a-fA-F]{8}", r.stdout.decode(OEM, "replace"))
        return int(hexes[-2], 16) if len(hexes) >= 2 else None
    except Exception:
        return None


def _detect_power_plan(cache=None):
    try:
        r = subprocess.run(["powercfg.exe", "/getactivescheme"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=20)
        m = GUID_RE.search(r.stdout.decode(OEM, "replace").lower())
    except Exception:
        return "unknown"
    if not m:
        return "unknown"
    g = m.group(1).lower()
    if g in (POWER_PLANS[0][0], POWER_PLANS[1][0]):
        return "on"
    # Outro GUID: pode ser a copia do 'Desempenho maximo' (outro GUID), Economia de energia, plano do fabricante...
    # Decide pelo NOME do plano ativo. Qualquer plano que nao seja de alto desempenho conta como 'nao aplicado'.
    nm = re.search(r"\(([^)]*)\)", r.stdout.decode(OEM, "replace"))
    if nm:
        name = "".join(c for c in unicodedata.normalize("NFD", nm.group(1).lower()) if unicodedata.category(c) != "Mn")
        if any(k in name for k in ("ultimate", "desempenho maximo", "maximo desempenho", "alto desempenho", "high performance")):
            return "on"
    return "off"


def run_power_plan(ctx):
    idx = ctx.choice
    for i in ([idx] + ([1] if idx == 0 else [])):
        guid, label = POWER_PLANS[i]
        real = _ensure_plan(ctx, guid)
        if not real:
            ctx.log("warn", f"  plano '{label}' indisponível neste PC")
            continue
        rc, lines = run_cmd(ctx, ["powercfg.exe", "/setactive", real])
        if rc == 0:
            if i == idx:
                return Result(OK, f"Plano de energia ativo: {label}")
            return Result(WARN, f"Plano ativo: {label} (o 'Desempenho máximo' não está disponível neste PC)")
    return Result(FAIL, "Não consegui ativar o plano de energia (PCs com 'Modern Standby' podem restringir planos)")


def make_powercfg_run(sub, setting, values, label):
    def run(ctx):
        v = values[min(ctx.choice, len(values) - 1)]
        ac_ok = False
        for flag in ("/setacvalueindex", "/setdcvalueindex"):
            rc, lines = run_cmd(ctx, ["powercfg.exe", flag, "SCHEME_CURRENT", sub, setting, v])
            if flag == "/setacvalueindex":
                ac_ok = (rc == 0)
                if not ac_ok:
                    return Result(FAIL, f"Não consegui ajustar: {label}", full=tail(lines, 4))
        run_cmd(ctx, ["powercfg.exe", "/setactive", "SCHEME_CURRENT"], quiet=True)
        return Result(OK, f"{label}: ajustado no plano de energia ativo")
    def detect(cache=None):
        ac = _powercfg_current(sub, setting)
        return "unknown" if ac is None else ("on" if ac == int(values[0]) else "off")
    run.detect = detect
    return run


PS_USBPWR = (
    "$t = ($env:MW_ENABLE -eq 'true'); $n=0; $tot=0; "
    "Get-WmiObject MSPower_DeviceEnable -Namespace root\\wmi | Where-Object { $_.InstanceName -like 'USB\\*' } | "
    "ForEach-Object { $tot++; if($_.Enable -ne $t){ $_.Enable=$t; $_.Put() | Out-Null; $n++ } }; "
    "Write-Output ('MWCOUNT=' + $n + ';MWTOTAL=' + $tot)")
PS_NETPWR = (
    "$t = ($env:MW_ENABLE -eq 'true'); $n=0; $tot=0; "
    "$ids = @(Get-NetAdapter -Physical | ForEach-Object { $_.PnPDeviceID }); "
    "Get-WmiObject MSPower_DeviceEnable -Namespace root\\wmi | ForEach-Object { $inst = $_.InstanceName; "
    "foreach($id in $ids){ if($id -and $inst -like ($id + '*')){ $tot++; "
    "if($_.Enable -ne $t){ $_.Enable=$t; $_.Put() | Out-Null; $n++ } } } }; "
    "Write-Output ('MWCOUNT=' + $n + ';MWTOTAL=' + $tot)")


def make_wmi_power_run(script, what):
    def run(ctx):
        rc, lines = run_ps(ctx, script, {"MW_ENABLE": "false" if ctx.choice == 0 else "true"})
        m = re.search(r"MWCOUNT=(\d+);MWTOTAL=(\d+)", " ".join(lines))
        if not m:
            return Result(FAIL, f"Não consegui alterar a energia ({what})", full="\n".join(lines[-8:]))
        n, tot = int(m.group(1)), int(m.group(2))
        if tot == 0:
            return Result(WARN, f"Nenhum dispositivo ({what}) com gerenciamento de energia encontrado")
        verb = "desativada" if ctx.choice == 0 else "reativada"
        return Result(OK, f"Economia de energia {verb} em {n} de {tot} dispositivo(s) ({what}); "
                          "dispositivos novos voltam ao padrão do Windows")
    which = "usb" if what == "USB" else "net"

    def detect(cache=None):
        lst = ((cache or {}).get("ps") or {}).get(which)
        if not isinstance(lst, list) or not lst:
            return "unknown"
        return "on" if not any(lst) else ("off" if all(lst) else "partial")
    run.detect = detect
    return run


# ---- Desempenho / sistema ---------------------------------------------------------
class ANIMATIONINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]


def _spi_ptr_bool(action, on):                  # BOOL passado em pvParam
    return bool(ctypes.windll.user32.SystemParametersInfoW(action, 0, ctypes.c_void_p(1 if on else 0), 3))


def _detect_visualfx(cache=None):
    v = reg_get(CU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", "VisualFXSetting")
    return "on" if v == 3 else "off"


def run_visualfx(ctx):
    """Opções de Desempenho no modo 'Personalizado': só 4 efeitos marcados (ou volta ao padrão do Windows).

    Ficam MARCADOS: mostrar conteúdo da janela ao arrastar; mostrar miniaturas em vez de ícones;
    usar fontes de tela com cantos arredondados; usar sombras subjacentes nos rótulos de ícones da área de trabalho.
    Todo o resto (animações, esmaecimentos, sombras sob janelas, Peek, etc.) fica DESMARCADO.
    """
    custom = ctx.choice == 0
    on = not custom                                  # no padrão do Windows, todos os efeitos ficam ligados
    effects = ((0x1003, "menus animados"), (0x1005, "caixas de combinação animadas"),
               (0x1007, "rolagem suave de listas"), (0x1013, "menus com fade"), (0x1015, "fade ao selecionar"),
               (0x1017, "dicas animadas"), (0x1019, "dicas com fade"), (0x101B, "sombra do ponteiro"),
               (0x1025, "sombras sob janelas"), (0x1043, "animação de controles"))
    bad = []
    if on:
        _spi_ptr_bool(0x103F, True)                  # chave geral de efeitos de interface
    for code, label in effects:
        if not _spi_ptr_bool(code, on):
            bad.append(label)
    ai = ANIMATIONINFO(ctypes.sizeof(ANIMATIONINFO), 1 if on else 0)                 # minimizar/maximizar
    if not ctypes.windll.user32.SystemParametersInfoW(0x0049, ctypes.sizeof(ai), ctypes.byref(ai), 3):
        bad.append("animação de minimizar/maximizar")
    if not on:
        _spi_ptr_bool(0x103F, False)
    # --- os efeitos que ficam LIGADOS nos dois modos ---
    ctypes.windll.user32.SystemParametersInfoW(0x0025, 1, None, 3)                   # conteúdo da janela ao arrastar
    ctypes.windll.user32.SystemParametersInfoW(0x004B, 1, None, 3)                   # suavizar fontes de tela
    ctypes.windll.user32.SystemParametersInfoW(0x200B, 0, ctypes.c_void_p(2), 3)     # ... no estilo ClearType
    v = 1 if on else 0
    base = r"Software\Microsoft\Windows\CurrentVersion"
    regs = [
        (CU, base + r"\Explorer\VisualEffects", "VisualFXSetting", 3 if custom else 0),   # 3 = Personalizado, 0 = Windows escolhe
        (CU, base + r"\Explorer\Advanced", "IconsOnly", 0),                 # LIGADO: miniaturas em vez de ícones
        (CU, base + r"\Explorer\Advanced", "ListviewShadow", 1),            # LIGADO: sombras nos rótulos dos ícones
        (CU, r"Control Panel\Desktop", "DragFullWindows", "1"),             # LIGADO: conteúdo ao arrastar
        (CU, base + r"\Explorer\Advanced", "TaskbarAnimations", v),
        (CU, base + r"\Explorer\Advanced", "ListviewAlphaSelect", v),       # retângulo de seleção translúcido
        (CU, r"Software\Microsoft\Windows\DWM", "EnableAeroPeek", v),
        (CU, r"Software\Microsoft\Windows\DWM", "AlwaysHibernateThumbnails", v),   # salvar miniaturas da barra de tarefas
        (CU, r"Control Panel\Desktop\WindowMetrics", "MinAnimate", str(v)),
    ]
    if not custom:                                   # "voltar ao padrão" também religa a transparência
        regs.append((CU, base + r"\Themes\Personalize", "EnableTransparency", 1))
    for root, path, name, val in regs:
        try:
            reg_set(root, path, name, val)
        except OSError as e:
            bad.append(f"{name}: {getattr(e, 'strerror', e)}")
    broadcast_settings()
    if custom:
        ok_msg = ("Efeitos visuais: só 4 ligados (conteúdo ao arrastar, miniaturas, fontes suaves, sombras nos rótulos); "
                  "o resto desligado")
    else:
        ok_msg = "Efeitos visuais: padrão do Windows restaurado (todos ligados, 'Deixar o Windows escolher')"
    if bad:
        return Result(WARN, f"{ok_msg} — mas {len(bad)} item(ns) não puderam ser alterados", full="\n".join(bad))
    return Result(OK, ok_msg)


def _detect_menu_delay(cache=None):
    v = reg_get(CU, r"Control Panel\Desktop", "MenuShowDelay")
    try:
        return "on" if v is not None and int(v) < 400 else "off"
    except ValueError:
        return "unknown"


def run_menu_delay(ctx):
    """MenuShowDelay: tempo (ms) que o Windows espera para abrir um submenu quando o mouse para sobre ele."""
    ms = (0, 100, 400)[min(ctx.choice, 2)]
    reg_set(CU, r"Control Panel\Desktop", "MenuShowDelay", str(ms))
    applied = bool(ctypes.windll.user32.SystemParametersInfoW(0x006B, ms, None, 3))        # SPI_SETMENUSHOWDELAY
    msg = f"Atraso dos submenus: {ms} ms" + (" (padrão do Windows)" if ms == 400 else "")
    return Result(OK if applied else WARN, msg + ("" if applied else " · entra em vigor após sair e entrar no Windows"))


def _detect_mouse(cache=None):
    vals = [reg_get(CU, r"Control Panel\Mouse", n) for n in ("MouseSpeed", "MouseThreshold1", "MouseThreshold2")]
    return "on" if all(str(v) == "0" for v in vals) else "off"


def run_mouse(ctx):
    off = ctx.choice == 0
    speed, t1, t2 = (0, 0, 0) if off else (1, 6, 10)
    for name, val in (("MouseSpeed", str(speed)), ("MouseThreshold1", str(t1)), ("MouseThreshold2", str(t2))):
        reg_set(CU, r"Control Panel\Mouse", name, val)
    arr = (ctypes.c_int * 3)(t1, t2, speed)
    applied = bool(ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 3))
    msg = "Aceleração do ponteiro desativada (movimento 1:1)" if off else "Aceleração do ponteiro reativada (padrão)"
    return Result(OK if applied else WARN, msg + ("" if applied else " · entra em vigor após sair e entrar no Windows"))


def make_service_run(name):
    def run(ctx):
        if ctx.choice == 0:
            rc, lines = run_cmd(ctx, ["sc.exe", "config", name, "start=", "disabled"])
            if rc != 0:
                return Result(FAIL, f"Não consegui desativar o serviço {name} (código {rc})", full=tail(lines, 4))
            run_cmd(ctx, ["sc.exe", "stop", name], quiet=True)               # 1062 = já estava parado
            return Result(OK, f"Serviço {name} desativado e parado")
        rc, lines = run_cmd(ctx, ["sc.exe", "config", name, "start=", "auto"])
        if rc != 0:
            return Result(FAIL, f"Não consegui reativar o serviço {name} (código {rc})", full=tail(lines, 4))
        run_cmd(ctx, ["sc.exe", "start", name], quiet=True)
        return Result(OK, f"Serviço {name} reativado (Automático)")
    def detect(cache=None):
        v = reg_get(LM, "SYSTEM\\CurrentControlSet\\Services\\" + name, "Start")
        return "unknown" if v is None else ("on" if v == 4 else "off")
    run.detect = detect
    return run


def make_sched_run(task_path):
    def run(ctx):
        flag = "/Disable" if ctx.choice == 0 else "/Enable"
        rc, lines = run_cmd(ctx, ["schtasks.exe", "/Change", "/TN", task_path, flag])
        if rc == 0:
            return Result(OK, ("Tarefa agendada desativada: " if ctx.choice == 0 else "Tarefa agendada reativada: ")
                          + task_path)
        return Result(WARN, "Não consegui alterar a tarefa agendada (ela pode não existir neste Windows): " + task_path,
                      full=tail(lines, 4))
    which = "winsat" if "WinSAT" in task_path else "defrag"

    def detect(cache=None):
        st = str(((cache or {}).get("ps") or {}).get(which) or "")
        return "unknown" if not st else ("on" if st.lower() == "disabled" else "off")
    run.detect = detect
    return run


def _detect_recall(cache=None):
    v = reg_get(LM, r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI", "DisableAIDataAnalysis")
    return "on" if v == 1 else "off"


def run_recall(ctx):
    disable = ctx.choice == 0
    pol = r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI"
    for root in (LM, CU):
        if disable:
            reg_set(root, pol, "DisableAIDataAnalysis", 1)
        else:
            reg_delete(root, pol, "DisableAIDataAnalysis")
    if not disable:
        return Result(OK, "Política removida (a feature Recall, se foi desinstalada, não é reinstalada por aqui)")
    rc, lines = run_cmd(ctx, ["dism.exe", "/Online", "/Get-FeatureInfo", "/FeatureName:Recall"], quiet=True)
    if rc != 0:
        return Result(OK, "Política aplicada; o recurso Recall não existe neste Windows/PC")
    rc, lines = run_cmd(ctx, ["dism.exe", "/Online", "/Disable-Feature", "/FeatureName:Recall", "/NoRestart"])
    if rc in (0, 3010):
        return Result(OK, "Recall desativado (política + recurso removido)")
    return Result(WARN, "Política aplicada, mas não consegui remover o recurso Recall", full="\n".join(lines[-8:]))


def _detect_classic_menu(cache=None):
    if not IS_WIN or sys.getwindowsversion().build < 22000:
        return "unknown"
    return "on" if reg_get(CU, r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32", "") is not None else "off"


def run_classic_menu(ctx):
    if not IS_WIN or sys.getwindowsversion().build < 22000:
        return Result(SKIP, "Só vale para o Windows 11")
    import winreg
    base = r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
    if ctx.choice == 0:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, base + r"\InprocServer32", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "")
        return Result(OK, "Menu de contexto clássico ativado")
    for sub in (base + r"\InprocServer32", base):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
        except FileNotFoundError:
            pass
    return Result(OK, "Menu de contexto do Windows 11 restaurado")


_UGP = r"Software\Microsoft\DirectX\UserGpuPreferences"


def _ugp_parse(txt):
    return dict(p.split("=", 1) for p in (txt or "").split(";") if "=" in p)


def run_windowed_opt(ctx):
    """Liga/desliga SwapEffectUpgradeEnable sem apagar as outras flags que o Windows guarda nessa mesma chave."""
    d = _ugp_parse(reg_get(CU, _UGP, "DirectXUserGlobalSettings"))
    if ctx.choice == 0:
        d["SwapEffectUpgradeEnable"] = "1"
    else:
        d.pop("SwapEffectUpgradeEnable", None)
    if d:
        reg_set(CU, _UGP, "DirectXUserGlobalSettings", "".join(f"{k}={v};" for k, v in d.items()))
    else:
        reg_delete(CU, _UGP, "DirectXUserGlobalSettings")
    return Result(OK, "Otimizações para jogos em janela " + ("ativadas" if ctx.choice == 0 else "desativadas (padrão)"))


run_windowed_opt.detect = lambda cache=None: ("on" if _ugp_parse(reg_get(CU, _UGP, "DirectXUserGlobalSettings")).get(
    "SwapEffectUpgradeEnable") == "1" else "off")


# ---- DNS (Cloudflare) -----------------------------------------------------------
DNS_SETS = (
    "1.1.1.1,1.0.0.1,2606:4700:4700::1111,2606:4700:4700::1001",
    "1.1.1.2,1.0.0.2,2606:4700:4700::1112,2606:4700:4700::1002",
    "1.1.1.3,1.0.0.3,2606:4700:4700::1113,2606:4700:4700::1003",
    "8.8.8.8,8.8.4.4,2001:4860:4860::8888,2001:4860:4860::8844",
    "AUTO",
)
PS_DNS = (
    "$ads = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' }); "
    "if($ads.Count -eq 0){ Write-Output 'MWNONE=1'; exit 0 }; "
    "foreach($a in $ads){ try { "
    "if($env:MW_DNS -eq 'AUTO'){ Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ResetServerAddresses -ErrorAction Stop } "
    "else { Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ServerAddresses ($env:MW_DNS -split ',') -ErrorAction Stop }; "
    "Write-Output ('MWOK=' + $a.Name) } catch { Write-Output ('MWFAIL=' + $a.Name + ': ' + $_.Exception.Message) } }; "
    "Clear-DnsClientCache")


def _detect_dns(cache=None):
    lst = ((cache or {}).get("ps") or {}).get("dns")
    if not isinstance(lst, list) or not lst:
        return "unknown"
    return "on" if any(str(x).startswith(("1.1.1.1", "1.1.1.2", "1.1.1.3", "8.8.8.8")) for x in lst) else "off"


def run_dns_set(ctx):
    sel = DNS_SETS[min(ctx.choice, len(DNS_SETS) - 1)]
    rc, lines = run_ps(ctx, PS_DNS, {"MW_DNS": sel})
    oks = [l[5:] for l in lines if l.startswith("MWOK=")]
    fails = [l[7:] for l in lines if l.startswith("MWFAIL=")]
    if any(l.startswith("MWNONE") for l in lines):
        return Result(WARN, "Nenhuma placa de rede física conectada no momento")
    what = "DNS automático (DHCP)" if sel == "AUTO" else "DNS " + sel.split(",")[0] + (" (Google)" if sel.startswith("8.8.8.8,") else " (Cloudflare)")
    if not oks:
        return Result(FAIL, "Não consegui alterar o DNS", full="\n".join(fails or lines) or f"PowerShell retornou {rc}")
    if fails:
        return Result(WARN, f"{what} em: {', '.join(oks)} · falhou em outras", full="\n".join(fails))
    return Result(OK, f"{what} aplicado em: {', '.join(oks)}")


# ----------------------------------------------------------------------------
# Catálogo de tarefas
# ----------------------------------------------------------------------------
@dataclass
class Task:
    key: str
    cat: str
    name: str
    desc: str
    run: Callable
    default: bool = False
    slow: bool = False
    admin: bool = True
    analyzable: bool = False
    presets: Tuple[str, ...] = ()
    choices: Tuple[str, ...] = ()      # opções escolhidas num combo (a 1ª = aplicar)
    tab: str = "manut"                 # "manut", "ajustes" ou "both"
    after: str = ""                    # observação acrescentada quando der OK
    risk: str = "green"                # semáforo: green / yellow / red
    tags: Tuple[str, ...] = ()         # categorias de filtro (Geral, Aparência, Desempenho, Privacidade, Gaming, Rede, GPU)
    recommended: bool = False          # estrela
    revert: bool = False               # cópia que executa a opção de reverter (ver revert_variant)


TASKS = [
    Task("restore", "Proteção", "Criar ponto de restauração",
         "Permite desfazer mudanças do sistema. Falha se a Proteção do Sistema estiver desligada.",
         run_restore_point, presets=("completa",), tab="both"),

    Task("temp_user", "Limpeza", "Temp do usuário (%TEMP%)",
         "Arquivos temporários do seu usuário.",
         make_clean_run([(P(TEMP), "dir", 0)]),
         default=True, admin=False, analyzable=True, presets=("rapida", "completa")),
    Task("temp_win", "Limpeza", "Temp do Windows (C:\\Windows\\Temp)",
         "Arquivos temporários do sistema.",
         make_clean_run([(P(WINDIR, "Temp"), "dir", 0)]),
         default=True, analyzable=True, presets=("rapida", "completa")),
    Task("recycle", "Limpeza", "Esvaziar Lixeira",
         "Esvazia a Lixeira de todos os discos fixos.",
         run_recycle, default=True, admin=False, analyzable=True, presets=("rapida", "completa")),
    Task("wu_cache", "Limpeza", "Cache do Windows Update",
         "Apaga SoftwareDistribution\\Download (o Windows baixa de novo se precisar). Pausa e religa os serviços sozinho.",
         make_clean_run([(P(WINDIR, "SoftwareDistribution", "Download"), "dir", 0)], services=("wuauserv", "bits")),
         default=True, analyzable=True, presets=("completa",)),
    Task("do_cache", "Limpeza", "Cache de Otimização de Entrega",
         "Cache do Delivery Optimization (compartilhamento de atualizações).",
         make_clean_run([(P(WINDIR, "ServiceProfiles", "NetworkService", "AppData", "Local", "Microsoft",
                            "Windows", "DeliveryOptimization", "Cache"), "dir", 0)], services=("dosvc",)),
         default=True, analyzable=True, presets=("completa",)),
    Task("wer", "Limpeza", "Relatórios de erro e dumps de memória",
         "Relatórios do WER, CrashDumps, Minidump, MEMORY.DMP e LiveKernelReports.",
         make_clean_run([
             (P(PROGRAMDATA, "Microsoft", "Windows", "WER", "ReportQueue"), "dir", 0),
             (P(PROGRAMDATA, "Microsoft", "Windows", "WER", "ReportArchive"), "dir", 0),
             (P(LOCALAPPDATA, "CrashDumps"), "dir", 0),
             (P(WINDIR, "Minidump"), "dir", 0),
             (P(WINDIR, "LiveKernelReports"), "dir", 0),
             (P(WINDIR, "MEMORY.DMP"), "files", 0)]),
         default=True, analyzable=True, presets=("completa",)),
    Task("thumbs", "Limpeza", "Cache de miniaturas e ícones",
         "O Windows recria sozinho. Alguns arquivos ficam em uso pelo Explorer e são ignorados.",
         make_clean_run([(P(LOCALAPPDATA, "Microsoft", "Windows", "Explorer", "thumbcache_*.db"), "files", 0),
                         (P(LOCALAPPDATA, "Microsoft", "Windows", "Explorer", "iconcache_*.db"), "files", 0)]),
         default=True, admin=False, analyzable=True, presets=("completa",)),
    Task("cbs", "Limpeza", "Logs antigos do Windows (CBS, +7 dias)",
         "Apaga só logs com mais de 7 dias; os recentes ficam para diagnóstico.",
         make_clean_run([(P(WINDIR, "Logs", "CBS", "*.log"), "files", 7)]),
         default=True, analyzable=True, presets=("completa",)),
    Task("prefetch", "Limpeza", "Prefetch",
         "Pode deixar a primeira abertura dos programas um pouco mais lenta. Opcional.",
         make_clean_run([(P(WINDIR, "Prefetch", "*.pf"), "files", 0)]), analyzable=True),
    Task("browsers", "Limpeza", "Cache de Brave / Chrome / Edge / Firefox",
         "Feche os navegadores antes. Não apaga senhas, histórico nem cookies.",
         run_browsers, admin=False, analyzable=True),
    Task("shaders", "Limpeza", "Cache de shaders (DirectX / NVIDIA / AMD)",
         "Recriado pelos jogos; a primeira abertura de cada jogo pode demorar mais.",
         make_clean_run([(P(LOCALAPPDATA, "D3DSCache"), "dir", 0),
                         (P(LOCALAPPDATA, "NVIDIA", "DXCache"), "dir", 0),
                         (P(LOCALAPPDATA, "NVIDIA", "GLCache"), "dir", 0),
                         (P(LOCALAPPDATA, "AMD", "DxCache"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("cache_discord", "Limpeza", "Cache do Discord",
         "Só o cache (imagens, código, GPU). Não apaga mensagens nem login.",
         make_app_cache_run(("Discord.exe",), [(P(APPDATA, "discord", "Cache"), "dir", 0),
                                               (P(APPDATA, "discord", "Code Cache"), "dir", 0),
                                               (P(APPDATA, "discord", "GPUCache"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("cache_spotify", "Limpeza", "Cache do Spotify",
         "Apaga o cache de músicas (pasta Data). Músicas baixadas para ouvir offline ficam intactas.",
         make_app_cache_run(("Spotify.exe",), [
             (P(LOCALAPPDATA, "Spotify", "Data"), "dir", 0),
             (P(LOCALAPPDATA, "Packages", "SpotifyAB.SpotifyMusic_*", "LocalCache", "Spotify", "Data"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("cache_teams", "Limpeza", "Cache do Microsoft Teams (clássico)",
         "Cache, código e GPU do Teams clássico. O Teams novo (Store) não é tratado aqui.",
         make_app_cache_run(("Teams.exe",), [(P(APPDATA, "Microsoft", "Teams", "Cache"), "dir", 0),
                                             (P(APPDATA, "Microsoft", "Teams", "Code Cache"), "dir", 0),
                                             (P(APPDATA, "Microsoft", "Teams", "GPUCache"), "dir", 0),
                                             (P(APPDATA, "Microsoft", "Teams", "blob_storage"), "dir", 0),
                                             (P(APPDATA, "Microsoft", "Teams", "tmp"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("cache_slack", "Limpeza", "Cache do Slack",
         "Cache, código e GPU do Slack. Não apaga conversas nem login.",
         make_app_cache_run(("slack.exe",), [(P(APPDATA, "Slack", "Cache"), "dir", 0),
                                             (P(APPDATA, "Slack", "Code Cache"), "dir", 0),
                                             (P(APPDATA, "Slack", "GPUCache"), "dir", 0),
                                             (P(APPDATA, "Slack", "Service Worker", "CacheStorage"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("cache_steam", "Limpeza", "Cache web do Steam (htmlcache)",
         "Só o cache do navegador interno do Steam. Não mexe em jogos instalados nem em saves.",
         make_app_cache_run(("steam.exe", "steamwebhelper.exe"), [(P(LOCALAPPDATA, "Steam", "htmlcache"), "dir", 0)]),
         admin=False, analyzable=True),
    Task("comp_cleanup", "Limpeza", "Limpeza de componentes do Windows (DISM)",
         "Remove versões antigas de componentes do WinSxS. Demorado.",
         dism_task(["/StartComponentCleanup"], "Componentes antigos limpos"), slow=True),
    Task("cleanmgr", "Limpeza", "Limpeza de Disco do Windows (escolha o disco)",
         "Usa a Limpeza de Disco (cleanmgr) só com categorias seguras e esvazia a Lixeira do disco escolhido. "
         "Não mexe em Windows.old nem na pasta Downloads. Em discos que não são o do sistema há pouco a limpar.",
         run_cleanmgr, slow=True, choices=drive_choices(), presets=("completa",)),

    Task("dns", "Rede", "Limpar cache de DNS",
         "Resolve alguns problemas de acesso a sites.",
         run_dns, default=True, presets=("rapida", "completa")),

    Task("winget", "Atualizações", "Atualizar programas (winget upgrade --all)",
         "Atualiza Brave e os demais programas instalados via winget. Feche os programas abertos antes. Demorado.",
         run_winget, admin=False, slow=True, presets=("completa",)),

    Task("def_update", "Antivírus", "Atualizar assinaturas do Defender",
         "Baixa as definições mais recentes do Microsoft Defender.",
         defender_task(["-SignatureUpdate"], "Assinaturas atualizadas", "Falha ao atualizar assinaturas"),
         default=True, presets=("rapida", "completa")),
    Task("def_quick", "Antivírus", "Verificação rápida de vírus",
         "Varredura rápida do Microsoft Defender.",
         defender_task(["-Scan", "-ScanType", "1"], "Nenhuma ameaça encontrada",
                       "A verificação reportou problema: veja Segurança do Windows > Histórico de proteção"),
         default=True, slow=True, presets=("rapida",)),
    Task("def_full", "Antivírus", "Verificação COMPLETA de vírus",
         "Varre todo o disco. Pode levar de dezenas de minutos a horas.",
         defender_task(["-Scan", "-ScanType", "2"], "Nenhuma ameaça encontrada",
                       "A verificação reportou problema: veja Segurança do Windows > Histórico de proteção"),
         slow=True, presets=("completa",)),

    Task("mrt", "Antivírus", "MRT: verificação completa com remoção",
         "Ferramenta de Remoção de Software Mal-Intencionado da Microsoft (MRT.exe /F:Y). Complementa o Defender. Demorado.",
         run_mrt, slow=True, presets=("completa",)),

    Task("dism_restore", "Reparo", "Reparar imagem do Windows (DISM /RestoreHealth)",
         "Repara a base do sistema usando o Windows Update (precisa de internet). Demorado.",
         dism_task(["/RestoreHealth"], "Imagem do Windows íntegra / reparada"),
         slow=True, presets=("completa",)),
    Task("dism_iso", "Reparo", "Reparar imagem do Windows usando uma ISO (DISM /Source)",
         "Use quando o reparo normal falhar (erro 0x800f081f). Escolha abaixo a ISO do Windows da MESMA versão e idioma do seu PC.",
         run_dism_iso, slow=True),
    Task("sfc", "Reparo", "Verificar arquivos do sistema (SFC)",
         "Procura e repara arquivos de sistema corrompidos. Demorado.",
         run_sfc, slow=True, presets=("completa",)),

    Task("chkdsk", "Disco", "Verificar erros do disco (chkdsk, só leitura)",
         "Varredura online do disco do sistema, sem reiniciar.",
         run_chkdsk, slow=True),
    Task("optimize", "Disco", "Otimizar unidade (TRIM em SSD / desfragmentar HD)",
         "O Windows escolhe o método certo para cada tipo de disco.",
         run_optimize, slow=True),
    Task("ram_ws", "Memória", "Esvaziar Working Sets (RAM)",
         "Tira da RAM as páginas ociosas dos programas abertos. Igual a Empty > Empty Working Sets do RAMMap.",
         make_ram_run([(MEM_EMPTY_WORKING_SETS, "Working Sets")], "Working Sets esvaziados")),
    Task("ram_standby", "Memória", "Esvaziar Standby List (cache de arquivos da RAM)",
         "Libera a memória em espera (cache de arquivos). Igual a Empty > Empty Standby List do RAMMap.",
         make_ram_run([(MEM_PURGE_STANDBY, "Standby List")], "Standby List esvaziada")),
]

# ----------------------------------------------------------------------------
# Ajustes do Windows (aba "Ajustes do Windows"): úteis depois de formatar
# ----------------------------------------------------------------------------
_EXPL = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
_CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
_ON_OFF = ("Aplicar", "Reverter ao padrão do Windows")

_DIAG = [
    (CU, r"Software\Microsoft\Input\TIPC", "Enabled", 0, 1),                                   # melhorar escrita à mão/digitação
    (CU, r"Software\Microsoft\InputPersonalization", "RestrictImplicitInkCollection", 1, 0),
    (CU, r"Software\Microsoft\InputPersonalization", "RestrictImplicitTextCollection", 1, 0),
    (CU, r"Software\Microsoft\InputPersonalization\TrainedDataStore", "HarvestContacts", 0, 1),
    (CU, r"Software\Microsoft\Personalization\Settings", "AcceptedPrivacyPolicy", 0, 1),
    (CU, r"Software\Microsoft\Windows\CurrentVersion\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0, 1),
    (LM, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 0, None),   # dados de diagnóstico opcionais
    (CU, r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 0, None),                  # frequência de comentários: nunca
]
_ADS = ([(CU, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0, 1),
         (CU, _EXPL, "Start_IrisRecommendations", 0, 1),
         (CU, _EXPL, "ShowSyncProviderNotifications", 0, 1),
         (CU, r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", 0, 1)]
        + [(CU, _CDM, n, 0, 1) for n in (
            "ContentDeliveryAllowed", "OemPreInstalledAppsEnabled", "PreInstalledAppsEnabled",
            "SilentInstalledAppsEnabled", "SystemPaneSuggestionsEnabled", "SubscribedContent-310093Enabled",
            "SubscribedContent-338387Enabled", "SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled",
            "SubscribedContent-338393Enabled", "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled",
            "RotatingLockScreenOverlayEnabled")])

# ---- Atalhos de acessibilidade (Aderência/Filtro/Alternância) ----------------
# O valor Flags é um campo de bits: o bit 0x4 liga o atalho de teclado. Os demais bits
# guardam outras preferências e variam de PC para PC, por isso a detecção NÃO compara o
# texto exato (506/122/58): aplicado = bit 0x4 desligado nas três chaves.
STICKY_KEYS = ((r"Control Panel\Accessibility\StickyKeys", "510"),
               (r"Control Panel\Accessibility\Keyboard Response", "126"),
               (r"Control Panel\Accessibility\ToggleKeys", "62"))
STICKY_BIT = 0x4


def sticky_flags_number(value, default):
    """Flags como número; usa o padrão do Windows se o valor estiver ausente/inválido."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return int(default)


def sticky_applied(values):
    """True se o atalho está desativado (bit 0x4 desligado) em todos os valores dados."""
    return all((sticky_flags_number(v, d) & STICKY_BIT) == 0
               for v, (_path, d) in zip(values, STICKY_KEYS))


def sticky_new_value(value, default, applied):
    """Novo Flags preservando os outros bits: aplicado desliga o bit 0x4; reverter religa."""
    n = sticky_flags_number(value, default)
    return str(n & ~STICKY_BIT if applied else n | STICKY_BIT)


def run_sticky(ctx):
    """Desativa (ou reativa) os atalhos mexendo só no bit 0x4 de cada Flags.
    Guarda os valores anteriores no backup, como os demais ajustes de registro."""
    revert = ctx.choice != 0
    key = run_sticky.tweak_key
    saved = backup_load() if key else {}
    mine = dict(saved.get(key, {})) if key else {}
    ok, errs = 0, []
    for path, default in STICKY_KEYS:
        ident = f"{CU}\\{path}\\Flags"
        try:
            cur = reg_get(CU, path, "Flags")
            if not revert and key and ident not in mine:
                mine[ident] = _MISSING if cur is None else cur
            prev = mine.get(ident)
            if revert and prev is not None and prev != _MISSING:
                # volta ao valor exato de antes, se ele tinha o atalho ligado
                novo = str(prev) if (sticky_flags_number(prev, default) & STICKY_BIT) else sticky_new_value(cur, default, False)
            else:
                novo = sticky_new_value(cur, default, not revert)
            reg_set(CU, path, "Flags", novo)
            ctx.log("info", f"  {CU}\\{path} : Flags = {novo}")
            ok += 1
        except OSError as e:
            errs.append(f"{CU}\\{path}\\Flags: {getattr(e, 'strerror', e)}")
    if key and not errs:
        if revert:
            saved.pop(key, None)
        else:
            saved[key] = mine
        backup_save(saved)
    broadcast_settings()
    if errs and not ok:
        return Result(FAIL, "Não foi possível alterar o registro", full="\n".join(errs))
    if errs:
        return Result(WARN, f"{ok} valor(es) ajustado(s), {len(errs)} com erro", full="\n".join(errs))
    return Result(OK, "Atalhos de acessibilidade " + ("reativados" if revert else "desativados"))


def _detect_sticky(cache=None):
    vals = [reg_get(CU, path, "Flags") for path, _d in STICKY_KEYS]
    hits = [(sticky_flags_number(v, d) & STICKY_BIT) == 0 for v, (_p, d) in zip(vals, STICKY_KEYS)]
    return "on" if all(hits) else ("off" if not any(hits) else "partial")


run_sticky.detect, run_sticky.tweak_key = _detect_sticky, None


TWEAKS = [
    # ---- Energia
    Task("power_plan", "Energia", "Plano de energia",
         "Ativa o plano escolhido. O 'Desempenho máximo' é criado se ainda não existir (alguns notebooks não permitem).",
         run_power_plan, default=True, tab="ajustes",
         choices=("Desempenho máximo (Ultimate Performance)", "Alto desempenho", "Equilibrado (padrão do Windows)")),
    Task("usb_selective", "Energia", "Desativar suspensão seletiva de USB",
         "Evita que portas USB 'adormeçam' (mouse/teclado/pendrive que somem ou atrasam). Vale para o plano ativo.",
         make_powercfg_run(SUB_USB, USB_SELSUSP, ("0", "1"), "Suspensão seletiva de USB"),
         default=True, tab="ajustes", choices=("Desativar", "Reativar (padrão)")),
    Task("usb_power", "Energia", "USB: não desligar dispositivos para economizar energia",
         "Equivale a desmarcar 'Permitir que o computador desligue este dispositivo' em todos os USB no Gerenciador de Dispositivos.",
         make_wmi_power_run(PS_USBPWR, "USB"), default=True, tab="ajustes",
         choices=("Desativar em todos os USB", "Reativar em todos os USB")),
    Task("net_power", "Energia", "Placas de rede: não desligar para economizar energia",
         "Evita quedas/atrasos de Wi-Fi e Ethernet por economia de energia.",
         make_wmi_power_run(PS_NETPWR, "rede"), tab="ajustes",
         choices=("Desativar economia de energia", "Reativar")),
    Task("pcie_aspm", "Energia", "Desligar a economia de energia do PCI Express (ASPM)",
         "Desliga a economia de energia dos slots PCIe (GPU/NVMe) no plano ativo. Mais consumo, menos latência.",
         make_powercfg_run(SUB_PCIE, PCIE_ASPM, ("0", "1"), "PCI Express (ASPM)"), tab="ajustes",
         choices=("Desligar (desempenho)", "Moderado (padrão)")),
    Task("fast_startup", "Energia", "Desativar a inicialização rápida do Windows",
         "Desativar faz o 'Desligar' ser um desligamento completo (resolve vários travamentos e problemas com dual boot).",
         make_reg_run([(LM, r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", 0, 1)]),
         tab="ajustes", choices=("Desativar", "Reativar (padrão)"), after="vale a partir do próximo desligamento"),

    # ---- Desempenho
    Task("visualfx", "Desempenho", "Reduzir os efeitos visuais (Opções de Desempenho)",
         "Modo 'Personalizado': deixa MARCADOS só estes 4 — Mostrar conteúdo da janela ao arrastar; Mostrar miniaturas em "
         "vez de ícones; Usar fontes de tela com cantos arredondados; Usar sombras subjacentes para rótulos de ícones na "
         "área de trabalho. Todo o resto (animações, esmaecimentos, sombras sob janelas, Peek...) fica desmarcado.",
         run_visualfx, default=True, admin=False, tab="ajustes",
         choices=("Só os 4 efeitos marcados (resto desligado)", "Voltar ao padrão do Windows"),
         after="saia e entre no Windows para refletir tudo"),
    Task("menu_delay", "Desempenho", "Reduzir o atraso dos submenus (MenuShowDelay)",
         "Tempo que o Windows espera antes de abrir um submenu quando o mouse para sobre ele (menus do botão direito, "
         "'Enviar para' etc.). O padrão é 400 ms. Não afeta desempenho nem as animações em si, só tira a espera.",
         run_menu_delay, admin=False, tab="ajustes",
         choices=("Instantâneo (0 ms)", "Rápido (100 ms, meio-termo)", "Voltar ao padrão (400 ms)"),
         after="vale nos próximos menus; se não notar, saia e entre no Windows"),
    Task("mouse_accel", "Desempenho", "Desativar a aceleração do ponteiro do mouse",
         "Desativa 'Aprimorar precisão do ponteiro' (movimento 1:1, ideal para jogos).",
         run_mouse, default=True, admin=False, tab="ajustes",
         choices=("Desativar aceleração", "Reativar (padrão)")),
    Task("sysmain", "Desempenho", "Desativar o serviço SysMain (Superfetch)",
         "Desativa e para o SysMain. Em SSD costuma fazer pouca diferença; em HD pode deixar o início dos programas mais lento.",
         make_service_run("SysMain"), default=True, tab="ajustes",
         choices=("Desativar", "Reativar (padrão)")),
    Task("winsat", "Desempenho", "Desativar o WinSAT na Manutenção automática",
         "Desativa a tarefa agendada que mede o desempenho do PC (Maintenance\\WinSAT).",
         make_sched_run("\\Microsoft\\Windows\\Maintenance\\WinSAT"), default=True, tab="ajustes",
         choices=("Desativar", "Reativar (padrão)")),
    Task("defrag_sched", "Desempenho", "Desativar a otimização/desfragmentação agendada",
         "Desativa a tarefa ScheduledDefrag. Em SSD o Windows continua enviando TRIM ao apagar arquivos; "
         "em HD, considere manter ativa.",
         make_sched_run("\\Microsoft\\Windows\\Defrag\\ScheduledDefrag"), default=True, tab="ajustes",
         choices=("Desativar", "Reativar (padrão)")),
    Task("game_dvr", "Desempenho", "Desativar a captura em segundo plano do Xbox Game Bar (Game DVR)",
         "Desativa a gravação em segundo plano, que pode custar FPS.",
         make_reg_run([(CU, r"System\GameConfigStore", "GameDVR_Enabled", 0, 1),
                       (CU, r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0, 1),
                       (LM, r"SOFTWARE\Policies\Microsoft\Windows\GameDVR", "AllowGameDVR", 0, None)]),
         tab="ajustes", choices=_ON_OFF),

    # ---- Privacidade
    Task("diag", "Privacidade", "Desativar diagnóstico e comentários (as 3 opções)",
         "Desliga: dados de diagnóstico opcionais, 'Melhorar escrita à mão e digitação' e 'Experiências personalizadas'; "
         "frequência de comentários = Nunca. O Windows pode mostrar 'gerenciado pela organização'.",
         make_reg_run(_DIAG), default=True, tab="ajustes", choices=("Desativar", "Reverter ao padrão do Windows")),
    Task("recall", "Privacidade", "Desativar o Recall (instantâneos com IA)",
         "Aplica a política que desliga o Recall e remove o recurso, se ele existir neste PC.",
         run_recall, default=True, tab="ajustes",
         choices=("Desativar e remover", "Remover só a política"), after="reinicie o PC para concluir"),
    Task("ads", "Privacidade", "Desativar anúncios, dicas e sugestões",
         "ID de publicidade, sugestões no Iniciar/tela de bloqueio, apps promovidos e pesquisa Bing no Iniciar.",
         make_reg_run(_ADS), admin=False, tab="ajustes", choices=("Desativar", "Reverter ao padrão do Windows")),

    # ---- Rede
    Task("dns_set", "Rede", "Servidor DNS",
         "Aplica nas placas de rede físicas conectadas (IPv4 e IPv6) e limpa o cache de DNS.",
         run_dns_set, default=True, tab="ajustes",
         choices=("Cloudflare (1.1.1.1)", "Cloudflare + bloqueio de malware (1.1.1.2)",
                  "Cloudflare + malware e conteúdo adulto (1.1.1.3)", "Google (8.8.8.8)", "Automático (DHCP) - padrão")),

    # ---- Conforto do Explorer / sistema
    Task("explorer_ext", "Conforto", "Mostrar extensões e arquivos ocultos",
         "Mostra .exe, .pdf etc. e arquivos ocultos no Explorer (arquivos protegidos do sistema continuam ocultos).",
         make_reg_run([(CU, _EXPL, "HideFileExt", 0, 1), (CU, _EXPL, "Hidden", 1, 2)]),
         admin=False, tab="ajustes", choices=("Mostrar", "Ocultar (padrão)")),
    Task("explorer_pc", "Conforto", "Abrir o Explorer em 'Este Computador'",
         "Em vez de Início/Acesso rápido.",
         make_reg_run([(CU, _EXPL, "LaunchTo", 1, None)]), admin=False, tab="ajustes",
         choices=("Este Computador", "Padrão do Windows")),
    Task("classic_menu", "Conforto", "Ativar o menu de contexto clássico (Windows 11)",
         "Volta o menu do botão direito completo, sem o 'Mostrar mais opções'.",
         run_classic_menu, admin=False, tab="ajustes", choices=("Clássico", "Padrão do Windows 11"),
         after="reinicie o PC (ou o Explorer) para valer"),
    Task("sticky", "Conforto", "Desativar atalhos de Aderência/Filtro/Alternância",
         "Acaba com aquele aviso ao apertar Shift 5 vezes (ótimo para jogos).",
         run_sticky,
         admin=False, tab="ajustes", choices=("Desativar", "Reativar (padrão)")),

    # ---- Novos (v2.0): todos com leitura do estado atual e reversão
    Task("taskbar_endtask", "Conforto", "Ativar 'Finalizar tarefa' no botão direito da barra",
         "Adiciona 'Finalizar tarefa' ao menu do botão direito dos apps na barra de tarefas (Windows 11 22H2/23H2 ou mais novo).",
         make_reg_run([(CU, _EXPL + r"\TaskbarDeveloperSettings", "TaskbarEndTask", 1, None)], min_build=22621),
         admin=False, tab="ajustes", choices=_ON_OFF),
    Task("taskbar_left", "Conforto", "Alinhar a barra de tarefas à esquerda",
         "Coloca os ícones da barra de tarefas à esquerda, como no Windows 10 (Windows 11).",
         make_reg_run([(CU, _EXPL, "TaskbarAl", 0, 1)], min_build=22000), admin=False, tab="ajustes",
         choices=_ON_OFF, after="reinicie o Explorer para valer"),
    Task("startup_delay", "Desempenho", "Remover o atraso na inicialização dos apps",
         "Por padrão o Windows espera alguns segundos depois de entrar na área de trabalho antes de abrir os programas de "
         "inicialização. Este ajuste zera essa espera (StartupDelayInMSec = 0), então os apps começam a abrir logo. "
         "Não desativa nenhum programa; ao reverter, o Windows volta a usar o atraso padrão.",
         make_reg_run([(CU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize", "StartupDelayInMSec", 0, None)]),
         admin=False, tab="ajustes", choices=_ON_OFF, after="vale a partir do próximo login no Windows"),
    Task("dark_windows", "Conforto", "Ativar o modo escuro do Windows",
         "Liga o tema escuro para o sistema e para os aplicativos.",
         make_reg_run([(CU, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 0, 1),
                       (CU, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "SystemUsesLightTheme", 0, 1)]),
         admin=False, tab="ajustes", choices=_ON_OFF),
    Task("bsod_detail", "Conforto", "Mostrar detalhes na tela azul",
         "Mostra na tela azul o código de erro e o arquivo que causou o problema (ajuda a diagnosticar).",
         make_reg_run([(LM, r"SYSTEM\CurrentControlSet\Control\CrashControl", "DisplayParameters", 1, None)]),
         tab="ajustes", choices=_ON_OFF),
    Task("game_mode", "Desempenho", "Ativar o Modo de Jogo do Windows",
         "Ativa o Modo de Jogo, que dá prioridade ao jogo em primeiro plano.",
         make_reg_run([(CU, r"Software\Microsoft\GameBar", "AllowAutoGameMode", 1, None),
                       (CU, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1, None)]),
         admin=False, tab="ajustes", choices=_ON_OFF),
    Task("windowed_opt", "Desempenho", "Ativar as otimizações para jogos em janela",
         "Ativa as 'Otimizações para jogos em janela' (melhora latência e FPS em jogos em tela cheia sem bordas).",
         run_windowed_opt, admin=False, tab="ajustes", choices=_ON_OFF),
    Task("hags", "Desempenho", "Ativar o agendamento de GPU acelerado por hardware (HAGS)",
         "Deixa a própria placa de vídeo gerenciar a memória de vídeo. Só aparece se este PC tiver suporte; exige reiniciar.",
         make_reg_run([(LM, r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", 2, 1)], need_existing=True),
         tab="ajustes", choices=_ON_OFF, after="reinicie o PC para valer"),
    Task("bg_apps", "Desempenho", "Desativar apps da Loja em segundo plano",
         "Impede que apps da Microsoft Store rodem em segundo plano (economiza memória, bateria e rede).",
         make_reg_run([(CU, r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
                        "GlobalUserDisabled", 1, 0)]), admin=False, tab="ajustes", choices=_ON_OFF),
    Task("copilot_off", "Privacidade", "Desativar o Copilot",
         "Esconde o botão e desliga o Copilot do Windows pela política (não desinstala nada). Em algumas versões do "
         "Windows 11 o efeito pode variar.",
         make_reg_run([(CU, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 1, None),
                       (CU, _EXPL, "ShowCopilotButton", 0, 1)]),
         admin=False, tab="ajustes", choices=_ON_OFF),
    Task("location_off", "Privacidade", "Desativar o rastreamento de localização",
         "Desliga o serviço de localização do Windows (mapas e clima deixam de saber onde você está).",
         make_reg_run([(LM, r"SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors", "DisableLocation", 1, None)]),
         tab="ajustes", choices=_ON_OFF),
]

# Tags (categorias de filtro) e estrelas
TWEAK_TAGS = {
    "power_plan": ("Desempenho", "Gaming"), "usb_selective": ("Desempenho", "Geral"), "usb_power": ("Desempenho", "Geral"),
    "net_power": ("Rede", "Desempenho"), "pcie_aspm": ("Desempenho", "Gaming", "GPU"), "fast_startup": ("Geral", "Desempenho"),
    "visualfx": ("Desempenho", "Aparência"), "menu_delay": ("Desempenho", "Aparência"), "mouse_accel": ("Gaming", "Desempenho"),
    "sysmain": ("Desempenho",), "winsat": ("Desempenho",), "defrag_sched": ("Desempenho",), "game_dvr": ("Gaming", "Desempenho"),
    "diag": ("Privacidade",), "recall": ("Privacidade",), "ads": ("Privacidade",), "dns_set": ("Rede", "Privacidade"),
    "explorer_ext": ("Geral",), "explorer_pc": ("Geral",), "classic_menu": ("Geral", "Aparência"), "sticky": ("Gaming", "Geral"),
    "taskbar_endtask": ("Geral",), "startup_delay": ("Desempenho", "Geral"), "taskbar_left": ("Geral", "Aparência"), "dark_windows": ("Aparência", "Geral"),
    "bsod_detail": ("Geral",), "game_mode": ("Gaming", "Desempenho"), "windowed_opt": ("Gaming", "Desempenho", "GPU"),
    "hags": ("Desempenho", "Gaming", "GPU"), "bg_apps": ("Desempenho", "Privacidade"), "copilot_off": ("Privacidade", "Desempenho"),
    "location_off": ("Privacidade",),
}
TWEAK_EXTRA_STAR = ("taskbar_endtask", "game_mode", "copilot_off")
TWEAK_FILTERS = ("Geral", "Aparência", "Desempenho", "Privacidade", "Gaming", "Rede", "GPU")
for _t in TWEAKS:
    _t.tags = TWEAK_TAGS.get(_t.key, ("Geral",))
    _t.recommended = _t.default or _t.key in TWEAK_EXTRA_STAR
    if hasattr(_t.run, "tweak_key"):
        _t.run.tweak_key = _t.key
run_power_plan.detect, run_visualfx.detect, run_menu_delay.detect = _detect_power_plan, _detect_visualfx, _detect_menu_delay
run_mouse.detect, run_recall.detect, run_classic_menu.detect, run_dns_set.detect = (
    _detect_mouse, _detect_recall, _detect_classic_menu, _detect_dns)

# ----------------------------------------------------------------------------
# Programas (aba "Programas"): instalar / atualizar / desinstalar via winget
# ----------------------------------------------------------------------------
def winget_exe():
    exe = shutil.which("winget")
    if exe:
        return exe
    cand = os.path.join(LOCALAPPDATA, "Microsoft", "WindowsApps", "winget.exe")
    return cand if os.path.exists(cand) else None


WINGET_JA_OK = (0x8A15002B, 0x8A150061)          # "sem atualização aplicável" / "já instalado"


def run_winget_pkg(ctx, pkg_id, pretty):
    pkg_id = (pkg_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]{1,100}", pkg_id):
        return Result(FAIL, "ID do winget inválido ou vazio")
    exe = winget_exe()
    if not exe:
        return Result(WARN, "winget não encontrado (instale/atualize o 'Instalador de Aplicativo' na Microsoft Store)")
    action = ctx.opts.get("apps_action", "install")
    base = [exe]
    if action == "uninstall":
        args = base + ["uninstall", "-e", "--id", pkg_id, "--silent", "--accept-source-agreements"]
        done = "desinstalado"
    elif action == "upgrade":
        args = base + ["upgrade", "-e", "--id", pkg_id, "--silent", "--accept-source-agreements",
                       "--accept-package-agreements"]
        done = "atualizado"
    else:
        args = base + ["install", "-e", "--id", pkg_id, "--source", "winget", "--silent",
                       "--accept-source-agreements", "--accept-package-agreements"]
        done = "instalado"
    rc, lines = run_cmd(ctx, args, encoding="utf-8", noise=_winget_noise)
    if rc is None:
        return Result(FAIL, f"Não foi possível executar o winget para {pretty}", full=tail(lines, 3))
    code = rc & 0xFFFFFFFF
    txt = strip_accents(" ".join(lines))
    if rc == 0:
        return Result(OK, f"{pretty}: {done} com sucesso", full=tail(lines, 4))
    if action != "uninstall" and (code in WINGET_JA_OK or "already installed" in txt or "ja esta instalado" in txt
                                  or "no available upgrade" in txt or "nenhuma atualizacao" in txt):
        return Result(OK, f"{pretty}: já estava instalado / sem atualização pendente")
    if action == "uninstall" and ("no installed package" in txt or "nenhum pacote instalado" in txt):
        return Result(OK, f"{pretty}: não estava instalado")
    if "no package found" in txt or "nenhum pacote encontrado" in txt:
        return Result(WARN, f"{pretty}: o ID '{pkg_id}' não foi encontrado no winget", full=tail(lines, 4))
    if rc in (3010, 1641):
        return Result(WARN, f"{pretty}: {done}, mas é preciso reiniciar o PC", full=tail(lines, 4))
    return Result(WARN, f"{pretty}: o winget terminou com código 0x{code:08X}", full="\n".join(lines[-12:]))


APPS = [      # (id do winget, nome, categoria, descrição curta, presets)
    ("Brave.Brave", "Brave", "Navegadores", "Navegador rápido com bloqueio de anúncios.", ("essenciais",)),
    ("Google.Chrome", "Google Chrome", "Navegadores", "Navegador do Google.", ()),
    ("Mozilla.Firefox", "Mozilla Firefox", "Navegadores", "Navegador da Mozilla.", ()),
    ("Opera.OperaGX", "Opera GX", "Navegadores", "Navegador voltado a jogos.", ()),
    ("VivaldiTechnologies.Vivaldi", "Vivaldi", "Navegadores", "Navegador muito personalizável.", ()),
    ("TorProject.TorBrowser", "Tor Browser", "Navegadores", "Navegação anônima.", ()),

    ("Discord.Discord", "Discord", "Comunicação", "Voz e chat para comunidades e jogos.", ("gamer",)),
    ("Telegram.TelegramDesktop", "Telegram", "Comunicação", "Mensageiro.", ()),
    ("OpenWhisperSystems.Signal", "Signal", "Comunicação", "Mensageiro focado em privacidade.", ()),
    ("Zoom.Zoom", "Zoom", "Comunicação", "Videochamadas.", ()),
    ("Microsoft.Teams", "Microsoft Teams", "Comunicação", "Reuniões e chat.", ()),
    ("SlackTechnologies.Slack", "Slack", "Comunicação", "Chat de equipes.", ()),

    ("Microsoft.VisualStudioCode", "Visual Studio Code", "Desenvolvimento", "Editor de código.", ("dev",)),
    ("Git.Git", "Git", "Desenvolvimento", "Controle de versão.", ("dev",)),
    ("GitHub.GitHubDesktop", "GitHub Desktop", "Desenvolvimento", "Cliente gráfico do GitHub.", ()),
    ("Python.Python.3.12", "Python 3.12", "Desenvolvimento", "Linguagem Python.", ("dev",)),
    ("OpenJS.NodeJS.LTS", "Node.js LTS", "Desenvolvimento", "JavaScript fora do navegador.", ("dev",)),
    ("Microsoft.WindowsTerminal", "Windows Terminal", "Desenvolvimento", "Terminal moderno.", ("dev",)),
    ("Microsoft.PowerShell", "PowerShell 7", "Desenvolvimento", "PowerShell atual (lado a lado com o 5.1).", ("dev",)),
    ("Docker.DockerDesktop", "Docker Desktop", "Desenvolvimento", "Contêineres (ativa virtualização).", ()),
    ("Postman.Postman", "Postman", "Desenvolvimento", "Testes de API.", ()),
    ("JetBrains.Toolbox", "JetBrains Toolbox", "Desenvolvimento", "Gerenciador das IDEs JetBrains.", ()),
    ("EclipseAdoptium.Temurin.21.JDK", "Java JDK 21 (Temurin)", "Desenvolvimento", "Kit de desenvolvimento Java.", ()),
    ("Notepad++.Notepad++", "Notepad++", "Desenvolvimento", "Editor de texto leve.", ("essenciais", "dev")),

    ("TheDocumentFoundation.LibreOffice", "LibreOffice", "Documentos", "Pacote de escritório gratuito.", ()),
    ("Adobe.Acrobat.Reader.64-bit", "Adobe Acrobat Reader", "Documentos", "Leitor de PDF.", ()),
    ("SumatraPDF.SumatraPDF", "SumatraPDF", "Documentos", "Leitor de PDF/ebooks super leve.", ()),
    ("Obsidian.Obsidian", "Obsidian", "Documentos", "Notas em Markdown.", ()),
    ("Notion.Notion", "Notion", "Documentos", "Notas e projetos.", ()),
    ("ONLYOFFICE.DesktopEditors", "ONLYOFFICE", "Documentos", "Editor compatível com arquivos do Office.", ()),

    ("Valve.Steam", "Steam", "Jogos", "Loja e biblioteca de jogos.", ("gamer",)),
    ("EpicGames.EpicGamesLauncher", "Epic Games Launcher", "Jogos", "Loja da Epic.", ("gamer",)),
    ("GOG.Galaxy", "GOG Galaxy", "Jogos", "Loja/biblioteca GOG.", ()),
    ("Blizzard.BattleNet", "Battle.net", "Jogos", "Launcher da Blizzard.", ()),
    ("ElectronicArts.EADesktop", "EA app", "Jogos", "Launcher da EA.", ()),
    ("Ubisoft.Connect", "Ubisoft Connect", "Jogos", "Launcher da Ubisoft.", ()),
    ("Playnite.Playnite", "Playnite", "Jogos", "Reúne todas as bibliotecas de jogos.", ()),
    ("HeroicGamesLauncher.HeroicGamesLauncher", "Heroic Games Launcher", "Jogos", "Epic/GOG sem o launcher oficial.", ()),

    ("VideoLAN.VLC", "VLC", "Multimídia", "Player que toca quase tudo.", ("essenciais",)),
    ("clsid2.mpc-hc", "MPC-HC", "Multimídia", "Player de vídeo leve.", ()),
    ("OBSProject.OBSStudio", "OBS Studio", "Multimídia", "Gravação e transmissão.", ("gamer",)),
    ("Spotify.Spotify", "Spotify", "Multimídia", "Música.", ()),
    ("Audacity.Audacity", "Audacity", "Multimídia", "Edição de áudio.", ()),
    ("HandBrake.HandBrake", "HandBrake", "Multimídia", "Conversor de vídeo.", ()),
    ("KDE.Krita", "Krita", "Multimídia", "Pintura digital.", ()),
    ("Inkscape.Inkscape", "Inkscape", "Multimídia", "Gráficos vetoriais.", ()),
    ("BlenderFoundation.Blender", "Blender", "Multimídia", "Modelagem 3D e animação.", ()),
    ("ShareX.ShareX", "ShareX", "Multimídia", "Capturas de tela e gravações.", ()),
    ("Gyan.FFmpeg", "FFmpeg", "Multimídia", "Ferramenta de vídeo/áudio por linha de comando.", ()),
    ("yt-dlp.yt-dlp", "yt-dlp", "Multimídia", "Baixar vídeos (linha de comando).", ()),
    ("qBittorrent.qBittorrent", "qBittorrent", "Multimídia", "Cliente de torrent.", ()),

    ("7zip.7zip", "7-Zip", "Utilitários", "Compactador/descompactador.", ("essenciais",)),
    ("RARLab.WinRAR", "WinRAR", "Utilitários", "Compactador.", ()),
    ("voidtools.Everything", "Everything", "Utilitários", "Busca instantânea de arquivos.", ("essenciais",)),
    ("Microsoft.PowerToys", "PowerToys", "Utilitários", "Ferramentas extras da Microsoft.", ("essenciais",)),
    ("Microsoft.Sysinternals.ProcessExplorer", "Process Explorer", "Utilitários", "Gerenciador de processos avançado.", ()),
    ("BleachBit.BleachBit", "BleachBit", "Utilitários", "Limpeza de arquivos.", ()),
    ("Klocman.BulkCrapUninstaller", "Bulk Crap Uninstaller", "Utilitários", "Desinstalador em massa.", ()),
    ("AntibodySoftware.WizTree", "WizTree", "Utilitários", "Mostra o que ocupa espaço no disco.", ()),
    ("CPUID.CPU-Z", "CPU-Z", "Utilitários", "Informações do processador.", ()),
    ("REALiX.HWiNFO", "HWiNFO", "Utilitários", "Sensores e informações de hardware.", ("gamer",)),
    ("TechPowerUp.GPU-Z", "GPU-Z", "Utilitários", "Informações da placa de vídeo.", ()),
    ("CrystalDewWorld.CrystalDiskInfo", "CrystalDiskInfo", "Utilitários", "Saúde de HD/SSD.", ()),
    ("CrystalDewWorld.CrystalDiskMark", "CrystalDiskMark", "Utilitários", "Teste de velocidade de disco.", ()),
    ("Guru3D.Afterburner", "MSI Afterburner", "Utilitários", "Monitoramento e overclock da GPU.", ()),
    ("AutoHotkey.AutoHotkey", "AutoHotkey", "Utilitários", "Automação e atalhos.", ()),
    ("Rufus.Rufus", "Rufus", "Utilitários", "Cria pendrive bootável.", ()),
    ("Ventoy.Ventoy", "Ventoy", "Utilitários", "Pendrive com várias ISOs.", ()),
    ("Balena.Etcher", "balenaEtcher", "Utilitários", "Grava imagens em pendrive/cartão.", ()),
    ("CodeSector.TeraCopy", "TeraCopy", "Utilitários", "Cópia de arquivos mais robusta.", ()),
    ("WinSCP.WinSCP", "WinSCP", "Utilitários", "Transferência SFTP/SCP.", ()),
    ("PuTTY.PuTTY", "PuTTY", "Utilitários", "Cliente SSH.", ()),
    ("WiresharkFoundation.Wireshark", "Wireshark", "Utilitários", "Análise de rede.", ()),
    ("AnyDeskSoftwareGmbH.AnyDesk", "AnyDesk", "Utilitários", "Acesso remoto.", ()),
    ("TeamViewer.TeamViewer", "TeamViewer", "Utilitários", "Acesso remoto.", ()),
    ("Google.GoogleDrive", "Google Drive", "Utilitários", "Sincronização de arquivos.", ()),
    ("Dropbox.Dropbox", "Dropbox", "Utilitários", "Sincronização de arquivos.", ()),

    ("Bitwarden.Bitwarden", "Bitwarden", "Segurança", "Gerenciador de senhas.", ()),
    ("KeePassXCTeam.KeePassXC", "KeePassXC", "Segurança", "Gerenciador de senhas offline.", ()),
    ("Malwarebytes.Malwarebytes", "Malwarebytes", "Segurança", "Verificação de malware.", ()),

    ("Microsoft.VCRedist.2015+.x64", "Visual C++ 2015-2022 (x64)", "Runtimes", "Necessário para muitos programas e jogos.", ("essenciais",)),
    ("Microsoft.VCRedist.2015+.x86", "Visual C++ 2015-2022 (x86)", "Runtimes", "Versão 32 bits.", ("essenciais",)),
    ("Microsoft.DotNet.DesktopRuntime.8", "Runtime .NET 8 (Desktop)", "Runtimes", "Necessário para apps .NET.", ("essenciais",)),
    ("Microsoft.DirectX", "DirectX (runtime)", "Runtimes", "Bibliotecas gráficas para jogos antigos.", ("essenciais",)),
]


def _app_run(pkg_id, pretty):
    return lambda ctx: run_winget_pkg(ctx, pkg_id, pretty)


APP_TASKS = [Task("app_" + i, c, n, d, _app_run(i, n), admin=False, tab="apps", presets=p)
             for i, n, c, d, p in APPS]
APP_TASKS.append(Task("app_custom", "Outro", "Outro programa (ID do winget)",
                      "Digite o ID exato do winget (ex.: Brave.Brave). Descubra com 'winget search nome' ou em winstall.app.",
                      lambda ctx: run_winget_pkg(ctx, ctx.opts.get("custom_id", ""), ctx.opts.get("custom_id", "")),
                      admin=False, tab="apps"))
# Manutenção rápida: tudo que apaga lixo do Windows, incl. Prefetch; sem cache de navegadores/apps/jogos,
# sem DISM/cleanmgr (demorados) e sem Defender/DNS.
RAPIDA_KEYS = ("temp_user", "temp_win", "recycle", "wu_cache", "do_cache", "wer", "thumbs", "cbs", "prefetch")
for _t in TASKS:
    _t.presets = tuple(p for p in _t.presets if p != "rapida") + (("rapida",) if _t.key in RAPIDA_KEYS else ())
ALL_TASKS = TASKS + TWEAKS + APP_TASKS
TASK_BY_KEY = {t.key: t for t in ALL_TASKS}

# ---- semáforo de risco e motivos (consulte aqui para mudar a cor de uma tarefa) ----
RISK_BY_KEY = {}
for _k in ("cache_discord", "cache_spotify", "cache_teams", "cache_slack", "cache_steam", "ram_ws", "ram_standby",
           "hags", "bg_apps", "location_off"):
    RISK_BY_KEY[_k] = "yellow"
for _k in ("recycle", "wu_cache", "prefetch", "browsers", "shaders", "cleanmgr", "winget", "def_full", "dism_restore",
           "dism_iso", "sfc", "optimize", "pcie_aspm", "fast_startup", "sysmain", "defrag_sched", "diag", "dns_set",
           "classic_menu"):
    RISK_BY_KEY[_k] = "yellow"
for _k in ("comp_cleanup", "mrt", "recall"):
    RISK_BY_KEY[_k] = "red"                  # o resto é "green"

RISK_WHY = {
    "hags": "Precisa de placa/driver compatível e de reiniciar; em alguns jogos pode causar instabilidade. Dá para reverter.",
    "bg_apps": "Apps da Loja deixam de atualizar blocos e notificações em segundo plano. Dá para reverter.",
    "location_off": "Mapas, clima e o 'Encontrar meu dispositivo' deixam de saber a localização. Dá para reverter.",
    "ram_ws": "Os programas abertos podem ficar lentos por alguns segundos enquanto recarregam o que precisam. "
              "O Windows já gerencia a RAM; use para liberar memória antes de algo pesado.",
    "ram_standby": "Apaga o cache de arquivos da RAM: o que você usa volta a ser lido do disco (leve lentidão "
                   "no começo). Costuma ajudar mais em jogos/edição que reclamam de pouca memória livre.",
    "cache_discord": "Feche o Discord antes; ele recria o cache e pode abrir um pouco mais devagar na primeira vez.",
    "cache_spotify": "Feche o Spotify antes; o cache é recriado ao ouvir (usa um pouco de internet de novo).",
    "cache_teams": "Feche o Teams antes; ele recria o cache e pode abrir mais devagar na primeira vez.",
    "cache_slack": "Feche o Slack antes; ele recria o cache e pode abrir mais devagar na primeira vez.",
    "cache_steam": "Feche o Steam antes; a loja/biblioteca pode carregar mais devagar na primeira abertura.",
    "recycle": "Esvazia a Lixeira de vez: o que estiver nela não volta.",
    "wu_cache": "Para e religa os serviços do Windows Update; o Windows baixa de novo o que precisar.",
    "prefetch": "A primeira abertura dos programas fica um pouco mais lenta.",
    "browsers": "Feche os navegadores antes; os sites carregam mais devagar na primeira vez.",
    "shaders": "Os jogos recriam o cache; a primeira abertura de cada jogo pode demorar mais.",
    "cleanmgr": "Inclui limpeza de atualizações do Windows e esvazia a Lixeira do disco escolhido.",
    "winget": "Altera programas instalados; alguns podem fechar ou reiniciar durante a atualização.",
    "def_full": "Usa bastante CPU/disco por um bom tempo.",
    "dism_restore": "Repara arquivos do sistema; demora e precisa de internet.",
    "dism_iso": "Repara o sistema com uma fonte externa (ISO). A ISO precisa ser da mesma versão e idioma.",
    "sfc": "Mexe em arquivos do sistema e demora. Evite interromper no meio.",
    "optimize": "Em HD faz desfragmentação (demora); em SSD só TRIM.",
    "pcie_aspm": "Aumenta o consumo de energia (principalmente em notebooks).",
    "fast_startup": "Muda o comportamento do 'Desligar' (o PC liga um pouco mais devagar).",
    "sysmain": "Em HD pode deixar a abertura de programas mais lenta.",
    "defrag_sched": "Em HD a desfragmentação automática faz falta; em SSD é seguro desativar.",
    "diag": "Aplica política de diagnóstico; o Windows pode mostrar 'gerenciado pela organização'.",
    "dns_set": "Troca o DNS das placas de rede. Se algo de rede quebrar, volte para 'Automático'.",
    "classic_menu": "Mexe no registro do usuário; dá para reverter pela opção do item.",
    "comp_cleanup": "Remove versões antigas de componentes: depois não dá para desinstalar atualizações antigas.",
    "mrt": "Remove automaticamente o que o MRT considerar infecção, sem perguntar (pode haver falso positivo).",
    "recall": "Remove um recurso do Windows; para voltar é preciso reinstalar o recurso.",
}
RISK_BY_KEY.update({"app_Docker.DockerDesktop": "yellow", "app_Spotify.Spotify": "yellow", "app_Guru3D.Afterburner": "yellow",
                    "app_Malwarebytes.Malwarebytes": "yellow"})
RISK_WHY.update({
    "app_Docker.DockerDesktop": "Ativa recursos de virtualização (WSL2/Hyper-V) e pode pedir reinicialização.",
    "app_Spotify.Spotify": ("O instalador do Spotify costuma recusar rodar como administrador. Se falhar, instale-o pela "
                            "Microsoft Store ou pelo site oficial." if FROZEN else
                            "O instalador do Spotify costuma recusar rodar como administrador. Se falhar, instale-o "
                            "abrindo este app com --no-elevate."),
    "app_Guru3D.Afterburner": "Mexe em clocks/ventoinhas da placa de vídeo; use com cuidado.",
    "app_Malwarebytes.Malwarebytes": "Instala serviço de proteção em tempo real que pode conviver mal com outro antivírus.",
})
for _t in ALL_TASKS:
    _t.risk = RISK_BY_KEY.get(_t.key, "green")


def run_order(tasks):
    """Ponto de restauração primeiro, depois ajustes (rápidos), a manutenção e, por último, os programas."""
    def phase(t):
        return 0 if t.cat == "Proteção" else (1 if t.tab == "ajustes" else (3 if t.tab == "apps" else 2))
    order = {t.key: i for i, t in enumerate(ALL_TASKS)}                 # por chave: vale também para cópias "reverter"
    return sorted(tasks, key=lambda t: (phase(t), order[t.key]))


# Grupo "Meus pedidos" / "Otimizações recomendadas": lista EXPLÍCITA (os ajustes marcados "Padrão = sim" no catálogo
# original). Ajustes novos NÃO entram aqui automaticamente; as estrelas extras (TWEAK_EXTRA_STAR) também não.
MEUS_PEDIDOS_KEYS = ("power_plan", "usb_selective", "usb_power", "visualfx", "mouse_accel", "sysmain",
                     "winsat", "defrag_sched", "diag", "recall", "dns_set")



def restore_batch_task():
    """Cópia da tarefa 'restore' que só termina OK se o ponto novo for confirmado (usada no lote recomendado)."""
    base = TASK_BY_KEY["restore"]
    return dataclasses.replace(base, name="Criar ponto de restauração (obrigatório neste lote)",
                               run=run_restore_point_verified, admin=True)


# ----------------------------------------------------------------------------
# Interface
# ----------------------------------------------------------------------------
def _app_dir():
    """Pasta do programa: a do .exe quando empacotado; a do script caso contrário."""
    if FROZEN:
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def ico_entries(data):
    """{tamanho: bytes PNG} das imagens de um .ico cujas entradas são PNG."""
    out = {}
    try:
        count = struct.unpack("<H", data[4:6])[0]
        for i in range(count):
            w, _h, _c, _r, _p, _b, size, off = struct.unpack("<BBBBHHII", data[6 + 16 * i: 22 + 16 * i])
            blob = data[off:off + size]
            if blob[:8] == b"\x89PNG\r\n\x1a\n":
                out[w or 256] = blob
    except Exception:
        pass
    return out


def icon_ico_bytes():
    """Conteúdo do .ico: 'shiro_boost.ico' ao lado do programa, se existir; senão, o ícone embutido."""
    data = _read_bytes(os.path.join(_app_dir(), "shiro_boost.ico"))
    if data and data[:4] == b"\x00\x00\x01\x00":
        return data
    return base64.b64decode(ICON_ICO_B64)


# Só o "S" da logo, com fundo transparente (sem o tile preto): usado dentro do app. O tile arredondado fica só como ícone.
LOGO_MARK_B64 = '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'


def logo_mark_png():
    return base64.b64decode(LOGO_MARK_B64)


def icon_png_list():
    """PNGs do ícone da janela, do maior para o menor: 'shiro_boost.png' (se existir) ou os do ícone embutido."""
    data = _read_bytes(os.path.join(_app_dir(), "shiro_boost.png"))
    if data and data[:8] == b"\x89PNG\r\n\x1a\n":
        return [data]
    ents = ico_entries(icon_ico_bytes())
    return [ents[k] for k in sorted(ents, reverse=True)]


# ----------------------------------------------------------------------------
# Varredura de tamanho da limpeza (só leitura; usa o mesmo modo "análise" das tarefas)
# ----------------------------------------------------------------------------
CLEAN_NO_SCAN = ("comp_cleanup", "cleanmgr")      # não há como estimar o tamanho sem executar


class ScanCtx(Ctx):
    """Contexto de análise: sempre dry=True, sem arquivo de log e sem mensagens."""
    def __init__(self, cancel):
        self.q = None
        self.skip = threading.Event()
        self.skip_hooks = []
        self.stop_flag = _StopFlag(self)
        self.dry = True
        self.cancel = cancel
        self.proc = None
        self.current_name = ""
        self.opts = {}
        self.choice = 0
        self.choice_text = ""
        self.log_path = os.devnull
        self._f = None

    def log(self, level, text):
        pass

    def status(self, text):
        pass


def clean_scan_keys():
    return [t.key for t in TASKS if t.cat == "Limpeza"]


def scan_clean_task(key, cancel=None):
    """Mede quanto uma tarefa de limpeza poderia liberar, SEM apagar nada.
    Retorna dict: state ('ok'|'admin'|'noscan'|'error'), bytes, files (-1 = não contado), locked, skipped."""
    t = TASK_BY_KEY[key]
    if key in CLEAN_NO_SCAN:
        return {"state": "noscan", "bytes": 0, "files": 0, "locked": 0, "skipped": 0}
    if t.admin and not IS_ADMIN:
        return {"state": "admin", "bytes": 0, "files": 0, "locked": 0, "skipped": 0}
    try:
        res = t.run(ScanCtx(cancel or threading.Event()))
    except Exception as e:
        return {"state": "error", "bytes": 0, "files": 0, "locked": 0, "skipped": 0, "error": f"{type(e).__name__}: {e}"}
    return {"state": "ok", "bytes": int(res.scan_bytes or 0), "files": int(res.scan_files),
            "locked": int(res.scan_locked or 0), "skipped": int(res.scan_skipped or 0)}


# ----------------------------------------------------------------------------
# Perfis, histórico, inicialização, winget export/import, agendamento, modo --auto
# ----------------------------------------------------------------------------
PROFILE_AUTO_DEFAULT = "Semanal"
DAYS_PT = (("Segunda-feira", "Monday"), ("Terça-feira", "Tuesday"), ("Quarta-feira", "Wednesday"),
           ("Quinta-feira", "Thursday"), ("Sexta-feira", "Friday"), ("Sábado", "Saturday"), ("Domingo", "Sunday"),
           ("Todos os dias", "Daily"))
EXPLORER_TWEAKS = ("visualfx", "classic_menu", "explorer_ext", "explorer_pc", "menu_delay")


def default_profiles():
    semanal = [t.key for t in TASKS if "rapida" in t.presets]
    pos = (["restore", "def_update", "winget"] + [t.key for t in TWEAKS if t.default]
           + [t.key for t in APP_TASKS if "essenciais" in t.presets])
    return {"Semanal": {"keys": semanal, "choices": {}, "apps_action": "install"},
            "Pós-formatação": {"keys": pos, "choices": {}, "apps_action": "install"}}


OLD_SEMANAL_KEYS = ("temp_user", "temp_win", "recycle", "dns", "def_update", "def_quick")     # padrão da v1.5.0


def get_profiles(cfg):
    """Perfis salvos em config.json; na primeira vez cria 'Semanal' e 'Pós-formatação'.
    Se o 'Semanal' ainda for o padrão antigo (v1.5.0), atualiza para a nova Manutenção rápida."""
    profs = cfg.get("profiles")
    if not isinstance(profs, dict) or not profs:
        profs = default_profiles()
        cfg["profiles"] = profs
        save_config(cfg)
    sem = profs.get("Semanal")
    if isinstance(sem, dict) and sorted(sem.get("keys", [])) == sorted(OLD_SEMANAL_KEYS):
        profs["Semanal"] = default_profiles()["Semanal"]
        save_config(cfg)
    return profs


def auto_eligible(keys):
    """Itens de um perfil que podem rodar sozinhos (modo --auto): só Manutenção, nunca 🔴, nunca a ISO."""
    out = [TASK_BY_KEY[k] for k in keys if k in TASK_BY_KEY]
    return run_order([t for t in out if t.tab in ("manut", "both") and t.risk != "red" and t.key != "dism_iso"])


def list_reports():
    """Relatórios salvos (mais recentes primeiro)."""
    seen, items = set(), []
    for d in all_log_dirs():
        for p in glob.glob(os.path.join(glob.escape(d), "relatorio_*.txt")):
            rp = os.path.normcase(os.path.abspath(p))
            if rp in seen:
                continue
            seen.add(rp)
            try:
                m = re.search(r"relatorio_(\d{8})_(\d{6})", os.path.basename(p))
                when = (dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S") if m
                        else dt.datetime.fromtimestamp(os.path.getmtime(p)))
                with open(p, encoding="utf-8", errors="replace") as f:
                    head = f.read(3000)
            except Exception:
                continue
            lines = head.splitlines()
            first = lines[1] if len(lines) > 1 else ""
            kind = "Análise" if "ANÁLISE" in first else ("Agendada" if "agendada" in first.lower() else "Manutenção")
            m2 = re.search(r"^Resumo \.+ (.+)$", head, re.M)
            m3 = re.search(r"^Liberado \(apagado\)\s*(.+)$", head, re.M)
            m4 = re.search(r"^Bytes liberados \.+ (\d+)", head, re.M)
            freed_txt = m3.group(1).strip() if m3 else ""
            items.append({"path": p, "when": when, "kind": kind, "summary": m2.group(1).strip() if m2 else "",
                          "freed": freed_txt, "bytes": int(m4.group(1)) if m4 else parse_size(freed_txt)})
    items.sort(key=lambda i: (i["when"], os.path.basename(i["path"])), reverse=True)   # mesmo segundo: pelo nome (sufixo b, bb…)
    return items


def parse_size(txt):
    """'1.1 GB' -> bytes (inverso do fmt_size); 0 se não entender."""
    m = re.match(r"\s*([\d.,]+)\s*(B|KB|MB|GB|TB)\b", txt or "")
    if not m:
        return 0
    try:
        return int(float(m.group(1).replace(",", ".")) * 1024 ** ("B KB MB GB TB".split().index(m.group(2))))
    except ValueError:
        return 0


def compare_text(runs):
    """Texto de comparação entre execuções de manutenção (mais recente primeiro)."""
    runs = [r for r in runs if r["kind"] != "Análise"]
    if not runs:
        return "Ainda não há execuções de manutenção para comparar."
    last = runs[0]
    t = f"Última ({last['when']:%d/%m %H:%M}): liberou {fmt_size(last['bytes'])}"
    if len(runs) > 1:
        prev = runs[1]
        diff = last["bytes"] - prev["bytes"]
        t += (f"  ·  anterior ({prev['when']:%d/%m}): {fmt_size(prev['bytes'])}  ·  "
              f"{'+' if diff >= 0 else '−'}{fmt_size(abs(diff))} que a anterior")
    recent = runs[:10]
    t += f"  ·  média das últimas {len(recent)}: {fmt_size(sum(r['bytes'] for r in recent) / len(recent))}"
    t += f"  ·  total: {fmt_size(sum(r['bytes'] for r in runs))} em {len(runs)} execução(ões)"
    return t


LOG_PREFIXES = ("analise_", "manutencao_", "auto_", "relatorio_", "ferramenta_", "winget_export_", "winget_import_",
                "agendador_", "explorer_", "reiniciar_", "ram_")


def safe_log_file(path):
    """Só permite apagar arquivos de log/relatório do próprio programa, dentro das pastas de log."""
    n = os.path.basename(path)
    if not (n.startswith(LOG_PREFIXES) and n.endswith((".log", ".txt"))):
        return False
    pasta = os.path.normcase(os.path.abspath(os.path.dirname(path)))
    return pasta in [os.path.normcase(os.path.abspath(d)) for d in all_log_dirs()]


def old_log_files(days):
    """[(caminho, tamanho)] dos logs e relatórios com mais de N dias."""
    cutoff = time.time() - days * 86400
    out = []
    for d in all_log_dirs():
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            p = os.path.join(d, n)
            if not safe_log_file(p):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            if st.st_mtime < cutoff:
                out.append((p, st.st_size))
    return out


def delete_log_files(paths):
    """Apaga os arquivos permitidos. Devolve (quantos, bytes, erros)."""
    n = size = 0
    erros = []
    for p in paths:
        if not safe_log_file(p):
            continue
        try:
            sz = os.path.getsize(p)
            os.remove(p)
            n += 1
            size += sz
        except OSError as e:
            erros.append(str(e))
    return n, size, erros


def read_text_tail(path, max_bytes=400_000):
    """Lê um arquivo de texto (só o final, se for enorme)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
            raw = f.read()
        txt = raw.decode("utf-8", errors="replace")
        return (f"[… arquivo grande: mostrando só o final ({fmt_size(max_bytes)}) …]\n" + txt) if size > max_bytes else txt
    except OSError as e:
        return f"Não foi possível ler {path}: {e}"


# ---- Programas de inicialização -------------------------------------------------
STARTUP_BASE = r"Software\Microsoft\Windows\CurrentVersion"
STARTUP_APPROVED = STARTUP_BASE + r"\Explorer\StartupApproved"


PS_STARTUP_TASKS = r"""
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'
$x = foreach($t in Get-ScheduledTask){
  if($t.TaskPath -like '\Microsoft\*'){ continue }
  $tr = @($t.Triggers | Where-Object { $_.CimClass.CimClassName -in 'MSFT_TaskLogonTrigger','MSFT_TaskBootTrigger' })
  if($tr.Count -eq 0){ continue }
  $a = $t.Actions | Select-Object -First 1
  [pscustomobject]@{ Name=$t.TaskName; Path=$t.TaskPath; State=[string]$t.State;
    Cmd=(([string]$a.Execute + ' ' + [string]$a.Arguments).Trim());
    When=((@($tr | ForEach-Object { if($_.CimClass.CimClassName -like '*Boot*'){'Ao ligar o PC'}else{'Ao entrar'} }) | Select-Object -Unique) -join ', ') }
}
ConvertTo-Json -InputObject @($x) -Compress
"""
PS_STARTUP_SERVICES = r"""
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'
$extra = @($env:MW_EXTRA -split ',' | Where-Object { $_ })
$x = Get-CimInstance Win32_Service | Where-Object { $_.PathName -and (
    ($_.StartMode -eq 'Auto' -and $_.PathName -notmatch '(?i)^"?[a-z]:\\Windows\\' -and
     $_.PathName -notmatch '(?i)\\(Windows Defender|WindowsApps|Microsoft)\\') -or ($extra -contains $_.Name)) } |
  ForEach-Object { [pscustomobject]@{ Name=$_.Name; Display=$_.DisplayName; State=[string]$_.State;
    Mode=[string]$_.StartMode; Delayed=[bool]$_.DelayedAutoStart; Path=[string]$_.PathName } }
ConvertTo-Json -InputObject @($x) -Compress
"""
PS_TASK_TOGGLE = ("$ErrorActionPreference='Stop'; "
                  "if($env:MW_ON -eq '1'){ Enable-ScheduledTask -TaskPath $env:MW_PATH -TaskName $env:MW_NAME | Out-Null } "
                  "else { Disable-ScheduledTask -TaskPath $env:MW_PATH -TaskName $env:MW_NAME | Out-Null }; 'OK'")
PS_SERVICE_MODE = ("$ErrorActionPreference='Stop'; "
                   "if($env:MW_MODE -eq 'Manual'){ Set-Service -Name $env:MW_NAME -StartupType Manual } "
                   "elseif($env:MW_MODE -eq 'Delayed'){ & sc.exe config $env:MW_NAME start= delayed-auto | Out-Null } "
                   "else { Set-Service -Name $env:MW_NAME -StartupType Automatic }; 'OK'")


def list_startup_tasks():
    raw = run_ps_json(PS_STARTUP_TASKS, timeout=90)
    if isinstance(raw, dict):
        raw = [raw]
    rows = [{"name": str(r.get("Name") or ""), "path": str(r.get("Path") or "\\"), "state": str(r.get("State") or ""),
             "cmd": str(r.get("Cmd") or ""), "when": str(r.get("When") or ""),
             "enabled": str(r.get("State") or "").lower() != "disabled"} for r in raw or [] if isinstance(r, dict)]
    rows.sort(key=lambda r: r["name"].lower())
    return rows


def list_startup_services(changed):
    """Serviços de terceiros que iniciam sozinhos + os que o usuário já mudou para Manual (para poder restaurar)."""
    raw = run_ps_json(PS_STARTUP_SERVICES, {"MW_EXTRA": ",".join(changed)}, timeout=90)
    if isinstance(raw, dict):
        raw = [raw]
    rows = []
    for r in raw or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("Name") or "")
        mode = str(r.get("Mode") or "")
        rows.append({"name": name, "display": str(r.get("Display") or name), "state": str(r.get("State") or ""),
                     "mode": mode, "delayed": bool(r.get("Delayed")), "path": str(r.get("Path") or ""),
                     "changed": name in changed, "auto": mode.lower() == "auto"})
    rows.sort(key=lambda r: r["display"].lower())
    return rows


def set_task_enabled(path, name, enable):
    rc, out, err = run_ps_quick(PS_TASK_TOGGLE, {"MW_PATH": path, "MW_NAME": name, "MW_ON": "1" if enable else "0"}, 60)
    if rc != 0 or "OK" not in out:
        raise RuntimeError(err or out or "o PowerShell não confirmou a alteração")
    return True


def set_service_mode(name, mode):
    """mode: 'Manual' | 'Auto' | 'Delayed'."""
    rc, out, err = run_ps_quick(PS_SERVICE_MODE, {"MW_NAME": name, "MW_MODE": mode}, 60)
    if rc != 0 or "OK" not in out:
        raise RuntimeError(err or out or "o PowerShell não confirmou a alteração")
    return True


def _approved_raw(hive, sub, name):
    """Bytes crus do StartupApproved (hive/sub/nome), ou None se não houver registro."""
    import winreg
    root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
    try:
        with winreg.OpenKey(root, STARTUP_APPROVED + "\\" + sub, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            data, _t = winreg.QueryValueEx(k, name)
    except OSError:
        return None
    return bytes(data) if isinstance(data, (bytes, bytearray)) else None


def _approved_state(hive, sub, name):
    """StartupApproved: True = habilitado, False = desativado, None = sem registro."""
    data = _approved_raw(hive, sub, name)
    if data:
        return (data[0] & 1) == 0
    return None


def _approved_backup(sub, name):
    """Estado do StartupApproved nos dois hives, em formato gravável no config.json."""
    out = []
    for hive in ("HKCU", "HKLM"):
        raw = _approved_raw(hive, sub, name)
        out.append({"hive": hive, "sub": sub, "name": name,
                    "data": base64.b64encode(raw).decode("ascii") if raw is not None else None})
    return out


def _approved_apply(entries):
    """Restaura o StartupApproved ao estado guardado (data None = apagar o registro).
    Devolve lista de erros (vazia = tudo certo)."""
    import winreg
    erros = []
    for e in entries or []:
        root = winreg.HKEY_CURRENT_USER if e.get("hive") == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        path = STARTUP_APPROVED + "\\" + str(e.get("sub") or "")
        try:
            if e.get("data") is None:
                try:
                    with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                        winreg.DeleteValue(k, e.get("name"))
                except FileNotFoundError:
                    pass
            else:
                with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                    winreg.SetValueEx(k, e.get("name"), 0, winreg.REG_BINARY,
                                      base64.b64decode(e["data"]))
        except OSError as exc:
            erros.append(str(exc))
    return erros


def list_startup():
    """Itens que iniciam com o Windows: chaves Run (registro) e pastas Inicializar.
    Cada item guarda a origem exata (hive/caminho/tipo ou arquivo) para ligar/desligar
    e para remover com backup restaurável."""
    import winreg
    items = []
    fontes = (("HKCU", winreg.HKEY_CURRENT_USER, STARTUP_BASE + r"\Run", "Run", "Usuário (registro)"),
              ("HKLM", winreg.HKEY_LOCAL_MACHINE, STARTUP_BASE + r"\Run", "Run", "Todos os usuários (registro)"),
              ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run",
               "Run32", "Todos os usuários (32 bits)"))
    for hive, root, path, approved, origin in fontes:
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                i = 0
                while True:
                    try:
                        name, val, typ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    st = _approved_state("HKCU", approved, name)
                    if st is None:
                        st = _approved_state("HKLM", approved, name)
                    items.append({"name": name, "cmd": str(val), "origin": origin, "approved": approved,
                                  "enabled": st is not False, "kind": "registry", "hive": hive,
                                  "key_path": path, "value_name": name, "value": val, "value_type": typ,
                                  "needs_admin": hive == "HKLM"})
        except OSError:
            continue
    pastas = ((os.path.join(APPDATA, "Microsoft", "Windows", "Start Menu", "Programs", "Startup"),
               "Pasta Inicializar (usuário)", False),
              (os.path.join(PROGRAMDATA, "Microsoft", "Windows", "Start Menu", "Programs", "StartUp"),
               "Pasta Inicializar (todos)", True))
    for pasta, origin, needs_admin in pastas:
        try:
            for e in os.scandir(pasta):
                if e.name.lower() == "desktop.ini" or not e.is_file(follow_symlinks=False):
                    continue
                st = _approved_state("HKCU", "StartupFolder", e.name)
                if st is None:
                    st = _approved_state("HKLM", "StartupFolder", e.name)
                items.append({"name": e.name, "cmd": e.path, "origin": origin, "approved": "StartupFolder",
                              "enabled": st is not False, "kind": "folder", "folder": pasta,
                              "file_path": e.path, "needs_admin": needs_admin})
        except OSError:
            continue
    items.sort(key=lambda i: i["name"].lower())
    return items


def set_startup_enabled(item, enabled):
    """Liga/desliga um item (igual ao Gerenciador de Tarefas > Inicializar). Nada é apagado."""
    import winreg
    data = bytes([2 if enabled else 3]) + bytes(11)
    sub = STARTUP_APPROVED + "\\" + item["approved"]
    alvos = [winreg.HKEY_CURRENT_USER]
    if IS_ADMIN and _approved_state("HKLM", item["approved"], item["name"]) is not None:
        alvos.append(winreg.HKEY_LOCAL_MACHINE)
    gravou, erros = False, []
    for root in alvos:
        try:
            with winreg.CreateKeyEx(root, sub, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                winreg.SetValueEx(k, item["name"], 0, winreg.REG_BINARY, data)
            gravou = True
        except OSError as e:
            erros.append(str(e))
    return gravou, "; ".join(erros)


# ---- Remover da inicialização (com backup restaurável) ------------------------
# Remover apaga só a ENTRADA de inicialização (valor da chave Run ou arquivo da pasta
# Inicializar); o programa continua instalado. Antes de apagar, a entrada é guardada
# no config.json (chave "startup_removed") e, no caso de arquivo, o arquivo é movido
# para a pasta de backup ao lado dos logs. Restaurar devolve tudo ao estado anterior,
# incluindo o registro em StartupApproved.
def _startup_backup_dir():
    return os.path.join(os.path.dirname(LOG_DIR), "startup_removed")


def _json_safe_value(value, typ):
    """Valor do registro em formato gravável em JSON: (valor, é_bytes)."""
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(bytes(value)).decode("ascii"), True
    if isinstance(value, (str, int, float)) or value is None:
        return value, False
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value], False
    return str(value), False


def list_removed_startup(cfg=None):
    """Entradas de inicialização removidas e ainda restauráveis (lista do config)."""
    cfg = load_config() if cfg is None else cfg
    rows = cfg.get("startup_removed") if isinstance(cfg, dict) else None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _startup_record_id(item):
    base = re.sub(r"[^A-Za-z0-9]+", "-", str(item.get("name") or "item")).strip("-").lower() or "item"
    return f"{base}-{int(time.time() * 1000)}"


def remove_startup(item, cfg=None):
    """Remove a entrada de inicialização guardando backup restaurável.
    Devolve (True, mensagem) ou (False, motivo). Nunca desinstala o programa."""
    cfg = load_config() if cfg is None else cfg
    if item.get("needs_admin") and not IS_ADMIN:
        return False, "Item de todos os usuários: abrir o app como administrador para remover."
    record = {"id": _startup_record_id(item), "name": item.get("name", ""), "cmd": item.get("cmd", ""),
              "origin": item.get("origin", ""), "approved": item.get("approved", ""),
              "kind": item.get("kind", ""), "removed_at": dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
              "approved_backup": _approved_backup(item.get("approved", ""), item.get("name", ""))}
    if item.get("kind") == "registry":
        import winreg
        # relê o valor atual: o backup guarda o que existe agora, não uma cópia velha
        root = winreg.HKEY_CURRENT_USER if item.get("hive") == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        try:
            with winreg.OpenKey(root, item["key_path"], 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                val, typ = winreg.QueryValueEx(k, item["value_name"])
        except OSError as e:
            return False, f"A entrada não foi encontrada no registro: {e}"
        safe, is_bytes = _json_safe_value(val, typ)
        record.update({"hive": item["hive"], "key_path": item["key_path"],
                       "value_name": item["value_name"], "value": safe,
                       "value_type": int(typ), "value_is_bytes": is_bytes})
    elif item.get("kind") == "folder":
        if not os.path.isfile(item.get("file_path") or ""):
            return False, "O arquivo não foi encontrado na pasta Inicializar."
        record.update({"folder": item["folder"], "file_path": item["file_path"],
                       "backup_file": os.path.join(_startup_backup_dir(), record["id"],
                                                   os.path.basename(item["file_path"]))})
    else:
        return False, "Tipo de item desconhecido."
    removed = list_removed_startup(cfg)
    removed.append(record)
    cfg["startup_removed"] = removed
    if not save_config(cfg):
        return False, "Não foi possível gravar o backup; nada foi removido."
    try:
        if record["kind"] == "registry":
            import winreg
            root = winreg.HKEY_CURRENT_USER if record["hive"] == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            with winreg.OpenKey(root, record["key_path"], 0,
                                winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                winreg.DeleteValue(k, record["value_name"])
        else:
            os.makedirs(os.path.dirname(record["backup_file"]), exist_ok=True)
            shutil.move(record["file_path"], record["backup_file"])
    except OSError as e:
        cfg["startup_removed"] = [r for r in removed if r.get("id") != record["id"]]
        save_config(cfg)
        return False, f"Não foi possível remover: {e}"
    # limpa o StartupApproved correspondente (o estado guardado volta ao restaurar)
    limpeza = [{"hive": e["hive"], "sub": e["sub"], "name": e["name"], "data": None}
               for e in record["approved_backup"]
               if e["hive"] == "HKCU" or IS_ADMIN]
    erros = _approved_apply(limpeza)
    msg = f"\"{record['name']}\" removido da inicialização. O programa continua instalado."
    if erros:
        msg += " O registro de ativação não pôde ser limpo por completo."
    return True, msg


def restore_startup(record_id, cfg=None):
    """Devolve uma entrada removida ao estado anterior. Devolve (True, mensagem) ou (False, motivo)."""
    cfg = load_config() if cfg is None else cfg
    removed = list_removed_startup(cfg)
    record = next((r for r in removed if r.get("id") == record_id), None)
    if record is None:
        return False, "Registro de remoção não encontrado."
    needs_admin = record.get("hive") == "HKLM" or (
        record.get("kind") == "folder" and PROGRAMDATA and
        os.path.normcase(record.get("folder") or "").startswith(os.path.normcase(PROGRAMDATA)))
    if needs_admin and not IS_ADMIN:
        return False, "Item de todos os usuários: abrir o app como administrador para restaurar."
    try:
        if record.get("kind") == "registry":
            import winreg
            root = winreg.HKEY_CURRENT_USER if record.get("hive") == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            try:
                with winreg.OpenKey(root, record["key_path"], 0,
                                    winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                    winreg.QueryValueEx(k, record["value_name"])
                return False, "Já existe uma entrada com esse nome na inicialização; nada foi sobrescrito."
            except FileNotFoundError:
                pass
            value = record.get("value")
            if record.get("value_is_bytes"):
                value = base64.b64decode(value or "")
            with winreg.CreateKeyEx(root, record["key_path"], 0,
                                    winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                winreg.SetValueEx(k, record["value_name"], 0, int(record.get("value_type") or 1), value)
        elif record.get("kind") == "folder":
            if os.path.exists(record["file_path"]):
                return False, "Já existe um arquivo com esse nome na pasta Inicializar; nada foi sobrescrito."
            if not os.path.isfile(record.get("backup_file") or ""):
                return False, "O arquivo guardado no backup não foi encontrado."
            os.makedirs(record["folder"], exist_ok=True)
            shutil.move(record["backup_file"], record["file_path"])
            try:
                os.rmdir(os.path.dirname(record["backup_file"]))
            except OSError:
                pass
        else:
            return False, "Tipo de item desconhecido."
    except OSError as e:
        return False, f"Não foi possível restaurar: {e}"
    erros = _approved_apply(record.get("approved_backup"))
    cfg["startup_removed"] = [r for r in removed if r.get("id") != record_id]
    save_config(cfg)
    msg = f"\"{record.get('name', '')}\" restaurado na inicialização."
    if erros:
        msg += " O estado ativo/desativado anterior não pôde ser reaplicado por completo."
    return True, msg



# ---- Histórico de limpezas ----------------------------------------------------
# Registro simples no config.json (chave "clean_history"): data, espaço liberado
# e quantas categorias entraram. Só entra execução real com categoria de limpeza;
# análise (dry) não registra nada.
CLEAN_HISTORY_MAX = 20


def list_clean_history(cfg=None):
    cfg = load_config() if cfg is None else cfg
    rows = cfg.get("clean_history") if isinstance(cfg, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        try:
            freed = max(0, int(r.get("freed") or 0)); items = max(0, int(r.get("items") or 0))
        except (TypeError, ValueError):
            continue
        out.append({"at": str(r.get("at") or ""), "freed": freed, "items": items})
    return out


def record_clean_history(freed, items, cfg=None, when=None):
    """Acrescenta uma limpeza ao histórico e devolve a lista (mais recente por último)."""
    cfg = load_config() if cfg is None else cfg
    rows = list_clean_history(cfg)
    try:
        freed = max(0, int(freed or 0)); items = max(0, int(items or 0))
    except (TypeError, ValueError):
        return rows
    if items <= 0:
        return rows
    rows.append({"at": when or dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
                 "freed": freed, "items": items})
    rows = rows[-CLEAN_HISTORY_MAX:]
    cfg["clean_history"] = rows
    save_config(cfg)
    return rows


# ---- Debloat: remover apps pré-instalados, um a um, só do usuário atual -------
# Catálogo curado e conservador: só pacotes Appx conhecidos, removíveis e que não
# sustentam o sistema. Nada de remoção em massa: a interface exige seleção manual
# e confirmação, e aqui só nomes exatos do catálogo chegam ao PowerShell (nunca
# texto livre). A remoção é só do usuário atual (sem -AllUsers e sem tocar no
# provisionamento), então outros usuários e contas futuras não são afetados e a
# reinstalação continua possível pela Microsoft Store.
DEBLOAT_TIERS = {
    "seguro": ("Seguro remover", "App de conteúdo ou promocional; a remoção não afeta o funcionamento do Windows."),
    "opcional": ("Opcional", "App utilitário que algumas pessoas usam; remover só se não fizer falta."),
}

# (pacotes exatos, nome exibido, faixa, descrição neutra do que é e do efeito de remover)
_DEBLOAT_ROWS = (
    (("Microsoft.MicrosoftSolitaireCollection",), "Microsoft Solitaire Collection", "seguro",
     "Jogos de paciência pré-instalados. Remover não afeta outros jogos nem o sistema."),
    (("Microsoft.BingNews",), "Notícias", "seguro",
     "Feed de notícias pré-instalado. Remover não afeta o navegador nem os widgets do sistema."),
    (("Microsoft.BingWeather",), "Clima", "seguro",
     "Previsão do tempo pré-instalada. Remover não afeta outros apps."),
    (("Microsoft.GetHelp",), "Obter Ajuda", "seguro",
     "App de ajuda e suporte pré-instalado. Remover não afeta as Configurações nem o Windows Update."),
    (("Microsoft.Getstarted",), "Dicas", "seguro",
     "App de dicas de uso do Windows. Remover não afeta nenhuma função do sistema."),
    (("Microsoft.WindowsFeedbackHub",), "Hub de Comentários", "seguro",
     "Envio de comentários e sugestões. Remover não afeta o funcionamento do Windows."),
    (("MicrosoftTeams",), "Microsoft Teams (pessoal)", "seguro",
     "Versão pessoal do Teams pré-instalada. Não é a versão de trabalho ou escola, que fica intacta."),
    (("Microsoft.SkypeApp",), "Skype", "seguro",
     "App de chamadas e mensagens pré-instalado. Remover não afeta contas nem outros apps de comunicação."),
    (("Microsoft.People",), "Pessoas", "seguro",
     "Lista de contatos pré-instalada. Remover não apaga contatos de contas conectadas."),
    (("Microsoft.WindowsMaps",), "Mapas", "seguro",
     "Mapas pré-instalados. Remover não afeta localização nem outros apps."),
    (("Microsoft.ZuneVideo",), "Filmes e TV", "seguro",
     "Reprodutor de filmes e séries pré-instalado. Remover não apaga arquivos de vídeo."),
    (("Microsoft.MicrosoftOfficeHub",), "Microsoft 365", "seguro",
     "Vitrine de instalação do pacote Office. Remover não desinstala Word, Excel ou outros apps já instalados."),
    (("Clipchamp.Clipchamp", "Microsoft.Clipchamp"), "Clipchamp", "opcional",
     "Editor de vídeo pré-instalado. Remover não apaga vídeos nem projetos exportados."),
    (("Microsoft.YourPhone",), "Vincular ao Celular", "opcional",
     "Integração com celular Android e iPhone. Remover encerra essa integração neste usuário."),
    (("Microsoft.OutlookForWindows",), "Outlook (novo)", "opcional",
     "Cliente de e-mail pré-instalado. Remover não apaga mensagens das contas conectadas."),
    (("Microsoft.windowscommunicationsapps",), "Email e Calendário (clássicos)", "opcional",
     "Apps clássicos de e-mail e calendário. Remover não apaga mensagens nem compromissos das contas."),
    (("Microsoft.Office.OneNote",), "OneNote", "opcional",
     "Bloco de anotações pré-instalado. Remover não apaga cadernos guardados na nuvem."),
    (("Microsoft.Todos",), "Microsoft To Do", "opcional",
     "Lista de tarefas pré-instalada. Remover não apaga tarefas guardadas na conta."),
    (("Microsoft.PowerAutomateDesktop",), "Power Automate", "opcional",
     "Automação de tarefas pré-instalada. Remover não afeta automações de outros programas."),
    (("MicrosoftCorporationII.QuickAssist",), "Assistência Rápida", "opcional",
     "Suporte remoto com outra pessoa. Remover impede receber ajuda por esse app."),
    (("MicrosoftCorporationII.MicrosoftFamily",), "Família", "opcional",
     "Gerenciamento de grupo familiar e controles dos pais. Remover não altera regras já aplicadas às contas."),
    (("Microsoft.WindowsAlarms",), "Alarmes e Relógio", "opcional",
     "Alarmes, cronômetro e temporizador. Remover apaga os alarmes definidos neste usuário."),
    (("Microsoft.WindowsSoundRecorder",), "Gravador de Som", "opcional",
     "Gravador de áudio pré-instalado. Remover não apaga gravações já salvas."),
    (("Microsoft.MicrosoftStickyNotes",), "Notas Autoadesivas", "opcional",
     "Notas rápidas na área de trabalho. Remover pode apagar notas guardadas só neste usuário."),
)

DEBLOAT_CATALOG = tuple(
    {"packages": pkgs, "name": name, "tier": tier, "desc": desc}
    for pkgs, name, tier, desc in _DEBLOAT_ROWS)

# Nunca listar para remoção: loja, navegador, segurança, shell, utilitários
# essenciais e dependências de outros apps. A validação do catálogo confere isto.
DEBLOAT_NEVER = frozenset((
    "Microsoft.WindowsStore", "Microsoft.StorePurchaseApp", "Microsoft.DesktopAppInstaller",
    "Microsoft.MicrosoftEdge.Stable", "Microsoft.MicrosoftEdge", "Microsoft.EdgeWebView2",
    "Microsoft.SecHealthUI", "Microsoft.Windows.SecHealthUI", "Microsoft.Windows.Defender",
    "Microsoft.Windows.ShellExperienceHost", "Microsoft.Windows.StartMenuExperienceHost",
    "Microsoft.Windows.Search", "MicrosoftWindows.Client.CBS", "Microsoft.Windows.Client.CBS",
    "Microsoft.WindowsTerminal", "Microsoft.WindowsNotepad", "Microsoft.WindowsCalculator",
    "Microsoft.ScreenSketch", "Microsoft.Windows.Photos", "Microsoft.Paint",
    "Microsoft.VCLibs.140.00", "Microsoft.VCLibs.140.00.UWPDesktop",
    "Microsoft.NET.Native.Framework.2.2", "Microsoft.NET.Native.Runtime.2.2",
    "Microsoft.UI.Xaml.2.8", "Microsoft.WindowsAppRuntime.1.5", "Microsoft.WindowsAppRuntime.1.6",
))

_DEBLOAT_PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.]*$")


def debloat_catalog_errors(catalog=DEBLOAT_CATALOG):
    """Erros do catálogo (vazio = válido): nomes, faixas, duplicados e lista de intocáveis."""
    errors, seen_pkgs, seen_names = [], set(), set()
    for item in catalog:
        name = str(item.get("name") or "").strip()
        if not name:
            errors.append("item sem nome")
        elif name.lower() in seen_names:
            errors.append(f"nome duplicado: {name}")
        seen_names.add(name.lower())
        if item.get("tier") not in DEBLOAT_TIERS:
            errors.append(f"faixa inválida em {name}: {item.get('tier')}")
        if not str(item.get("desc") or "").strip():
            errors.append(f"sem descrição: {name}")
        pkgs = item.get("packages") or ()
        if not pkgs:
            errors.append(f"sem pacote: {name}")
        for pkg in pkgs:
            if not _DEBLOAT_PKG_RE.fullmatch(str(pkg)):
                errors.append(f"nome de pacote inválido: {pkg}")
            if pkg in DEBLOAT_NEVER:
                errors.append(f"pacote intocável no catálogo: {pkg}")
            if pkg in seen_pkgs:
                errors.append(f"pacote duplicado: {pkg}")
            seen_pkgs.add(pkg)
    return errors


def debloat_item_for_package(package):
    """Item do catálogo dono deste pacote exato, ou None (fora do catálogo não se remove)."""
    for item in DEBLOAT_CATALOG:
        if package in item["packages"]:
            return item
    return None


def _debloat_ps_names(packages):
    """Valida e monta a lista de nomes para o PowerShell; só pacotes do catálogo passam."""
    names = []
    for pkg in packages:
        pkg = str(pkg)
        if not _DEBLOAT_PKG_RE.fullmatch(pkg) or debloat_item_for_package(pkg) is None:
            raise ValueError(f"pacote fora do catálogo: {pkg}")
        if pkg not in names:
            names.append(pkg)
    return names


def list_debloat_installed():
    """Apps do catálogo instalados para o usuário atual, com tamanho quando viável.

    Consulta em segundo plano (chamada pela interface fora da thread principal).
    Pacotes de framework ou não removíveis nunca entram na lista."""
    all_names = [pkg for item in DEBLOAT_CATALOG for pkg in item["packages"]]
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "$names = $env:SB_DEBLOAT_NAMES -split ','; $out = @(); "
        "foreach ($n in $names) { foreach ($p in @(Get-AppxPackage -Name $n)) { "
        "$out += [pscustomobject]@{ Name=[string]$p.Name; Full=[string]$p.PackageFullName; "
        "Location=[string]$p.InstallLocation; Framework=[bool]$p.IsFramework; "
        "NonRemovable=[bool]$p.NonRemovable } } }; "
        "ConvertTo-Json -InputObject @($out) -Compress")
    raw = run_ps_json(script, env={"SB_DEBLOAT_NAMES": ",".join(all_names)}, timeout=120)
    if isinstance(raw, dict):
        raw = [raw]
    found = {}
    for row in raw or []:
        if not isinstance(row, dict):
            continue
        pkg = str(row.get("Name") or "")
        item = debloat_item_for_package(pkg)
        if item is None or row.get("Framework") or row.get("NonRemovable"):
            continue
        size = None
        loc = str(row.get("Location") or "")
        if loc and os.path.isdir(loc):
            try:
                size = int(dir_size(loc))
            except Exception:
                size = None
        entry = found.setdefault(item["name"], {**item, "installed": [], "size": None})
        if pkg not in entry["installed"]:
            entry["installed"].append(pkg)
        if size:
            entry["size"] = (entry["size"] or 0) + size
    return [found[item["name"]] for item in DEBLOAT_CATALOG if item["name"] in found]


def list_removed_debloat(cfg=None):
    cfg = load_config() if cfg is None else cfg
    rows = cfg.get("debloat_removed") if isinstance(cfg, dict) else None
    return [r for r in rows if isinstance(r, dict) and r.get("package")] if isinstance(rows, list) else []


def _record_debloat_removed(packages, cfg):
    rows = [r for r in list_removed_debloat(cfg) if r.get("package") not in packages]
    when = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    for pkg in packages:
        item = debloat_item_for_package(pkg)
        rows.append({"name": item["name"] if item else pkg, "package": pkg, "removed_at": when})
    cfg["debloat_removed"] = rows
    save_config(cfg)
    return rows


def remove_debloat(packages, cfg=None):
    """Remove pacotes do catálogo só do usuário atual. Devolve dict com removidos e falhas.

    Cada pacote é conferido antes e depois; o que o Windows recusar entra em
    'failed' com o motivo, sem interromper os demais."""
    cfg = load_config() if cfg is None else cfg
    names = _debloat_ps_names(packages)
    if not names:
        return {"removed": [], "failed": []}
    script = (
        "$ErrorActionPreference='Stop'; "
        "$names = $env:SB_DEBLOAT_NAMES -split ','; $out = @(); "
        "foreach ($n in $names) { $ok = $false; $err = ''; "
        "try { $pkgs = @(Get-AppxPackage -Name $n); "
        "if ($pkgs.Count -eq 0) { $err = 'não encontrado para o usuário atual' } "
        "else { foreach ($p in $pkgs) { Remove-AppxPackage -Package $p.PackageFullName -ErrorAction Stop }; "
        "if (@(Get-AppxPackage -Name $n).Count -eq 0) { $ok = $true } "
        "else { $err = 'o Windows manteve o pacote instalado' } } } "
        "catch { $err = $_.Exception.Message }; "
        "$out += [pscustomobject]@{ Name=$n; Ok=[bool]$ok; Error=[string]$err } }; "
        "ConvertTo-Json -InputObject @($out) -Compress")
    raw = run_ps_json(script, env={"SB_DEBLOAT_NAMES": ",".join(names)}, timeout=300)
    if isinstance(raw, dict):
        raw = [raw]
    by_name = {str(r.get("Name")): r for r in raw or [] if isinstance(r, dict)}
    removed, failed = [], []
    for pkg in names:
        row = by_name.get(pkg) or {}
        if row.get("Ok"):
            removed.append(pkg)
        else:
            failed.append({"package": pkg, "error": str(row.get("Error") or "sem resposta do Windows")[:300]})
    if removed:
        _record_debloat_removed(removed, cfg)
    return {"removed": removed, "failed": failed}


def store_search_uri(name):
    """Endereço de busca da Microsoft Store pelo nome do app (sem inventar ID de produto)."""
    return "ms-windows-store://search/?query=" + urllib.parse.quote(str(name or "").strip())


def open_store_search(name):
    """Abre a Microsoft Store na busca do app. Devolve (True, '') ou (False, motivo)."""
    if not str(name or "").strip():
        return False, "Nome vazio."
    try:
        os.startfile(store_search_uri(name))
        return True, ""
    except Exception as e:
        return False, f"Não foi possível abrir a Microsoft Store: {e}"


# ---- Drivers: inventário somente leitura e caminhos oficiais ------------------
# Esta área NUNCA baixa nem instala driver. Ela lista o que o Windows já tem
# (nome, fabricante, versão, data, classe), destaca drivers antigos e classes
# importantes, e oferece apenas dois caminhos seguros: o Windows Update e a
# página oficial do fabricante detectado (só abre o navegador).
DRIVER_VENDOR_SITES = {
    "nvidia": ("NVIDIA", "https://www.nvidia.com/en-us/drivers/"),
    "amd": ("AMD", "https://www.amd.com/en/support"),
    "intel": ("Intel", "https://www.intel.com/content/www/us/en/download-center/home.html"),
    "realtek": ("Realtek", "https://www.realtek.com/en/downloads"),
}
DRIVER_CLASS_LABELS = {
    "DISPLAY": "Vídeo", "NET": "Rede", "MEDIA": "Áudio", "SYSTEM": "Sistema",
    "HDC": "Armazenamento", "SCSIADAPTER": "Armazenamento", "DISKDRIVE": "Armazenamento",
    "USB": "USB", "BLUETOOTH": "Bluetooth", "HIDCLASS": "Dispositivos de entrada",
    "KEYBOARD": "Teclado", "MOUSE": "Mouse", "MONITOR": "Monitor", "PRINTER": "Impressora",
    "IMAGE": "Imagem", "CAMERA": "Câmera", "BATTERY": "Bateria", "PROCESSOR": "Processador",
    "FIRMWARE": "Firmware", "SECURITYDEVICES": "Segurança", "SOFTWARECOMPONENT": "Componente de software",
}
# Classes em que um driver antigo costuma merecer atenção primeiro.
DRIVER_IMPORTANT_CLASSES = frozenset(("DISPLAY", "NET", "MEDIA", "SYSTEM", "HDC", "SCSIADAPTER", "DISKDRIVE"))
DRIVER_OLD_DAYS = 730          # mais de 2 anos


def driver_vendor_key(manufacturer, name=""):
    """Fabricante conhecido a partir do texto do Windows, ou '' (sem chute)."""
    txt = strip_accents(f"{manufacturer or ''} {name or ''}")
    for key in DRIVER_VENDOR_SITES:
        if key in txt:
            return key
    if "advanced micro devices" in txt:
        return "amd"
    return ""


def _driver_date(value):
    """Data do driver como date, aceitando os formatos que o PowerShell devolve."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return dt.datetime.fromtimestamp(value / 1000 if value > 10_000_000_000 else value).date()
        except (OverflowError, OSError, ValueError):
            return None
    txt = str(value).strip()
    m = re.search(r"/Date\((-?\d+)", txt)
    if m:
        return _driver_date(int(m.group(1)))
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(txt[:19] if "T" in txt or " " in txt else txt[:10], fmt).date()
        except ValueError:
            continue
    return None


def parse_driver_rows(raw, today=None):
    """Normaliza o JSON do inventário: campos limpos, idade, destaque e fabricante."""
    today = today or dt.date.today()
    if isinstance(raw, dict):
        raw = [raw]
    out, seen = [], set()
    for r in raw or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("DeviceName") or r.get("Name") or "").strip()
        if not name:
            continue
        maker = str(r.get("Manufacturer") or "").strip()
        version = str(r.get("DriverVersion") or "").strip()
        cls = str(r.get("DeviceClass") or r.get("Class") or "").strip().upper()
        date = _driver_date(r.get("DriverDate"))
        key = (name.lower(), maker.lower(), version, cls)
        if key in seen:
            continue
        seen.add(key)
        age = (today - date).days if date else None
        vendor = driver_vendor_key(maker, name)
        out.append({
            "name": name, "manufacturer": maker, "version": version,
            "date": date.strftime("%d/%m/%Y") if date else "",
            "age_days": age, "old": bool(age is not None and age > DRIVER_OLD_DAYS),
            "class": cls, "class_label": DRIVER_CLASS_LABELS.get(cls, cls.title() or "Outros"),
            "important": cls in DRIVER_IMPORTANT_CLASSES,
            "vendor": vendor,
            "vendor_name": DRIVER_VENDOR_SITES[vendor][0] if vendor else "",
        })
    out.sort(key=lambda d: (not d["important"], not d["old"], d["class_label"], d["name"].lower()))
    return out


PS_DRIVERS = (
    "$ErrorActionPreference='SilentlyContinue'; "
    "$rows = Get-CimInstance Win32_PnPSignedDriver | "
    "Where-Object { $_.DeviceName } | "
    "Select-Object DeviceName, Manufacturer, DriverVersion, DriverDate, DeviceClass; "
    "ConvertTo-Json -InputObject @($rows) -Compress")


def list_drivers():
    """Inventário de drivers assinados (somente leitura), para a interface em segundo plano."""
    return parse_driver_rows(run_ps_json(PS_DRIVERS, timeout=120))


def open_windows_update():
    """Abre a tela do Windows Update nas Configurações. Devolve (True, '') ou (False, motivo)."""
    try:
        os.startfile("ms-settings:windowsupdate")
        return True, ""
    except Exception as e:
        return False, f"Não foi possível abrir o Windows Update: {e}"


def open_driver_vendor(key):
    """Abre a página oficial do fabricante. Só chaves do catálogo interno são aceitas."""
    site = DRIVER_VENDOR_SITES.get(str(key or ""))
    if not site:
        return False, "Fabricante fora da lista de páginas oficiais."
    try:
        os.startfile(site[1])
        return True, ""
    except Exception as e:
        return False, f"Não foi possível abrir a página do fabricante: {e}"


# ---- Feedback: relato de bug / sugestão via GitHub Issues ------------------
# Nada é enviado pelo app: monta-se apenas o endereço da página de nova issue
# do repositório oficial, já preenchida, para revisão e envio manual no
# navegador. Informações do sistema só entram se a opção estiver marcada.
FEEDBACK_REPO = "https://github.com/shiro-fps/shiroboost"
FEEDBACK_KINDS = {"bug": ("[Bug] ", "bug"), "sugestao": ("[Sugestão] ", "enhancement")}


def feedback_url(kind, title, description, include_system=True):
    """Endereço de nova issue preenchida. Devolve (url, '') ou ('', motivo)."""
    kind = str(kind or "").strip().lower()
    if kind not in FEEDBACK_KINDS:
        return "", "Tipo de relato inválido."
    title = " ".join(str(title or "").split())[:120]
    description = str(description or "").strip()[:4000]
    if not title:
        return "", "Informe um título curto para o relato."
    if not description:
        return "", "Descreva o problema ou a sugestão."
    prefix, label = FEEDBACK_KINDS[kind]
    body = description
    if include_system:
        body += ("\n\n---\n"
                 f"- Shiro Boost: v{APP_VERSION}\n"
                 f"- Sistema: {platform.platform()}\n"
                 f"- Modo: {'administrador' if IS_ADMIN else 'modo limitado'}")
    query = urllib.parse.urlencode(
        {"title": prefix + title, "body": body, "labels": label})
    return f"{FEEDBACK_REPO}/issues/new?{query}", ""


def open_feedback(kind, title, description, include_system=True):
    """Abre a página de nova issue no navegador. O envio é manual, no site."""
    url, erro = feedback_url(kind, title, description, include_system)
    if erro:
        return False, erro
    try:
        os.startfile(url)
        return True, ""
    except Exception as e:
        return False, f"Não foi possível abrir o navegador: {e}"


# ---- Otimizar apps: catálogo curado, cache conhecido e config com backup -----
# Só apps conhecidos, só pastas de cache conhecidas e seguras (nunca dados do
# usuário, login ou saves) e só configurações documentadas em arquivo JSON, com
# cópia de segurança antes de alterar e desfazer restaurando a cópia. Quando não
# há ação segura e documentada, a oferta é apenas cache e/ou abrir a pasta de
# configurações do app. Nada roda sem clique e confirmação na interface.
# Caminhos são relativos a raízes conhecidas: APPDATA, LOCALAPPDATA,
# PROGRAMFILES e PROGRAMFILES86. "*" casa um nível (perfis de navegador etc.).
APP_OPT_CATALOG = (
    {"key": "discord", "name": "Discord", "image": "Discord.exe",
     "desc": "Comunicação por voz e texto. Cache de imagens e código; a aceleração de hardware pode ser desligada com backup da configuração.",
     "detect": (("APPDATA", "discord"), ("LOCALAPPDATA", "Discord")),
     "uninstall": ("discord",),
     "cache": (("APPDATA", "discord", "Cache"), ("APPDATA", "discord", "Code Cache"),
               ("APPDATA", "discord", "GPUCache")),
     "config": {"path": ("APPDATA", "discord", "settings.json"), "keys": ("hardwareAcceleration",),
                "label": "Desativar aceleração de hardware",
                "why": "Em alguns PCs a aceleração de hardware do Discord causa travamentos e uso alto de GPU. Desligar pode deixar a interface um pouco menos fluida."},
     "config_dir": ("APPDATA", "discord")},
    {"key": "steam", "name": "Steam", "image": "steam.exe",
     "desc": "Loja e biblioteca de jogos. Só o cache do navegador interno; jogos instalados e saves ficam intactos.",
     "detect": (("LOCALAPPDATA", "Steam"), ("PROGRAMFILES86", "Steam"), ("PROGRAMFILES", "Steam")),
     "uninstall": ("steam",),
     "cache": (("LOCALAPPDATA", "Steam", "htmlcache"),),
     "config": None,
     "config_dir": ("PROGRAMFILES86", "Steam", "config")},
    {"key": "spotify", "name": "Spotify", "image": "Spotify.exe",
     "desc": "Música por streaming. Cache de reprodução; músicas baixadas para ouvir offline ficam intactas.",
     "detect": (("APPDATA", "Spotify"), ("LOCALAPPDATA", "Spotify")),
     "uninstall": ("spotify",),
     "cache": (("LOCALAPPDATA", "Spotify", "Data"),
               ("LOCALAPPDATA", "Packages", "SpotifyAB.SpotifyMusic_*", "LocalCache", "Spotify", "Data")),
     "config": None,
     "config_dir": ("APPDATA", "Spotify")},
    {"key": "chrome", "name": "Google Chrome", "image": "chrome.exe",
     "desc": "Navegador. Cache de páginas, código e GPU de todos os perfis; senhas, histórico e favoritos ficam intactos.",
     "detect": (("LOCALAPPDATA", "Google", "Chrome", "User Data"),),
     "uninstall": ("google chrome",),
     "cache": (("LOCALAPPDATA", "Google", "Chrome", "User Data", "*", "Cache", "Cache_Data"),
               ("LOCALAPPDATA", "Google", "Chrome", "User Data", "*", "Code Cache"),
               ("LOCALAPPDATA", "Google", "Chrome", "User Data", "*", "GPUCache")),
     "config": {"path": ("LOCALAPPDATA", "Google", "Chrome", "User Data", "Local State"),
                "keys": ("hardware_acceleration_mode", "enabled"),
                "label": "Desativar aceleração de hardware",
                "why": "Em alguns PCs a aceleração de hardware do Chrome causa travamentos de vídeo. Desligar pode aumentar o uso de CPU em páginas pesadas."},
     "config_dir": ("LOCALAPPDATA", "Google", "Chrome", "User Data")},
    {"key": "edge", "name": "Microsoft Edge", "image": "msedge.exe",
     "desc": "Navegador. Cache de páginas, código e GPU de todos os perfis; senhas, histórico e favoritos ficam intactos.",
     "detect": (("LOCALAPPDATA", "Microsoft", "Edge", "User Data"),),
     "uninstall": ("microsoft edge",),
     "cache": (("LOCALAPPDATA", "Microsoft", "Edge", "User Data", "*", "Cache", "Cache_Data"),
               ("LOCALAPPDATA", "Microsoft", "Edge", "User Data", "*", "Code Cache"),
               ("LOCALAPPDATA", "Microsoft", "Edge", "User Data", "*", "GPUCache")),
     "config": {"path": ("LOCALAPPDATA", "Microsoft", "Edge", "User Data", "Local State"),
                "keys": ("hardware_acceleration_mode", "enabled"),
                "label": "Desativar aceleração de hardware",
                "why": "Em alguns PCs a aceleração de hardware do Edge causa travamentos de vídeo. Desligar pode aumentar o uso de CPU em páginas pesadas."},
     "config_dir": ("LOCALAPPDATA", "Microsoft", "Edge", "User Data")},
    {"key": "firefox", "name": "Mozilla Firefox", "image": "firefox.exe",
     "desc": "Navegador. Cache de páginas dos perfis; senhas, histórico e favoritos ficam intactos.",
     "detect": (("APPDATA", "Mozilla", "Firefox", "Profiles"), ("LOCALAPPDATA", "Mozilla", "Firefox")),
     "uninstall": ("mozilla firefox",),
     "cache": (("LOCALAPPDATA", "Mozilla", "Firefox", "Profiles", "*", "cache2"),
               ("APPDATA", "Mozilla", "Firefox", "Profiles", "*", "cache2")),
     "config": None,
     "config_dir": ("APPDATA", "Mozilla", "Firefox", "Profiles")},
    {"key": "obs", "name": "OBS Studio", "image": "obs64.exe",
     "desc": "Gravação e transmissão. Sem limpeza automática segura conhecida: a oferta é abrir a pasta de configurações.",
     "detect": (("APPDATA", "obs-studio"), ("PROGRAMFILES", "obs-studio")),
     "uninstall": ("obs studio",),
     "cache": (),
     "config": None,
     "config_dir": ("APPDATA", "obs-studio")},
    {"key": "vscode", "name": "Visual Studio Code", "image": "Code.exe",
     "desc": "Editor de código. Cache da interface e de extensões compiladas; configurações, extensões e projetos ficam intactos.",
     "detect": (("APPDATA", "Code"), ("LOCALAPPDATA", "Programs", "Microsoft VS Code")),
     "uninstall": ("visual studio code",),
     "cache": (("APPDATA", "Code", "Cache"), ("APPDATA", "Code", "CachedData"),
               ("APPDATA", "Code", "Code Cache"), ("APPDATA", "Code", "GPUCache")),
     "config": None,
     "config_dir": ("APPDATA", "Code", "User")},
)
APP_OPT_BY_KEY = {a["key"]: a for a in APP_OPT_CATALOG}


def _app_roots(roots=None):
    base = {"APPDATA": APPDATA, "LOCALAPPDATA": LOCALAPPDATA,
            "PROGRAMFILES": env("ProgramFiles", r"C:\Program Files"),
            "PROGRAMFILES86": env("ProgramFiles(x86)", r"C:\Program Files (x86)")}
    if roots:
        base.update({k: v for k, v in roots.items() if v})
    return base


def _app_expand(spec, roots):
    """Expande um caminho do catálogo (raiz + partes, com * de um nível) para pastas reais."""
    if not spec:
        return []
    root = roots.get(spec[0]) or ""
    if not root:
        return []
    pattern = P(root, *spec[1:])
    return sorted(p for p in glob.glob(pattern) if os.path.isdir(p))


def _app_file(spec, roots):
    if not spec:
        return ""
    root = roots.get(spec[0]) or ""
    return os.path.join(root, *spec[1:]) if root else ""


def _uninstall_names():
    """Nomes de programas instalados (somente leitura do registro de desinstalação)."""
    names = []
    try:
        import winreg
    except Exception:
        return names
    keys = ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"))
    for hive, path in keys:
        try:
            with winreg.OpenKey(hive, path, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(k, sub) as sk:
                            names.append(str(winreg.QueryValueEx(sk, "DisplayName")[0]))
                    except OSError:
                        continue
        except OSError:
            continue
    return names


def _process_running_simple(image):
    """True/False se o processo está aberto; None quando não foi possível conferir."""
    if not IS_WIN or not image:
        return None
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           creationflags=CREATE_NO_WINDOW, timeout=15)
        return image.lower() in r.stdout.decode("utf-8", "replace").lower()
    except Exception:
        return None


def app_cache_paths(key, roots=None):
    """Pastas de cache existentes do app, só as do catálogo. Chave fora do catálogo: lista vazia."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app:
        return []
    roots = _app_roots(roots)
    out = []
    for spec in app["cache"]:
        for p in _app_expand(spec, roots):
            if p not in out and not is_reparse_path(p):
                out.append(p)
    return out


def app_config_state(key, roots=None, cfg=None):
    """Estado da configuração documentada do app: valor atual, backup e registro."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app or not app.get("config"):
        return None
    cfg = load_config() if cfg is None else cfg
    path = _app_file(app["config"]["path"], _app_roots(roots))
    backup = path + ".shiroboost.bak" if path else ""
    value = None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        node = data
        for k in app["config"]["keys"]:
            node = node.get(k) if isinstance(node, dict) else None
        value = node if isinstance(node, bool) else None
    except Exception:
        value = None
    rec = (cfg.get("app_optimize") or {}).get(app["key"]) if isinstance(cfg, dict) else None
    return {"path": path, "backup": backup, "value": value,
            "has_backup": bool(backup and os.path.isfile(backup)),
            "applied": bool(isinstance(rec, dict) and rec.get("config_backup"))}


def detect_apps(roots=None, uninstall_names=None, cfg=None):
    """Apps do catálogo encontrados neste PC, com tamanho de cache e ações disponíveis."""
    roots = _app_roots(roots)
    names = _uninstall_names() if uninstall_names is None else list(uninstall_names)
    names_low = [strip_accents(n) for n in names]
    out = []
    for app in APP_OPT_CATALOG:
        by_folder = any(_app_expand(spec, roots) for spec in app["detect"])
        by_reg = any(any(u in n for u in app["uninstall"]) for n in names_low)
        if not (by_folder or by_reg):
            continue
        paths = app_cache_paths(app["key"], roots)
        size = sum(dir_size(p) for p in paths)
        cfg_state = app_config_state(app["key"], roots, cfg)
        config_dir = ""
        for p in _app_expand(app["config_dir"], roots):
            config_dir = p
            break
        out.append({**app, "cache_paths": paths, "cache_size": size,
                    "config_state": cfg_state, "config_dir_path": config_dir,
                    "running": _process_running_simple(app["image"])})
    return out


def _record_app_cache(key, freed, files, cfg):
    rows = cfg.get("app_cache_history") if isinstance(cfg, dict) else None
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    rows.append({"app": key, "at": dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
                 "freed": int(freed), "files": int(files)})
    cfg["app_cache_history"] = rows[-20:]
    save_config(cfg)


def clear_app_cache(key, roots=None, cfg=None, paths=None):
    """Limpa só as pastas de cache do catálogo do app. Caminho fora do catálogo é recusado.

    Devolve dict com freed/files/errors/running. O conteúdo das pastas é apagado;
    as pastas em si ficam, e atalhos/junções nunca são seguidos."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app:
        raise ValueError(f"app fora do catálogo: {key}")
    cfg = load_config() if cfg is None else cfg
    allowed = app_cache_paths(app["key"], roots)
    allowed_norm = {_norm(p) for p in allowed}
    targets = allowed if paths is None else list(paths)
    for p in targets:
        if _norm(p) not in allowed_norm:
            raise ValueError(f"caminho de cache fora do catálogo: {p}")
    st = Stats()
    cancel = threading.Event()
    for p in targets:
        clean_dir(p, st, False, None, cancel)
    if st.files or st.bytes:
        _record_app_cache(app["key"], st.bytes, st.files, cfg)
    return {"freed": st.bytes, "files": st.files, "locked": st.locked,
            "errors": list(st.errors), "running": _process_running_simple(app["image"])}


def apply_app_config(key, roots=None, cfg=None):
    """Desliga a configuração documentada do app, com backup antes. Devolve (ok, mensagem).

    Recusa se o app estiver aberto (ele reescreveria o arquivo ao fechar), se o
    arquivo não existir ou se o conteúdo não for JSON válido."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app or not app.get("config"):
        return False, "Este app não tem configuração automática conhecida."
    cfg = load_config() if cfg is None else cfg
    if _process_running_simple(app["image"]):
        return False, f"Feche o {app['name']} antes: com o app aberto, a alteração seria desfeita ao fechar."
    state = app_config_state(app["key"], roots, cfg)
    path, backup = state["path"], state["backup"]
    if not path or not os.path.isfile(path):
        return False, "Arquivo de configuração não encontrado."
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return False, "O arquivo de configuração não pôde ser lido como JSON; nada foi alterado."
    if not isinstance(data, dict):
        return False, "O arquivo de configuração tem formato inesperado; nada foi alterado."
    try:
        if not os.path.isfile(backup):
            shutil.copyfile(path, backup)
        node = data
        for k in app["config"]["keys"][:-1]:
            if not isinstance(node.get(k), dict):
                node[k] = {}
            node = node[k]
        previous = node.get(app["config"]["keys"][-1])
        node[app["config"]["keys"][-1]] = False
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError as e:
        return False, f"Não foi possível alterar a configuração: {e}"
    records = cfg.get("app_optimize") if isinstance(cfg.get("app_optimize"), dict) else {}
    records[app["key"]] = {"config_backup": backup, "config_path": path,
                           "previous": previous if isinstance(previous, bool) else None,
                           "applied_at": dt.datetime.now().strftime("%d/%m/%Y %H:%M")}
    cfg["app_optimize"] = records
    save_config(cfg)
    return True, f"{app['config']['label']}: feito, com cópia de segurança guardada. Vale na próxima abertura do app."


def undo_app_config(key, roots=None, cfg=None):
    """Desfaz a configuração do app restaurando a cópia de segurança. Devolve (ok, mensagem)."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app or not app.get("config"):
        return False, "Este app não tem configuração automática conhecida."
    cfg = load_config() if cfg is None else cfg
    if _process_running_simple(app["image"]):
        return False, f"Feche o {app['name']} antes de desfazer."
    state = app_config_state(app["key"], roots, cfg)
    path, backup = state["path"], state["backup"]
    if not backup or not os.path.isfile(backup):
        return False, "Cópia de segurança não encontrada; nada foi alterado."
    try:
        shutil.copyfile(backup, path)
    except OSError as e:
        return False, f"Não foi possível restaurar a configuração: {e}"
    records = cfg.get("app_optimize") if isinstance(cfg.get("app_optimize"), dict) else {}
    records.pop(app["key"], None)
    cfg["app_optimize"] = records
    save_config(cfg)
    return True, "Configuração restaurada a partir da cópia de segurança."


def open_app_config_dir(key, roots=None):
    """Abre a pasta de configurações do app (só a do catálogo). Devolve (ok, mensagem)."""
    app = APP_OPT_BY_KEY.get(str(key or ""))
    if not app:
        return False, "App fora do catálogo."
    for p in _app_expand(app["config_dir"], _app_roots(roots)):
        try:
            os.startfile(p)
            return True, ""
        except Exception as e:
            return False, f"Não foi possível abrir a pasta: {e}"
    return False, "Pasta de configurações não encontrada."


# ---- Resultados medidos: só números já registrados, sem estimativa inventada --
def measured_results(cfg=None):
    """Resumo honesto do que já foi feito e registrado: limpeza, debloat,
    inicialização e cache de apps. Sem registro, os números são zero."""
    cfg = load_config() if cfg is None else cfg
    hist = list_clean_history(cfg)
    cache_rows = cfg.get("app_cache_history") if isinstance(cfg, dict) else None
    cache_rows = [r for r in cache_rows if isinstance(r, dict)] if isinstance(cache_rows, list) else []
    def _int(v):
        try:
            return max(0, int(v or 0))
        except (TypeError, ValueError):
            return 0
    return {
        "clean_freed": sum(r["freed"] for r in hist),
        "clean_runs": len(hist),
        "clean_last": hist[-1]["at"] if hist else "",
        "debloat_removed": len(list_removed_debloat(cfg)),
        "startup_removed": len(list_removed_startup(cfg)),
        "app_cache_freed": sum(_int(r.get("freed")) for r in cache_rows),
        "app_cache_runs": len(cache_rows),
        "app_config_applied": len(cfg.get("app_optimize") or {}) if isinstance(cfg, dict) else 0,
    }


# ---- Atualização do próprio app (Releases do repositório oficial) -------------
# Consulta somente a release mais recente do repositório oficial. Nada é baixado ou
# instalado sem clique: baixar confere tamanho e, quando a API informa, o SHA-256;
# só então o instalador é aberto para confirmação manual.
UPDATE_REPO = "shiro-fps/shiroboost"
UPDATE_API_URL = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
UPDATE_PAGE_URL = f"https://github.com/{UPDATE_REPO}/releases"
UPDATE_ASSET_NAME = "ShiroBoost_Setup.exe"
_UPDATE_DOWNLOAD_PREFIX = f"https://github.com/{UPDATE_REPO}/releases/download/"
_UPDATE_MAX_BYTES = 500 * 1024 * 1024


def parse_version(text):
    """'v1.2.0' -> (1, 2, 0); devolve None se não for uma versão numérica simples."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def version_is_newer(latest, current=APP_VERSION):
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


def parse_release(data, current=APP_VERSION):
    """Valida a resposta da API de releases. Devolve dict com status:
    'update' (há versão nova), 'current' (já é a mais recente) ou 'invalid'."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return {"status": "invalid"}
    tag = str(data.get("tag_name") or "")
    version = parse_version(tag)
    if not version:
        return {"status": "invalid"}
    info = {"version": ".".join(str(x) for x in version), "tag": tag,
            "notes": str(data.get("body") or "").strip()[:2000],
            "page_url": str(data.get("html_url") or UPDATE_PAGE_URL)}
    if not version_is_newer(info["version"], current):
        info["status"] = "current"
        return info
    asset = next((a for a in data.get("assets") or []
                  if isinstance(a, dict) and a.get("name") == UPDATE_ASSET_NAME), None)
    if not asset:
        info["status"] = "no_asset"
        return info
    url = str(asset.get("browser_download_url") or "")
    size = asset.get("size")
    digest = str(asset.get("digest") or "")
    sha = digest[7:].lower() if digest.lower().startswith("sha256:") else ""
    if not url.startswith(_UPDATE_DOWNLOAD_PREFIX) or not isinstance(size, int) or size <= 0 \
            or size > _UPDATE_MAX_BYTES or (sha and not re.fullmatch(r"[0-9a-f]{64}", sha)):
        return {"status": "invalid"}
    info.update({"status": "update", "url": url, "size": size, "sha256": sha})
    return info


def check_update(timeout=8):
    """Consulta a release mais recente. Sem internet/sem release ainda, devolve
    status 'none'/'error' com mensagem neutra; nunca levanta exceção para a interface."""
    req = urllib.request.Request(UPDATE_API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"ShiroBoost/{APP_VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"status": "none", "message": "Nenhuma versão publicada ainda."}
        return {"status": "error", "message": "Não foi possível consultar atualizações agora."}
    except Exception:
        return {"status": "error", "message": "Não foi possível consultar atualizações agora. Verificar a conexão."}
    info = parse_release(data)
    if info["status"] == "invalid":
        return {"status": "error", "message": "A resposta de atualização não pôde ser validada."}
    if info["status"] == "no_asset":
        info["message"] = "Há uma versão nova, mas o instalador ainda não está disponível."
    return info


def download_update(info, progress=None):
    """Baixa o instalador da release validada e confere tamanho e SHA-256 (quando informado).
    Devolve o caminho do arquivo pronto; levanta RuntimeError com mensagem neutra em caso de falha."""
    if not isinstance(info, dict) or info.get("status") != "update" \
            or not str(info.get("url") or "").startswith(_UPDATE_DOWNLOAD_PREFIX):
        raise RuntimeError("Atualização não validada.")
    pasta = os.path.join(tempfile.gettempdir(), "ShiroBoost_update")
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, UPDATE_ASSET_NAME)
    parcial = destino + ".part"
    req = urllib.request.Request(info["url"], headers={"User-Agent": f"ShiroBoost/{APP_VERSION}"})
    hasher, total = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(req, timeout=30) as resp, open(parcial, "wb") as f:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _UPDATE_MAX_BYTES:
                    raise RuntimeError("Arquivo de atualização maior que o esperado.")
                hasher.update(chunk)
                f.write(chunk)
                if progress:
                    progress(total, int(info.get("size") or 0))
    except RuntimeError:
        _remove_quiet(parcial)
        raise
    except Exception:
        _remove_quiet(parcial)
        raise RuntimeError("Não foi possível baixar a atualização. Verificar a conexão.")
    if info.get("size") and total != int(info["size"]):
        _remove_quiet(parcial)
        raise RuntimeError("O download terminou incompleto e foi descartado.")
    if info.get("sha256") and hasher.hexdigest().lower() != str(info["sha256"]).lower():
        _remove_quiet(parcial)
        raise RuntimeError("A conferência de integridade falhou e o arquivo foi descartado.")
    os.replace(parcial, destino)
    return destino


def _remove_quiet(path):
    try:
        os.remove(path)
    except OSError:
        pass


def open_update_installer(path):
    """Abre o instalador baixado para confirmação manual. Não instala nada sozinho."""
    if os.path.basename(str(path)) != UPDATE_ASSET_NAME or not os.path.isfile(path):
        return False
    try:
        os.startfile(path)  # noqa: S606 - caminho validado acima, abertura manual do instalador oficial
        return True
    except Exception:
        return False


# ---- winget: exportar / importar a lista de programas ---------------------------
def count_winget_packages(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return sum(len(src.get("Packages", [])) for src in data.get("Sources", []))
    except Exception:
        return None


def make_winget_export(path):
    def run(ctx):
        exe = winget_exe()
        if not exe:
            return Result(WARN, "winget não encontrado (instale/atualize o 'Instalador de Aplicativo' na Microsoft Store)")
        rc, lines = run_cmd(ctx, [exe, "export", "-o", path, "--accept-source-agreements"],
                            encoding="utf-8", noise=_winget_noise)
        n = count_winget_packages(path) if os.path.isfile(path) else None
        if n is None:
            return Result(FAIL, "O winget não gerou a lista", full=tail(lines, 8))
        detail = f"Lista salva com {n} programa(s): {path}"
        if rc not in (0, None):
            return Result(WARN, detail + " · o winget avisou que alguns programas não existem nas fontes dele "
                                         "(não entram na lista)", full=tail(lines, 10))
        return Result(OK, detail)
    return run


def make_winget_import(path):
    def run(ctx):
        exe = winget_exe()
        if not exe:
            return Result(WARN, "winget não encontrado (instale/atualize o 'Instalador de Aplicativo' na Microsoft Store)")
        rc, lines = run_cmd(ctx, [exe, "import", "-i", path, "--accept-package-agreements",
                                  "--accept-source-agreements", "--ignore-unavailable", "--ignore-versions",
                                  "--disable-interactivity"], encoding="utf-8", noise=_winget_noise)
        if rc is None:
            return Result(FAIL, "Não foi possível executar o winget", full=tail(lines, 3))
        txt = strip_accents(" ".join(lines))
        done = len(re.findall(r"successfully installed|instalado com exito", txt))
        if rc == 0:
            return Result(OK, f"Importação concluída ({done} programa(s) instalado(s); os que já existiam foram mantidos)",
                          full=tail(lines, 8))
        return Result(WARN, f"winget terminou com código 0x{rc & 0xFFFFFFFF:08X} ({done} instalado(s)). "
                            "Alguns programas podem ter falhado: veja o Log e rode de novo.",
                      full="\n".join(lines[-15:]))
    return run


# ---- Agendador de Tarefas (modo --auto): vários agendamentos (perfil / dia / hora) ----------
SCHED_PREFIX = "ShiroBoost Auto"
DAY_SHORT = {"Monday": "Seg", "Tuesday": "Ter", "Wednesday": "Qua", "Thursday": "Qui", "Friday": "Sex",
             "Saturday": "Sab", "Sunday": "Dom", "Daily": "Todos"}
PS_SCHED_CREATE = (
    "$ErrorActionPreference='Stop'; "
    "$a=New-ScheduledTaskAction -Execute $env:MW_EXE -Argument $env:MW_ARGS; "
    "if($env:MW_DAY -eq 'Daily'){ $t=New-ScheduledTaskTrigger -Daily -At ([datetime]$env:MW_TIME) } "
    "else { $t=New-ScheduledTaskTrigger -Weekly -DaysOfWeek $env:MW_DAY -At ([datetime]$env:MW_TIME) }; "
    "$u=[Security.Principal.WindowsIdentity]::GetCurrent().Name; "
    "$p=New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Highest; "
    "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
    "-ExecutionTimeLimit (New-TimeSpan -Hours 6); "
    "Register-ScheduledTask -TaskName $env:MW_TASK -Action $a -Trigger $t -Principal $p -Settings $s "
    "-Description 'Shiro Boost (modo automatico)' -Force | Out-Null; 'OK'")
PS_SCHED_REMOVE = ("$ErrorActionPreference='Stop'; "
                   "Unregister-ScheduledTask -TaskName $env:MW_TASK -Confirm:$false; 'OK'")
PS_SCHED_RUNNOW = "$ErrorActionPreference='Stop'; Start-ScheduledTask -TaskName $env:MW_TASK; 'OK'"
PS_SCHED_LIST = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'; "
    "$x = Get-ScheduledTask | Where-Object { $_.TaskName -like 'ShiroBoost Auto*' -or $_.TaskName -eq 'ManutencaoWindows Semanal' } | "
    "ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; [pscustomobject]@{ Name=$_.TaskName; State=[string]$_.State; "
    "Next=[string]$i.NextRunTime; Last=[string]$i.LastRunTime; Result=[string]$i.LastTaskResult; "
    "Args=[string]$_.Actions[0].Arguments } }; ConvertTo-Json -InputObject @($x) -Compress")
PS_TOAST = (
    "$ErrorActionPreference='Stop'; try { "
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
    "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null; "
    "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
    "$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text></text><text></text></binding></visual></toast>'); "
    "$t = $xml.GetElementsByTagName('text'); "
    "$t.Item(0).AppendChild($xml.CreateTextNode($env:MW_TITLE)) | Out-Null; "
    "$t.Item(1).AppendChild($xml.CreateTextNode($env:MW_MSG)) | Out-Null; "
    "$toast = New-Object Windows.UI.Notifications.ToastNotification $xml; "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($toast) } "
    "catch { Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
    "$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; "
    "$n.Visible = $true; $n.ShowBalloonTip(8000, $env:MW_TITLE, $env:MW_MSG, 'Info'); Start-Sleep -Seconds 9; $n.Dispose() }")


def notify_done(title, msg):
    """Notificação do Windows (toast; se falhar, balão da bandeja). Nunca levanta erro."""
    try:
        env_ = dict(os.environ)
        env_.update({"MW_TITLE": title, "MW_MSG": msg})
        subprocess.run(PS_BASE + [PS_TOAST], env=env_, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW if IS_WIN else 0, timeout=40)
    except Exception:
        pass


def sched_task_name(profile, day, at):
    safe = re.sub(r"[^\w -]", "_", profile).strip() or "perfil"
    return f"{SCHED_PREFIX} - {safe} - {DAY_SHORT.get(day, day[:3])} {at.replace(':', '')}"


def parse_auto_profile(args):
    """Nome do perfil dentro dos argumentos da tarefa (--auto=Perfil ou "--auto=Meu perfil")."""
    m = re.search(r'"--auto=([^"]*)"|--auto=(\S+)', args or "")
    return (m.group(1) or m.group(2)) if m else ""


def schedule_exe_and_args(profile, notify=True):
    """Programa e argumentos que o Agendador de Tarefas vai executar (o .exe instalado ou pythonw + script)."""
    exe, parts = self_command(["--auto=" + profile] + ([] if notify else ["--no-toast"]))
    return exe, subprocess.list2cmdline(parts)


def list_schedules():
    """Agendamentos do Shiro Boost no Agendador de Tarefas: lista de dicts já legíveis."""
    raw = run_ps_json(PS_SCHED_LIST, timeout=60)
    if isinstance(raw, dict):
        raw = [raw]
    rows = []
    for r in raw or []:
        name = str(r.get("Name") or "")
        args = str(r.get("Args") or "")
        m = re.match(re.escape(SCHED_PREFIX) + r" - (.*) - (\w+) (\d{4})$", name)
        if m:
            when = {v: k for k, v in DAY_SHORT.items()}.get(m.group(2), m.group(2))
            when = ("Todos os dias" if when == "Daily" else dict((en, pt) for pt, en in DAYS_PT).get(when, when)) \
                + f" às {m.group(3)[:2]}:{m.group(3)[2:]}"
            prof = parse_auto_profile(args) or m.group(1)
        else:
            when, prof = "semanal (agendamento antigo)", parse_auto_profile(args) or PROFILE_AUTO_DEFAULT
        code = str(r.get("Result") or "")
        res = {"0": "OK", "267011": "ainda não rodou", "267009": "rodando"}.get(code, f"código {code}" if code else "—")
        rows.append({"name": name, "profile": prof, "when": when, "next": str(r.get("Next") or "—"),
                     "last": str(r.get("Last") or "—"), "result": res, "state": str(r.get("State") or ""),
                     "notify": "--no-toast" not in args})
    rows.sort(key=lambda x: (x["profile"].lower(), x["when"]))
    return rows


def make_schedule_run(action, name="", profile="", day="Monday", day_label="", at="20:00", notify=True):
    """action: 'create' | 'remove' | 'runnow'."""
    def run(ctx):
        env_ = {"MW_TASK": name}
        if action == "create":
            if DEV:
                return Result(WARN, "Agendamentos só na versão estável instalada: o modo de teste (--dev) não cria "
                                    "agendamentos, para o Agendador nunca apontar para a versão de teste.")
            exe, args = schedule_exe_and_args(profile, notify)
            env_.update({"MW_EXE": exe, "MW_ARGS": args, "MW_DAY": day, "MW_TIME": at})
            rc, lines = run_ps(ctx, PS_SCHED_CREATE, env_)
            if rc == 0 and any(l.strip() == "OK" for l in lines):
                return Result(OK, f"Agendado: perfil '{profile}' · {day_label.lower()} às {at}"
                                  f"{' · com notificação ao terminar' if notify else ''}. "
                                  "Roda sem janela, como administrador, quando você estiver logado.")
            return Result(FAIL, "Não foi possível criar o agendamento", full=tail(lines, 8))
        if action == "remove":
            rc, lines = run_ps(ctx, PS_SCHED_REMOVE, env_)
            if rc == 0 and any(l.strip() == "OK" for l in lines):
                return Result(OK, "Agendamento removido")
            return Result(WARN, "Não consegui remover o agendamento (talvez já não exista)", full=tail(lines, 6))
        rc, lines = run_ps(ctx, PS_SCHED_RUNNOW, env_)
        if rc == 0 and any(l.strip() == "OK" for l in lines):
            return Result(OK, "Agendamento iniciado agora: ele roda sem janela; o relatório aparece no Histórico "
                              "quando terminar.")
        return Result(FAIL, "Não consegui iniciar o agendamento", full=tail(lines, 6))
    return run


def run_headless(profile_name, toast=True):
    """Modo --auto: roda um perfil sem janela (Agendador de Tarefas). Só Manutenção de risco 🟢/🟡."""
    ensure_log_dir()
    cfg = load_config()
    prof = get_profiles(cfg).get(profile_name) or default_profiles().get(profile_name)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    while os.path.exists(os.path.join(LOG_DIR, f"relatorio_{stamp}.txt")):
        stamp += "b"
    log_path = os.path.join(LOG_DIR, f"auto_{stamp}.log")
    ctx = Ctx(queue.Queue(), False, threading.Event(), log_path)
    if not prof:
        ctx.log("err", f"Perfil '{profile_name}' não encontrado em {CONFIG_PATH}.")
        ctx.close()
        return
    tasks = auto_eligible(prof.get("keys", []))
    saved = prof.get("choices", {})
    ctx.opts = {"iso": "", "choices": {}, "apps_action": "install", "custom_id": ""}
    for t in tasks:
        if t.choices:
            vals = list(t.choices)
            idx = vals.index(saved[t.key]) if saved.get(t.key) in vals else 0
            ctx.opts["choices"][t.key] = (idx, vals[idx])
    free0, _ = disk_info()
    t_start = time.time()
    results = []
    ctx.log("head", f"=== MANUTENÇÃO AGENDADA · perfil '{profile_name}' · v{APP_VERSION} · {platform.platform()} · "
                    f"{'administrador' if IS_ADMIN else 'sem administrador'} ===")
    for t in tasks:
        if t.admin and not IS_ADMIN:
            res = Result(SKIP, "Requer administrador")
        else:
            ctx.skip.clear()
            ctx.skip_hooks.clear()
            ctx.current_name = t.name
            ctx.choice, ctx.choice_text = ctx.opts["choices"].get(t.key, (0, ""))
            ctx.log("head", f"--- {t.name} ---")
            t0 = time.time()
            try:
                res = t.run(ctx)
            except Exception as e:
                ctx.log("err", traceback.format_exc())
                res = Result(FAIL, f"Erro inesperado: {e}")
            res.seconds = time.time() - t0
        lvl = {OK: "ok", WARN: "warn", FAIL: "err", SKIP: "info"}[res.status]
        ctx.log(lvl, f"{STATUS_LABEL[res.status]}  {t.name}: {res.detail}")
        results.append((t, res))
    free1, _ = disk_info()
    reboot = pending_reboot()
    report = build_report(results, False, free0, free1, reboot, time.time() - t_start, ctx.log_path,
                               tag=f"(agendada · perfil {profile_name})")
    try:
        with open(os.path.join(LOG_DIR, f"relatorio_{stamp}.txt"), "w", encoding="utf-8") as f:
            f.write(report)
    except Exception:
        pass
    ctx.log("head", "=== Finalizado ===")
    ctx.close()
    n = {OK: 0, WARN: 0, FAIL: 0, SKIP: 0}
    for _, r in results:
        n[r.status] += 1
    cfg["last_auto"] = {"when": dt.datetime.now().strftime("%d/%m/%Y %H:%M"), "profile": profile_name,
                        "summary": f"{n[OK]} ok · {n[WARN]} aviso(s) · {n[FAIL]} falha(s) · {n[SKIP]} ignorada(s)"}
    save_config(cfg)
    if toast and cfg.get("notify", True):
        freed = sum(r.freed for _, r in results)
        notify_done(f"{APP_NAME} · manutenção agendada concluída",
                    f"Perfil {profile_name}: {n[OK]} ok · {n[WARN]} aviso(s) · {n[FAIL]} falha(s)"
                    + (f" · liberou {fmt_size(freed)}" if freed else ""))


# ---- Reiniciar o Explorer (o app NÃO reinicia o PC: só avisa que é recomendável) ---------
def run_restart_explorer(ctx):
    run_cmd(ctx, ["taskkill", "/F", "/IM", "explorer.exe"])
    time.sleep(3)                                # o Windows costuma reabrir o Explorer sozinho
    if not process_running(ctx, "explorer.exe"):
        try:
            subprocess.Popen(["explorer.exe"], creationflags=CREATE_NO_WINDOW)
        except OSError as e:
            return Result(FAIL, f"O Explorer fechou e não reabriu sozinho: {e}. Abra o Gerenciador de Tarefas "
                                "(Ctrl+Shift+Esc) > Executar nova tarefa > explorer.exe")
    return Result(OK, "Explorer reiniciado")


# ---- Saúde dos discos (painel do topo) ---------------------------------------------
# Leitura direta do log SMART do NVMe (byte 5 = 'Percentage Used'), o mesmo dado que o Windows mostra em
# Configuracoes > Armazenamento. O campo 'Wear' do Get-StorageReliabilityCounter vem 0 em muitos NVMe e
# levava o app a mostrar 100% de vida util mesmo com desgaste real.
NVME_SMART_CS = r"""
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class SbNvme {
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
  static extern SafeFileHandle CreateFile(string n, uint a, uint s, IntPtr sec, uint d, uint f, IntPtr t);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool DeviceIoControl(SafeFileHandle h, uint c, byte[] i, int il, byte[] o, int ol, out int r, IntPtr ov);
  public static int PercentUsed(int disk) {
    uint[] accesses = new uint[] { 0xC0000000u, 0u };
    foreach (uint acc in accesses) {
      using (SafeFileHandle h = CreateFile("\\\\.\\PhysicalDrive" + disk, acc, 3u, IntPtr.Zero, 3u, 0u, IntPtr.Zero)) {
        if (h.IsInvalid) continue;
        byte[] inb = new byte[48];
        BitConverter.GetBytes(50).CopyTo(inb, 0);    // StorageDeviceProtocolSpecificProperty
        BitConverter.GetBytes(0).CopyTo(inb, 4);     // PropertyStandardQuery
        BitConverter.GetBytes(3).CopyTo(inb, 8);     // ProtocolTypeNvme
        BitConverter.GetBytes(2).CopyTo(inb, 12);    // NVMeDataTypeLogPage
        BitConverter.GetBytes(2).CopyTo(inb, 16);    // pagina de log 2 (SMART / Health)
        BitConverter.GetBytes(0).CopyTo(inb, 20);
        BitConverter.GetBytes(40).CopyTo(inb, 24);   // ProtocolDataOffset
        BitConverter.GetBytes(512).CopyTo(inb, 28);  // ProtocolDataLength
        byte[] outb = new byte[4096]; int ret;
        if (!DeviceIoControl(h, 0x2D1400u, inb, inb.Length, outb, outb.Length, out ret, IntPtr.Zero)) continue;
        if (ret < 54) continue;
        int off = BitConverter.ToInt32(outb, 24);
        int len = BitConverter.ToInt32(outb, 28);
        if (off < 40 || len < 6 || 8 + off + 6 > ret) continue;
        return outb[8 + off + 5];
      }
    }
    return -1;
  }
}
"""

PS_DISK_HEALTH = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'; "
    "Add-Type -TypeDefinition $env:SB_NVME_CS; "
    "$out = foreach($d in Get-PhysicalDisk){ "
    "$r = $d | Get-StorageReliabilityCounter; "
    "$nv = -1; if([string]$d.BusType -eq 'NVMe'){ try { $nv = [SbNvme]::PercentUsed([int]$d.DeviceId) } catch { $nv = -1 } }; "
    "$letters = @(Get-Partition -DiskNumber ([int]$d.DeviceId) | Where-Object DriveLetter | ForEach-Object { [string]$_.DriveLetter }); "
    "[pscustomobject]@{ Name=[string]$d.FriendlyName; Media=[string]$d.MediaType; Bus=[string]$d.BusType; "
    "Health=[string]$d.HealthStatus; Op=(@($d.OperationalStatus) -join ','); Size=[int64]$d.Size; "
    "Temp=$r.Temperature; Wear=$r.Wear; NvmeUsed=$nv; Hours=$r.PowerOnHours; ReadErr=$r.ReadErrorsTotal; "
    "WriteErr=$r.WriteErrorsTotal; Letters=$letters } }; "
    "ConvertTo-Json -InputObject @($out) -Compress -Depth 4")


def run_ps_quick(script, env=None, timeout=60):
    """Roda um script do PowerShell (sem janela). Devolve (código, saída, erro) como texto."""
    env_ = dict(os.environ)
    env_.update(env or {})
    r = subprocess.run(PS_BASE + [script], env=env_, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW if IS_WIN else 0, timeout=timeout)
    return (r.returncode, r.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff"),
            r.stderr.decode("utf-8", "replace").strip())


def run_ps_json(script, env=None, timeout=60):
    """Roda um script do PowerShell (sem janela) que imprime JSON e devolve o objeto Python (lista/dict)."""
    rc, text, err = run_ps_quick(script, env, timeout)
    r = types.SimpleNamespace(returncode=rc, stderr=err.encode("utf-8"))
    starts = [i for i in (text.find("["), text.find("{")) if i >= 0]
    if not starts:
        if r.returncode != 0:
            raise RuntimeError((err or "PowerShell falhou").strip()[-300:])
        return []
    return json.loads(text[min(starts):])


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def parse_disk_health(raw):
    """Normaliza o JSON do PowerShell: lista de discos com campos numéricos limpos e letras de unidade."""
    if isinstance(raw, dict):
        raw = [raw]
    disks = []
    for r in raw or []:
        if not isinstance(r, dict):
            continue
        letters = r.get("Letters") or []
        if isinstance(letters, str):
            letters = [letters]
        media = str(r.get("Media") or "").strip()
        bus = str(r.get("Bus") or "").strip()
        if media.lower() in ("", "unspecified", "0") and bus.lower() == "nvme":
            media = "SSD"
        # Desgaste: 1) SMART do NVMe (fonte do Windows); 2) contador do Windows so se for > 0 (0 e comum quando o
        # driver nao informa, entao NAO e tratado como 'disco novo'); caso contrario, sem dado (nunca inventa 100%).
        nv = _num(r.get("NvmeUsed"))
        wc = _num(r.get("Wear"))
        if nv is not None and 0 <= nv <= 255:
            wear, wsrc = float(min(100, nv)), "SMART NVMe"
        elif wc is not None and wc > 0:
            wear, wsrc = float(min(100, wc)), "contador do Windows"
        else:
            wear, wsrc = None, ""
        disks.append({"name": str(r.get("Name") or "Disco").strip(), "media": media if media.lower() not in ("unspecified", "0") else "",
                      "bus": bus if bus.lower() not in ("unknown", "0") else "", "health": str(r.get("Health") or "").strip(),
                      "op": str(r.get("Op") or "").strip(), "size": _num(r.get("Size")) or 0, "temp": _num(r.get("Temp")),
                      "wear": wear, "wear_src": wsrc, "hours": _num(r.get("Hours")), "rerr": _num(r.get("ReadErr")) or 0,
                      "werr": _num(r.get("WriteErr")) or 0, "letters": [str(x) for x in letters if x], "vols": []})
    return disks


def attach_usage(d):
    """Espaço (total/livre) das unidades que ficam neste disco."""
    vols = []
    for L in d.get("letters", []):
        try:
            u = shutil.disk_usage(f"{L}:\\")
            vols.append({"letter": L, "total": u.total, "free": u.free})
        except OSError:
            pass
    d["vols"] = vols
    return d


def collect_disk_health():
    return [attach_usage(d) for d in parse_disk_health(run_ps_json(PS_DISK_HEALTH, {"SB_NVME_CS": NVME_SMART_CS}, timeout=60))]


def disk_life_pct(d):
    """Vida util restante em % (inteiro) ou None quando o disco nao informa um desgaste confiavel."""
    w = d.get("wear")
    return None if w is None else int(max(0, min(100, round(100 - w))))


def disk_status(d):
    """('ok'|'warn'|'bad'|'unk', texto curto, [motivos]) a partir de saúde do Windows, desgaste, temperatura e erros."""
    lvl, why = 0, []
    h = d.get("health", "").lower()
    if h == "unhealthy":
        lvl = 2
        why.append("O Windows marcou este disco como NÃO saudável: faça backup e verifique o disco.")
    elif h == "warning":
        lvl = max(lvl, 1)
        why.append("O Windows está avisando que este disco precisa de atenção.")
    elif h and h != "healthy":
        lvl = max(lvl, 1)
        why.append(f"Estado informado pelo Windows: {d['health']}.")
    wear = d.get("wear")
    if wear is not None:
        if wear >= 90:
            lvl = 2
            why.append(f"Desgaste de {wear:.0f}%: perto do fim da vida útil.")
        elif wear >= 70:
            lvl = max(lvl, 1)
            why.append(f"Desgaste de {wear:.0f}%: planeje um backup/troca.")
    t = d.get("temp")
    if t:
        warn, bad = (50, 60) if d.get("media") == "HDD" else (65, 75)
        if t >= bad:
            lvl = 2
            why.append(f"Temperatura alta: {t:.0f} °C.")
        elif t >= warn:
            lvl = max(lvl, 1)
            why.append(f"Temperatura elevada: {t:.0f} °C.")
    errs = (d.get("rerr") or 0) + (d.get("werr") or 0)
    if errs > 0:
        lvl = max(lvl, 1)
        why.append(f"{errs} erro(s) de leitura/escrita registrados pelo disco.")
    if not h and wear is None and not t:
        return "unk", "Sem dados", ["O Windows não informou dados de saúde deste disco (comum em pendrives/discos virtuais)."]
    return ("ok", "Saudável", why) if lvl == 0 else (("warn", "Atenção", why) if lvl == 1 else ("bad", "Crítico", why))


def disk_details_text(d):
    st, label, why = disk_status(d)
    L = [f"{d['name']}", f"  Tipo ........... {d['media'] or '?'} · {d['bus'] or '?'} · {fmt_size(d['size']) if d['size'] else '?'}",
         f"  Saúde .......... {label}" + (f" (Windows: {d['health']})" if d["health"] else "")]
    if d["wear"] is not None:
        L.append(f"  Vida útil ...... {disk_life_pct(d)}% restante (desgaste {d['wear']:.0f}%, fonte: {d.get('wear_src') or 'Windows'})")
    else:
        L.append("  Vida útil ...... não informada por este disco")
    if d["temp"]:
        L.append(f"  Temperatura .... {d['temp']:.0f} °C")
    if d["hours"] is not None:
        L.append(f"  Horas ligado ... {int(d['hours']):,}".replace(",", ".") + f" h (≈ {int(d['hours'] // 24)} dias)")
    L.append(f"  Erros .......... leitura {int(d['rerr'])} · escrita {int(d['werr'])}")
    for v in d["vols"]:
        L.append(f"  Unidade {v['letter']}: ...... {fmt_size(v['free'])} livres de {fmt_size(v['total'])}")
    for w in why:
        L.append(f"  ⚠ {w}")
    return "\n".join(L)


# ---- Estado atual dos ajustes (somente leitura) ----------------------------------------
PS_STATE_BATCH = r"""
$ErrorActionPreference='SilentlyContinue'
$o = [ordered]@{}
$w = @(Get-WmiObject MSPower_DeviceEnable -Namespace root\wmi)
$o.usb = @($w | Where-Object { $_.InstanceName -like 'USB\*' } | ForEach-Object { [bool]$_.Enable })
$ids = @(Get-NetAdapter -Physical | ForEach-Object { $_.PnPDeviceID })
$o.net = @($w | ForEach-Object { $inst = $_.InstanceName; foreach($id in $ids){ if($id -and $inst -like ($id + '*')){ [bool]$_.Enable } } })
$o.dns = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' } | Get-DnsClientServerAddress -AddressFamily IPv4 | ForEach-Object { ($_.ServerAddresses -join ',') })
$o.winsat = [string](Get-ScheduledTask -TaskPath '\Microsoft\Windows\Maintenance\' -TaskName 'WinSAT').State
$o.defrag = [string](Get-ScheduledTask -TaskPath '\Microsoft\Windows\Defrag\' -TaskName 'ScheduledDefrag').State
ConvertTo-Json -InputObject $o -Compress -Depth 4
"""


def detect_all_states():
    """Lê o estado atual de todos os ajustes sem alterar nada: {chave: 'on'|'off'|'partial'|'unknown'}."""
    cache = {}
    try:
        raw = run_ps_json(PS_STATE_BATCH, timeout=60)
        cache["ps"] = raw if isinstance(raw, dict) else {}
    except Exception:
        cache["ps"] = {}
    out = {}
    for t in TWEAKS:
        det = getattr(t.run, "detect", None)
        try:
            out[t.key] = det(cache) if det else "unknown"
        except Exception:
            out[t.key] = "unknown"
    return out


def revert_variant(t):
    """Cópia do ajuste que, ao rodar, executa a opção de reverter (a última da lista de opções)."""
    return dataclasses.replace(t, name="Reverter: " + t.name, revert=True)


def revert_index(t):
    return max(0, len(t.choices) - 1)


# ---- Hardware e sistema (Painel) ----------------------------------------------------
PS_HARDWARE = r"""
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { $n = $_.Name; $vram = [int64]$_.AdapterRAM
  foreach($k in Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'){
    $p = Get-ItemProperty $k.PSPath
    if($p.DriverDesc -eq $n -and $p.'HardwareInformation.qwMemorySize'){ $vram = [int64]$p.'HardwareInformation.qwMemorySize'; break } }
  [pscustomobject]@{ Name = $n; Vram = $vram } })
$mem = @(Get-CimInstance Win32_PhysicalMemory)
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$dv = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').DisplayVersion
[pscustomobject]@{ Cpu = $cpu.Name; Cores = $cpu.NumberOfCores; Threads = $cpu.NumberOfLogicalProcessors; Gpus = $gpus;
  RamTotal = [int64]$cs.TotalPhysicalMemory; RamType = ($mem | Select-Object -First 1).SMBIOSMemoryType;
  RamSpeed = ($mem | Select-Object -First 1).ConfiguredClockSpeed; Sticks = $mem.Count; Os = $os.Caption;
  Build = $os.BuildNumber; Version = $dv; Boot = $os.LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss');
  Pc = $env:COMPUTERNAME; User = $env:USERNAME } | ConvertTo-Json -Compress -Depth 4
"""
RAM_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 34: "DDR5"}


def parse_hardware(r):
    """Normaliza o JSON do PowerShell em campos simples para o Painel."""
    if not isinstance(r, dict):
        return {}
    gpus = r.get("Gpus") or []
    if isinstance(gpus, dict):
        gpus = [gpus]
    gl = [{"name": str(g.get("Name") or "").strip(), "vram": _num(g.get("Vram")) or 0} for g in gpus if isinstance(g, dict)]

    def dedicated(g):                                   # prefere a placa dedicada à integrada/básica
        n = g["name"].lower()
        return (any(k in n for k in ("nvidia", "geforce", "radeon rx", "radeon pro", "arc ")), g["vram"])
    gl.sort(key=dedicated, reverse=True)
    return {"cpu": str(r.get("Cpu") or "").strip(), "cores": int(_num(r.get("Cores")) or 0),
            "threads": int(_num(r.get("Threads")) or 0), "gpus": gl, "ram_total": int(_num(r.get("RamTotal")) or 0),
            "ram_type": RAM_TYPES.get(int(_num(r.get("RamType")) or 0), ""), "ram_speed": int(_num(r.get("RamSpeed")) or 0),
            "os": str(r.get("Os") or "").replace("Microsoft ", "").strip(), "version": str(r.get("Version") or ""),
            "build": str(r.get("Build") or ""), "boot": str(r.get("Boot") or ""), "pc": str(r.get("Pc") or ""),
            "user": str(r.get("User") or "")}


def collect_hardware():
    return parse_hardware(run_ps_json(PS_HARDWARE, timeout=60))


def uptime_text(boot):
    """'2026-10-17 08:30:00' -> '3 d 4 h' (tempo desde que o PC ligou)."""
    try:
        sec = (dt.datetime.now() - dt.datetime.strptime(boot, "%Y-%m-%d %H:%M:%S")).total_seconds()
    except (ValueError, TypeError):
        return "—"
    d, rem = divmod(int(max(0, sec)), 86400)
    h, m = rem // 3600, (rem % 3600) // 60
    return f"{d} d {h} h" if d else (f"{h} h {m} min" if h else f"{m} min")


# ---- Pontos de restauração ----------------------------------------------------------
PS_RESTORE_LIST = r"""
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'
$x = Get-ComputerRestorePoint | ForEach-Object { [pscustomobject]@{ Seq = [int]$_.SequenceNumber; Desc = [string]$_.Description;
  When = ([Management.ManagementDateTimeConverter]::ToDateTime($_.CreationTime)).ToString('yyyy-MM-dd HH:mm'); Type = [int]$_.RestorePointType } }
ConvertTo-Json -InputObject @($x) -Compress
"""
PS_RESTORE_CREATE = r"""
$ErrorActionPreference='Stop'
$k = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore'
$old = (Get-ItemProperty $k -Name SystemRestorePointCreationFrequency -ErrorAction SilentlyContinue).SystemRestorePointCreationFrequency
Set-ItemProperty $k -Name SystemRestorePointCreationFrequency -Value 0 -Type DWord
try { Checkpoint-Computer -Description $env:MW_DESC -RestorePointType MODIFY_SETTINGS }
finally { if($null -eq $old){ Remove-ItemProperty $k -Name SystemRestorePointCreationFrequency -ErrorAction SilentlyContinue }
          else { Set-ItemProperty $k -Name SystemRestorePointCreationFrequency -Value $old -Type DWord } }
'OK'
"""
RP_TYPES = {0: "Instalação de app", 1: "Desinstalação de app", 10: "Instalação de driver", 12: "Alteração de configurações",
            13: "Cancelamento de operação", 7: "Revertido"}


def list_restore_points():
    raw = run_ps_json(PS_RESTORE_LIST, timeout=60)
    if isinstance(raw, dict):
        raw = [raw]
    rows = [{"seq": int(_num(r.get("Seq")) or 0), "desc": str(r.get("Desc") or "").strip(), "when": str(r.get("When") or ""),
             "type": RP_TYPES.get(int(_num(r.get("Type")) or -1), "Manual/Outro")} for r in raw or [] if isinstance(r, dict)]
    rows.sort(key=lambda r: r["seq"], reverse=True)
    return rows


def make_restore_create(desc):
    def run(ctx):
        rc, lines = run_ps(ctx, PS_RESTORE_CREATE, {"MW_DESC": desc})
        if rc == 0 and any(l.strip() == "OK" for l in lines):
            return Result(OK, f"Ponto de restauração criado: {desc}")
        return Result(WARN, "Não foi possível criar (a Proteção do Sistema pode estar desativada para o disco C:)",
                      full="\n".join(lines[-8:]))
    return run


def make_restore_remove(seq, desc):
    def run(ctx):
        try:
            rc = ctypes.windll.srclient.SRRemoveRestorePoint(ctypes.c_ulong(seq))
        except Exception as e:
            return Result(FAIL, f"Não consegui chamar a API de restauração: {e}")
        ctx.log("info", f"  SRRemoveRestorePoint({seq}) -> {rc}")
        if rc == 0:
            return Result(OK, f"Ponto de restauração excluído: {desc}")
        return Result(WARN, f"O Windows não excluiu o ponto de restauração (código {rc})")
    return run



# ---- Relatório (extraído da antiga classe App) ----
def build_report(results, dry, free0, free1, reboot, secs, log_path, tag=""):
    n = {OK: 0, WARN: 0, FAIL: 0, SKIP: 0}
    freed = 0
    for _, r in results:
        n[r.status] += 1
        freed += r.freed
    L = ["=" * 70,
         "RELATÓRIO DE " + ("ANÁLISE" if dry else "MANUTENÇÃO") + " DO WINDOWS" + (" " + tag if tag else ""),
         "=" * 70,
         "Data/hora ........ " + dt.datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
         "Versão do app .... " + APP_NAME + " v" + APP_VERSION,
         "Sistema ........... " + platform.platform(),
         "Administrador ..... " + ("sim" if IS_ADMIN else "não"),
         "Duração ........... " + fmt_time(secs)]
    if not dry:
        L += [f"Espaço livre ..... antes {fmt_size(free0)} → depois {fmt_size(free1)}",
              f"Liberado (apagado) {fmt_size(freed)}",
              f"Bytes liberados .. {int(freed)}"]
    L += [f"Resumo ............ {n[OK]} ok · {n[WARN]} aviso(s) · {n[FAIL]} falha(s) · {n[SKIP]} ignorada(s)"]
    if reboot:
        L += ["", "⚠ O Windows indica que há uma REINICIALIZAÇÃO PENDENTE. Reinicie o PC quando puder."]
    L += ["", "-" * 70, "RESULTADO POR TAREFA", "-" * 70]
    for t, r in results:
        L.append(f"{STATUS_LABEL[r.status]:<12} {t.name}  ({fmt_time(r.seconds)})")
        L.append(f"             {r.detail}")
        if r.full:
            for l in r.full.splitlines():
                L.append("             · " + l)
    L += ["", "Log completo: " + log_path]
    return "\n".join(L) + "\n"


# ---- Novidades da versão, alertas e configurações (1.5.0) -------------------
WHATS_NEW = {
    "1.5.0": [
        "Nova aba Bugs e sugestões para relatar problemas e enviar ideias.",
        "Aviso quando um disco está quase cheio.",
        "Busca global por páginas, ajustes e tarefas.",
        "Diagnóstico de gargalos com leitura de CPU, memória, disco e inicialização.",
        "Lista de arquivos grandes e possíveis duplicados, sem apagar nada.",
        "Exportar e importar configurações em arquivo JSON.",
        "Aviso quando a saúde de um disco piora em relação ao registro anterior.",
    ],
}

# Sinais de que já houve uso em versão anterior (para não mostrar "o que mudou"
# numa instalação nova, mas mostrar para quem atualizou de uma versão sem o registro).
_PRIOR_USE_KEYS = ("clean_history", "profiles", "debloat_removed", "app_optimize",
                   "startup_removed", "app_cache_history", "services_changed", "choices",
                   "iso", "last_auto", "notify")


def _has_prior_use(cfg):
    if not isinstance(cfg, dict):
        return False
    for k in _PRIOR_USE_KEYS:
        if k not in cfg:
            continue
        v = cfg[k]
        # "notify" pode estar desligado (False) e ainda assim é sinal de uso anterior.
        if k == "notify" or v:
            return True
    return False


def whats_new_pending(cfg, current=APP_VERSION):
    """(mostrar, versão, itens) do resumo "o que mudou" da versão atual.

    Mostra quando a última versão vista é anterior à atual. Sem registro de
    versão vista, mostra só se houver sinais de uso anterior (atualização de
    versão antiga); instalação nova, sem sinais, não mostra. Registro ilegível
    é tratado como uso anterior, para o resumo aparecer uma vez e ser regravado.
    """
    items = list(WHATS_NEW.get(current) or [])
    if not items:
        return False, current, []
    cfg = cfg if isinstance(cfg, dict) else {}
    seen = cfg.get("last_seen_version")
    if seen == current:
        return False, current, items
    if seen:
        a, b = parse_version(seen), parse_version(current)
        if a and b:
            return a < b, current, items
        return True, current, items
    return _has_prior_use(cfg), current, items


def mark_whats_new_seen(cfg, current=APP_VERSION):
    """Registra a versão atual como vista, grava a configuração e devolve o cfg."""
    cfg = cfg if isinstance(cfg, dict) else {}
    cfg["last_seen_version"] = current
    save_config(cfg)
    return cfg


def low_disk_alerts(vols=None):
    """Unidades fixas quase cheias, da pior para a menos grave.

    Cada item: {letter, total, free, pct_free, level}. level é "bad" com menos
    de 5% livres ou menos de 10 GB livres, e "warn" com menos de 10% livres ou
    menos de 20 GB livres. Sem vols, coleta das unidades fixas; vols aceita
    tuplas (letter, total, free) ou dicts {letter, total, free} (para teste).
    """
    gb = 1024 ** 3
    if vols is None:
        vols = []
        for letter in fixed_drives():
            try:
                u = shutil.disk_usage(f"{letter}:\\")
                vols.append((letter, u.total, u.free))
            except OSError:
                continue
    out = []
    for v in vols or []:
        if isinstance(v, dict):
            letter, total, free = v.get("letter"), _num(v.get("total")), _num(v.get("free"))
        else:
            try:
                letter, total, free = v[0], _num(v[1]), _num(v[2])
            except (TypeError, IndexError):
                continue
        if not total or total <= 0 or free is None or free < 0:
            continue
        pct_free = free * 100.0 / total
        if pct_free < 5 or free < 10 * gb:
            level = "bad"
        elif pct_free < 10 or free < 20 * gb:
            level = "warn"
        else:
            continue
        out.append({"letter": str(letter or "").strip().rstrip(":").upper(),
                    "total": int(total), "free": int(free),
                    "pct_free": round(pct_free, 1), "level": level})
    out.sort(key=lambda a: (0 if a["level"] == "bad" else 1, a["pct_free"], a["free"]))
    return out


# Chaves de configuração conhecidas do app (motor + interface). Na importação,
# qualquer outra chave é descartada; arquivo sem nenhuma chave conhecida é recusado.
KNOWN_CONFIG_KEYS = frozenset((
    "app_cache_history", "app_optimize", "choices", "clean_history", "debloat_removed",
    "iso", "last_auto", "notify", "profiles", "services_changed", "startup_removed",
    "last_seen_version", "disk_health_state",
))
_CONFIG_MAX_BYTES = 5 * 1024 * 1024


def export_config(path, cfg=None):
    """Exporta a configuração para um arquivo JSON. Devolve (ok, mensagem).

    A escrita é atômica (temporário na mesma pasta + troca), como em save_config.
    """
    cfg = load_config() if cfg is None else cfg
    if not isinstance(cfg, dict):
        return False, "Não há configuração válida para exportar."
    tmp = str(path) + ".tmp"
    try:
        pasta = os.path.dirname(os.path.abspath(str(path)))
        os.makedirs(pasta, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except (OSError, TypeError, ValueError) as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False, f"Não foi possível exportar as configurações: {e}"
    return True, f"Configurações exportadas para {path}."


def _json_value_ok(v, depth=0):
    """True se o valor é um tipo JSON simples (sem NaN/Infinito nem aninhamento absurdo)."""
    if v is None or isinstance(v, (bool, str)):
        return True
    if isinstance(v, int):
        return True
    if isinstance(v, float):
        return v == v and v not in (float("inf"), float("-inf"))
    if depth > 20:
        return False
    if isinstance(v, list):
        return all(_json_value_ok(x, depth + 1) for x in v)
    if isinstance(v, dict):
        return all(isinstance(k, str) and _json_value_ok(x, depth + 1) for k, x in v.items())
    return False


def import_config(path):
    """Importa configurações de um arquivo JSON. Devolve (ok, mensagem, novo_cfg ou None).

    Valida existência, tamanho (máx. 5 MB), JSON em formato de objeto e tipos
    JSON. Só chaves conhecidas do app são mantidas; chaves desconhecidas são
    descartadas em silêncio, e arquivo sem nenhuma chave conhecida é recusado.
    Arquivo inválido não toca na configuração atual. Antes de gravar, a
    configuração atual é copiada para CONFIG_PATH + ".bak".
    """
    try:
        size = os.path.getsize(path)
    except OSError:
        return False, f"O arquivo não existe: {path}", None
    if size > _CONFIG_MAX_BYTES:
        return False, "O arquivo é maior que 5 MB e não foi importado.", None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return False, f"Não foi possível ler o arquivo de configurações: {e}", None
    if not isinstance(data, dict):
        return False, "O arquivo não contém um objeto de configurações válido.", None
    novo = {k: v for k, v in data.items() if k in KNOWN_CONFIG_KEYS}
    if not novo:
        return False, "O arquivo não contém nenhuma configuração conhecida do app.", None
    if not all(_json_value_ok(v) for v in novo.values()):
        return False, "O arquivo contém valores em formato não aceito.", None
    backup = CONFIG_PATH + ".bak"
    tinha_backup = False
    if os.path.exists(CONFIG_PATH):
        try:
            shutil.copy2(CONFIG_PATH, backup)
            tinha_backup = True
        except OSError as e:
            return False, f"Não foi possível guardar a cópia da configuração atual: {e}", None
    if not save_config(novo):
        if tinha_backup:
            try:
                shutil.copy2(backup, CONFIG_PATH)
            except OSError:
                pass
        return False, "Não foi possível gravar a configuração importada.", None
    return True, "Configurações importadas. A configuração anterior ficou guardada em cópia de segurança.", novo


# ---- Busca global -------------------------------------------------------------
SEARCH_PAGES = [
    ("painel", "Painel", "Visão geral do sistema, hardware, espaço livre e saúde dos discos"),
    ("otim", "Otimizações", "Ajustes de desempenho, energia, rede, privacidade e aparência"),
    ("limpeza", "Limpeza", "Arquivos temporários, caches e espaço recuperável"),
    ("debloat", "Debloat", "Remoção de programas pré-instalados do Windows"),
    ("drivers", "Drivers", "Drivers instalados, datas e páginas oficiais dos fabricantes"),
    ("appopt", "Otimizar apps", "Cache e configurações de programas conhecidos"),
    ("diag", "Diagnóstico", "Gargalos de CPU, memória, disco do sistema e inicialização"),
    ("arquivos", "Arquivos grandes", "Arquivos grandes e possíveis duplicados, sem apagar nada"),
    ("manut", "Manutenção", "Verificação, reparo e tarefas de manutenção do Windows"),
    ("inic", "Inicialização", "Programas e serviços que iniciam com o Windows"),
    ("rest", "Restauração", "Pontos de restauração do sistema"),
    ("apps", "Programas", "Instalação e atualização de programas pelo winget"),
    ("tools", "Ferramentas", "Ferramentas do Windows e utilitários rápidos"),
    ("logs", "Relatório e logs", "Relatórios, histórico de limpezas e registros das execuções"),
    ("feedback", "Bugs e sugestões", "Relato de problemas e envio de sugestões"),
    ("config", "Configurações", "Perfis, avisos, exportar e importar configurações"),
    ("agenda", "Agendamentos", "Manutenção agendada em dias e horários definidos"),
]


def search_app(query, limit=12):
    """Busca global sem acento/caixa em páginas, ajustes e tarefas.

    Devolve [{title, sub, page, key, kind}], kind "page" | "tweak" | "task".
    Todos os termos da busca precisam casar no título ou na descrição; itens
    com casamento no título vêm primeiro. Busca vazia devolve lista vazia.
    Tarefas da categoria Limpeza apontam para a página "limpeza" (é lá que
    aparecem na interface), mesmo com tab "manut"; as demais, para "manut".
    """
    terms = strip_accents(str(query or "")).split()
    if not terms or limit <= 0:
        return []
    candidatos = []
    for key, titulo, descricao in SEARCH_PAGES:
        candidatos.append({"title": titulo, "sub": descricao, "page": key, "key": key,
                          "kind": "page", "_hay": f"{titulo} {descricao}"})
    for t in TWEAKS:
        candidatos.append({"title": t.name, "sub": f"{t.cat} · {t.desc}"[:110],
                           "page": "otim", "key": t.key, "kind": "tweak",
                           "_hay": f"{t.name} {t.cat} {t.desc}"})
    for t in ALL_TASKS:
        if t.tab not in ("manut", "limpeza", "both"):
            continue
        page = "limpeza" if (t.tab == "limpeza" or t.cat == "Limpeza") else "manut"
        candidatos.append({"title": t.name, "sub": f"{t.cat} · {t.desc}"[:110],
                           "page": page, "key": t.key, "kind": "task",
                           "_hay": f"{t.name} {t.cat} {t.desc}"})
    ordem_kind = {"page": 0, "tweak": 1, "task": 2}
    achados = []
    for i, c in enumerate(candidatos):
        titulo_norm = strip_accents(c["title"])
        hay_norm = strip_accents(c["_hay"])
        if not all(term in hay_norm for term in terms):
            continue
        no_titulo = sum(1 for term in terms if term in titulo_norm)
        faixa = 0 if no_titulo == len(terms) else (1 if no_titulo else 2)
        achados.append((faixa, ordem_kind[c["kind"]], i, c))
    achados.sort(key=lambda x: x[:3])
    return [{k: c[k] for k in ("title", "sub", "page", "key", "kind")}
            for _, _, _, c in achados[:limit]]


# ---- Aviso de piora da saúde dos discos ---------------------------------------
def disk_health_alerts(disks, cfg):
    """Compara a saúde atual dos discos com o registro anterior e avisa pioras.

    disks segue o formato de parse_disk_health. O estado fica em
    cfg["disk_health_state"] = {id: {life, errors}}, com id = nome + tamanho.
    Na primeira leitura de um disco, só registra, sem aviso. Avisa se a vida
    útil caiu ou se os erros de leitura/escrita aumentaram; sem dado de vida
    útil, compara só os erros. Atualiza o cfg com o estado atual, mantendo
    registros de discos ausentes nesta leitura. Não grava a configuração:
    quem chama decide quando salvar.
    """
    if not isinstance(cfg, dict):
        cfg = {}
    estado = cfg.get("disk_health_state")
    if not isinstance(estado, dict):
        estado = {}
    alertas = []
    for d in disks or []:
        if not isinstance(d, dict):
            continue
        nome = str(d.get("name") or "Disco").strip() or "Disco"
        try:
            tamanho = int(d.get("size") or 0)
        except (TypeError, ValueError):
            tamanho = 0
        disco_id = f"{nome}|{tamanho}"
        life = disk_life_pct(d)
        errors = int((d.get("rerr") or 0) + (d.get("werr") or 0))
        anterior = estado.get(disco_id)
        if isinstance(anterior, dict):
            motivos = []
            life_ant = anterior.get("life")
            if life is not None and isinstance(life_ant, (int, float)) and life < life_ant:
                motivos.append(f"vida útil registrada caiu de {int(life_ant)}% para {life}%")
            err_ant = anterior.get("errors")
            if isinstance(err_ant, (int, float)) and errors > err_ant:
                motivos.append(f"erros de leitura/escrita registrados subiram de {int(err_ant)} para {errors}")
            if motivos:
                alertas.append(f"Saúde do disco {nome}: " + "; ".join(motivos) +
                               ". Vale manter cópia de segurança dos arquivos importantes.")
        estado[disco_id] = {"life": life, "errors": errors}
    cfg["disk_health_state"] = estado
    return alertas


# ---- Diagnóstico de gargalos --------------------------------------------------
PS_DIAGNOSIS = r"""
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'
$cpus = @(Get-CimInstance Win32_Processor)
$cpu = $cpus | Select-Object -First 1
$loads = @($cpus | ForEach-Object { $_.LoadPercentage } | Where-Object { $null -ne $_ })
$load = if($loads.Count){ [int][Math]::Round(($loads | Measure-Object -Average).Average) } else { $null }
$os = Get-CimInstance Win32_OperatingSystem
$vol = Get-CimInstance Win32_LogicalDisk | Where-Object { $_.DeviceID -eq $env:SystemDrive } | Select-Object -First 1
$media = ''
try {
  $dn = (Get-Partition -DriveLetter $env:SystemDrive.TrimEnd(':')).DiskNumber
  $pd = Get-PhysicalDisk | Where-Object { [int]$_.DeviceId -eq [int]$dn } | Select-Object -First 1
  $media = [string]$pd.MediaType
  if($media -in @('', 'Unspecified', '0') -and [string]$pd.BusType -eq 'NVMe'){ $media = 'SSD' }
} catch { }
[pscustomobject]@{ CpuName = [string]$cpu.Name; Cores = $cpu.NumberOfCores;
  Threads = $cpu.NumberOfLogicalProcessors; CpuLoad = $load;
  RamTotal = [int64]$os.TotalVisibleMemorySize * 1024; RamFree = [int64]$os.FreePhysicalMemory * 1024;
  SysLetter = $env:SystemDrive.TrimEnd(':'); SysTotal = [int64]$vol.Size; SysFree = [int64]$vol.FreeSpace;
  Media = $media } | ConvertTo-Json -Compress -Depth 4
"""


def _pct(parte, total):
    if not total or parte is None:
        return None
    return round(max(0.0, min(100.0, parte * 100.0 / total)), 1)


def parse_diagnosis(raw):
    """Normaliza a leitura bruta e monta os achados do diagnóstico de gargalos.

    raw é o JSON do PowerShell (CpuName, Cores, Threads, CpuLoad, RamTotal,
    RamFree, SysLetter, SysTotal, SysFree, Media, StartupCount), em bytes.
    Devolve {cpu, ram, sysdisk, startup, findings}; cada finding é
    {level: "ok"|"warn"|"bad", title, text, page}. Leitura sem dados não vira
    "tudo certo": vira aviso de coleta incompleta.
    """
    raw = raw if isinstance(raw, dict) else {}
    load = _num(raw.get("CpuLoad"))
    cpu = {"name": str(raw.get("CpuName") or "").strip(),
           "cores": int(_num(raw.get("Cores")) or 0),
           "threads": int(_num(raw.get("Threads")) or 0),
           "load": None if load is None else int(max(0, min(100, round(load))))}
    ram_total = int(_num(raw.get("RamTotal")) or 0)
    ram_free = _num(raw.get("RamFree"))
    ram = {"total": ram_total, "free": None if ram_free is None else int(ram_free),
           "used_pct": _pct(ram_total - ram_free, ram_total) if ram_free is not None else None}
    sys_total = int(_num(raw.get("SysTotal")) or 0)
    sys_free = _num(raw.get("SysFree"))
    media = str(raw.get("Media") or "").strip()
    if media.lower() in ("unspecified", "unknown", "0"):
        media = ""
    elif "ssd" in media.lower():
        media = "SSD"
    elif "hdd" in media.lower():
        media = "HDD"
    sysdisk = {"letter": str(raw.get("SysLetter") or "").strip().rstrip(":").upper(),
               "total": sys_total, "free": None if sys_free is None else int(sys_free),
               "pct_free": _pct(sys_free, sys_total), "media": media}
    startup_count = _num(raw.get("StartupCount"))
    startup = {"count": None if startup_count is None else int(startup_count)}

    findings = []

    def add(level, title, text, page):
        findings.append({"level": level, "title": title, "text": text, "page": page})

    if ram["used_pct"] is not None and ram["used_pct"] >= 90:
        add("bad", "Memória quase cheia",
            f"Leitura de {ram['used_pct']:.0f}% da memória em uso. Programas abertos e itens de "
            "inicialização são os primeiros pontos de verificação.", "inic")
    elif ram["used_pct"] is not None and ram["used_pct"] >= 80:
        add("warn", "Memória com uso alto",
            f"Leitura de {ram['used_pct']:.0f}% da memória em uso. Vale observar quais programas "
            "ficam abertos em segundo plano.", "inic")
    if sysdisk["pct_free"] is not None and sysdisk["pct_free"] < 5:
        add("bad", "Disco do sistema quase cheio",
            f"Unidade {sysdisk['letter'] or 'do sistema'}: com {sysdisk['pct_free']:.0f}% livres "
            f"({fmt_size(sysdisk['free'] or 0)}). Pouco espaço livre atrapalha atualizações e arquivos temporários.",
            "limpeza")
    elif sysdisk["pct_free"] is not None and sysdisk["pct_free"] < 10:
        add("warn", "Disco do sistema com pouco espaço livre",
            f"Unidade {sysdisk['letter'] or 'do sistema'}: com {sysdisk['pct_free']:.0f}% livres "
            f"({fmt_size(sysdisk['free'] or 0)}). Uma limpeza pode recuperar espaço.", "limpeza")
    if cpu["load"] is not None and cpu["load"] >= 90:
        add("warn", "CPU com carga alta nesta leitura",
            f"Carga de {cpu['load']}% no instante da leitura. Pode ser um pico momentâneo; "
            "vale repetir a leitura e observar o Gerenciador de Tarefas.", "painel")
    if startup["count"] is not None and startup["count"] > 25:
        add("bad", "Muitos itens de inicialização",
            f"{startup['count']} itens habilitados para iniciar com o Windows. Desativar os que "
            "não são necessários tende a deixar a entrada no Windows mais leve.", "inic")
    elif startup["count"] is not None and startup["count"] > 15:
        add("warn", "Vários itens de inicialização",
            f"{startup['count']} itens habilitados para iniciar com o Windows. Vale revisar a lista "
            "e desativar os que não são necessários.", "inic")
    if media == "HDD":
        add("warn", "Disco do sistema é um HD mecânico",
            "HD mecânico como disco do sistema costuma deixar abertura de programas e do próprio "
            "Windows mais lenta que um SSD. É uma característica do hardware, não um defeito.", "painel")

    tem_dado = bool(cpu["name"] or ram_total or sys_total or startup["count"] is not None)
    if raw.get("_coleta_falhou") or not tem_dado:
        add("warn", "Leitura incompleta",
            "Não foi possível coletar todos os dados desta leitura. Tentar novamente pode completar o diagnóstico.",
            "painel")
    elif not findings:
        add("ok", "Nenhum gargalo evidente nesta leitura",
            "CPU, memória, espaço no disco do sistema e itens de inicialização dentro do esperado "
            "no instante da leitura.", "painel")
    ordem = {"bad": 0, "warn": 1, "ok": 2}
    findings.sort(key=lambda f: ordem[f["level"]])
    return {"cpu": cpu, "ram": ram, "sysdisk": sysdisk, "startup": startup, "findings": findings}


def collect_diagnosis():
    """Coleta o diagnóstico (PowerShell fixo, sem texto livre) e devolve parse_diagnosis.

    A contagem de inicialização reaproveita list_startup (só itens habilitados).
    Falha de coleta não levanta exceção: volta como finding de leitura incompleta.
    """
    raw = {}
    try:
        got = run_ps_json(PS_DIAGNOSIS, timeout=60)
        if isinstance(got, dict):
            raw = got
        else:
            raw["_coleta_falhou"] = True
    except Exception:
        raw["_coleta_falhou"] = True
    if not _num(raw.get("SysTotal")):
        free, total = disk_info()
        if total:
            raw.setdefault("SysLetter", SYSDRIVE[:1])
            raw["SysTotal"], raw["SysFree"] = total, free
    try:
        raw["StartupCount"] = sum(1 for i in list_startup() if i.get("enabled"))
    except Exception:
        pass
    return parse_diagnosis(raw)


# ---- Arquivos grandes e duplicados (somente leitura) --------------------------
_SCAN_PROTECTED_DIRS = frozenset((
    "windows", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information", "appdata", "recovery", "perflogs",
))


def _path_has_protected_dir(path):
    partes = re.split(r"[\\/]+", str(path))
    return any(p.strip().lower() in _SCAN_PROTECTED_DIRS for p in partes if p.strip())


def _partial_hash(path, size):
    """Hash dos primeiros e últimos 64 KB (mais o tamanho), para confirmar duplicados."""
    h = hashlib.sha256()
    h.update(str(size).encode("ascii"))
    with open(path, "rb") as f:
        h.update(f.read(64 * 1024))
        if size > 64 * 1024:
            f.seek(max(0, size - 64 * 1024))
            h.update(f.read(64 * 1024))
    return h.hexdigest()


def scan_large_files(roots=None, min_size=100 * 1024 * 1024, dup_min_size=10 * 1024 * 1024,
                     limit=200, time_limit=180, cancel=None):
    """Procura arquivos grandes e possíveis duplicados. Nunca apaga nada.

    Devolve {large: [{path, size, mtime}], duplicates: [{size, paths}],
    scanned, truncated}. scanned conta arquivos regulares examinados;
    truncated indica corte por tempo, limite ou cancelamento. Pastas
    protegidas (Windows, Program Files, AppData etc.) são excluídas em
    qualquer nível, inclusive se uma raiz apontar para dentro delas.
    Junções e links não são seguidos. Duplicados são agrupados por tamanho
    e confirmados por hash parcial, nunca só pelo tamanho.
    Sem roots, varre o perfil do usuário e a raiz das outras unidades fixas.
    cancel é um threading.Event opcional.
    """
    if roots is None:
        roots = [USERPROFILE] + [f"{l}:\\" for l in fixed_drives()
                                 if l.upper() != SYSDRIVE[:1].upper()]
    elif isinstance(roots, (str, os.PathLike)):
        roots = [roots]
    deadline = time.monotonic() + time_limit if time_limit else None
    truncated = False

    def cortado():
        return bool((cancel is not None and cancel.is_set()) or
                    (deadline is not None and time.monotonic() >= deadline))

    large = []
    por_tamanho = {}
    scanned = 0
    vistos = 0
    pilha = []
    raizes_vistas = set()
    for r in roots or []:
        r = os.fspath(r)
        chave = os.path.normcase(os.path.abspath(r))
        if chave in raizes_vistas or _path_has_protected_dir(r) or is_reparse_path(r):
            continue
        raizes_vistas.add(chave)
        pilha.append(r)
    while pilha:
        if cortado():
            truncated = True
            break
        pasta = pilha.pop()
        try:
            with os.scandir(pasta) as it:
                entradas = list(it)
        except OSError:
            continue
        for e in entradas:
            vistos += 1
            if vistos % 256 == 0 and cortado():
                truncated = True
                break
            try:
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() in _SCAN_PROTECTED_DIRS or is_reparse_path(e.path):
                        continue
                    pilha.append(e.path)
                    continue
                if not e.is_file(follow_symlinks=False) or is_reparse_path(e.path):
                    continue
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            scanned += 1
            if st.st_size >= min_size:
                large.append({"path": e.path, "size": int(st.st_size), "mtime": st.st_mtime})
            if st.st_size >= dup_min_size:
                por_tamanho.setdefault(int(st.st_size), []).append(e.path)
        if truncated:
            break

    large.sort(key=lambda x: x["size"], reverse=True)
    if len(large) > limit:
        truncated = True
        large = large[:max(0, limit)]

    duplicates = []
    for size in sorted((s for s, ps in por_tamanho.items() if len(ps) >= 2), reverse=True):
        if cortado():
            truncated = True
            break
        por_hash = {}
        for path in por_tamanho[size]:
            if cortado():
                truncated = True
                break
            try:
                digest = _partial_hash(path, size)
            except OSError:
                continue
            por_hash.setdefault(digest, []).append(path)
        for paths in por_hash.values():
            if len(paths) >= 2:
                duplicates.append({"size": size, "paths": sorted(paths)})
    duplicates.sort(key=lambda g: g["size"], reverse=True)
    if len(duplicates) > 100:
        truncated = True
        duplicates = duplicates[:100]
    return {"large": large, "duplicates": duplicates,
            "scanned": scanned, "truncated": truncated}


def open_file_location(path):
    """Abre o Explorer com o arquivo selecionado. Devolve (ok, mensagem)."""
    if not path or not os.path.exists(path):
        return False, f"O caminho não existe: {path}"
    if not IS_WIN:
        return False, "disponível só no Windows"
    try:        # deixa o Explorer trazer a janela para frente (o app roda como administrador)
        ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
    except Exception:
        pass
    try:
        subprocess.Popen(["explorer.exe", "/select," + os.path.normpath(str(path))],
                         creationflags=CREATE_NO_WINDOW)
        return True, "explorer.exe"
    except OSError as e:
        return False, f"Não foi possível abrir o Explorer: {e}"


# ---- Logo embutida ----
ICON_ICO_B64 = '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'
