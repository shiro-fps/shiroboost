# Shiro Boost - interface PySide6 (Qt). Este arquivo é a INTERFACE; o "motor" (limpeza, ajustes, reparo) está em motor.py.
# Os arquivos desta pasta são lidos de fora do .exe: módulos novos da biblioteca padrão
# precisam ser importados também no launcher.py para entrarem no programa gerado.
import os, sys, time, threading, queue, traceback, subprocess, platform, html, re
import datetime as dt
import ctypes
from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QRectF, Property, Signal, QTimer, QSize, QByteArray, QPoint, QEvent
from PySide6.QtGui import QColor, QPainter, QFont, QIcon, QPixmap, QPalette, QPen, QGuiApplication
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QHBoxLayout, QVBoxLayout, QGridLayout, QPushButton, QLabel,
                               QStackedWidget, QFrame, QScrollArea, QLineEdit, QComboBox as _QtComboBox, QProgressBar, QTabWidget, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QPlainTextEdit, QTextEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QFileDialog, QInputDialog, QMenu, QDialog)
import motor as M

class QComboBox(_QtComboBox):
    """Roda do mouse só altera opções enquanto a lista está aberta."""
    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            # Devolve a rolagem à página, mesmo se o campo ainda tiver foco.
            event.ignore()


Q = queue.Queue()

# Identidade Shiro: monocromatica — branco sobre grafite, a partir do simbolo do app. Cores apenas nos estados (ok/aviso/erro).
T = dict(bg="#101112", side="#17181a", card="#1b1c1e", card2="#222326", line="#2c2e31", text="#f0f0ee", muted="#9a9da3",
         accent="#f4f4f2", btn="#f4f4f2", btnh="#ffffff", onacc="#101112", navsel="#f4f4f2", iconbg="#26282b", tile="#26282b", track="#3a3c40",
         sel="#f4f4f2", info="#1b1c1e", infoline="#3a3c40", ok="#4ade80", warn="#fbbf24", bad="#f87171")

TAG_COLORS = {"Geral": "#e8e8e4", "Aparência": "#c9c9c4", "Desempenho": "#f4f4f2", "Privacidade": "#a8abae",
              "Gaming": "#d8d8d3", "Rede": "#b8babd", "GPU": "#e0e0da"}
RISK_TXT = {"yellow": "#fbbf24", "red": "#f87171"}
STX = {M.OK: "OK", M.WARN: "Aviso", M.FAIL: "Falhou", M.SKIP: "Ignorado"}
STATE_TXT = {"on": "Aplicado", "off": "Não aplicado", "partial": "Parcial", "unknown": "Desconhecido"}
SELECT_PAGES = ("otim", "limpeza", "manut", "apps")

# ---------------------------------------------------------------- ícones (traço fino, estilo Lucide) — nada de emoji
SVG = {
 "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
 "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
 "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/>',
 "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
 "shield-check": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
 "package": '<path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
 "settings": '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
 "wrench": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
 "file-text": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
 "rocket": '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>',
 "calendar": '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
 "cpu": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
 "hard-drive": '<line x1="22" x2="2" y1="12" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" x2="6.01" y1="16" y2="16"/><line x1="10" x2="10.01" y1="16" y2="16"/>',
 "memory": '<path d="M6 19v-3"/><path d="M10 19v-3"/><path d="M14 19v-3"/><path d="M18 19v-3"/><path d="M8 11V9"/><path d="M16 11V9"/><path d="M12 11V9"/><path d="M2 15h20"/><path d="M2 7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v1.1a2 2 0 0 0 0 3.837V17a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5.1a2 2 0 0 0 0-3.837Z"/>',
 "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
 "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
 "power": '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>',
 "x-circle": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
 "refresh": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
 "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
 "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
 "gauge": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
 "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
 "pointer": '<path d="M4.037 4.688a.495.495 0 0 1 .651-.651l16 6.5a.5.5 0 0 1-.063.947l-6.124 1.58a2 2 0 0 0-1.438 1.435l-1.579 6.126a.5.5 0 0 1-.947.063z"/>',
 "message": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
 "code": '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
 "gamepad": '<line x1="6" x2="10" y1="11" y2="11"/><line x1="8" x2="8" y1="9" y2="13"/><line x1="15" x2="15.01" y1="12" y2="12"/><line x1="18" x2="18.01" y1="10" y2="10"/><path d="M17.32 5H6.68a4 4 0 0 0-3.978 3.59c-.006.052-.01.101-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258-.007-.05-.011-.1-.017-.151A4 4 0 0 0 17.32 5z"/>',
 "film": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
 "layers": '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
 "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
 "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
 "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
 "play": '<polygon points="6 3 20 12 6 21 6 3"/>',
 "skip": '<polygon points="5 4 15 12 5 20 5 4"/><line x1="19" x2="19" y1="5" y2="19"/>',
 "stop": '<rect width="18" height="18" x="3" y="3" rx="2"/>',
 "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
 "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
 "octagon-x": '<path d="m15 9-6 6"/><path d="M2.586 16.726A2 2 0 0 1 2 15.312V8.688a2 2 0 0 1 .586-1.414l4.688-4.688A2 2 0 0 1 8.688 2h6.624a2 2 0 0 1 1.414.586l4.688 4.688A2 2 0 0 1 22 8.688v6.624a2 2 0 0 1-.586 1.414l-4.688 4.688a2 2 0 0 1-1.414.586H8.688a2 2 0 0 1-1.414-.586z"/><path d="m9 9 6 6"/>',
 "chevron-left": '<path d="m15 18-6-6 6-6"/>',
 "chevron-right": '<path d="m9 18 6-6-6-6"/>',
 "chevron-down": '<path d="m6 9 6 6 6-6"/>',
 "save": '<path d="M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7"/><path d="M7 3v4a1 1 0 0 0 1 1h7"/>',
 "app-x": '<rect width="18" height="18" x="3" y="3" rx="3"/><path d="M3 9h18"/><path d="m10 13 4 4"/><path d="m14 13-4 4"/>',
 "star": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
 "activity": '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
 "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
}
CAT_SVG = {"Proteção": "shield", "Limpeza": "trash", "Rede": "globe", "Atualizações": "download", "Antivírus": "shield-check",
           "Reparo": "wrench", "Disco": "hard-drive", "Energia": "zap", "Desempenho": "gauge", "Privacidade": "lock", "Conforto": "pointer",
           "Memória": "memory", "Navegadores": "globe", "Comunicação": "message", "Desenvolvimento": "code", "Documentos": "file-text",
           "Jogos": "gamepad", "Multimídia": "film", "Utilitários": "wrench", "Segurança": "lock", "Runtimes": "layers", "Outro": "plus"}
NAV = (("painel", "home", "Painel"), ("otim", "zap", "Otimizações"), ("limpeza", "trash", "Limpeza"), ("debloat", "app-x", "Debloat"),
       ("drivers", "cpu", "Drivers"), ("appopt", "gauge", "Otimizar apps"),
       ("diag", "activity", "Diagnóstico"), ("arquivos", "layers", "Arquivos grandes"),
       ("manut", "wrench", "Manutenção"), ("inic", "rocket", "Inicialização"), ("rest", "shield", "Restauração"),
       ("apps", "package", "Programas"), ("tools", "wrench", "Ferramentas"), ("logs", "file-text", "Relatório e logs"), ("feedback", "message", "Bugs e sugestões"), ("config", "settings", "Configurações"))

_pm_cache = {}
def pix(name, color, size=20):
    key = (name, color, size)
    if key in _pm_cache: return _pm_cache[key]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{SVG.get(name, SVG["plus"])}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode("utf-8"))); d = 2
    pm = QPixmap(size * d, size * d); pm.fill(Qt.transparent); p = QPainter(pm); r.render(p); p.end(); pm.setDevicePixelRatio(d)
    _pm_cache[key] = pm; return pm

def ico(name, color, size=20): return QIcon(pix(name, color, size))

def ico2(name, off, on, size=20):
    i = QIcon(); i.addPixmap(pix(name, off, size), QIcon.Normal, QIcon.Off); i.addPixmap(pix(name, on, size), QIcon.Normal, QIcon.On)
    i.addPixmap(pix(name, on, size), QIcon.Active, QIcon.On); return i

def icon_label(name, color, size=18):
    l = QLabel(); l.setPixmap(pix(name, color, size)); l.setFixedSize(size + 2, size + 2); l.setAlignment(Qt.AlignCenter); return l

def qss():
    return f"""
    QWidget {{ font-family: 'Segoe UI'; font-size: 14px; color: {T['text']}; background-color: transparent; }}
    QMainWindow, QDialog, QStackedWidget, QTabWidget, QTabWidget::pane {{ background-color: {T['bg']}; }}
    QAbstractScrollArea, QAbstractScrollArea > QWidget, QAbstractScrollArea::corner {{ background-color: {T['bg']}; }}
    QScrollArea > QWidget > QWidget {{ background-color: {T['bg']}; }}
    QTableWidget > QWidget, QListWidget > QWidget, QPlainTextEdit > QWidget, QTextEdit > QWidget {{ background-color: {T['card']}; }}
    QHeaderView, QTableCornerButton::section {{ background-color: {T['side']}; border: none; }}
    QMenu {{ background-color: {T['card']}; color: {T['text']}; border: 1px solid {T['line']}; }}
    QMenu::item:selected {{ background-color: {T['line']}; }}
    QScrollBar:horizontal {{ background-color: {T['bg']}; height: 10px; }}
    QScrollBar::handle:horizontal {{ background-color: {T['line']}; border-radius: 5px; min-width: 30px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QToolTip {{ background: {T['side']}; color: {T['text']}; border: 1px solid {T['line']}; padding: 6px; }}
    #root {{ background: {T['bg']}; }}
    #side {{ background: {T['side']}; border-right: 1px solid {T['line']}; }}
    #card, #hero, #info {{ background: transparent; border: none; }}
    #count {{ background: {T['tile']}; color: {T['muted']}; border-radius: 9px; padding: 1px 8px; font-size: 12px; }}
    #title {{ font-size: 22px; font-weight: 600; }}
    #h2 {{ font-size: 15px; font-weight: 600; }}
    #cat {{ font-size: 14px; font-weight: 600; color: {T['accent']}; }}
    #muted {{ color: {T['muted']}; }}
    #verpill {{ background: {T['tile']}; color: {T['muted']}; border-radius: 8px; padding: 1px 8px; font-size: 12px; font-weight: 700; }}
    #nav {{ background: transparent; border: none; border-radius: 8px; text-align: left; padding: 10px 12px; color: {T['muted']}; }}
    #nav:hover {{ background: {T['card2']}; color: {T['text']}; }}
    #nav:checked {{ background: {T['navsel']}; color: {T['onacc']}; }}
    #sub {{ background: transparent; border: none; border-radius: 8px; text-align: left; padding: 6px 12px 6px 42px; color: {T['muted']}; font-size: 13px; }}
    #sub:hover {{ background: {T['card2']}; color: {T['text']}; }}
    #sub:checked {{ background: {T['navsel']}; color: {T['onacc']}; }}
    /* botões e caixas: fundo/borda são pintados por SoftButton/Surface (bordas suaves); aqui só texto e espaçamento */
    #chip {{ background: transparent; border: none; border-radius: 14px; padding: 5px 13px; color: {T['muted']}; }}
    #chip:hover {{ color: {T['text']}; }}
    #chip:checked {{ color: {T['onacc']}; }}
    #primary {{ background: transparent; color: {T['onacc']}; border: none; border-radius: 12px; padding: 10px 22px; font-weight: 600; }}
    #primary:disabled {{ color: {T['muted']}; }}
    #ghost {{ background: transparent; border: none; border-radius: 12px; padding: 10px 16px; }}
    #ghost:disabled {{ color: {T['muted']}; }}
    #danger {{ background: transparent; border: none; color: {T['bad']}; border-radius: 12px; padding: 10px 16px; }}
    #danger:disabled {{ color: {T['muted']}; }}
    #disk {{ background: transparent; border: none; border-radius: 18px; padding: 10px 14px; text-align: left; }}
    #runbar {{ background: {T['side']}; border-top: 1px solid {T['line']}; }}
    #sep {{ background: {T['line']}; }}
    #pill {{ border: 1px solid {T['accent']}; border-radius: 12px; padding: 3px 12px; font-weight: 600; }}
    #badge {{ font-size: 12px; font-weight: 700; }}
    QLineEdit, QComboBox {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 12px; padding: 7px 12px; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {T['accent']}; }}
    QComboBox QAbstractItemView {{ background: {T['card']}; border: 1px solid {T['line']}; selection-background-color: {T['btn']}; selection-color: {T['onacc']}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QProgressBar {{ background: {T['tile']}; border: none; border-radius: 3px; }}
    QProgressBar::chunk {{ background: {T['btn']}; border-radius: 3px; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ background: transparent; padding: 8px 16px; color: {T['muted']}; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ color: {T['accent']}; border-bottom: 2px solid {T['accent']}; }}
    QTableWidget, QPlainTextEdit, QTextEdit, QListWidget {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 12px; gridline-color: {T['line']}; }}
    QTableWidget::item:selected, QListWidget::item:selected {{ background: {T['btn']}; color: {T['onacc']}; }}
    #searchpop {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 12px; outline: none; }}
    #searchpop::item {{ padding: 7px 12px; border-radius: 8px; }}
    #searchpop::item:selected {{ background: {T['btn']}; color: {T['onacc']}; }}
    QHeaderView::section {{ background: {T['side']}; color: {T['muted']}; border: none; padding: 6px; }}
    QMessageBox, QInputDialog {{ background: {T['bg']}; }}
    """

# ---------------------------------------------------------------- widgets
class Toggle(QWidget):
    mudou = Signal(bool)
    def __init__(self, on=False, w=44, h=24):
        super().__init__(); self.W, self.H = w, h; self.setFixedSize(w, h); self.setCursor(Qt.PointingHandCursor)
        self._on = on; self._pos = 1.0 if on else 0.0
        self.anim = QPropertyAnimation(self, b"pos_", self); self.anim.setDuration(160); self.anim.setEasingCurve(QEasingCurve.OutCubic)
    def getPos(self): return self._pos
    def setPos(self, v): self._pos = v; self.update()
    pos_ = Property(float, getPos, setPos)
    def isOn(self): return self._on
    def set_on(self, v):
        self._on = bool(v); self._pos = 1.0 if self._on else 0.0; self.update()
    def _flip(self):
        if not self.isEnabled(): return
        self._on = not self._on
        self.anim.stop(); self.anim.setStartValue(self._pos); self.anim.setEndValue(1.0 if self._on else 0.0); self.anim.start()
        self.mudou.emit(self._on)
    def mousePressEvent(self, e): self._flip()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        a, b, k = QColor(T["track"]), QColor(T["btn"]), self._pos
        cor = QColor(int(a.red()+(b.red()-a.red())*k), int(a.green()+(b.green()-a.green())*k), int(a.blue()+(b.blue()-a.blue())*k))
        if not self.isEnabled(): cor.setAlpha(110)
        p.setPen(Qt.NoPen); p.setBrush(cor); p.drawRoundedRect(self.rect(), self.H / 2, self.H / 2)
        d = self.H - 6
        ka, kb = QColor("#eceef1"), QColor(T["onacc"])
        p.setBrush(QColor(int(ka.red()+(kb.red()-ka.red())*k), int(ka.green()+(kb.green()-ka.green())*k), int(ka.blue()+(kb.blue()-ka.blue())*k)))
        p.drawEllipse(QRectF(3 + k * (self.W - d - 6), 3, d, d))

class ClickLabel(QLabel):
    clicked = Signal()
    def __init__(self, txt):
        super().__init__(txt); self.setCursor(Qt.PointingHandCursor)
    def mousePressEvent(self, e): self.clicked.emit()

class FlowGrid(QWidget):
    """Grade que ajusta o número de colunas à largura da janela."""
    def __init__(self, colsfn, spacing=12):
        super().__init__(); self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(spacing)
        self.colsfn = colsfn; self.items = []; self.vis = set(); self._cols = 0
    def clear(self):
        while self.g.count(): self.g.takeAt(0)
        for w in self.items: w.setParent(None); w.deleteLater()
        self.items, self.vis, self._cols = [], set(), 0
    def set_items(self, ws):
        self.items = list(ws); self.vis = set(ws)
        for w in ws: w.setParent(self)
        self._layout(True)
    def show_only(self, ws):
        self.vis = set(ws); self._layout(True)
    def resizeEvent(self, e):
        super().resizeEvent(e); self._layout(False); self._fit()
    def showEvent(self, e):
        super().showEvent(e); QTimer.singleShot(0, self._fit); QTimer.singleShot(150, self._fit)
    def _fit(self):
        """Altura exata de cada cartão para a largura REAL da coluna e altura mínima de cada
        linha da grade: conteúdo que aparece depois (ex.: notas da medição) nunca sobrepõe
        o cartão da linha seguinte."""
        shown = [w for w in self.items if w in self.vis]
        if not shown or self.width() <= 0: return
        cols = max(1, self._cols or 1); sp = self.g.spacing(); cw = max(60, int((self.width() - sp * (cols - 1)) / cols))
        rows = {}
        for i, w in enumerate(shown):
            lay = w.layout()
            h = lay.totalHeightForWidth(cw) if (lay is not None and lay.hasHeightForWidth()) else w.sizeHint().height()
            if h > 0:
                if w.height() != h or w.minimumHeight() != h: w.setFixedHeight(h)
                r = i // cols; rows[r] = max(rows.get(r, 0), h)
        total = 0
        for r in range((len(shown) + cols - 1) // cols):
            rh = rows.get(r, 0); self.g.setRowMinimumHeight(r, rh); total += rh
        if rows: total += sp * (len(rows) - 1)
        if total > 0 and self.minimumHeight() != total: self.setMinimumHeight(total)
        self.updateGeometry()
    def _layout(self, force):
        cols = max(1, self.colsfn(self.width()))
        if not force and cols == self._cols: return
        self._cols = cols
        while self.g.count(): self.g.takeAt(0)
        shown = [w for w in self.items if w in self.vis]
        for w in self.items: w.setVisible(w in self.vis)
        for i, w in enumerate(shown): self.g.addWidget(w, i // cols, i % cols)
        for c in range(8): self.g.setColumnStretch(c, 1 if c < cols else 0)
        self._fit()

class Surface(QFrame):
    """Caixa arredondada pintada à mão: borda de 1 px com meio pixel de recuo e antialiasing (sem o serrilhado do QSS)."""
    KINDS = {"card": ("card", "line", 16), "hero": ("card2", "line", 18), "info": ("info", "infoline", 12)}
    def __init__(self, kind="card"):
        super().__init__(); self.setObjectName(kind); self.kind = kind
    def paintEvent(self, e):
        bgk, lnk, r = self.KINDS.get(self.kind, self.KINDS["card"])
        line = T["ok"] if self.property("applied") else (T["sel"] if self.property("sel") else T[lnk])
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(line), 1)); p.setBrush(QColor(T[bgk]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r); p.end()

class SoftButton(QPushButton):
    """Botão com fundo/borda pintados à mão (antialiasing); o texto e o ícone continuam vindo do estilo."""
    RADIUS = {"primary": 12, "ghost": 12, "danger": 12, "chip": 14, "disk": 18}
    def __init__(self, txt="", name="ghost"):
        super().__init__(txt); self.setObjectName(name); self.setAttribute(Qt.WA_Hover, True)
    def paintEvent(self, e):
        n = self.objectName(); r = self.RADIUS.get(n)
        if r is None: return super().paintEvent(e)
        hov = self.underMouse() and self.isEnabled(); dis = not self.isEnabled(); on = self.isChecked(); fill = line = None
        if n == "primary": fill = T["line"] if dis else (T["btnh"] if (hov or self.isDown()) else T["btn"])
        elif n == "ghost": line = T["accent"] if hov else T["line"]
        elif n == "danger": line = T["line"] if dis else T["bad"]
        elif n == "chip": fill = T["btn"] if on else None; line = T["btn"] if on else (T["accent"] if hov else T["line"])
        elif n == "disk": fill = T["card"]; line = T["accent"] if hov else T["line"]
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(line), 1) if line else Qt.NoPen); p.setBrush(QColor(fill) if fill else Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r); p.end()
        super().paintEvent(e)

def cartao(name="card"):
    return Surface(name)

def lbl(txt="", name=None, wrap=False, color=None, bold=False, size=None):
    l = QLabel(txt)
    if name: l.setObjectName(name)
    l.setWordWrap(wrap)
    css = []
    if color: css.append(f"color:{color}")
    if bold: css.append("font-weight:600")
    if size: css.append(f"font-size:{size}px")
    if css: l.setStyleSheet(";".join(css))
    return l

def btn(txt, name="ghost", cb=None, icon=None):
    b = SoftButton(txt, name); b.setCursor(Qt.PointingHandCursor)
    if icon:
        col = {"primary": T["onacc"], "danger": T["bad"]}.get(name, T["text"]); b.setIcon(ico(icon, col, 18)); b.setIconSize(QSize(18, 18))
    if cb: b.clicked.connect(lambda _=False: cb())
    return b

def chip(txt, cb, checked=False):
    b = SoftButton(txt, "chip"); b.setCheckable(True); b.setChecked(checked); b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda _=False, x=txt: cb(x)); return b

def dot(risk, size=14):
    name, color, why = M.RISK_LEVELS[risk]
    l = QLabel("●"); l.setStyleSheet(f"color:{color};font-size:{size}px"); l.setFixedWidth(size + 4); return l

def square_icon(name, color, size=40, isz=22):
    """Ícone em caixa arredondada. Visual ÚNICO em todo o app (caixa grafite + ícone branco), qualquer que seja o 'color' recebido."""
    l = QLabel(); l.setAlignment(Qt.AlignCenter); l.setFixedSize(size, size); l.setPixmap(pix(name, T["accent"], isz))
    l.setStyleSheet(f"background:{T['iconbg']};border-radius:10px"); return l

def cat_header(cat):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
    h.addWidget(icon_label(CAT_SVG.get(cat, "plus"), T["accent"], 18)); h.addWidget(lbl(cat, "cat")); h.addStretch(); return w

def vline():
    f = QFrame(); f.setObjectName("sep"); f.setFixedHeight(1); return f

def scroll_page():
    sa = QScrollArea(); sa.setWidgetResizable(True); inner = QWidget(); sa.setWidget(inner)
    lay = QVBoxLayout(inner); lay.setSpacing(12); lay.setContentsMargins(0, 0, 10, 16)
    return sa, lay

def header(title, sub="", right=None):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl(title, "title"))
    if sub: col.addWidget(lbl(sub, "muted"))
    h.addLayout(col, 1)
    if right is not None: h.addWidget(right, 0, Qt.AlignTop)
    return w

def page_box(spacing=10):
    w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(28, 22, 22, 6); v.setSpacing(spacing); return w, v

def make_table(headers, stretch=()):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers); t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.horizontalHeader().setHighlightSections(False)
    for i in range(len(headers)):
        t.horizontalHeader().setSectionResizeMode(i, QHeaderView.Stretch if i in stretch else QHeaderView.ResizeToContents)
    return t

def fill_table(t, rows):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, val in enumerate(row): t.setItem(i, j, QTableWidgetItem(str(val)))

def bg(work, done):
    """Roda 'work' em outra thread e chama 'done(resultado)' na thread da interface."""
    def run():
        try: r = work()
        except Exception as e: r = e
        Q.put(("call", lambda: done(r)))
    threading.Thread(target=run, daemon=True).start()

def norm(s): return M.strip_accents(s or "")

def app_icon():
    ic = QIcon()
    try:
        for blob in M.icon_png_list():
            pm = QPixmap(); pm.loadFromData(blob); ic.addPixmap(pm)
    except Exception: pass
    return ic

# ---------------------------------------------------------------- janela
class Janela(QMainWindow):
    KEYS = ["painel", "otim", "limpeza", "debloat", "drivers", "appopt", "diag", "arquivos", "manut", "rest", "apps", "tools", "logs", "feedback", "config", "inic", "agenda"]
    APP_NAMES = {"install": "Instalar", "upgrade": "Atualizar", "uninstall": "Desinstalar"}

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{M.APP_TITLE} {M.APP_VERSION}"); self.resize(1240, 800); self.setMinimumSize(940, 640)
        self.setWindowIcon(app_icon())
        try:
            preference = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 33, ctypes.byref(preference), ctypes.sizeof(preference))
        except Exception:
            pass
        self.cfg = M.load_config()
        self.want, self.states, self.states_ready = {}, {}, False
        self.reco_armed, self._reco_restore_before, self._reco_run, self._reco_keep = False, False, None, None
        self.cl_res, self.cl_ui, self.cl_groups, self.cl_group_of = {}, {}, {}, {}
        self.cl_token, self.cl_done, self.cl_scanning, self.cl_last, self.cl_stop = 0, 0, False, 0.0, None
        self.su_cards, self.st_cards, self.su_removed_cards = [], [], []
        self.db_rows, self.db_cards, self.db_removed_cards, self.db_sel = [], [], [], set()
        self.db_loaded, self.db_loading = False, False
        self.dr_rows, self.dr_loaded, self.dr_loading = [], False, False
        self.ao_rows, self.ao_loaded, self.ao_loading = [], False, False
        self.dg_loaded, self.dg_loading = False, False
        self.arq_loading, self.arq_cancel = False, None
        self._health_shown = set()          # textos de piora de disco já mostrados nesta sessão
        self.su_loaded, self.update_info, self._disks_at = set(), None, 0.0
        self.toggles, self.combos, self.cards = {}, {}, {}
        self.tw_badges, self.mn_cards, self.risk_lbls = {}, {}, {}
        self.cancel = threading.Event(); self.worker = None; self.ctx = None; self.busy = False
        self.results, self.run_started, self.adhoc_cb, self.last_dry = {}, time.time(), None, False
        self.tw_filter, self.mn_filter, self.hw, self.rows = "Todos", "Todos", {}, {}
        self.disks, self.su_rows, self.st_rows, self.sv_rows, self.sc_rows, self.reports = [], [], [], [], [], []
        self.last_report, self.last_report_path, self.page = "", "", "painel"
        self.logo_pm = None
        try:
            for blob in M.icon_png_list():
                pm = QPixmap(); pm.loadFromData(blob)
                if self.logo_pm is None or abs(pm.width() - 64) < abs(self.logo_pm.width() - 64): self.logo_pm = pm
        except Exception: pass
        self.mark_pm = None                       # só o "S" (sem o tile preto): usado dentro do app
        try:
            pm = QPixmap(); pm.loadFromData(M.logo_mark_png())
            if not pm.isNull(): self.mark_pm = pm
        except Exception: pass
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self._sidebar())
        right = QVBoxLayout(); right.setSpacing(0); h.addLayout(right, 1)
        right.addWidget(self._topbar())
        self.stack = QStackedWidget(); right.addWidget(self.stack, 1)
        for fn in (self._pg_painel, self._pg_otim, self._pg_limpeza, self._pg_debloat, self._pg_drivers, self._pg_appopt, self._pg_diag, self._pg_arquivos, self._pg_manut, self._pg_rest, self._pg_apps, self._pg_tools, self._pg_logs, self._pg_feedback,
                   self._pg_config, self._pg_inic, self._pg_agenda):
            self.stack.addWidget(fn())
        right.addWidget(self._runbar())
        self.timer = QTimer(self); self.timer.timeout.connect(self._poll); self.timer.start(100)
        self.live = QTimer(self); self.live.timeout.connect(self._refresh_live); self.live.start(4000)
        self.diskt = QTimer(self); self.diskt.timeout.connect(lambda: self.refresh_disks() if self.page == "painel" else None); self.diskt.start(600000)
        QTimer.singleShot(2500, lambda: self.check_updates(manual=False))
        QTimer.singleShot(700, self._check_whats_new)
        self.show_page("painel")
        self.refresh_hw(); self.refresh_states(); self.refresh_disks(); self._refresh_live(); self._refresh_history(); self.rp_reload()
        self._refresh_profiles(); self._refresh_dash()

    # ---------------------------------------------------------- estrutura
    def _sidebar(self):
        self.side = QFrame(); self.side.setObjectName("side"); self.side.setFixedWidth(232)
        v = QVBoxLayout(self.side); v.setContentsMargins(12, 16, 12, 12); v.setSpacing(3)
        top = QHBoxLayout(); top.setSpacing(10)
        self.logo = QLabel()
        _lp = self.mark_pm or self.logo_pm
        if _lp: self.logo.setPixmap(_lp.scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.logo.setFixedSize(42, 42); top.addWidget(self.logo)
        self.title_box = QWidget(); tb = QVBoxLayout(self.title_box); tb.setContentsMargins(0, 0, 0, 0); tb.setSpacing(2)
        tb.addWidget(lbl(M.APP_TITLE, bold=True, size=16)); pill = QLabel(f"v{M.APP_VERSION}"); pill.setObjectName("verpill"); pill.setFixedWidth(52)
        tb.addWidget(pill); top.addWidget(self.title_box, 1); v.addLayout(top); v.addSpacing(14)
        self.navs, self.subs, self.groups = {}, {}, {}
        nav_sa = QScrollArea(); nav_sa.setWidgetResizable(True); nav_sa.setFrameShape(QFrame.NoFrame)
        nav_sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); nav_sa.viewport().setAutoFillBackground(False)
        nav_in = QWidget(); nav_in.setAutoFillBackground(False); nav_sa.setWidget(nav_in)
        nv = QVBoxLayout(nav_in); nv.setContentsMargins(0, 0, 0, 0); nv.setSpacing(v.spacing())
        for key, icon, text in NAV:
            b = QPushButton("  " + text); b.setObjectName("nav"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(ico2(icon, T["muted"], T["onacc"], 20)); b.setIconSize(QSize(20, 20)); b.setProperty("full", "  " + text)
            if key in ("otim", "manut"): self._build_group(key, b, nv)
            else: b.clicked.connect(lambda _=False, k=key: self.show_page(k)); nv.addWidget(b)
            self.navs[key] = b
        nv.addStretch(); v.addWidget(nav_sa, 1)
        self.btn_rec = btn("Recolher menu", "nav", self.recolhe, "chevron-left"); self.btn_rec.setIcon(ico("chevron-left", T["muted"], 20)); v.addWidget(self.btn_rec)
        self.lbl_admin = lbl("● Administrador" if M.IS_ADMIN else "● Modo limitado", bold=True, size=13, color=T["ok"] if M.IS_ADMIN else T["warn"])
        self.lbl_admin.setContentsMargins(12, 6, 0, 0); v.addWidget(self.lbl_admin)
        self.aberto = True
        self.a1 = QPropertyAnimation(self.side, b"minimumWidth"); self.a2 = QPropertyAnimation(self.side, b"maximumWidth")
        for a in (self.a1, self.a2): a.setDuration(200); a.setEasingCurve(QEasingCurve.InOutCubic)
        return self.side

    # ---- grupos do menu (Otimizações e Manutenção): subitens abaixo do nome, um grupo aberto por vez
    def _mn_cat_names(self):
        cats = []
        for t in M.ALL_TASKS:
            if t.tab in ("manut", "both") and t.cat != "Limpeza" and t.cat not in cats: cats.append(t.cat)
        return cats

    def _build_group(self, key, b, nv):
        b.clicked.connect(lambda _=False, k=key: self._group_click(k))
        chev = QLabel(); chev.setFixedSize(16, 16); chev.setAttribute(Qt.WA_TransparentForMouseEvents); chev.setStyleSheet("background: transparent;")
        bl = QHBoxLayout(b); bl.setContentsMargins(0, 0, 12, 0); bl.addStretch(); bl.addWidget(chev)
        box = QWidget(); box.setAutoFillBackground(False); bx = QVBoxLayout(box); bx.setContentsMargins(0, 0, 0, 4); bx.setSpacing(1)
        self.subs[key] = {}
        if key == "otim": names = [("Todos", "Todos"), ("★ Recomendados", "Recomendados")] + [(f, f) for f in M.TWEAK_FILTERS]
        else: names = [("Todos", "Todos")] + [(c, c) for c in self._mn_cat_names()]
        for n, shown in names:
            sb = QPushButton(shown); sb.setObjectName("sub"); sb.setCheckable(True); sb.setCursor(Qt.PointingHandCursor)
            cnt = QLabel(""); cnt.setAttribute(Qt.WA_TransparentForMouseEvents); cnt.setStyleSheet(f"color:{T['muted']};font-size:12px;background:transparent;")
            sl = QHBoxLayout(sb); sl.setContentsMargins(0, 0, 12, 0); sl.addStretch(); sl.addWidget(cnt)
            sb.clicked.connect(lambda _=False, k=key, nn=n: self._sub_click(k, nn))
            bx.addWidget(sb); self.subs[key][n] = (sb, cnt)
        box.hide(); nv.addWidget(b); nv.addWidget(box)
        self.groups[key] = {"box": box, "chev": chev, "open": False}; self._set_chev(key)

    def _set_chev(self, key):
        g = self.groups[key]; g["chev"].setPixmap(pix("chevron-down" if g["open"] else "chevron-right", T["muted"], 16))

    def _open_group(self, key):
        for k, g in self.groups.items():
            g["open"] = (k == key); g["box"].setVisible(self.aberto and g["open"]); self._set_chev(k)

    def _set_filter(self, key, n):
        if key == "otim": self.tw_filter = n; self._tw_render()
        else: self.mn_filter = n; self._mn_render()

    def _group_click(self, key):
        was_collapsed = not self.aberto
        if was_collapsed: self.recolhe()
        if self.page != key:
            self._set_filter(key, "Todos"); self.show_page(key); self._open_group(key)
        else:
            g = self.groups[key]; g["open"] = True if was_collapsed else not g["open"]
            g["box"].setVisible(g["open"]); self._set_chev(key)

    def _sub_click(self, key, n):
        self._set_filter(key, n); self.show_page(key)

    def _refit_page(self):
        w = self.stack.currentWidget()
        if w is None: return
        for g in w.findChildren(FlowGrid): g._fit()

    def _sync_subs(self):
        for key, d in self.subs.items():
            cur = self.tw_filter if key == "otim" else self.mn_filter
            for n, (sb, cnt) in d.items(): sb.setChecked(self.page == key and n == cur)
        self._refresh_subs()

    def _tw_in(self, t, f):
        return f == "Todos" or (f == "★ Recomendados" and t.recommended) or f in t.tags

    def _refresh_subs(self):
        if not getattr(self, "subs", None): return
        for n, (sb, cnt) in self.subs.get("otim", {}).items():
            items = [t for t in M.TWEAKS if self._tw_in(t, n)]
            if not self.states_ready or not items: cnt.setText(""); sb.setToolTip(""); continue
            a = sum(1 for t in items if self.states.get(t.key) == "on"); cnt.setText(f"{a}/{len(items)}")
            sb.setToolTip(f"{a} de {len(items)} já aplicadas no Windows")
        if hasattr(self, "mn_tasks"):
            for n, (sb, cnt) in self.subs.get("manut", {}).items():
                m = sum(1 for t in self.mn_tasks if (n == "Todos" or t.cat == n) and self.want.get(t.key))
                cnt.setText(str(m) if m else ""); sb.setToolTip(f"{m} marcada(s)" if m else "")

    def recolhe(self):
        self.side.setMinimumWidth(0); self.side.setMaximumWidth(16777215)
        ini, fim = (232, 68) if self.aberto else (68, 232)
        for a in (self.a1, self.a2): a.setStartValue(ini); a.setEndValue(fim); a.start()
        self.aberto = not self.aberto
        for b in self.navs.values(): b.setText(b.property("full") if self.aberto else "")
        for k, g in self.groups.items(): g["chev"].setVisible(self.aberto); g["box"].setVisible(self.aberto and g["open"])
        self.title_box.setVisible(self.aberto); self.lbl_admin.setVisible(self.aberto)
        self.btn_rec.setText("Recolher menu" if self.aberto else ""); self.btn_rec.setIcon(ico("chevron-left" if self.aberto else "chevron-right", T["muted"], 20))

    def show_page(self, key):
        self.page = key; self.stack.setCurrentIndex(self.KEYS.index(key))
        mark = "tools" if key == "agenda" else key
        for k, b in self.navs.items(): b.setChecked(k == mark)
        if key in self.groups: self._open_group(key)
        self._sync_subs()
        if key == "inic" and 0 not in self.su_loaded: self._load_startup_tab(0)
        if key == "painel" and time.time() - self._disks_at > 600: self.refresh_disks()
        if key == "agenda": self.reload_sched()
        if key == "limpeza": self.scan_clean()
        if key == "debloat" and not self.db_loaded: self._load_debloat()
        if key == "drivers" and not self.dr_loaded: self._load_drivers()
        if key == "appopt" and not self.ao_loaded: self._load_appopt()
        if key == "diag" and not self.dg_loaded: self._load_diag()
        # "arquivos" não varre sozinho ao abrir: a varredura é pesada e espera o clique em "Varrer agora".
        if hasattr(self, "search_pop"): self.search_pop.hide()
        if key == "painel": self._refresh_results()
        QTimer.singleShot(60, self._refit_page)
        self._update_runbar()

    def _runbar(self):
        outer = QFrame(); outer.setObjectName("runbar"); self.runbar = outer
        v = QVBoxLayout(outer); v.setContentsMargins(24, 8, 24, 10); v.setSpacing(6)
        self.rb_warn = cartao("info"); wh = QHBoxLayout(self.rb_warn); wh.setContentsMargins(12, 6, 8, 6); wh.setSpacing(8)
        wh.addWidget(icon_label("alert", T["warn"], 16)); self.rb_warn_txt = lbl("", wrap=True, size=13, color=T["warn"]); wh.addWidget(self.rb_warn_txt, 1)
        wh.addWidget(btn("Criar ponto agora", "ghost", lambda: self.rp_create(False), "shield")); self.rb_warn.hide(); v.addWidget(self.rb_warn)
        self.rb_note = cartao("info"); nh = QHBoxLayout(self.rb_note); nh.setContentsMargins(12, 6, 8, 6); nh.setSpacing(8)
        nh.addWidget(icon_label("refresh", T["accent"], 16)); self.rb_note_txt = lbl("", wrap=True, size=13, color=T["accent"]); nh.addWidget(self.rb_note_txt, 1)
        nh.addWidget(btn("Entendi", "ghost", lambda: self.rb_note.hide())); self.rb_note.hide(); v.addWidget(self.rb_note)
        self.rb_update = cartao("info"); uh = QHBoxLayout(self.rb_update); uh.setContentsMargins(12, 6, 8, 6); uh.setSpacing(8)
        uh.addWidget(icon_label("download", T["accent"], 16)); self.rb_update_txt = lbl("", wrap=True, size=13, color=T["accent"]); uh.addWidget(self.rb_update_txt, 1)
        self.btn_update_now = btn("Baixar e instalar", "primary", self.download_update, "download"); uh.addWidget(self.btn_update_now)
        uh.addWidget(btn("Agora não", "ghost", lambda: self.rb_update.hide())); self.rb_update.hide(); v.addWidget(self.rb_update)
        self.rb_top = QWidget(); th = QHBoxLayout(self.rb_top); th.setContentsMargins(0, 0, 0, 0); th.setSpacing(8)
        th.addWidget(lbl("Marcados:", "muted"))
        for key in ("green", "yellow", "red"):
            name, color, why = M.RISK_LEVELS[key]; d = dot(key, 15); d.setToolTip(f"{name}: {why}"); th.addWidget(d)
            l = lbl(f"{name} 0"); l.setToolTip(f"{name}: {why}"); th.addWidget(l); th.addSpacing(8); self.risk_lbls[key] = l
        th.addStretch(); th.addWidget(lbl("Perfil:", "muted")); self.cmb_profile = QComboBox(); self.cmb_profile.setMinimumWidth(160); th.addWidget(self.cmb_profile)
        b1 = btn("Carregar", "ghost", self.load_profile); b1.setToolTip("Marca de uma vez os itens (e as opções) guardados no perfil escolhido.")
        b2 = btn("Salvar", "ghost", self.save_profile, "save"); b2.setToolTip("Guarda o que está marcado agora, em todas as páginas.\nO perfil 'Semanal' é o usado pela manutenção automática.")
        b3 = btn("Excluir", "ghost", self.delete_profile, "trash")
        for b in (b1, b2, b3): th.addWidget(b)
        v.addWidget(self.rb_top)
        self.rb_prog = QWidget(); ph = QHBoxLayout(self.rb_prog); ph.setContentsMargins(0, 0, 0, 0)
        self.progress = QProgressBar(); self.progress.setFixedHeight(6); self.progress.setTextVisible(False); self.progress.setValue(0); ph.addWidget(self.progress, 1)
        self.lbl_elapsed = lbl("", "muted"); self.lbl_elapsed.setFixedWidth(70); self.lbl_elapsed.setAlignment(Qt.AlignRight); ph.addWidget(self.lbl_elapsed)
        v.addWidget(self.rb_prog)
        self.lbl_status = lbl("Pronto.", "muted"); v.addWidget(self.lbl_status)
        self.rb_btns = QWidget(); bh = QHBoxLayout(self.rb_btns); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(8)
        self.btn_run = btn("Executar selecionados", "primary", lambda: self.start(False), "play")
        self.btn_skip = btn("Pular tarefa atual", "ghost", self.on_skip, "skip"); self.btn_cancel = btn("Cancelar tudo", "danger", self.on_cancel, "stop")
        for b in (self.btn_run, self.btn_skip, self.btn_cancel): bh.addWidget(b)
        bh.addStretch(); v.addWidget(self.rb_btns)
        self.btn_skip.setEnabled(False); self.btn_cancel.setEnabled(False)
        return outer

    def _update_runbar(self):
        sel = self.page in SELECT_PAGES
        self.rb_top.setVisible(sel); self.rb_prog.setVisible(sel or self.busy); self.rb_btns.setVisible(sel or self.busy)
        self.btn_run.setVisible(sel)
        n = {"green": 0, "yellow": 0, "red": 0}; sel_tasks = self.selected()
        for t in sel_tasks: n[t.risk] += 1
        for k, l in self.risk_lbls.items(): l.setText(f"{M.RISK_LEVELS[k][0]} {n[k]}")
        risky = [t for t in sel_tasks if t.risk != "green"]
        warn = bool(sel and risky and not self.busy and not any(t.key == "restore" for t in sel_tasks))
        self.rb_warn.setVisible(warn)
        if warn: self.rb_warn_txt.setText(f"{len(risky)} item(ns) com risco marcado(s). É recomendável criar um ponto de restauração antes.")
        self.btn_run.setEnabled(not self.busy)
        self._refresh_reco(); self._refresh_subs(); self._cl_refresh_all()

    # ---------------------------------------------------------- BARRA SUPERIOR FIXA: ponto de restauração
    def _topbar(self):
        bar = QWidget(); bar.setObjectName("topbar"); th = QHBoxLayout(bar); th.setContentsMargins(28, 10, 24, 0); th.setSpacing(10)
        self.search_edit = QLineEdit(); self.search_edit.setPlaceholderText("Buscar no app…"); self.search_edit.setFixedWidth(260)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setToolTip("Busca páginas, ajustes e tarefas pelo nome. Enter abre o primeiro resultado; Esc limpa.")
        self.search_edit.textChanged.connect(self._search_changed)
        self.search_edit.installEventFilter(self)
        th.addWidget(self.search_edit); th.addStretch()
        self.btn_rp = btn("Ponto de restauração", "primary", self._restore_menu, "shield")
        self.btn_rp.setToolTip("Criar um ponto de restauração agora ou ver os anteriores. Recomendado antes de aplicar qualquer opção com risco.")
        th.addWidget(self.btn_rp)
        # Lista suspensa de resultados: filha da janela (sobreposta), sem tirar o foco do campo de busca.
        self.search_pop = QListWidget(self); self.search_pop.setObjectName("searchpop")
        self.search_pop.setFocusPolicy(Qt.NoFocus); self.search_pop.hide()
        self.search_pop.itemClicked.connect(self._search_activate)
        return bar

    def _search_place(self):
        pos = self.search_edit.mapTo(self, QPoint(0, self.search_edit.height() + 4))
        self.search_pop.move(pos)

    def _search_changed(self, text):
        q = (text or "").strip()
        if len(q) < 2:
            self.search_pop.hide(); return
        try:
            results = M.search_app(q, limit=12) or []
        except Exception:
            results = []
        results = [r for r in results if isinstance(r, dict)][:12]
        self.search_pop.clear()
        if not results:
            it = QListWidgetItem("Nada encontrado"); it.setFlags(Qt.NoItemFlags); self.search_pop.addItem(it)
        for r in results:
            title = str(r.get("title") or ""); sub = str(r.get("sub") or "")
            it = QListWidgetItem(title + ("\n" + sub if sub else ""))
            it.setData(Qt.UserRole, r); it.setToolTip(sub or title)
            self.search_pop.addItem(it)
        self.search_pop.setCurrentRow(0 if results else -1)
        n = max(1, self.search_pop.count())
        self.search_pop.setFixedSize(380, min(392, max(52, n * 56 + 10)))
        self._search_place(); self.search_pop.show(); self.search_pop.raise_()

    def _search_activate(self, item=None):
        if item is None or item is False:
            item = self.search_pop.currentItem()
        data = item.data(Qt.UserRole) if item is not None else None
        if not isinstance(data, dict):
            return
        title = str(data.get("title") or ""); page = data.get("page")
        kind = data.get("kind"); key = data.get("key")
        self.search_pop.hide()
        self.search_edit.blockSignals(True); self.search_edit.clear(); self.search_edit.blockSignals(False)
        if page not in self.KEYS:
            self.lbl_status.setText(f"Busca: {title}" if title else "Busca sem destino."); return
        if kind in ("tweak", "task") and key:
            self._search_clear_filters(page)   # filtro/busca da página não pode esconder o cartão procurado
        self.show_page(page)
        if title:
            self.lbl_status.setText(f"Busca: {title}")
        if kind in ("tweak", "task") and key and key in self.cards:
            QTimer.singleShot(90, lambda k=key: self._highlight_card(k))

    def _search_clear_filters(self, page):
        try:
            if page == "otim":
                self.tw_filter = "Todos"; self.tw_search.clear(); self._tw_render(); self._sync_subs()
            elif page == "manut":
                self.mn_filter = "Todos"; self.mn_search.clear(); self._mn_render(); self._sync_subs()
            elif page == "limpeza":
                self.cl_search.clear(); self._cl_render()
            elif page == "apps":
                self.ap_search.clear(); self._ap_render()
        except Exception:
            pass

    def _highlight_card(self, key):
        card = self.cards.get(key)
        if card is None or not card.isVisible():
            return
        w = card.parentWidget()
        while w is not None:
            if isinstance(w, QScrollArea):
                w.ensureWidgetVisible(card, 24, 24); break
            w = w.parentWidget()
        if isinstance(card, Surface):
            prev = card.property("sel")
            card.setProperty("sel", True); card.update()
            def restore(c=card, p=prev):
                c.setProperty("sel", p); c.update()
        else:
            prev = card.styleSheet()
            card.setStyleSheet(f"background:{T['card2']};border-radius:12px")
            def restore(c=card, p=prev):
                c.setStyleSheet(p)
        QTimer.singleShot(1800, restore)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "search_edit", None):
            if event.type() == QEvent.KeyPress:
                k = event.key()
                if k == Qt.Key_Escape:
                    self.search_pop.hide(); self.search_edit.clear(); return True
                if k in (Qt.Key_Return, Qt.Key_Enter) and self.search_pop.isVisible():
                    self._search_activate(); return True
                if k in (Qt.Key_Down, Qt.Key_Up) and self.search_pop.isVisible() and self.search_pop.count():
                    row = self.search_pop.currentRow()
                    row = min(self.search_pop.count() - 1, row + 1) if k == Qt.Key_Down else max(0, row - 1)
                    self.search_pop.setCurrentRow(row); return True
            elif event.type() == QEvent.FocusOut:
                # Atraso curto: clique num resultado ainda chega antes de a lista fechar.
                QTimer.singleShot(250, lambda: None if self.search_pop.underMouse() else self.search_pop.hide())
        return super().eventFilter(obj, event)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "search_pop") and self.search_pop.isVisible():
            self._search_place()

    def _restore_actions(self):
        return [("Criar ponto de restauração agora", lambda: self.rp_create(False)),
                ("Criar com nome…", lambda: self.rp_create(True)),
                None,
                ("Ver pontos anteriores", self.open_restore_points)]

    def open_restore_points(self):
        self.show_page("rest"); self.rp_reload()

    def _restore_menu(self):
        m = QMenu(self)
        for it in self._restore_actions():
            if it is None: m.addSeparator(); continue
            a = m.addAction(it[0]); a.triggered.connect(lambda _=False, f=it[1]: f())
        m.exec(self.btn_rp.mapToGlobal(self.btn_rp.rect().bottomLeft()))

    # ---------------------------------------------------------- PAINEL
    def _pg_painel(self):
        sa, lay = scroll_page(); lay.setContentsMargins(28, 22, 22, 16)
        hr = dt.datetime.now().hour; greet = "Bom dia" if 5 <= hr < 12 else ("Boa tarde" if 12 <= hr < 18 else "Boa noite")
        user = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
        lay.addWidget(header(greet + (f", {user.title()}" if user else ""), "Visão geral do sistema, da saúde dos discos e do estado das otimizações"))
        hero = cartao("hero"); hh = QHBoxLayout(hero); hh.setContentsMargins(18, 16, 18, 16); hh.setSpacing(14)
        hh.addWidget(square_icon("trash", T["tile"], 52, 26))
        col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl("Manutenção rápida", bold=True, size=16))
        col.addWidget(lbl("Seleciona a limpeza recomendada do Windows (temporários, Lixeira, caches do Windows Update e de miniaturas…) e abre a Limpeza para revisão antes de executar.", "muted", wrap=True))
        hh.addLayout(col, 1); hh.addWidget(btn("Revisar e executar", "primary", self.quick_maintenance)); lay.addWidget(hero)
        self.alert_disk = cartao("info"); adh = QHBoxLayout(self.alert_disk); adh.setContentsMargins(14, 10, 10, 10); adh.setSpacing(10)
        self.alert_disk_icon = icon_label("alert", T["warn"], 18); adh.addWidget(self.alert_disk_icon, 0, Qt.AlignTop)
        self.alert_disk_txt = lbl("", wrap=True); adh.addWidget(self.alert_disk_txt, 1)
        adh.addWidget(btn("Abrir Limpeza", "ghost", lambda: self.show_page("limpeza"), "trash"), 0, Qt.AlignTop)
        self.alert_disk.hide(); lay.addWidget(self.alert_disk)
        self.alert_health = cartao("info"); ahh = QHBoxLayout(self.alert_health); ahh.setContentsMargins(14, 10, 10, 10); ahh.setSpacing(10)
        ahh.addWidget(icon_label("hard-drive", T["warn"], 18), 0, Qt.AlignTop)
        self.alert_health_txt = lbl("", wrap=True, color=T["warn"]); ahh.addWidget(self.alert_health_txt, 1)
        ahh.addWidget(btn("Entendi", "ghost", lambda: self.alert_health.hide()), 0, Qt.AlignTop)
        self.alert_health.hide(); lay.addWidget(self.alert_health)
        self.tiles = FlowGrid(lambda w: 4 if w >= 880 else (2 if w >= 480 else 1)); self.dash = {}; ws = []
        for key, icon, color, cap in (("cpu", "cpu", T["tile"], "Processador"), ("gpu", "monitor", T["tile"], "Gráficos"),
                                      ("ram", "memory", T["tile"], "Memória"), ("disk", "hard-drive", T["tile"], "Armazenamento")):
            c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(14, 14, 14, 14); v.setSpacing(4)
            top = QHBoxLayout(); top.addWidget(square_icon(icon, color, 40, 22)); top.addStretch()
            badge = lbl("", "badge", color=T["accent"]); top.addWidget(badge, 0, Qt.AlignTop); v.addLayout(top)
            v.addSpacing(6); v.addWidget(lbl(cap, "muted")); val = lbl("…", bold=True, size=14, wrap=True); v.addWidget(val)
            self.dash[key] = (val, badge); ws.append(c)
        self.tiles.set_items(ws); lay.addWidget(self.tiles)
        top = QHBoxLayout(); top.addWidget(lbl("Saúde dos discos", "h2")); top.addStretch(); top.addWidget(btn("Atualizar", "ghost", self.refresh_disks, "refresh")); lay.addLayout(top)
        self.disk_grid = FlowGrid(lambda w: 3 if w >= 900 else (2 if w >= 560 else 1)); lay.addWidget(self.disk_grid)
        self.disk_msg = lbl("Lendo discos…", "muted"); lay.addWidget(self.disk_msg)
        two = QHBoxLayout(); two.setSpacing(12); self.dash_os, self.dash_stat = {}, {}
        for title, sub, rows, store in (("Sistema operacional", "Informações do sistema", (("os", "Sistema"), ("version", "Versão"), ("uptime", "Ligado há"), ("pc", "Computador")), self.dash_os),
                                        ("Status de otimização", "Resumo dos ajustes e da manutenção", (("avail", "Ajustes disponíveis"), ("on", "Ajustes ativos"), ("level", "Nível de otimização"), ("last", "Última manutenção")), self.dash_stat)):
            c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(4)
            v.addWidget(lbl(title, "h2")); v.addWidget(lbl(sub, "muted")); v.addSpacing(6)
            for key, label in rows:
                r = QHBoxLayout(); r.addWidget(lbl(label, "muted")); r.addStretch(); x = lbl("—", bold=True); r.addWidget(x); v.addLayout(r); store[key] = x
            two.addWidget(c)
        lay.addLayout(two)
        rc = cartao(); rv = QVBoxLayout(rc); rv.setContentsMargins(16, 14, 16, 14); rv.setSpacing(4)
        rv.addWidget(lbl("Resultados medidos", "h2"))
        rv.addWidget(lbl("Somente números já registrados pelo próprio app. Sem registro, o valor é zero — nada é estimado.", "muted", wrap=True))
        rv.addSpacing(6); self.res_rows = {}
        for key, label in (("clean", "Espaço liberado em limpezas"), ("debloat", "Apps pré-instalados removidos"),
                           ("startup", "Entradas de inicialização removidas"), ("appcache", "Cache de apps limpo")):
            r = QHBoxLayout(); r.addWidget(lbl(label, "muted")); r.addStretch()
            x = lbl("—", bold=True); r.addWidget(x); rv.addLayout(r); self.res_rows[key] = x
        self.res_empty = lbl("Ainda não há resultados registrados. Limpezas, remoções e caches executados por aqui passam a aparecer neste cartão.", "muted", wrap=True)
        rv.addWidget(self.res_empty); lay.addWidget(rc)
        lay.addStretch(); return sa

    def _refresh_results(self):
        if not hasattr(self, "res_rows"): return
        try:
            r = M.measured_results(self.cfg)
        except Exception:
            return
        self.res_rows["clean"].setText(
            f"{M.fmt_size(r['clean_freed'])} em {r['clean_runs']} limpeza(s)" + (f" · última em {r['clean_last']}" if r["clean_last"] else "")
            if r["clean_runs"] else "0 B")
        self.res_rows["debloat"].setText(str(r["debloat_removed"]))
        self.res_rows["startup"].setText(str(r["startup_removed"]))
        self.res_rows["appcache"].setText(
            f"{M.fmt_size(r['app_cache_freed'])} em {r['app_cache_runs']} vez(es)" if r["app_cache_runs"] else "0 B")
        total = r["clean_runs"] + r["debloat_removed"] + r["startup_removed"] + r["app_cache_runs"]
        self.res_empty.setVisible(total == 0)

    def quick_maintenance(self):
        self.apply_preset("limpeza", "rapida"); self.show_page("limpeza")

    def refresh_hw(self): bg(M.collect_hardware, self._on_hw)

    def _on_hw(self, r):
        if isinstance(r, Exception) or not r:
            self.dash["cpu"][0].setText("Não foi possível ler"); return
        self.hw = r; gp = ", ".join(g["name"] for g in r.get("gpus", [])[:2]) or "—"
        self.dash["cpu"][0].setText(f"{r['cpu']}"); self.dash["cpu"][1].setText(f"{r['cores']} núcleos · {r['threads']} threads")
        self.dash["gpu"][0].setText(gp)
        vr = r["gpus"][0]["vram"] if r.get("gpus") else 0
        self.dash["gpu"][1].setText(M.fmt_size(vr) if vr and vr > 0 else "")
        self.dash_os["os"].setText(r["os"] or "—"); self.dash_os["version"].setText(f"{r['version']} (build {r['build']})")
        self.dash_os["uptime"].setText(M.uptime_text(r["boot"])); self.dash_os["pc"].setText(r["pc"] or "—")
        self._refresh_live()

    def _refresh_live(self):
        if self.page != "painel": return
        try:
            av, tot = M.ram_status(); used = int((tot - av) * 100 / tot) if tot else 0
            t = self.hw.get("ram_total") or tot
            self.dash["ram"][0].setText(f"{M.fmt_size(t)} {self.hw.get('ram_type', '')} {str(self.hw.get('ram_speed')) + ' MHz' if self.hw.get('ram_speed') else ''}".strip())
            self.dash["ram"][1].setText(f"{used}% em uso")
        except Exception: pass
        try:
            fr, tt = M.disk_info()
            self.dash["disk"][0].setText(f"{M.fmt_size(fr)} livres de {M.fmt_size(tt)}"); self.dash["disk"][1].setText(f"{int((tt - fr) * 100 / tt) if tt else 0}% usado")
        except Exception: pass

    def _refresh_dash(self):
        known = {k: v for k, v in self.states.items() if v != "unknown"}
        self.dash_stat["avail"].setText(str(len(known)) if self.states_ready else str(len(M.TWEAKS)))
        self.dash_stat["on"].setText(str(sum(1 for v in self.states.values() if v == "on")) if self.states_ready else "…")
        rec = [t for t in M.TWEAKS if t.recommended and self.states.get(t.key) in ("on", "off", "partial")]
        lvl = round(100 * sum(1 for t in rec if self.states.get(t.key) == "on") / len(rec)) if rec else 0
        self.dash_stat["level"].setText(f"{lvl}%" if self.states_ready else "…")
        try:
            runs = [r for r in M.list_reports() if r["kind"] != "Análise"]
            self.dash_stat["last"].setText(f"{runs[0]['when']:%d/%m %H:%M} · {M.fmt_size(runs[0]['bytes'])}" if runs else "ainda não rodou")
        except Exception: self.dash_stat["last"].setText("—")

    # ---- saúde dos discos
    def refresh_disks(self): bg(M.collect_disk_health, self._on_disks)

    def _refresh_low_disk(self):
        """Aviso de disco quase cheio. Chamado só quando os discos atualizam (sem custo no ciclo ao vivo)."""
        if not hasattr(self, "alert_disk"):
            return
        try:
            alerts = M.low_disk_alerts() or []
        except Exception:
            self.alert_disk.hide(); return
        alerts = [a for a in alerts if isinstance(a, dict)]
        if not alerts:
            self.alert_disk.hide(); return
        cor = T["bad"] if any(a.get("level") == "bad" for a in alerts) else T["warn"]
        linhas = []
        for a in alerts:
            letra = str(a.get("letter") or "?").rstrip(":") + ":"
            total, free = a.get("total") or 0, a.get("free") or 0
            pct = (100.0 * free / total) if total else a.get("pct_free")
            pct_txt = f" ({float(pct):.0f}% livres)" if pct is not None else ""
            linhas.append(f"Unidade {letra} {M.fmt_size(free)} livres de {M.fmt_size(total)}{pct_txt}.")
        self.alert_disk_icon.setPixmap(pix("alert", cor, 18))
        self.alert_disk_txt.setStyleSheet(f"color:{cor}")
        self.alert_disk_txt.setText("Espaço livre baixo.\n" + "\n".join(linhas))
        self.alert_disk.show()

    def _on_disks(self, res):
        self._disks_at = time.time()
        self._refresh_low_disk()
        self.disk_grid.clear()
        if isinstance(res, Exception) or not res:
            self.disk_msg.setText("Não foi possível ler a saúde dos discos (alguns PCs exigem administrador)."); self.disk_msg.show(); return
        self.disk_msg.hide(); self.disks = res; cores = {"ok": T["ok"], "warn": T["warn"], "bad": T["bad"], "unk": T["muted"]}; ws = []
        for d in res:
            st, label, _ = M.disk_status(d); l2 = []; pct = M.disk_life_pct(d)
            if d["temp"]: l2.append(f"{d['temp']:.0f} °C")
            vols = " · ".join(f"{x['letter']}: {M.fmt_size(x['free'])} livres" for x in d["vols"])
            b = SoftButton(f"{d['name']}\n{d['media'] or '?'} · {M.fmt_size(d['size']) if d['size'] else '?'}\n{(str(pct) + '%') if pct is not None else label}" + (f" · {' · '.join(l2)}" if l2 else "") + (f"\n{vols}" if vols else ""))
            b.setObjectName("disk"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(("Vida útil restante do disco. " if pct is not None else "") + "Clique para ver os detalhes")
            b.setStyleSheet(f"#disk {{ border-left: 4px solid {cores[st]}; }}")
            b.clicked.connect(lambda _=False, dd=d: self.info(M.disk_details_text(dd))); ws.append(b)
        self.disk_grid.set_items(ws)
        # Piora de saúde: o motor compara com o registro guardado e atualiza cfg em memória; aqui grava.
        try:
            textos = M.disk_health_alerts(res, self.cfg) or []
            M.save_config(self.cfg)
        except Exception:
            textos = []
        novos = [str(t) for t in textos if str(t) not in self._health_shown]
        if novos:
            self._health_shown.update(novos)
            self.alert_health_txt.setText("Aviso de saúde de disco:\n" + "\n".join(novos))
            self.alert_health.show()

    def show_disk_details(self):
        if not self.disks: self.info("Ainda não há dados de saúde dos discos."); return
        self.info("\n\n".join(M.disk_details_text(d) for d in self.disks))

    # ---------------------------------------------------------- componentes de tarefa
    def _combo_for(self, t, layout):
        vals = list(t.choices)
        if t.tab == "ajustes" and t.key != "dns_set":
            if len(vals) <= 2: return
            vals = vals[:-1]
        cb = QComboBox(); cb.addItems(vals); cb.currentIndexChanged.connect(lambda _=0: self._update_runbar())
        layout.addWidget(cb); self.combos[t.key] = cb
        if t.key == "dns_set":
            layout.addWidget(btn("Aplicar DNS escolhido", "ghost", self.apply_dns_choice, "globe"))
        saved = (self.cfg.get("choices") or {}).get(t.key)
        if saved in vals: cb.setCurrentText(saved)

    def apply_dns_choice(self):
        t = M.TASK_BY_KEY["dns_set"]
        cb = self.combos["dns_set"]
        idx = cb.currentIndex()
        if not self.ask("Aplicar " + cb.currentText() + " nas placas físicas conectadas?\n\nAutomático remove o DNS fixo e volta a obter os servidores pela rede (DHCP). Não restaura um DNS manual anterior."):
            return
        def work(ctx):
            ctx.choice = idx
            return M.run_dns_set(ctx)
        self.run_adhoc("Configurar DNS", work, "dns", self.refresh_states)

    def _make_toggle(self, t, w=44, h=24):
        tg = Toggle(False, w, h); tg.mudou.connect(lambda on, k=t.key: self._set_want(k, on)); self.toggles[t.key] = tg; self.want[t.key] = False
        return tg

    def _set_want(self, key, on):
        self.want[key] = bool(on)
        if key in self.tw_badges: self._tw_style(key)
        if self.reco_armed and key == "restore" and not on:
            self._disarm_reco("Lote recomendado desfeito: o ponto de restauração foi desmarcado.", restore_back=False); return
        self._update_runbar()

    def _title_row(self, t, size=14):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
        h.addWidget(lbl(t.name, bold=True, size=size, wrap=True), 0)
        if t.slow:
            c = icon_label("clock", T["muted"], 15); c.setToolTip("Pode demorar bastante"); h.addWidget(c)
        h.addStretch(); return w

    def _risk_warning(self, t):
        if t.risk != "green" and t.key in M.RISK_WHY:
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 2, 0, 0); h.setSpacing(6)
            h.addWidget(icon_label("octagon-x" if t.risk == "red" else "alert", RISK_TXT[t.risk], 15), 0, Qt.AlignTop)
            h.addWidget(lbl(M.RISK_WHY[t.key], wrap=True, color=RISK_TXT[t.risk], size=13), 1); return w
        return None

    def _search_box(self, hint, cb):
        e = QLineEdit(); e.setPlaceholderText(hint); e.textChanged.connect(lambda _=None: cb()); return e

    def _preset_row(self, items, tab):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); h.addWidget(lbl("Seleção rápida:", "muted"))
        for n, k in items: h.addWidget(btn(n, "ghost", lambda kk=k: self.apply_preset(tab, kk)))
        h.addStretch(); return w

    def _chip_row(self, names, cb, first):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); chips = []
        for n in names:
            c = chip(n, cb, n == first); h.addWidget(c); chips.append(c)
        h.addStretch(); return w, chips

    # ---------------------------------------------------------- OTIMIZAÇÕES
    def _pg_otim(self):
        w, v = page_box()
        self.otim_badge = QLabel("…"); self.otim_badge.setObjectName("pill"); self.otim_badge.setStyleSheet(f"color:{T['ok']};border-color:{T['ok']}")
        v.addWidget(header("Otimizações do Windows", f"{len(M.TWEAKS)} ajustes disponíveis · mostra o estado atual do PC e permite reverter", self.otim_badge))
        v.addWidget(self._reco_block())
        self.tw_search = self._search_box("Buscar ajustes por nome ou descrição…", self._tw_render); v.addWidget(self.tw_search)
        v.addWidget(self._preset_row((("Meus pedidos", "pedidos"), ("Todos os ajustes", "tudo"), ("Voltar ao estado atual", "nenhuma")), "ajustes"))
        sa, lay = scroll_page(); self.tw_grid = FlowGrid(lambda w: 3 if w >= 940 else (2 if w >= 600 else 1)); cards = []
        for t in M.TWEAKS:
            c = self._tweak_card(t); cards.append(c); self.cards[t.key] = c
        self.tw_grid.set_items(cards); lay.addWidget(self.tw_grid)
        self.tw_empty = lbl("Nenhum ajuste encontrado.", "muted"); self.tw_empty.setAlignment(Qt.AlignCenter); self.tw_empty.hide(); lay.addWidget(self.tw_empty)
        lay.addStretch(); v.addWidget(sa, 1); return w

    def _tweak_card(self, t):
        c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        top = QHBoxLayout()
        if t.recommended: top.addWidget(icon_label("star", T["warn"], 15))
        badge = lbl("verificando…", "badge"); top.addWidget(badge); top.addStretch()
        tg = self._make_toggle(t); tg.setEnabled(False); top.addWidget(tg); v.addLayout(top); self.tw_badges[t.key] = badge
        tags = QHBoxLayout(); tags.setSpacing(6)
        for tgname in t.tags:
            col = TAG_COLORS.get(tgname, T["accent"]); p = lbl(tgname, size=13); p.setStyleSheet(f"color:{col};font-size:12px;border:1px solid {col};border-radius:8px;padding:1px 7px"); tags.addWidget(p)
        tags.addStretch(); d = dot(t.risk, 15); name, color, why = M.RISK_LEVELS[t.risk]; d.setToolTip(f"{name}: {M.RISK_WHY.get(t.key, why)}"); tags.addWidget(d); v.addLayout(tags)
        v.addWidget(self._title_row(t, 15)); v.addWidget(lbl(t.desc, "muted", wrap=True))
        rw = self._risk_warning(t)
        if rw: v.addWidget(rw)
        if len(t.choices) > 2: self._combo_for(t, v)
        v.addStretch(); return c

    def _tw_style(self, key):
        self._tw_style_core(key)
        c = getattr(self, "cards", {}).get(key)
        if c is None or key not in self.tw_badges: return
        flag = bool(self.states_ready and key != "dns_set" and self.states.get(key) == "on")
        if bool(c.property("applied")) != flag:
            c.setProperty("applied", flag); c.update()

    def _tw_style_core(self, key):
        b = self.tw_badges.get(key)
        if b is None: return
        if not self.states_ready: txt, col = "verificando…", T["muted"]
        else:
            st = self.states.get(key, "unknown"); want = self.want.get(key, False)
            if key == "dns_set":
                b.setText("Seleção pronta" if want else "Escolha e aplique"); b.setStyleSheet(f"color:{T['muted']};font-size:12px"); return
            if want and st != "on": txt, col = "Será aplicado", T["accent"]
            elif not want and st == "on": txt, col = "Será revertido", T["warn"]
            else: txt, col = STATE_TXT[st], {"on": T["ok"], "partial": T["warn"]}.get(st, T["muted"])
        b.setText(txt); b.setStyleSheet(f"color:{col};font-size:12px;font-weight:700")

    def _tw_set(self, n):
        self.tw_filter = n; self._tw_render(); self._sync_subs()

    def _tw_match(self, t):
        if not self._tw_in(t, self.tw_filter): return False
        q = norm(self.tw_search.text().strip()); return not q or q in norm(f"{t.name} {t.desc} {' '.join(t.tags)}")

    def _tw_render(self):
        shown = [self.cards[t.key] for t in M.TWEAKS if self._tw_match(t)]
        self.tw_grid.show_only(shown); self.tw_empty.setVisible(not shown)

    def refresh_states(self):
        self.states_ready = False; self.otim_badge.setText("…")
        for t in M.TWEAKS: self.toggles[t.key].setEnabled(False); self._tw_style(t.key)
        self._refresh_reco(); self._refresh_subs()
        bg(M.detect_all_states, self._on_states)

    def _on_states(self, res):
        if self.reco_armed: self._disarm_reco(None, True)        # os toggles voltam ao estado real; o lote preparado deixa de valer
        self.states = {t.key: "unknown" for t in M.TWEAKS} if isinstance(res, Exception) else res
        self.states_ready = True
        for t in M.TWEAKS:
            on = self.states.get(t.key) == "on" and t.key != "dns_set"; self.toggles[t.key].set_on(on); self.toggles[t.key].setEnabled(True); self.want[t.key] = on; self._tw_style(t.key)
        if self._reco_keep:                                       # seleções de ajustes fora do lote, preservadas após o lote
            for k, v in self._reco_keep.items():
                if k in self.toggles: self.toggles[k].set_on(v); self.want[k] = v; self._tw_style(k)
            self._reco_keep = None
        n_on = sum(1 for v in self.states.values() if v == "on"); self.otim_badge.setText(f"{n_on} de {len(M.TWEAKS)} ativos")
        self._refresh_dash(); self._update_runbar()

    # ---------------------------------------------------------- OPÇÕES RECOMENDADAS (lote)
    RECO_STATE_TXT = {"on": "Aplicado", "off": "Não aplicado", "partial": "Parcial", "unknown": "Não verificado"}

    def _reco_block(self):
        keys = M.MEUS_PEDIDOS_KEYS
        box = cartao("hero"); box.setProperty("sel", True); bv = QVBoxLayout(box); bv.setContentsMargins(18, 14, 18, 14); bv.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(12); top.addWidget(square_icon("star", T["tile"], 44, 22), 0, Qt.AlignTop)
        col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl("Otimizações recomendadas", bold=True, size=17))
        col.addWidget(lbl("Leia a descrição de cada otimização antes de aplicar.", "muted", wrap=True))
        top.addLayout(col, 1)
        cnt = QVBoxLayout(); cnt.setSpacing(0)
        self.reco_count = lbl("…", bold=True, size=22); self.reco_count.setAlignment(Qt.AlignRight)
        self.reco_count.setToolTip("Quantas destas otimizações já estão aplicadas no Windows (leitura somente de consulta). Marcar não altera este número. Não é nota de desempenho nem promessa de ganho de FPS.")
        self.reco_count_sub = lbl("otimizações ativadas", "muted"); self.reco_count_sub.setAlignment(Qt.AlignRight)
        cnt.addWidget(self.reco_count); cnt.addWidget(self.reco_count_sub); top.addLayout(cnt); bv.addLayout(top)
        self.reco_bar = QProgressBar(); self.reco_bar.setFixedHeight(6); self.reco_bar.setTextVisible(False)
        self.reco_bar.setMaximum(len(keys)); self.reco_bar.setValue(0); bv.addWidget(self.reco_bar)
        self.reco_text = lbl("Lendo o estado atual do Windows…", "muted", wrap=True); bv.addWidget(self.reco_text)
        act = QHBoxLayout(); act.setSpacing(8)
        self.btn_reco = btn("Marcar todas + ponto de restauração", "primary", self.arm_recommended, "shield")
        self.btn_reco.setToolTip("Marca o ponto de restauração e as otimizações recomendadas ainda não aplicadas. Nada é alterado no Windows até Executar selecionados.")
        self.btn_reco_clear = btn("Limpar lote", "ghost", lambda: self._disarm_reco("Lote recomendado limpo.", True, True)); self.btn_reco_clear.hide()
        self.btn_reco_more = btn("Ver as otimizações", "ghost", self._toggle_reco_list)
        act.addWidget(self.btn_reco); act.addWidget(self.btn_reco_clear); act.addWidget(self.btn_reco_more); act.addStretch(); bv.addLayout(act)
        self.reco_list = QWidget(); gl = QGridLayout(self.reco_list); gl.setContentsMargins(0, 4, 0, 0); gl.setHorizontalSpacing(14); gl.setVerticalSpacing(4)
        self.reco_rows = {}
        for i, key in enumerate(keys):
            t = M.TASK_BY_KEY[key]; name, color, why = M.RISK_LEVELS[t.risk]
            d = dot(t.risk, 13); d.setToolTip(f"{name}: {M.RISK_WHY.get(key, why)}")
            n = lbl(t.name, wrap=False, size=13); n.setToolTip(t.desc)
            st = lbl("verificando…", "muted", size=13)
            r, c = divmod(i, 2); gl.addWidget(d, r, c * 3); gl.addWidget(n, r, c * 3 + 1); gl.addWidget(st, r, c * 3 + 2)
            self.reco_rows[key] = st
        gl.addWidget(lbl("A contagem vem da leitura real do Windows. DNS conta como ativo quando um DNS Cloudflare ou Google está em uso. Itens 'Não verificado' não entram na contagem. O ponto de restauração não é um backup completo e não cobre todos os efeitos dos ajustes.", "muted", wrap=True, size=12), (len(keys) + 1) // 2, 0, 1, 6)
        self.reco_list.hide(); bv.addWidget(self.reco_list)
        self.btn_reco.setEnabled(False)
        return box

    def _toggle_reco_list(self):
        show = not self.reco_list.isVisible(); self.reco_list.setVisible(show)
        self.btn_reco_more.setText("Ocultar as otimizações" if show else "Ver as otimizações")

    def _dns_is_auto(self):
        cb = self.combos.get("dns_set")
        return bool(cb) and cb.currentIndex() == len(M.TASK_BY_KEY["dns_set"].choices) - 1

    def _refresh_reco(self):
        if not hasattr(self, "reco_count"): return
        keys = M.MEUS_PEDIDOS_KEYS; total = len(keys)
        pend = self._reco_pending_keys() if self.reco_armed else []
        if not self.states_ready:
            self.reco_count.setText(f"… de {total}"); self.reco_bar.setValue(0); self.reco_text.setText("Lendo o estado atual do Windows…")
            for k, l in self.reco_rows.items(): l.setText("verificando…"); l.setStyleSheet(f"color:{T['muted']};font-size:13px")
            self.btn_reco.setEnabled(False); self.btn_reco_clear.hide(); return
        sts = {k: self.states.get(k, "unknown") for k in keys}
        n_on = sum(1 for v in sts.values() if v == "on"); n_off = sum(1 for v in sts.values() if v == "off")
        n_par = sum(1 for v in sts.values() if v == "partial"); n_unk = sum(1 for v in sts.values() if v not in ("on", "off", "partial"))
        self.reco_count.setText(f"{n_on} de {total}"); self.reco_bar.setValue(n_on)
        parts = []
        if n_off: parts.append(f"{n_off} não aplicada(s)")
        if n_par: parts.append(f"{n_par} parcial(is)")
        if n_unk: parts.append(f"{n_unk} não verificada(s)")
        if n_unk == total: txt = "Não foi possível verificar o estado destas otimizações neste PC."
        elif not parts: txt = "Todas as otimizações recomendadas já estão aplicadas neste PC."
        else: txt = "Faltam: " + " · ".join(parts) + "."
        if self.reco_armed:
            txt += f"  Lote preparado: ponto de restauração + {len(pend)} ajuste(s). Para aplicar, usar Executar selecionados (nada foi alterado ainda)."
        self.reco_text.setText(txt)
        for k, l in self.reco_rows.items():
            v = sts[k]; col = {"on": T["ok"], "partial": T["warn"]}.get(v, T["muted"])
            l.setText(self.RECO_STATE_TXT[v] + (" · marcado" if k in pend else "")); l.setStyleSheet(f"color:{col};font-size:13px;font-weight:700")
        self.btn_reco.setEnabled(not self.busy); self.btn_reco_clear.setVisible(self.reco_armed)

    def _reco_pending_keys(self):
        out = []
        for key in M.MEUS_PEDIDOS_KEYS:
            if not self.want.get(key): continue
            if self.states.get(key, "unknown") == "on": continue
            if key == "dns_set" and self._dns_is_auto(): continue
            out.append(key)
        return out

    def _reco_batch_tasks(self):
        return M.run_order([M.restore_batch_task()] + [M.TASK_BY_KEY[k] for k in self._reco_pending_keys()])

    def arm_recommended(self):
        if self.busy or (self.worker and self.worker.is_alive()): self.info("Há uma tarefa em andamento. Aguardar o término."); return
        if not self.states_ready: self.info("A leitura do estado atual do Windows ainda está em andamento. Tentar novamente em alguns segundos."); return
        todo, dns_auto = [], False
        for key in M.MEUS_PEDIDOS_KEYS:
            if self.states.get(key) == "on": continue
            if key == "dns_set" and self._dns_is_auto(): dns_auto = True; continue
            todo.append(key)
        if not todo:
            self.info("Nenhuma otimização recomendada pendente para marcar." + (" (O DNS está em 'Automático'; selecionar outro provedor para incluí-lo.)" if dns_auto else "")); return
        if not self.reco_armed: self._reco_restore_before = bool(self.want.get("restore", False))
        self.want["restore"] = True
        if "restore" in self.toggles: self.toggles["restore"].set_on(True)
        for key in todo:
            self.want[key] = True; self.toggles[key].set_on(True); self._tw_style(key)
        self.reco_armed = True
        self.lbl_status.setText(f"Lote preparado: ponto de restauração + {len(todo)} ajuste(s). Nada foi alterado; para aplicar, usar Executar selecionados.")
        self._update_runbar()

    def _disarm_reco(self, msg=None, restore_back=True, unmark_group=False):
        if not self.reco_armed: return
        self.reco_armed = False
        if restore_back:
            v = bool(self._reco_restore_before); self.want["restore"] = v
            if "restore" in self.toggles: self.toggles["restore"].set_on(v)
        if unmark_group:
            for key in M.MEUS_PEDIDOS_KEYS:
                v = self.states.get(key) == "on" and key != "dns_set"; self.want[key] = v
                if key in self.toggles: self.toggles[key].set_on(v)
                self._tw_style(key)
        if msg: self.lbl_status.setText(msg)
        self._update_runbar()

    # ---------------------------------------------------------- MANUTENÇÃO
    CLEAN_ICONS = {"temp_user": "file-text", "temp_win": "layers", "recycle": "trash", "wu_cache": "refresh", "do_cache": "download",
                   "wer": "alert", "thumbs": "film", "cbs": "history", "prefetch": "zap", "browsers": "globe", "shaders": "monitor",
                   "cache_discord": "message", "cache_spotify": "play", "cache_teams": "message", "cache_slack": "message",
                   "cache_steam": "gamepad", "comp_cleanup": "package", "cleanmgr": "hard-drive"}

    def _pg_limpeza(self):
        w, v = page_box()
        v.addWidget(header("Limpeza", "Tamanho de cada item medido automaticamente, sem apagar nada. A limpeza só age em locais permitidos e nada é apagado até executar."))
        self.cl_search = self._search_box("Buscar na limpeza…", self._cl_render); v.addWidget(self.cl_search)
        v.addWidget(self._preset_row((("Recomendadas", "padrao"), ("Rápida", "rapida"), ("Completa", "completa"), ("Tudo", "tudo"), ("Nenhuma", "nenhuma")), "limpeza"))
        sa, lay = scroll_page()
        lay.addWidget(self._clean_section([t for t in M.ALL_TASKS if t.cat == "Limpeza"]))
        self.cl_hist_box = QWidget(); self.cl_hist_lay = QVBoxLayout(self.cl_hist_box)
        self.cl_hist_lay.setContentsMargins(0, 0, 0, 0); self.cl_hist_lay.setSpacing(8)
        lay.addWidget(self.cl_hist_box); lay.addStretch(); v.addWidget(sa, 1)
        self._refresh_clean_history(); return w

    def _refresh_clean_history(self):
        if not hasattr(self, "cl_hist_lay"): return
        self._clear_layout(self.cl_hist_lay)
        rows = M.list_clean_history(self.cfg)
        hdr = QWidget(); hh = QHBoxLayout(hdr); hh.setContentsMargins(2, 6, 2, 0); hh.setSpacing(8)
        hh.addWidget(lbl("Histórico de limpezas", bold=True, size=15))
        if rows:
            total = sum(r["freed"] for r in rows)
            cnt = QLabel(M.fmt_size(total) + " no total"); cnt.setObjectName("count"); hh.addWidget(cnt)
        hh.addStretch(); self.cl_hist_lay.addWidget(hdr)
        if not rows:
            self.cl_hist_lay.addWidget(lbl("Nenhuma limpeza registrada ainda. O registro aparece aqui após a primeira execução.", "muted", wrap=True)); return
        card = cartao(); cv = QVBoxLayout(card); cv.setContentsMargins(16, 8, 16, 8); cv.setSpacing(0)
        for i, r in enumerate(reversed(rows[-8:])):
            if i: cv.addWidget(vline())
            row = QWidget(); rh = QHBoxLayout(row); rh.setContentsMargins(0, 8, 0, 8); rh.setSpacing(10)
            rh.addWidget(square_icon("history", T["tile"], 36, 18), 0, Qt.AlignVCenter)
            col = QVBoxLayout(); col.setSpacing(2)
            col.addWidget(lbl(r["at"] or "Data não registrada", bold=True, size=14))
            col.addWidget(lbl(f"{r['items']} categoria(s) executada(s)", "muted", size=12))
            rh.addLayout(col, 1); rh.addWidget(lbl(M.fmt_size(r["freed"]), bold=True, size=15), 0, Qt.AlignVCenter)
            cv.addWidget(row)
        self.cl_hist_lay.addWidget(card)

    def _cl_render(self):
        q = norm(self.cl_search.text().strip()) if hasattr(self, "cl_search") else ""
        for gname, (hdr, grid) in self.cl_groups.items():
            vis = [self.cards[t.key] for t in M.ALL_TASKS
                   if t.cat == "Limpeza" and self.cl_group_of.get(t.key) == gname
                   and (not q or q in norm(f"{t.name} {t.desc} {t.cat}"))]
            grid.show_only(vis); hdr.setVisible(bool(vis))

    def _pg_manut(self):
        w, v = page_box()
        v.addWidget(header("Manutenção do sistema", "Reparo, proteção, disco, memória, rede e atualizações. A limpeza de arquivos fica na página Limpeza."))
        self.mn_search = self._search_box("Buscar na manutenção…", self._mn_render); v.addWidget(self.mn_search)
        v.addWidget(self._preset_row((("Padrão", "padrao"), ("Rápida", "rapida"), ("Completa", "completa"), ("Tudo", "tudo"), ("Nenhuma", "nenhuma")), "manut"))
        tasks = [t for t in M.ALL_TASKS if t.tab in ("manut", "both") and t.cat != "Limpeza"]; self.mn_cats = []
        for t in tasks:
            if t.cat not in self.mn_cats: self.mn_cats.append(t.cat)
        sa, lay = scroll_page(); self.mn_tasks = tasks
        for cat in self.mn_cats:
            card = cartao(); cv = QVBoxLayout(card); cv.setContentsMargins(16, 12, 16, 8); cv.setSpacing(0)
            cv.addWidget(cat_header(cat)); cv.addSpacing(4)
            first = True
            for t in tasks:
                if t.cat != cat: continue
                if not first: cv.addWidget(vline())
                first = False
                r = self._task_row(t); cv.addWidget(r); self.cards[t.key] = r
            lay.addWidget(card); self.mn_cards[cat] = card
        self.mn_empty = lbl("Nada encontrado.", "muted"); self.mn_empty.setAlignment(Qt.AlignCenter); self.mn_empty.hide(); lay.addWidget(self.mn_empty)
        lay.addStretch(); v.addWidget(sa, 1); return w

    # ---- Limpeza: resumo no topo + cartões com o tamanho encontrado em cada item
    def _clean_section(self, tasks):
        box = QWidget(); bv = QVBoxLayout(box); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(14)
        bv.addWidget(self._clean_hero())
        for gname, sel in (("Recomendadas", [t for t in tasks if t.default]), ("Mais opções", [t for t in tasks if not t.default])):
            if not sel: continue
            hdr = QWidget(); hh = QHBoxLayout(hdr); hh.setContentsMargins(2, 6, 2, 0); hh.setSpacing(8)
            hh.addWidget(lbl(gname, bold=True, size=15)); cnt = QLabel(str(len(sel))); cnt.setObjectName("count"); hh.addWidget(cnt); hh.addStretch()
            if gname == "Recomendadas":
                cl = ClickLabel("Limpar seleção"); cl.setStyleSheet(f"color:{T['muted']};font-size:13px"); cl.clicked.connect(self.clean_clear); hh.addWidget(cl)
            grid = FlowGrid(lambda w: 3 if w >= 900 else (2 if w >= 560 else 1)); tiles = []
            for t in sel:
                c = self._clean_tile(t); tiles.append(c); self.cards[t.key] = c; self.cl_group_of[t.key] = gname
            grid.set_items(tiles); bv.addWidget(hdr); bv.addWidget(grid); self.cl_groups[gname] = (hdr, grid)
        return box

    def _clean_hero(self):
        hero = cartao("hero"); hh = QHBoxLayout(hero); hh.setContentsMargins(24, 20, 24, 20); hh.setSpacing(20)
        left = QVBoxLayout(); left.setSpacing(4); left.addWidget(lbl("SELECIONADO PARA LIMPEZA", "muted", size=12))
        big = QHBoxLayout(); big.setSpacing(6); self.cl_num = lbl("0", bold=True, size=44); self.cl_unit = lbl("B", "muted", size=20)
        big.addWidget(self.cl_num, 0, Qt.AlignBottom); big.addWidget(self.cl_unit, 0, Qt.AlignBottom); big.addStretch(); left.addLayout(big)
        self.cl_sub = lbl("Nenhuma categoria selecionada", size=13); left.addWidget(self.cl_sub); left.addSpacing(8)
        self.cl_bar = QProgressBar(); self.cl_bar.setFixedHeight(6); self.cl_bar.setTextVisible(False); self.cl_bar.setRange(0, 1000); self.cl_bar.setValue(0); left.addWidget(self.cl_bar)
        foot = QHBoxLayout(); self.cl_found = lbl("", "muted", size=12); self.cl_pct = lbl("", "muted", size=12)
        foot.addWidget(self.cl_found); foot.addStretch(); foot.addWidget(self.cl_pct); left.addLayout(foot); hh.addLayout(left, 1)
        right = QVBoxLayout(); right.setSpacing(8); right.addStretch()
        self.cl_btn = btn("Limpar agora", "primary", self.clean_now, "trash"); right.addWidget(self.cl_btn)
        self.cl_rescan = btn("Atualizar tamanhos", "ghost", lambda: self.scan_clean(True), "refresh"); right.addWidget(self.cl_rescan)
        self.cl_state = lbl("", "muted", size=12); self.cl_state.setAlignment(Qt.AlignRight); right.addWidget(self.cl_state); right.addStretch(); hh.addLayout(right)
        self.cl_btn.setEnabled(False); return hero

    def _clean_tile(self, t):
        c = cartao("card"); v = QVBoxLayout(c); v.setContentsMargins(16, 14, 16, 12); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(10)
        top.addWidget(square_icon(self.CLEAN_ICONS.get(t.key, "trash"), T["tile"], 36, 18), 0, Qt.AlignTop)
        mid = QVBoxLayout(); mid.setSpacing(2); mid.addWidget(self._title_row(t, 14)); mid.addWidget(lbl(t.desc, "muted", wrap=True, size=12)); top.addLayout(mid, 1)
        name, color, why = M.RISK_LEVELS[t.risk]; d = dot(t.risk, 13); d.setToolTip(f"{name}: {M.RISK_WHY.get(t.key, why)}"); top.addWidget(d, 0, Qt.AlignTop)
        top.addWidget(self._make_toggle(t, 40, 22), 0, Qt.AlignTop); v.addLayout(top)
        rw = self._risk_warning(t)
        if rw: v.addWidget(rw)
        if t.choices: self._combo_for(t, v)
        ib = cartao("info"); il = QVBoxLayout(ib); il.setContentsMargins(10, 6, 10, 6); note = lbl("", wrap=True, size=12, color=T["muted"]); il.addWidget(note); ib.hide(); v.addWidget(ib)
        v.addStretch(); v.addWidget(vline())
        foot = QHBoxLayout(); foot.setSpacing(8); size = lbl("…", bold=True, size=15); files = lbl("", "muted", size=12)
        foot.addWidget(size); foot.addWidget(files); foot.addStretch(); v.addLayout(foot)
        self.cl_ui[t.key] = {"size": size, "files": files, "note": note, "box": ib, "card": c}; return c

    @staticmethod
    def _plural(n, one, many): return f"{n} {one if n == 1 else many}"

    def _cl_show(self, key):
        ui = self.cl_ui.get(key)
        if not ui: return
        r = self.cl_res.get(key); note = ""
        if r is None: size, files = "…", ("analisando…" if self.cl_scanning else "")
        elif r["state"] == "ok":
            size = M.fmt_size(r["bytes"]); files = self._plural(r["files"], "arquivo", "arquivos") if r["files"] >= 0 else ""; parts = []
            if r["locked"]: parts.append(f"{self._plural(r['locked'], 'item', 'itens')} em uso agora; serão ignorados.")
            if r["skipped"]: parts.append(f"{r['skipped']} poupado(s) (recentes ou atalhos).")
            note = " ".join(parts)
        elif r["state"] == "noscan": size, files = "—", "tamanho calculado ao executar"
        elif r["state"] == "admin": size, files = "—", "abra como administrador para medir"
        else:
            size, files = "—", "não foi possível medir"; note = "Motivo: " + str(r.get("error") or "desconhecido")[:160]
        ui["size"].setText(size); ui["files"].setText(files); ui["note"].setText(note); ui["box"].setVisible(bool(note))
        if not getattr(self, "_cl_fit_pending", False):
            self._cl_fit_pending = True
            def _refit():
                self._cl_fit_pending = False
                for _hdr, grid in getattr(self, "cl_groups", {}).values(): grid._fit()
            QTimer.singleShot(0, _refit)

    def _cl_refresh_all(self):
        if not self.cl_ui: return
        tot = sel_b = sel_f = sel_n = unk = 0
        for k, ui in self.cl_ui.items():
            c = ui["card"]; on = bool(self.want.get(k))
            if bool(c.property("sel")) != on: c.setProperty("sel", on); c.update()
            r = self.cl_res.get(k); ok = bool(r and r["state"] == "ok")
            if ok: tot += r["bytes"]
            if on:
                sel_n += 1
                if ok: sel_b += r["bytes"]; sel_f += max(0, r["files"])
                else: unk += 1
        num, _, unit = M.fmt_size(sel_b).partition(" "); self.cl_num.setText(num); self.cl_unit.setText(unit)
        sub = self._plural(sel_n, "categoria selecionada", "categorias selecionadas") if sel_n else "Nenhuma categoria selecionada"
        if sel_f: sub += f" · {self._plural(sel_f, 'arquivo', 'arquivos')}"
        if unk: sub += f" · {unk} sem estimativa"
        self.cl_sub.setText(sub)
        self.cl_found.setText(f"{M.fmt_size(sel_b)} de {M.fmt_size(tot)} encontrados" if tot else ("Analisando…" if self.cl_scanning else "Nada medido ainda"))
        pct = (sel_b / tot) if tot else 0.0; self.cl_bar.setValue(int(pct * 1000)); self.cl_pct.setText(f"{round(pct * 100)}%" if tot else "")
        self.cl_btn.setEnabled(sel_n > 0 and not self.busy); self.cl_rescan.setEnabled(not self.busy and not self.cl_scanning)

    def scan_clean(self, force=False):
        """Mede o que cada limpeza poderia liberar (somente leitura; nada é apagado)."""
        if self.cl_scanning or self.busy or not self.cl_ui: return
        if not force and self.cl_last and time.time() - self.cl_last < 120: return
        self.cl_token += 1; token = self.cl_token; self.cl_scanning = True; self.cl_done = 0; self.cl_res = {}
        keys = [k for k in M.clean_scan_keys() if k in self.cl_ui]; stop = threading.Event(); self.cl_stop = stop
        for k in self.cl_ui: self._cl_show(k)
        self.cl_state.setText(f"Analisando… 0/{len(keys)}"); self._cl_refresh_all()
        def one(k):
            if stop.is_set(): return
            try: r = M.scan_clean_task(k, stop)
            except Exception as e: r = {"state": "error", "bytes": 0, "files": 0, "locked": 0, "skipped": 0, "error": f"{type(e).__name__}: {e}"}
            Q.put(("call", lambda: self._on_scan_one(token, k, r, len(keys))))
        def work():
            # threads simples (nada de concurrent.futures: o app empacotado carrega este arquivo de fora e esse módulo pode não vir no .exe)
            jobs = queue.Queue()
            for k in keys: jobs.put(k)
            def loop():
                while True:
                    try: k = jobs.get_nowait()
                    except queue.Empty: return
                    one(k)
            ths = [threading.Thread(target=loop, daemon=True) for _ in range(3)]
            for th in ths: th.start()
            for th in ths: th.join()
            return True
        bg(work, lambda res: self._on_scan_done(token, res if isinstance(res, Exception) else None))

    def _on_scan_one(self, token, key, r, total):
        if token != self.cl_token: return
        self.cl_res[key] = r; self.cl_done += 1; self._cl_show(key); self.cl_state.setText(f"Analisando… {self.cl_done}/{total}"); self._cl_refresh_all()

    def _on_scan_done(self, token, err=None):
        if token != self.cl_token: return
        self.cl_scanning = False; self.cl_last = time.time()
        for k in self.cl_ui:
            if k not in self.cl_res:
                why = f"{type(err).__name__}: {err}" if err is not None else "a medição terminou sem resposta deste item"
                self.cl_res[k] = {"state": "error", "bytes": 0, "files": 0, "locked": 0, "skipped": 0, "error": why}
            self._cl_show(k)
        self.cl_state.setText("Atualizado às " + time.strftime("%H:%M")); self._cl_refresh_all()

    def clean_now(self):
        self.start(False, only="Limpeza")

    def clean_clear(self):
        for k in self.cl_ui:
            self.want[k] = False
            if k in self.toggles: self.toggles[k].set_on(False)
        self._update_runbar()

    def _task_row(self, t):
        row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 10, 0, 10); h.setSpacing(10)
        d = dot(t.risk, 16); name, color, why = M.RISK_LEVELS[t.risk]; d.setToolTip(f"{name}: {M.RISK_WHY.get(t.key, why)}"); h.addWidget(d, 0, Qt.AlignTop)
        mid = QVBoxLayout(); mid.setSpacing(3)
        mid.addWidget(self._title_row(t)); mid.addWidget(lbl(t.desc, "muted", wrap=True))
        rw = self._risk_warning(t)
        if rw: mid.addWidget(rw)
        if t.choices: self._combo_for(t, mid)
        if t.key == "dism_iso":
            r2 = QHBoxLayout(); self.iso_edit = QLineEdit(self.cfg.get("iso", "")); self.iso_edit.setPlaceholderText("Caminho da ISO / install.wim / install.esd")
            r2.addWidget(self.iso_edit, 1); r2.addWidget(btn("Procurar…", "ghost", self.browse_iso)); mid.addLayout(r2)
        h.addLayout(mid, 1); h.addWidget(self._make_toggle(t), 0, Qt.AlignTop); return row

    def browse_iso(self):
        p, _ = QFileDialog.getOpenFileName(self, "Escolha a ISO do Windows", "", "ISO / WIM / ESD (*.iso *.wim *.esd);;Todos (*.*)")
        if p: self.iso_edit.setText(p)

    def _mn_set(self, n):
        self.mn_filter = n; self._mn_render(); self._sync_subs()

    def _mn_render(self):
        q = norm(self.mn_search.text().strip()); any_ = False
        for cat in self.mn_cats:
            n = 0
            for t in self.mn_tasks:
                if t.cat != cat: continue
                ok = (self.mn_filter == "Todos" or cat == self.mn_filter) and (not q or q in norm(f"{t.name} {t.desc} {t.cat}"))
                self.cards[t.key].setVisible(ok); n += 1 if ok else 0
            self.mn_cards[cat].setVisible(n > 0); any_ = any_ or n > 0
        self.mn_empty.setVisible(not any_)

    def apply_preset(self, tab, name):
        self._disarm_reco(None, True)
        for t in M.ALL_TASKS:
            if tab in ("manut", "limpeza") and (t.cat == "Limpeza") != (tab == "limpeza"):
                continue
            if t.tab == tab or (tab == "limpeza" and t.tab == "manut"):
                on = tab == "ajustes" and self.states.get(t.key) == "on"
                if name in ("padrao", "pedidos"): v = t.default or on
                elif name == "tudo": v = True
                elif name == "nenhuma": v = on
                else: v = (name in t.presets) or on
            elif t.tab == "both" and tab in ("manut", "ajustes"):
                v = (name != "nenhuma") if tab == "ajustes" else (name == "tudo" or name in t.presets)
            else: continue
            self.want[t.key] = bool(v)
            if t.key in self.toggles: self.toggles[t.key].set_on(v)
            if t.key in self.tw_badges: self._tw_style(t.key)
        self._update_runbar()

    # ---- perfis
    def _refresh_profiles(self, select=None):
        names = list(M.get_profiles(self.cfg).keys()); cur = select or self.cmb_profile.currentText()
        self.cmb_profile.clear(); self.cmb_profile.addItems(names)
        if cur in names: self.cmb_profile.setCurrentText(cur)

    def save_profile(self):
        name, ok = QInputDialog.getText(self, M.APP_NAME, "Nome do perfil (ex.: Semanal, Pós-formatação, Jogos):", text=self.cmb_profile.currentText())
        name = (name or "").strip()[:40]
        if not ok or not name: return
        keys = [t.key for t in M.ALL_TASKS if self.want.get(t.key)]
        if not keys: self.info("Marque ao menos um item (em qualquer página) antes de salvar o perfil."); return
        profs = M.get_profiles(self.cfg)
        if name in profs and not self.ask(f'Já existe o perfil "{name}". Substituir?'): return
        profs[name] = {"keys": keys, "choices": {k: self.combos[k].currentText() for k in keys if k in self.combos}, "apps_action": self._apps_action}
        self.cfg["profiles"] = profs
        self.lbl_status.setText(f'Perfil "{name}" salvo com {len(keys)} item(ns).' if M.save_config(self.cfg) else "Não consegui gravar a configuração; o perfil vale só até fechar.")
        self._refresh_profiles(name)

    def load_profile(self):
        name = self.cmb_profile.currentText(); prof = M.get_profiles(self.cfg).get(name)
        if not prof: return
        keys = set(prof.get("keys", []))
        self._disarm_reco(None, True)
        for t in M.ALL_TASKS:
            v = t.key in keys
            if t.tab == "ajustes" and self.states.get(t.key) == "on": v = True
            self.want[t.key] = v
            if t.key in self.toggles: self.toggles[t.key].set_on(v)
            if t.key in self.tw_badges: self._tw_style(t.key)
        for k, txt in prof.get("choices", {}).items():
            if k in self.combos and self.combos[k].findText(txt) >= 0: self.combos[k].setCurrentText(txt)
        if prof.get("apps_action") in ("install", "upgrade", "uninstall"): self.set_apps_action(prof["apps_action"])
        self.lbl_status.setText(f'Perfil "{name}" carregado: {sum(1 for k in keys if k in M.TASK_BY_KEY)} item(ns) marcado(s).'); self._update_runbar()

    def delete_profile(self):
        name = self.cmb_profile.currentText(); profs = M.get_profiles(self.cfg)
        if name not in profs or not self.ask(f'Excluir o perfil "{name}"?'): return
        del profs[name]
        if not profs: self.cfg["profiles"] = {}
        M.save_config(self.cfg); self._refresh_profiles()

    # ---------------------------------------------------------- DEBLOAT
    def _pg_debloat(self):
        w, v = page_box()
        v.addWidget(header("Debloat", "Remoção manual de apps pré-instalados, só do usuário atual. Nada vem marcado e nada é removido sem confirmação."))
        info = cartao("info"); ih = QHBoxLayout(info); ih.setContentsMargins(14, 10, 14, 10); ih.setSpacing(10)
        ih.addWidget(icon_label("shield", T["accent"], 18), 0, Qt.AlignTop)
        ih.addWidget(lbl("Só entram apps de uma lista curta e conhecida. Loja, navegador, segurança, Configurações e componentes do sistema nunca aparecem aqui. "
                         "A remoção vale apenas para o usuário atual, sem afetar outros usuários, e a reinstalação continua possível pela Microsoft Store. "
                         "É recomendável criar um ponto de restauração antes (botão no topo).", "muted", wrap=True), 1)
        v.addWidget(info)
        self.db_search = self._search_box("Buscar apps pré-instalados…", self._db_render); v.addWidget(self.db_search)
        bar = QWidget(); bh = QHBoxLayout(bar); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(8)
        self.db_status = lbl("A lista é carregada ao abrir esta página.", "muted"); bh.addWidget(self.db_status, 1)
        self.db_btn_refresh = btn("Atualizar lista", "ghost", lambda: self._load_debloat(True), "refresh"); bh.addWidget(self.db_btn_refresh)
        self.db_btn_remove = btn("Remover selecionados", "primary", self._db_remove, "trash")
        self.db_btn_remove.setEnabled(False); bh.addWidget(self.db_btn_remove); v.addWidget(bar)
        sa, lay = scroll_page(); self.db_lay = lay; lay.addStretch(); v.addWidget(sa, 1); return w

    def _load_debloat(self, force=False):
        if self.db_loading or (self.db_loaded and not force): return
        self.db_loading = True; self.db_status.setText("Procurando apps pré-instalados…")
        self.db_btn_refresh.setEnabled(False); self.db_btn_remove.setEnabled(False)
        bg(M.list_debloat_installed, self._on_debloat)

    def _db_card(self, item):
        c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(16, 14, 16, 12); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(10)
        top.addWidget(square_icon("app-x", T["tile"], 36, 18), 0, Qt.AlignTop)
        mid = QVBoxLayout(); mid.setSpacing(2)
        mid.addWidget(lbl(item["name"], bold=True, size=14, wrap=True))
        tier_name, tier_why = M.DEBLOAT_TIERS[item["tier"]]
        pill = lbl(tier_name, size=12); pill.setToolTip(tier_why)
        pill.setStyleSheet(f"color:{T['text']};font-size:12px;border:1px solid {T['line']};border-radius:8px;padding:1px 7px")
        prow = QHBoxLayout(); prow.setContentsMargins(0, 0, 0, 0); prow.addWidget(pill); prow.addStretch(); mid.addLayout(prow)
        mid.addWidget(lbl(item["desc"], "muted", wrap=True, size=12))
        top.addLayout(mid, 1)
        tg = Toggle(False, 40, 22); top.addWidget(tg, 0, Qt.AlignTop); v.addLayout(top)
        v.addStretch(); v.addWidget(vline())
        foot = QHBoxLayout(); foot.setSpacing(8)
        size = M.fmt_size(item["size"]) if item.get("size") else "tamanho não medido"
        foot.addWidget(lbl(size, bold=True, size=14)); foot.addStretch()
        foot.addWidget(lbl(", ".join(item["installed"]), "muted", size=11)); v.addLayout(foot)
        def flip(on, it=item, card=c):
            if on: self.db_sel.update(it["installed"])
            else: self.db_sel.difference_update(it["installed"])
            card.setProperty("sel", on); card.update(); self._db_refresh_bar()
        tg.mudou.connect(flip); return c

    def _db_refresh_bar(self):
        n = len(self.db_sel)
        self.db_btn_remove.setEnabled(n > 0 and not self.db_loading and not self.busy)
        self.db_btn_remove.setText(f"Remover selecionados ({n})" if n else "Remover selecionados")

    def _on_debloat(self, res):
        self.db_loading = False; self.db_btn_refresh.setEnabled(True)
        self._clear_layout(self.db_lay); self.db_cards = []; self.db_removed_cards = []; self.db_sel = set()
        if isinstance(res, Exception):
            self.db_rows = []; self.db_loaded = False
            self.db_status.setText("Não foi possível listar os apps pré-instalados.")
            self.db_lay.addWidget(lbl(f"Motivo: {res}", "muted", wrap=True))
        else:
            self.db_rows = res; self.db_loaded = True
            self.db_status.setText(f"{len(res)} app(s) da lista encontrado(s) neste usuário." if res
                                   else "Nenhum app da lista foi encontrado neste usuário.")
            for tier in ("seguro", "opcional"):
                items = [it for it in res if it["tier"] == tier]
                if not items: continue
                hdr = QWidget(); hh = QHBoxLayout(hdr); hh.setContentsMargins(2, 6, 2, 0); hh.setSpacing(8)
                hh.addWidget(lbl(M.DEBLOAT_TIERS[tier][0], bold=True, size=15))
                cnt = QLabel(str(len(items))); cnt.setObjectName("count"); hh.addWidget(cnt)
                hh.addWidget(lbl(M.DEBLOAT_TIERS[tier][1], "muted", size=12, wrap=True), 1)
                grid = FlowGrid(lambda w: 3 if w >= 900 else (2 if w >= 560 else 1)); tiles = []
                for it in items:
                    c = self._db_card(it); tiles.append(c); self.db_cards.append((it, c, hdr, grid))
                grid.set_items(tiles); self.db_lay.addWidget(hdr); self.db_lay.addWidget(grid)
        removidos = M.list_removed_debloat(self.cfg)
        if removidos:
            self.db_lay.addWidget(lbl("Removidos", "cat"))
            self.db_lay.addWidget(lbl("Apps removidos por aqui. A reinstalação é feita pela Microsoft Store, na busca pelo nome.", "muted", wrap=True))
            for rec in reversed(removidos):
                c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
                col = QVBoxLayout(); col.setSpacing(2)
                col.addWidget(lbl(rec.get("name", ""), bold=True, size=14, wrap=True))
                col.addWidget(lbl(f"{rec.get('package', '')} · removido em {rec.get('removed_at', '')}", "muted", size=12, wrap=True))
                h.addLayout(col, 1)
                h.addWidget(btn("Abrir na Microsoft Store", "ghost",
                                lambda rr=rec: self._db_open_store(rr), "download"), 0, Qt.AlignVCenter)
                self.db_lay.addWidget(c); self.db_removed_cards.append((rec, c))
        self.db_lay.addStretch(); self._db_render(); self._db_refresh_bar()

    def _db_render(self):
        q = norm(self.db_search.text().strip()) if hasattr(self, "db_search") else ""
        groups = {}
        for item, c, hdr, grid in self.db_cards:
            entry = groups.setdefault(id(grid), (hdr, grid, []))
            if not q or q in norm(f"{item['name']} {item['desc']} {' '.join(item['installed'])}"):
                entry[2].append(c)
        for hdr, grid, vis in groups.values():
            grid.show_only(vis); hdr.setVisible(bool(vis))
        for rec, c in self.db_removed_cards:
            c.setVisible(not q or q in norm(f"{rec.get('name', '')} {rec.get('package', '')}"))

    def _db_open_store(self, rec):
        ok, msg = M.open_store_search(rec.get("name", ""))
        if not ok: self.info(msg, "warn")

    def _db_remove(self):
        pkgs = [p for it in self.db_rows for p in it["installed"] if p in self.db_sel]
        if not pkgs or self.db_loading or self.busy: return
        names = [it["name"] for it in self.db_rows if any(p in self.db_sel for p in it["installed"])]
        msg = (f"Remover {len(names)} app(s) pré-instalado(s) do usuário atual?\n\n  • "
               + "\n  • ".join(names) +
               "\n\nA remoção vale só para o usuário atual e não afeta outros usuários nem o provisionamento do Windows. "
               "A reinstalação continua possível pela Microsoft Store.\n\n"
               "É recomendável criar um ponto de restauração antes (botão \"Ponto de restauração\", no topo).")
        if not self.ask(msg): return
        self.db_loading = True; self.db_btn_remove.setEnabled(False); self.db_btn_refresh.setEnabled(False)
        self.db_status.setText("Removendo…")
        def done(res):
            self.cfg = M.load_config()
            if isinstance(res, Exception):
                self.db_loading = False; self.db_btn_refresh.setEnabled(True); self._db_refresh_bar()
                self.info(f"Não foi possível remover: {res}", "err"); return
            removed, failed = res.get("removed", []), res.get("failed", [])
            self.lbl_status.setText(f"Debloat: {len(removed)} app(s) removido(s)" + (f", {len(failed)} falha(s)." if failed else "."))
            if failed:
                lines = []
                for f in failed:
                    it = M.debloat_item_for_package(f["package"])
                    lines.append(f"• {it['name'] if it else f['package']}: {f['error']}")
                self.info("Alguns apps não puderam ser removidos:\n\n" + "\n".join(lines), "warn")
            self._load_debloat(force=True)
        bg(lambda: M.remove_debloat(pkgs), done)

    # ---------------------------------------------------------- DRIVERS
    def _pg_drivers(self):
        w, v = page_box()
        v.addWidget(header("Drivers", "Inventário somente leitura dos drivers instalados. Nada é baixado nem instalado por aqui."))
        info = cartao("info"); ih = QHBoxLayout(info); ih.setContentsMargins(14, 10, 14, 10); ih.setSpacing(10)
        ih.addWidget(icon_label("shield", T["accent"], 18), 0, Qt.AlignTop)
        ih.addWidget(lbl("Atualização de driver só por caminho oficial: o Windows Update ou a página do fabricante do hardware. "
                         "Driver de fonte genérica ou desconhecida é risco de instabilidade e de código malicioso, e nunca é oferecido aqui. "
                         "Antes de atualizar qualquer driver, é recomendável criar um ponto de restauração (botão no topo).", "muted", wrap=True), 1)
        v.addWidget(info)
        self.dr_search = self._search_box("Buscar driver, fabricante ou classe…", self._dr_render); v.addWidget(self.dr_search)
        bar = QWidget(); bh = QHBoxLayout(bar); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(8)
        self.dr_status = lbl("A lista é carregada ao abrir esta página.", "muted"); bh.addWidget(self.dr_status, 1)
        bh.addWidget(btn("Abrir Windows Update", "primary", self._dr_open_update, "download"))
        self.dr_btn_refresh = btn("Atualizar lista", "ghost", lambda: self._load_drivers(True), "refresh")
        bh.addWidget(self.dr_btn_refresh); v.addWidget(bar)
        sa, lay = scroll_page(); self.dr_lay = lay; lay.addStretch(); v.addWidget(sa, 1); return w

    def _load_drivers(self, force=False):
        if self.dr_loading or (self.dr_loaded and not force): return
        self.dr_loading = True; self.dr_status.setText("Lendo o inventário de drivers…")
        self.dr_btn_refresh.setEnabled(False)
        bg(M.list_drivers, self._on_drivers)

    def _on_drivers(self, res):
        self.dr_loading = False; self.dr_btn_refresh.setEnabled(True)
        if isinstance(res, Exception):
            self.dr_rows = []; self.dr_loaded = False
            self.dr_status.setText("Não foi possível ler o inventário de drivers.")
            self._clear_layout(self.dr_lay)
            self.dr_lay.addWidget(lbl(f"Motivo: {res}", "muted", wrap=True)); self.dr_lay.addStretch(); return
        self.dr_rows = res; self.dr_loaded = True
        old = sum(1 for d in res if d["old"] and d["important"])
        self.dr_status.setText(f"{len(res)} driver(s) no inventário." +
                               (f" {old} de classe importante com mais de 2 anos." if old else ""))
        self._dr_render()

    def _dr_row(self, d):
        c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(12)
        col = QVBoxLayout(); col.setSpacing(2)
        col.addWidget(lbl(d["name"], bold=True, size=14, wrap=True))
        meta = " · ".join(x for x in (d["manufacturer"], d["class_label"],
                                      f"versão {d['version']}" if d["version"] else "",
                                      f"de {d['date']}" if d["date"] else "sem data registrada") if x)
        col.addWidget(lbl(meta, "muted", size=12, wrap=True))
        h.addLayout(col, 1)
        if d["old"]:
            tag = lbl("mais de 2 anos", size=12, color=T["warn"])
            tag.setStyleSheet(f"color:{T['warn']};font-size:12px;border:1px solid {T['line']};border-radius:8px;padding:1px 7px")
            h.addWidget(tag, 0, Qt.AlignVCenter)
        if d["vendor"]:
            h.addWidget(btn(f"Página oficial {d['vendor_name']}", "ghost",
                            lambda k=d["vendor"]: self._dr_open_vendor(k), "globe"), 0, Qt.AlignVCenter)
        return c

    def _dr_render(self):
        if not hasattr(self, "dr_lay"): return
        q = norm(self.dr_search.text().strip()) if hasattr(self, "dr_search") else ""
        rows = [d for d in self.dr_rows
                if not q or q in norm(f"{d['name']} {d['manufacturer']} {d['class_label']} {d['version']}")]
        self._clear_layout(self.dr_lay)
        if self.dr_loaded and not rows:
            self.dr_lay.addWidget(lbl("Nenhum driver encontrado para a busca." if q else "Nenhum driver no inventário.", "muted", wrap=True))
        destaque = [d for d in rows if d["important"] and d["old"]]
        if destaque:
            self.dr_lay.addWidget(lbl("Merecem atenção", "cat"))
            self.dr_lay.addWidget(lbl("Drivers de vídeo, rede, áudio, sistema ou armazenamento com mais de 2 anos. "
                                      "Antigo não significa defeituoso: atualizar só se houver motivo, e sempre pelo caminho oficial.", "muted", wrap=True))
            for d in destaque: self.dr_lay.addWidget(self._dr_row(d))
        grupos = {}
        for d in rows: grupos.setdefault(d["class_label"], []).append(d)
        for label in sorted(grupos):
            hdr = QWidget(); hh = QHBoxLayout(hdr); hh.setContentsMargins(2, 6, 2, 0); hh.setSpacing(8)
            hh.addWidget(lbl(label, bold=True, size=15))
            cnt = QLabel(str(len(grupos[label]))); cnt.setObjectName("count"); hh.addWidget(cnt); hh.addStretch()
            self.dr_lay.addWidget(hdr)
            for d in grupos[label]: self.dr_lay.addWidget(self._dr_row(d))
        self.dr_lay.addStretch()
        QTimer.singleShot(60, self._refit_page)

    def _dr_open_update(self):
        ok, msg = M.open_windows_update()
        if not ok: self.info(msg, "warn")

    def _dr_open_vendor(self, key):
        ok, msg = M.open_driver_vendor(key)
        if not ok: self.info(msg, "warn")

    # ---------------------------------------------------------- OTIMIZAR APPS
    def _pg_appopt(self):
        w, v = page_box()
        v.addWidget(header("Otimizar apps", "Ações por aplicativo detectado: cache conhecido e configuração documentada, sempre com confirmação."))
        info = cartao("info"); ih = QHBoxLayout(info); ih.setContentsMargins(14, 10, 14, 10); ih.setSpacing(10)
        ih.addWidget(icon_label("shield", T["accent"], 18), 0, Qt.AlignTop)
        ih.addWidget(lbl("Só entram apps de uma lista curta e conhecida. Cache limpo é só pasta de cache: login, mensagens, "
                         "senhas, saves e projetos ficam intactos. Alteração de configuração guarda cópia de segurança antes "
                         "e pode ser desfeita no mesmo cartão. Nada é executado sem clique.", "muted", wrap=True), 1)
        v.addWidget(info)
        self.ao_search = self._search_box("Buscar aplicativo…", self._ao_render); v.addWidget(self.ao_search)
        bar = QWidget(); bh = QHBoxLayout(bar); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(8)
        self.ao_status = lbl("A lista é carregada ao abrir esta página.", "muted"); bh.addWidget(self.ao_status, 1)
        self.ao_btn_refresh = btn("Atualizar lista", "ghost", lambda: self._load_appopt(True), "refresh")
        bh.addWidget(self.ao_btn_refresh); v.addWidget(bar)
        sa, lay = scroll_page(); self.ao_lay = lay; lay.addStretch(); v.addWidget(sa, 1); return w

    def _load_appopt(self, force=False):
        if self.ao_loading or (self.ao_loaded and not force): return
        self.ao_loading = True; self.ao_status.setText("Procurando aplicativos conhecidos…")
        self.ao_btn_refresh.setEnabled(False)
        bg(lambda: M.detect_apps(cfg=self.cfg), self._on_appopt)

    def _on_appopt(self, res):
        self.ao_loading = False; self.ao_btn_refresh.setEnabled(True)
        if isinstance(res, Exception):
            self.ao_rows = []; self.ao_loaded = False
            self.ao_status.setText("Não foi possível procurar os aplicativos.")
            self._clear_layout(self.ao_lay)
            self.ao_lay.addWidget(lbl(f"Motivo: {res}", "muted", wrap=True)); self.ao_lay.addStretch(); return
        self.ao_rows = res; self.ao_loaded = True
        self.ao_status.setText(f"{len(res)} aplicativo(s) da lista encontrado(s) neste PC." if res
                               else "Nenhum aplicativo da lista foi encontrado neste PC.")
        self._ao_render()

    def _ao_card(self, app):
        c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(16, 14, 16, 12); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(10)
        top.addWidget(square_icon("gauge", T["tile"], 36, 18), 0, Qt.AlignTop)
        mid = QVBoxLayout(); mid.setSpacing(2)
        mid.addWidget(lbl(app["name"], bold=True, size=14, wrap=True))
        mid.addWidget(lbl(app["desc"], "muted", wrap=True, size=12))
        if app.get("running"):
            mid.addWidget(lbl("Aplicativo aberto agora: parte do cache pode ficar em uso.", size=12, color=T["warn"], wrap=True))
        top.addLayout(mid, 1); v.addLayout(top)
        v.addStretch(); v.addWidget(vline())
        acts = QHBoxLayout(); acts.setSpacing(8)
        if app["cache_paths"]:
            acts.addWidget(lbl(f"Cache: {M.fmt_size(app['cache_size'])}", bold=True, size=14))
            acts.addStretch()
            acts.addWidget(btn("Limpar cache", "ghost", lambda a=app: self._ao_clear_cache(a), "trash"))
        else:
            acts.addStretch()
        if app.get("config"):
            st = app.get("config_state") or {}
            if st.get("applied"):
                acts.addWidget(btn("Desfazer configuração", "ghost", lambda a=app: self._ao_undo_config(a), "history"))
            elif st.get("value") is False:
                acts.addWidget(lbl("Aceleração de hardware já desligada", "muted", size=12))
            else:
                b = btn(app["config"]["label"], "ghost", lambda a=app: self._ao_apply_config(a), "zap")
                b.setToolTip(app["config"]["why"]); acts.addWidget(b)
        if app.get("config_dir_path"):
            acts.addWidget(btn("Abrir pasta de configurações", "ghost", lambda a=app: self._ao_open_dir(a), "file-text"))
        v.addLayout(acts); return c

    def _ao_render(self):
        if not hasattr(self, "ao_lay"): return
        q = norm(self.ao_search.text().strip()) if hasattr(self, "ao_search") else ""
        rows = [a for a in self.ao_rows if not q or q in norm(f"{a['name']} {a['desc']}")]
        self._clear_layout(self.ao_lay)
        if self.ao_loaded and not rows:
            self.ao_lay.addWidget(lbl("Nenhum aplicativo encontrado para a busca." if q else "Nenhum aplicativo da lista foi encontrado neste PC.", "muted", wrap=True))
        if rows:
            grid = FlowGrid(lambda w: 2 if w >= 760 else 1)
            grid.set_items([self._ao_card(a) for a in rows])
            self.ao_lay.addWidget(grid)
        self.ao_lay.addStretch()
        QTimer.singleShot(60, self._refit_page)

    def _ao_clear_cache(self, app):
        if self.ao_loading or self.busy: return
        msg = (f"Limpar o cache do {app['name']}?\n\n"
               f"Serão apagados os arquivos de {len(app['cache_paths'])} pasta(s) de cache conhecida(s), "
               f"medidas em {M.fmt_size(app['cache_size'])}. Login, mensagens, senhas, saves e projetos ficam intactos.\n\n"
               "O cache é recriado pelo aplicativo conforme o uso; a primeira abertura pode demorar um pouco mais.")
        if app.get("running"):
            msg += "\n\nO aplicativo está aberto: arquivos em uso serão mantidos."
        if not self.ask(msg): return
        self.ao_loading = True; self.ao_status.setText(f"Limpando o cache do {app['name']}…")
        def done(res):
            self.ao_loading = False; self.cfg = M.load_config()
            if isinstance(res, Exception):
                self.info(f"Não foi possível limpar o cache: {res}", "err"); self._load_appopt(force=True); return
            txt = f"Cache do {app['name']}: {M.fmt_size(res['freed'])} liberados ({res['files']} arquivo(s))."
            if res["locked"]: txt += f" {res['locked']} item(ns) em uso foram mantidos."
            self.lbl_status.setText(txt); self._refresh_results(); self._load_appopt(force=True)
        bg(lambda: M.clear_app_cache(app["key"], cfg=self.cfg), done)

    def _ao_apply_config(self, app):
        if self.ao_loading or self.busy: return
        msg = (f"{app['config']['label']} no {app['name']}?\n\n{app['config']['why']}\n\n"
               "Antes de alterar, uma cópia de segurança do arquivo de configuração é guardada, "
               "e o desfazer fica disponível neste mesmo cartão. A alteração vale na próxima abertura do aplicativo, "
               "que precisa estar fechado agora.")
        if not self.ask(msg): return
        self.ao_loading = True
        def done(res):
            self.ao_loading = False; self.cfg = M.load_config()
            ok, txt = res if isinstance(res, tuple) else (False, str(res))
            self.info(txt, "info" if ok else "warn"); self._load_appopt(force=True)
        bg(lambda: M.apply_app_config(app["key"], cfg=self.cfg), done)

    def _ao_undo_config(self, app):
        if self.ao_loading or self.busy: return
        if not self.ask(f"Desfazer a alteração de configuração do {app['name']}, restaurando a cópia de segurança?"): return
        self.ao_loading = True
        def done(res):
            self.ao_loading = False; self.cfg = M.load_config()
            ok, txt = res if isinstance(res, tuple) else (False, str(res))
            self.info(txt, "info" if ok else "warn"); self._load_appopt(force=True)
        bg(lambda: M.undo_app_config(app["key"], cfg=self.cfg), done)

    def _ao_open_dir(self, app):
        ok, msg = M.open_app_config_dir(app["key"])
        if not ok: self.info(msg, "warn")

    # ---------------------------------------------------------- DIAGNÓSTICO
    @staticmethod
    def _pct_txt(v):
        try:
            return f"{float(v):.0f}%"
        except (TypeError, ValueError):
            return "—"

    def _pg_diag(self):
        w, v = page_box()
        self.dg_btn_refresh = btn("Atualizar", "ghost", lambda: self._load_diag(True), "refresh")
        v.addWidget(header("Diagnóstico",
                           "Leitura honesta de processador, memória, disco e inicialização. Sem promessa de ganho de FPS.",
                           self.dg_btn_refresh))
        self.dg_status = lbl("A leitura é feita ao abrir esta página.", "muted", wrap=True); v.addWidget(self.dg_status)
        sa, lay = scroll_page(); self.dg_lay = lay; lay.addStretch(); v.addWidget(sa, 1); return w

    def _load_diag(self, force=False):
        if self.dg_loading or (self.dg_loaded and not force):
            return
        self.dg_loading = True; self.dg_status.setText("Lendo…")
        self.dg_btn_refresh.setEnabled(False)
        bg(M.collect_diagnosis, self._on_diag)

    def _on_diag(self, res):
        self.dg_loading = False; self.dg_btn_refresh.setEnabled(True)
        self._clear_layout(self.dg_lay)
        if isinstance(res, Exception) or not isinstance(res, dict):
            self.dg_loaded = False
            self.dg_status.setText("Não foi possível concluir a leitura.")
            self.dg_lay.addWidget(lbl(f"Motivo: {res}", "muted", wrap=True)); self.dg_lay.addStretch(); return
        self.dg_loaded = True
        self.dg_status.setText("Leitura concluída. Valores do momento da coleta; carga e memória mudam a todo instante.")
        cpu = res.get("cpu") or {}; ram = res.get("ram") or {}
        sd = res.get("sysdisk") or {}; ini = res.get("startup") or {}
        ram_used = ram.get("used_pct")
        if ram_used is None and ram.get("total"):
            ram_used = 100.0 * (ram["total"] - (ram.get("free") or 0)) / ram["total"]
        sd_pct = (100.0 * (sd.get("free") or 0) / sd["total"]) if sd.get("total") else sd.get("pct_free")
        letra = str(sd.get("letter") or "?").rstrip(":") + ":"
        metrics = (
            ("cpu", "Processador", str(cpu.get("name") or "—"),
             f"{cpu.get('cores') or '—'} núcleos · {cpu.get('threads') or '—'} threads · carga {self._pct_txt(cpu.get('load'))}"),
            ("memory", "Memória", M.fmt_size(ram["total"]) if ram.get("total") else "—",
             f"{self._pct_txt(ram_used)} em uso" + (f" · {M.fmt_size(ram['free'])} livres" if ram.get("free") is not None else "")),
            ("hard-drive", "Disco do sistema",
             f"{letra} {M.fmt_size(sd['free'])} livres" if sd.get("free") is not None else "—",
             f"{self._pct_txt(sd_pct)} livres" + (f" de {M.fmt_size(sd['total'])}" if sd.get("total") else "")
             + (f" · {sd['media']}" if sd.get("media") else "")),
            ("rocket", "Inicialização",
             f"{ini.get('count')} item(ns)" if ini.get("count") is not None else "—",
             "Entradas que ligam junto com o Windows."),
        )
        grid = FlowGrid(lambda w: 4 if w >= 880 else (2 if w >= 480 else 1)); ws = []
        for icon, cap, val, sub in metrics:
            c = cartao(); cv = QVBoxLayout(c); cv.setContentsMargins(14, 14, 14, 14); cv.setSpacing(4)
            top = QHBoxLayout(); top.addWidget(square_icon(icon, T["tile"], 40, 22)); top.addStretch(); cv.addLayout(top)
            cv.addSpacing(6); cv.addWidget(lbl(cap, "muted"))
            cv.addWidget(lbl(val, bold=True, size=14, wrap=True)); cv.addWidget(lbl(sub, "muted", wrap=True, size=12))
            ws.append(c)
        grid.set_items(ws); self.dg_lay.addWidget(grid)
        self.dg_lay.addWidget(lbl("Achados", "cat"))
        findings = [f for f in (res.get("findings") or []) if isinstance(f, dict)]
        if not findings:
            self.dg_lay.addWidget(lbl("Nenhum achado registrado nesta leitura.", "muted", wrap=True))
        cores = {"ok": T["ok"], "warn": T["warn"], "bad": T["bad"]}
        icons = {"ok": "shield-check", "warn": "alert", "bad": "octagon-x"}
        for f in findings:
            nivel = f.get("level") if f.get("level") in cores else "warn"
            c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
            h.addWidget(icon_label(icons[nivel], cores[nivel], 18), 0, Qt.AlignTop)
            col = QVBoxLayout(); col.setSpacing(2)
            col.addWidget(lbl(str(f.get("title") or "Achado"), bold=True, size=14, wrap=True))
            if f.get("text"):
                col.addWidget(lbl(str(f["text"]), "muted", wrap=True))
            h.addLayout(col, 1)
            if f.get("page") in self.KEYS:
                h.addWidget(btn("Abrir", "ghost", lambda pg=f["page"]: self.show_page(pg)), 0, Qt.AlignTop)
            self.dg_lay.addWidget(c)
        self.dg_lay.addStretch()
        QTimer.singleShot(60, self._refit_page)

    # ---------------------------------------------------------- ARQUIVOS GRANDES
    def _pg_arquivos(self):
        w, v = page_box()
        v.addWidget(header("Arquivos grandes",
                           "Revisão manual de arquivos grandes e possíveis duplicados. Nada é apagado pelo app."))
        info = cartao("info"); ih = QHBoxLayout(info); ih.setContentsMargins(14, 10, 14, 10); ih.setSpacing(10)
        ih.addWidget(icon_label("shield", T["accent"], 18), 0, Qt.AlignTop)
        ih.addWidget(lbl("A varredura é somente leitura, fica fora das pastas do sistema e só começa no clique em "
                         "Varrer agora. Apagar ou mover qualquer arquivo é decisão manual, feita no Explorer. "
                         "Grupos de possíveis duplicados são listados para conferência antes de qualquer decisão.", "muted", wrap=True), 1)
        v.addWidget(info)
        bar = QWidget(); bh = QHBoxLayout(bar); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(8)
        bh.addWidget(lbl("Tamanho mínimo:", "muted"))
        self.arq_min = QComboBox()
        for mb in (50, 100, 500):
            self.arq_min.addItem(f"{mb} MB", mb * 1024 * 1024)
        self.arq_min.setCurrentIndex(1); bh.addWidget(self.arq_min)
        self.arq_btn_scan = btn("Varrer agora", "primary", self._scan_arquivos, "search"); bh.addWidget(self.arq_btn_scan)
        self.arq_btn_cancel = btn("Cancelar", "ghost", self._cancel_arquivos, "stop")
        self.arq_btn_cancel.setEnabled(False); bh.addWidget(self.arq_btn_cancel); bh.addStretch(); v.addWidget(bar)
        self.arq_status = lbl("Nenhuma varredura feita ainda. Em discos grandes, a varredura pode demorar alguns minutos.", "muted", wrap=True)
        v.addWidget(self.arq_status)
        sa, lay = scroll_page(); self.arq_lay = lay; lay.addStretch(); v.addWidget(sa, 1); return w

    def _scan_arquivos(self):
        if self.arq_loading:
            return
        self.arq_loading = True
        cancel = threading.Event(); self.arq_cancel = cancel
        min_size = self.arq_min.currentData()
        self.arq_btn_scan.setEnabled(False); self.arq_btn_cancel.setEnabled(True); self.arq_min.setEnabled(False)
        self.arq_status.setText("Varrendo… Pastas do sistema ficam fora da varredura. Cancelar interrompe e mostra o resultado parcial, se houver.")
        bg(lambda: M.scan_large_files(min_size=min_size, cancel=cancel), self._on_arquivos)

    def _cancel_arquivos(self):
        if self.arq_cancel is not None:
            self.arq_cancel.set()
        self.arq_btn_cancel.setEnabled(False)
        self.arq_status.setText("Cancelando…")

    def _open_file_loc(self, path):
        try:
            ok, msg = M.open_file_location(path)
        except Exception as e:
            ok, msg = False, str(e)
        if not ok:
            self.info(msg or "Não foi possível abrir a pasta do arquivo.", "warn")

    def _on_arquivos(self, res):
        self.arq_loading = False
        self.arq_btn_scan.setEnabled(True); self.arq_btn_cancel.setEnabled(False); self.arq_min.setEnabled(True)
        self._clear_layout(self.arq_lay)
        if isinstance(res, Exception) or not isinstance(res, dict):
            self.arq_status.setText("Não foi possível concluir a varredura.")
            self.arq_lay.addWidget(lbl(f"Motivo: {res}", "muted", wrap=True)); self.arq_lay.addStretch(); return
        large = [x for x in (res.get("large") or []) if isinstance(x, dict)]
        dups = [x for x in (res.get("duplicates") or []) if isinstance(x, dict)]
        scanned = res.get("scanned")
        parcial = bool(res.get("truncated")) or (self.arq_cancel is not None and self.arq_cancel.is_set())
        txt = "Varredura concluída."
        if scanned is not None:
            txt += f" {scanned} arquivo(s) examinado(s)."
        if parcial:
            txt += " Varredura parcial (limite de tempo ou cancelamento): o resultado pode estar incompleto."
        self.arq_status.setText(txt)
        # --- arquivos grandes
        hdr = QWidget(); hh = QHBoxLayout(hdr); hh.setContentsMargins(2, 6, 2, 0); hh.setSpacing(8)
        hh.addWidget(lbl("Arquivos grandes", bold=True, size=15))
        cnt = QLabel(str(len(large))); cnt.setObjectName("count"); hh.addWidget(cnt); hh.addStretch()
        self.arq_lay.addWidget(hdr)
        if not large:
            self.arq_lay.addWidget(lbl("Nenhum arquivo acima do tamanho mínimo foi encontrado nas pastas varridas.", "muted", wrap=True))
        else:
            shown = large[:200]
            self.arq_lay.addWidget(lbl("Clique duplo numa linha, ou o botão Abrir pasta, abre a pasta do arquivo no Explorer.", "muted", wrap=True, size=12))
            t = make_table(["Arquivo", "Tamanho", "Modificado", ""], stretch=(0,))
            t.setRowCount(len(shown))
            for i, x in enumerate(shown):
                path = str(x.get("path") or "")
                it = QTableWidgetItem(path); it.setToolTip(path); t.setItem(i, 0, it)
                t.setItem(i, 1, QTableWidgetItem(M.fmt_size(x["size"]) if x.get("size") is not None else "—"))
                mod = "—"
                if x.get("mtime"):
                    try:
                        mod = dt.datetime.fromtimestamp(float(x["mtime"])).strftime("%d/%m/%Y %H:%M")
                    except (TypeError, ValueError, OSError):
                        mod = "—"
                t.setItem(i, 2, QTableWidgetItem(mod))
                t.setCellWidget(i, 3, btn("Abrir pasta", "ghost", lambda pth=path: self._open_file_loc(pth), "folder"))
                t.setRowHeight(i, 46)
            t.cellDoubleClicked.connect(lambda r, _c, rows=shown: self._open_file_loc(str(rows[r].get("path") or "")) if 0 <= r < len(rows) else None)
            t.setMinimumHeight(min(540, 52 + len(shown) * 44))
            self.arq_lay.addWidget(t)
            if len(large) > len(shown):
                self.arq_lay.addWidget(lbl(f"Exibindo os {len(shown)} maiores de {len(large)} encontrados.", "muted", wrap=True, size=12))
        # --- possíveis duplicados
        hdr2 = QWidget(); hh2 = QHBoxLayout(hdr2); hh2.setContentsMargins(2, 6, 2, 0); hh2.setSpacing(8)
        hh2.addWidget(lbl("Possíveis duplicados", bold=True, size=15))
        cnt2 = QLabel(str(len(dups))); cnt2.setObjectName("count"); hh2.addWidget(cnt2); hh2.addStretch()
        self.arq_lay.addWidget(hdr2)
        if not dups:
            self.arq_lay.addWidget(lbl("Nenhum grupo de possíveis duplicados foi encontrado nas pastas varridas.", "muted", wrap=True))
        for g in dups[:100]:
            paths = [str(pth) for pth in (g.get("paths") or [])]
            c = cartao(); cv = QVBoxLayout(c); cv.setContentsMargins(16, 12, 16, 12); cv.setSpacing(4)
            cv.addWidget(lbl(f"{M.fmt_size(g['size']) if g.get('size') is not None else '—'} · {len(paths)} cópia(s)", bold=True, size=14))
            for path in paths[:50]:
                row = QWidget(); rh = QHBoxLayout(row); rh.setContentsMargins(0, 2, 0, 2); rh.setSpacing(8)
                pl = lbl(path, "muted", wrap=True, size=12); pl.setToolTip(path); rh.addWidget(pl, 1)
                rh.addWidget(btn("Abrir pasta", "ghost", lambda pth=path: self._open_file_loc(pth), "folder"), 0, Qt.AlignTop)
                cv.addWidget(row)
            if len(paths) > 50:
                cv.addWidget(lbl(f"Mais {len(paths) - 50} caminho(s) neste grupo, não exibido(s).", "muted", wrap=True, size=12))
            self.arq_lay.addWidget(c)
        if len(dups) > 100:
            self.arq_lay.addWidget(lbl(f"Exibindo 100 de {len(dups)} grupos de possíveis duplicados.", "muted", wrap=True, size=12))
        self.arq_lay.addStretch()
        QTimer.singleShot(60, self._refit_page)

    # ---------------------------------------------------------- PROGRAMAS
    def set_apps_action(self, key):
        self._apps_action = key
        for b in self.ap_act_chips: b.setChecked(b.text() == self.APP_NAMES[key])

    def _pg_apps(self):
        self._apps_action = "install"
        w, v = page_box()
        v.addWidget(header("Programas", "Instale, atualize ou desinstale programas pelo winget"))
        self.ap_search = self._search_box("Buscar programas…", self._ap_render); v.addWidget(self.ap_search)
        v.addWidget(self._preset_row((("Essenciais", "essenciais"), ("Gamer", "gamer"), ("Dev", "dev"), ("Nenhuma", "nenhuma")), "apps"))
        row = QHBoxLayout(); row.setSpacing(8); row.addWidget(lbl("Ação:", "muted")); self.ap_act_chips = []
        for k, n in self.APP_NAMES.items():
            c = chip(n, lambda nm, kk=k: self.set_apps_action(kk), k == "install"); row.addWidget(c); self.ap_act_chips.append(c)
        row.addStretch(); row.addWidget(btn("Exportar lista…", "ghost", self.export_programs, "download")); row.addWidget(btn("Importar lista…", "ghost", self.import_programs, "package")); v.addLayout(row)
        cust = cartao(); ch = QHBoxLayout(cust); ch.setContentsMargins(14, 10, 14, 10); ch.setSpacing(10)
        ct = next(t for t in M.ALL_TASKS if t.key == "app_custom"); ch.addWidget(self._make_toggle(ct))
        ch.addWidget(icon_label("plus", T["accent"], 18)); ch.addWidget(lbl("Outro programa (ID do winget):", bold=True)); self.custom_id = QLineEdit(); self.custom_id.setPlaceholderText("ex.: Brave.Brave")
        self.custom_id.setToolTip("Ex.: Brave.Brave\nDescubra o ID com 'winget search nome' ou em winstall.app"); ch.addWidget(self.custom_id, 1); v.addWidget(cust)
        sa, lay = scroll_page(); self.ap_cats = []; self.ap_cards = {}; self.ap_cells = {}
        for t in M.ALL_TASKS:
            if t.tab == "apps" and t.key != "app_custom" and t.cat not in self.ap_cats: self.ap_cats.append(t.cat)
        for cat in self.ap_cats:
            card = cartao(); cv = QVBoxLayout(card); cv.setContentsMargins(16, 12, 16, 12); cv.setSpacing(8)
            cv.addWidget(cat_header(cat)); grid = FlowGrid(lambda w: 4 if w >= 900 else (3 if w >= 650 else 2), 6); cells = []
            for t in M.ALL_TASKS:
                if t.tab != "apps" or t.cat != cat or t.key == "app_custom": continue
                cell = QWidget(); ch2 = QHBoxLayout(cell); ch2.setContentsMargins(0, 3, 6, 3); ch2.setSpacing(8)
                ch2.addWidget(self._make_toggle(t, 34, 18)); nm = ClickLabel(t.name); nm.setToolTip(f"{t.key[4:]}\n{t.desc}")
                nm.clicked.connect(lambda k=t.key: self.toggles[k]._flip()); ch2.addWidget(nm)
                if t.risk != "green": d = dot(t.risk, 12); n_, c_, w_ = M.RISK_LEVELS[t.risk]; d.setToolTip(f"{n_}: {M.RISK_WHY.get(t.key, w_)}"); ch2.addWidget(d)
                ch2.addStretch(); cells.append(cell); self.cards[t.key] = cell; self.ap_cells[id(cell)] = t
            grid.set_items(cells); cv.addWidget(grid); lay.addWidget(card); self.ap_cards[cat] = (card, grid, cells)
        self.ap_empty = lbl("Nenhum programa encontrado.", "muted"); self.ap_empty.setAlignment(Qt.AlignCenter); self.ap_empty.hide(); lay.addWidget(self.ap_empty)
        lay.addStretch(); v.addWidget(sa, 1); return w

    def _ap_render(self):
        q = norm(self.ap_search.text().strip()); any_ = False
        for cat in self.ap_cats:
            card, grid, cells = self.ap_cards[cat]; ok = []
            for c in cells:
                t = self.ap_cells[id(c)]
                if not q or q in norm(f"{t.name} {t.key[4:]} {cat} {t.desc}"): ok.append(c)
            grid.show_only(ok); card.setVisible(bool(ok)); any_ = any_ or bool(ok)
        self.ap_empty.setVisible(not any_)

    def export_programs(self):
        p, _ = QFileDialog.getSaveFileName(self, "Salvar lista de programas", "programas.json", "JSON (*.json)")
        if p: self.run_adhoc("Exportar lista de programas", M.make_winget_export(p), "winget_export")

    def import_programs(self):
        p, _ = QFileDialog.getOpenFileName(self, "Abrir lista de programas", "", "JSON (*.json)")
        if p and self.ask(f"Instalar os programas da lista?\n\n{p}\n\n({M.count_winget_packages(p)} pacote(s))"):
            self.run_adhoc("Importar lista de programas", M.make_winget_import(p), "winget_import")

    # ---------------------------------------------------------- RESTAURAÇÃO
    def _pg_rest(self):
        w, v = page_box(12)
        v.addWidget(header("Restauração do sistema", "Pontos de restauração: dá para voltar o Windows a um momento anterior se um ajuste der problema"))
        h = QHBoxLayout(); h.setSpacing(8)
        h.addWidget(btn("Criar ponto rápido", "primary", lambda: self.rp_create(False), "plus")); h.addWidget(btn("Criar com nome…", "ghost", lambda: self.rp_create(True)))
        h.addWidget(btn("Excluir selecionado", "danger", self.rp_delete, "trash")); h.addWidget(btn("Abrir Restauração do Windows", "ghost", self.rp_open))
        h.addWidget(btn("Atualizar", "ghost", self.rp_reload, "refresh")); h.addStretch(); v.addLayout(h)
        self.rp_table = make_table(["Nº", "Descrição", "Data", "Tipo"], stretch=(1,)); v.addWidget(self.rp_table, 1); self.rp_rows = []
        v.addWidget(lbl("Se a lista ficar vazia, a Proteção do Sistema pode estar desligada para o disco C:.", "muted")); return w

    def rp_reload(self): bg(M.list_restore_points, self._on_rp)

    def _on_rp(self, res):
        self.rp_rows = [] if isinstance(res, Exception) else res
        fill_table(self.rp_table, [(r["seq"], r["desc"], r["when"], r["type"]) for r in self.rp_rows])

    def rp_create(self, custom):
        desc = f"Shiro Boost {dt.datetime.now():%d/%m/%Y %H:%M}"
        if custom:
            desc, ok = QInputDialog.getText(self, M.APP_NAME, "Nome do ponto de restauração:", text=desc)
            if not ok or not desc.strip(): return
        self.run_adhoc("Criar ponto de restauração", M.make_restore_create(desc.strip()), "restauracao", self.rp_reload)

    def rp_delete(self):
        i = self.rp_table.currentRow()
        if i < 0 or i >= len(self.rp_rows): self.info("Selecione um ponto na lista."); return
        r = self.rp_rows[i]
        if self.ask(f"Excluir o ponto de restauração?\n\n#{r['seq']} · {r['desc']}\n{r['when']}\n\nNão dá para desfazer."):
            self.run_adhoc("Excluir ponto de restauração", M.make_restore_remove(r["seq"], r["desc"]), "restauracao", self.rp_reload)

    def rp_open(self):
        try: subprocess.Popen(["rstrui.exe"], creationflags=M.CREATE_NO_WINDOW)
        except Exception as e: self.info(f"Não consegui abrir: {e}")

    # ---------------------------------------------------------- FERRAMENTAS
    def _pg_tools(self):
        sa, lay = scroll_page(); lay.setContentsMargins(28, 22, 22, 16)
        lay.addWidget(header("Ferramentas", "Atalhos para tarefas avulsas do sistema"))
        items = (("calendar", T["tile"], "Manutenção automática", "Agende perfis por dia e hora; roda sem janela e avisa ao terminar.", "Abrir", lambda: self.show_page("agenda")),
                 ("hard-drive", T["tile"], "Saúde dos discos", "Detalhes de SMART, temperatura, vida útil e espaço de cada disco.", "Ver detalhes", self.show_disk_details),
                 ("history", T["tile"], "Histórico de execuções", "Relatórios anteriores, comparação e limpeza de logs antigos.", "Abrir", self.open_history),
                 ("memory", T["tile"], "Liberar RAM", "Esvazia Working Sets e a Standby List, como no RAMMap.", "Executar", self.free_ram),
                 ("refresh", T["tile"], "Reiniciar o Explorer", "Fecha e reabre o Explorer (útil depois de alguns ajustes).", "Executar", self.restart_explorer))
        grid = FlowGrid(lambda w: 3 if w >= 900 else (2 if w >= 560 else 1)); ws = []
        for icon, color, title, desc, label, cmd in items:
            c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(14, 14, 14, 14); v.setSpacing(4)
            top = QHBoxLayout(); top.addWidget(square_icon(icon, color, 40, 22)); top.addStretch(); top.addWidget(btn(label, "primary", cmd))
            v.addLayout(top); v.addSpacing(6); v.addWidget(lbl(title, bold=True, size=15, wrap=True)); v.addWidget(lbl(desc, "muted", wrap=True)); v.addStretch(); ws.append(c)
        grid.set_items(ws); lay.addWidget(grid); lay.addStretch(); return sa

    def open_history(self):
        self.show_page("logs"); self.tabs.setCurrentIndex(2); self._refresh_history()

    def restart_explorer(self, confirm=True):
        if confirm and not self.ask("Reiniciar o Explorer?\n\nAs janelas de pastas fecham e a barra de tarefas some por alguns segundos. Seus outros programas continuam abertos."): return
        self.run_adhoc("Reiniciar o Explorer", M.run_restart_explorer, "explorer")

    def free_ram(self):
        if self.ask("Liberar RAM agora (Working Sets + Standby List, como no RAMMap)?\n\nOs programas abertos podem ficar um pouco lentos por alguns segundos enquanto recarregam o que precisam."):
            self.run_adhoc("Liberar RAM", M.make_ram_run([(M.MEM_EMPTY_WORKING_SETS, "Working Sets"), (M.MEM_PURGE_STANDBY, "Standby List")], "RAM liberada"), "ram")

    def open_logs(self):
        ok, how = M.open_folder(M.LOG_DIR)
        if not ok: self.info(f"Não consegui abrir a pasta.\n\nCaminho: {M.LOG_DIR}\n{how}")

    def create_shortcut(self):
        def work():
            ico_path = os.path.join(os.path.dirname(M.LOG_DIR), "shiro_boost.ico"); os.makedirs(os.path.dirname(ico_path), exist_ok=True)
            open(ico_path, "wb").write(M.icon_ico_bytes())
            exe, parts = M.self_command()
            ps = ("$ws = New-Object -ComObject WScript.Shell; $p = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Shiro Boost.lnk'; "
                  "$l = $ws.CreateShortcut($p); $l.TargetPath = $env:MW_EXE; $l.Arguments = $env:MW_ARGS; $l.WorkingDirectory = $env:MW_DIR; "
                  "$l.IconLocation = $env:MW_ICO; $l.Description = 'Shiro Boost'; $l.Save(); Write-Output ('MWLNK=' + $p)")
            env_ = dict(os.environ, MW_EXE=exe, MW_ARGS=subprocess.list2cmdline(parts), MW_DIR=M._app_dir(), MW_ICO=(exe if M.FROZEN else ico_path) + ",0")
            r = subprocess.run(M.PS_BASE + [ps], env=env_, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=M.CREATE_NO_WINDOW, timeout=40)
            out = r.stdout.decode(M.OEM, "replace"); m = re.search(r"MWLNK=(.+)", out)
            if r.returncode == 0 and m: return m.group(1).strip()
            raise RuntimeError(out[-500:])
        bg(work, lambda res: self.info(f"Não consegui criar o atalho:\n{res}", "err") if isinstance(res, Exception)
           else self.info(f"Atalho criado na Área de Trabalho:\n{res}\n\nSe quiser, clique com o botão direito nele e escolha 'Fixar na barra de tarefas'."))

    # ---------------------------------------------------------- RELATÓRIO E LOGS
    def _pg_logs(self):
        w, v = page_box()
        self.btn_export = btn("Exportar relatório", "ghost", self.export_report, "save"); self.btn_export.setEnabled(False)
        v.addWidget(header("Relatório e logs", "Resultado da última execução, log detalhado e histórico", self.btn_export))
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        p1 = QWidget(); l1 = QVBoxLayout(p1); l1.setContentsMargins(0, 10, 0, 0); l1.setSpacing(8)
        self.lbl_summary = lbl("Escolha as tarefas e clique em Analisar ou Executar.", bold=True, size=14); l1.addWidget(self.lbl_summary)
        self.res_table = make_table(["Status", "Tarefa", "Resultado", "Tempo"], stretch=(1, 2)); self.res_table.itemSelectionChanged.connect(self._on_row)
        l1.addWidget(self.res_table, 1); l1.addWidget(lbl("Detalhes da linha selecionada:", "muted"))
        self.detail = QPlainTextEdit(); self.detail.setReadOnly(True); self.detail.setMaximumHeight(130); l1.addWidget(self.detail); tabs.addTab(p1, "Relatório")
        self.log_view = QTextEdit(); self.log_view.setReadOnly(True); self.log_view.setFont(QFont("Consolas", 10)); tabs.addTab(self.log_view, "Log detalhado")
        p3 = QWidget(); l3 = QVBoxLayout(p3); l3.setContentsMargins(0, 10, 0, 0)
        self.lbl_cmp = lbl("", "muted", wrap=True); l3.addWidget(self.lbl_cmp)
        body = QHBoxLayout(); l3.addLayout(body, 1)
        left = QVBoxLayout(); self.hist_list = QListWidget(); self.hist_list.setMaximumWidth(350); self.hist_list.currentRowChanged.connect(self._on_hist); left.addWidget(self.hist_list, 1)
        hb = QHBoxLayout(); hb.addWidget(btn("Atualizar", "ghost", self._refresh_history, "refresh")); hb.addWidget(btn("Pasta", "ghost", self.open_logs)); left.addLayout(hb)
        hb2 = QHBoxLayout(); hb2.addWidget(btn("Apagar selecionado", "danger", self.hist_delete, "trash")); hb2.addWidget(btn("Apagar antigos…", "danger", self.hist_delete_old)); left.addLayout(hb2)
        body.addLayout(left); self.hist_view = QPlainTextEdit(); self.hist_view.setReadOnly(True); self.hist_view.setFont(QFont("Consolas", 10)); body.addWidget(self.hist_view, 1)
        tabs.addTab(p3, "Histórico"); self.tabs = tabs; return w

    def export_report(self):
        if not self.last_report: self.info("Ainda não há relatório para exportar."); return
        p, _ = QFileDialog.getSaveFileName(self, "Exportar relatório", f"relatorio_{dt.datetime.now():%Y%m%d_%H%M}.txt", "Texto (*.txt)")
        if p:
            try: open(p, "w", encoding="utf-8").write(self.last_report); self.lbl_status.setText("Relatório exportado: " + p)
            except OSError as e: self.info(f"Não consegui salvar: {e}", "err")

    def _refresh_history(self):
        try: self.reports = M.list_reports()
        except Exception: self.reports = []
        self.hist_list.clear()
        for r in self.reports: self.hist_list.addItem(f"{r['when']:%d/%m/%Y %H:%M} · {r['kind']}" + (f" · {r['freed']}" if r["freed"] else ""))
        self.lbl_cmp.setText(M.compare_text(self.reports))

    def _on_hist(self, i):
        if 0 <= i < len(self.reports):
            try: self.hist_view.setPlainText(M.read_text_tail(self.reports[i]["path"]))
            except Exception as e: self.hist_view.setPlainText(str(e))

    def hist_delete(self):
        i = self.hist_list.currentRow()
        if i < 0 or i >= len(self.reports): self.info("Selecione uma execução na lista."); return
        p = self.reports[i]["path"]; files = [p]
        m = re.search(r"^Log completo: (.+)$", self.hist_view.toPlainText(), re.M)
        if m and os.path.isfile(m.group(1).strip()): files.append(m.group(1).strip())
        files = [f for f in files if os.path.isfile(f) and M.safe_log_file(f)]
        if not files or not self.ask(f"Apagar este relatório (e o log dele)?\n\n{os.path.basename(p)}"): return
        n, size, erros = M.delete_log_files(files); self._refresh_history(); self.hist_view.clear()
        self.lbl_status.setText(f"{n} arquivo(s) apagado(s) ({M.fmt_size(size)})." + (f" Erros: {erros[0]}" if erros else ""))

    def hist_delete_old(self):
        days, ok = QInputDialog.getInt(self, M.APP_NAME, "Apagar logs e relatórios com mais de quantos dias?", 30, 1, 3650)
        if not ok: return
        files = M.old_log_files(days)
        if not files: self.info(f"Não há logs com mais de {days} dias."); return
        if self.ask(f"Apagar {len(files)} arquivo(s) com mais de {days} dias ({M.fmt_size(sum(s for _, s in files))})?\n\nSó arquivos de log/relatório do próprio Shiro Boost."):
            n, size, erros = M.delete_log_files([p for p, _ in files]); self._refresh_history(); self.lbl_status.setText(f"{n} arquivo(s) apagado(s) ({M.fmt_size(size)}).")

    def _on_row(self):
        i = self.res_table.currentRow()
        if i >= 0 and self.res_table.item(i, 1): self.detail.setPlainText(self.res_table.item(i, 1).data(Qt.UserRole) or "")

    def _append_log(self, level, line):
        col = {"ok": T["ok"], "warn": T["warn"], "err": T["bad"], "head": T["accent"]}.get(level, T["text"])
        self.log_view.append(f'<span style="color:{col}">{html.escape(line)}</span>')

    # ---------------------------------------------------------- CONFIGURAÇÕES
    def _pg_config(self):
        sa, lay = scroll_page(); lay.setContentsMargins(28, 22, 22, 16)
        lay.addWidget(header("Configurações", "Notificações, arquivos do programa e atalho"))
        def setting(title, desc, widget):
            c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 14, 16, 14); col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl(title, bold=True, size=14))
            col.addWidget(lbl(desc, "muted", wrap=True)); h.addLayout(col, 1); h.addWidget(widget); lay.addWidget(c)
        lay.addWidget(lbl("Notificações", "cat"))
        self.cf_notify = Toggle(bool(self.cfg.get("notify", True))); self.cf_notify.mudou.connect(self._set_notify)
        setting("Avisar ao terminar a manutenção agendada", "Mostra um aviso do Windows quando a execução sem janela termina.", self.cf_notify)
        lay.addWidget(lbl("Arquivos do programa", "cat"))
        setting("Pasta de logs e relatórios", M.LOG_DIR, btn("Abrir pasta", "ghost", self.open_logs))
        setting("Arquivo de configuração", M.CONFIG_PATH, QLabel(""))
        lay.addWidget(lbl("Configurações do app", "cat"))
        cfg_btns = QWidget(); cbh = QHBoxLayout(cfg_btns); cbh.setContentsMargins(0, 0, 0, 0); cbh.setSpacing(8)
        cbh.addWidget(btn("Exportar configurações", "ghost", self._export_config, "download"))
        cbh.addWidget(btn("Importar configurações", "ghost", self._import_config, "package"))
        setting("Exportar e importar",
                "Arquivo JSON com perfis, notificações e demais preferências do app. "
                "Na importação, as configurações atuais são substituídas e uma cópia de segurança é guardada antes.",
                cfg_btns)
        lay.addWidget(lbl("Atalho", "cat"))
        setting("Atalho na Área de Trabalho", "Cria um atalho com o ícone do Shiro Boost.", btn("Criar atalho", "ghost", self.create_shortcut))
        lay.addWidget(lbl("Sobre", "cat"))
        setting(f"{M.APP_NAME} v{M.APP_VERSION}", f"Modo: {M.run_mode_label()} · {'administrador' if M.IS_ADMIN else 'modo limitado'}\n{platform.platform()}", QLabel(""))
        lay.addWidget(lbl("Atualizações", "cat"))
        self.cf_update_txt = lbl("A verificação automática é discreta e não instala nada sem confirmação.", "muted", wrap=True)
        c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 14, 16, 14); h.setSpacing(8)
        col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl("Atualização do Shiro Boost", bold=True, size=14)); col.addWidget(self.cf_update_txt)
        h.addLayout(col, 1)
        self.btn_cf_check = btn("Verificar atualizações", "ghost", lambda: self.check_updates(manual=True), "refresh"); h.addWidget(self.btn_cf_check)
        self.btn_cf_download = btn("Baixar e instalar", "primary", self.download_update, "download"); self.btn_cf_download.hide(); h.addWidget(self.btn_cf_download)
        lay.addWidget(c)
        lay.addStretch(); return sa

    # ---------------------------------------------------------- BUGS E SUGESTÕES
    def _pg_feedback(self):
        sa, lay = scroll_page(); lay.setContentsMargins(28, 22, 22, 16)
        lay.addWidget(header("Bugs e sugestões",
                             "Relato de problema ou ideia de melhoria. Nada é enviado pelo app: "
                             "o botão abre a página oficial no navegador, já preenchida, para revisão e envio manual."))
        c = cartao(); v = QVBoxLayout(c); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(8)
        v.addWidget(lbl("Tipo", bold=True, size=14))
        self.fb_kind = QComboBox(); self.fb_kind.addItem("Reportar um bug", "bug"); self.fb_kind.addItem("Enviar uma sugestão", "sugestao")
        v.addWidget(self.fb_kind)
        v.addWidget(lbl("Título", bold=True, size=14))
        self.fb_title = QLineEdit(); self.fb_title.setMaxLength(120)
        self.fb_title.setPlaceholderText("Resumo curto, ex.: botão de limpeza não responde")
        v.addWidget(self.fb_title)
        v.addWidget(lbl("Descrição", bold=True, size=14))
        self.fb_desc = QPlainTextEdit(); self.fb_desc.setMinimumHeight(150)
        self.fb_desc.setPlaceholderText("O que aconteceu, em qual página e como repetir. Para sugestão: o que seria útil e por quê.")
        v.addWidget(self.fb_desc)
        row = QHBoxLayout(); row.setSpacing(8)
        self.fb_sys = Toggle(True); row.addWidget(self.fb_sys)
        row.addWidget(lbl(f"Incluir versão do app e do Windows (v{M.APP_VERSION})", "muted", wrap=True), 1)
        v.addLayout(row)
        self.fb_status = lbl("", "muted", wrap=True); v.addWidget(self.fb_status)
        brow = QHBoxLayout(); brow.setSpacing(8)
        brow.addWidget(btn("Abrir página de envio", "primary", self._send_feedback, "message"))
        brow.addWidget(btn("Copiar texto do relato", "ghost", self._copy_feedback, "file-text"))
        brow.addStretch(); v.addLayout(brow)
        lay.addWidget(c)
        lay.addWidget(lbl("É necessária uma conta gratuita do GitHub para concluir o envio na página. "
                          "Sem conta, o texto pode ser copiado e enviado por outro canal.", "muted", wrap=True))
        lay.addStretch(); return sa

    def _feedback_data(self):
        return (self.fb_kind.currentData(), self.fb_title.text(),
                self.fb_desc.toPlainText(), self.fb_sys.isOn())

    def _send_feedback(self):
        ok, erro = M.open_feedback(*self._feedback_data())
        self.fb_status.setText("Página aberta no navegador. Confira o texto e clique em enviar por lá." if ok else erro)

    def _copy_feedback(self):
        kind, title, desc, sysinfo = self._feedback_data()
        url, erro = M.feedback_url(kind, title, desc, sysinfo)
        if erro:
            self.fb_status.setText(erro); return
        texto = f"{title.strip()}\n\n{desc.strip()}"
        if sysinfo:
            texto += f"\n\nShiro Boost v{M.APP_VERSION} · {platform.platform()}"
        QGuiApplication.clipboard().setText(texto)
        self.fb_status.setText("Texto copiado. Cole onde preferir enviar.")

    def _set_notify(self, on): self.cfg["notify"] = bool(on); M.save_config(self.cfg)

    def _export_config(self):
        p, _ = QFileDialog.getSaveFileName(self, "Exportar configurações", "shiro-boost-config.json", "JSON (*.json)")
        if not p:
            return
        try:
            ok, msg = M.export_config(p, self.cfg)
        except Exception as e:
            ok, msg = False, str(e)
        self.info(msg or ("Configurações exportadas." if ok else "Não foi possível exportar as configurações."),
                  "info" if ok else "err")

    def _import_config(self):
        p, _ = QFileDialog.getOpenFileName(self, "Importar configurações", "", "JSON (*.json)")
        if not p:
            return
        if not self.ask("Importar as configurações deste arquivo?\n\n"
                        f"{p}\n\n"
                        "As configurações atuais (perfis, notificações e demais preferências) são substituídas. "
                        "Uma cópia de segurança das configurações atuais é guardada antes da troca."):
            return
        try:
            ok, msg, novo = M.import_config(p)
        except Exception as e:
            ok, msg, novo = False, str(e), None
        if ok and isinstance(novo, dict):
            self.cfg = novo
            if hasattr(self, "cf_notify"):
                self.cf_notify.set_on(bool(self.cfg.get("notify", True)))
            if hasattr(self, "ag_notify"):
                self.ag_notify.set_on(bool(self.cfg.get("notify", True)))
            self._refresh_profiles(); self._refresh_results()
            self.info(msg or "Configurações importadas.", "info")
        else:
            self.info(msg or "Não foi possível importar as configurações. Nada foi alterado.", "err")

    # ---------------------------------------------------------- O QUE MUDOU
    def _check_whats_new(self):
        try:
            pending, versao, itens = M.whats_new_pending(self.cfg)
        except Exception:
            return
        if not pending:
            # Marca como visto mesmo sem mostrar (instalação nova ou mesma versão):
            # a próxima abertura não precisa reavaliar, e nada fica pendente por engano.
            try:
                M.mark_whats_new_seen(self.cfg)
            except Exception:
                pass
            return
        dlg = QDialog(self); dlg.setWindowTitle(M.APP_NAME); dlg.setModal(True); dlg.setMinimumWidth(470)
        v = QVBoxLayout(dlg); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        v.addWidget(lbl(f"O que mudou na versão {versao or M.APP_VERSION}", "title", wrap=True))
        itens = [str(i) for i in (itens or []) if str(i).strip()]
        if itens:
            for item in itens:
                row = QWidget(); rh = QHBoxLayout(row); rh.setContentsMargins(0, 0, 0, 0); rh.setSpacing(8)
                rh.addWidget(icon_label("shield-check", T["accent"], 16), 0, Qt.AlignTop)
                rh.addWidget(lbl(item, wrap=True), 1); v.addWidget(row)
        else:
            v.addWidget(lbl("Atualização instalada.", "muted", wrap=True))
        brow = QHBoxLayout(); brow.addStretch()
        brow.addWidget(btn("Entendi", "primary", dlg.accept)); v.addLayout(brow)
        dlg.exec()
        try:
            M.mark_whats_new_seen(self.cfg)
        except Exception:
            pass

    # ---------------------------------------------------------- ATUALIZAÇÃO DO APP
    def check_updates(self, manual=False):
        if manual:
            self.btn_cf_check.setEnabled(False); self.cf_update_txt.setText("Verificando atualizações…")
        def done(res):
            if manual: self.btn_cf_check.setEnabled(True)
            if isinstance(res, Exception):
                res = {"status": "error", "message": "Não foi possível consultar atualizações agora."}
            if res.get("status") == "update":
                self.update_info = res
                txt = f"Versão {res['version']} disponível (instalada: {M.APP_VERSION})."
                self.cf_update_txt.setText(txt + " O download confere a integridade do arquivo antes de abrir o instalador.")
                self.btn_cf_download.show()
                self.rb_update_txt.setText(txt); self.btn_update_now.setEnabled(True); self.rb_update.show()
            elif manual:
                self.update_info = None; self.btn_cf_download.hide()
                if res.get("status") == "current":
                    self.cf_update_txt.setText(f"Versão {M.APP_VERSION} instalada: é a mais recente publicada.")
                else:
                    self.cf_update_txt.setText(res.get("message") or "Não foi possível consultar atualizações agora.")
        bg(M.check_update, done)

    def download_update(self):
        info = self.update_info
        if not info or info.get("status") != "update":
            self.check_updates(manual=True); return
        self.btn_update_now.setEnabled(False); self.btn_cf_download.setEnabled(False)
        self.cf_update_txt.setText(f"Baixando a versão {info['version']}…")
        def progress(done_bytes, total):
            pct = f" ({int(done_bytes * 100 / total)}%)" if total else ""
            Q.put(("call", lambda: self.cf_update_txt.setText(f"Baixando a versão {info['version']}…{pct}")))
        def done(res):
            self.btn_update_now.setEnabled(True); self.btn_cf_download.setEnabled(True)
            if isinstance(res, Exception):
                self.cf_update_txt.setText(str(res)); self.lbl_status.setText(str(res)); return
            if M.open_update_installer(res):
                self.rb_update.hide()
                self.cf_update_txt.setText("Instalador aberto. A instalação só continua com a confirmação na janela do instalador.")
                self.lbl_status.setText("Instalador da atualização aberto.")
            else:
                self.cf_update_txt.setText(f"Download concluído e conferido em {res}. Não foi possível abrir o instalador automaticamente.")
        bg(lambda: M.download_update(info, progress), done)

    # ---------------------------------------------------------- INICIALIZAÇÃO
    def _sub_header(self, title, sub):
        h = QHBoxLayout(); h.addWidget(btn("Voltar", "ghost", lambda: self.show_page("tools"), "arrow-left"))
        h.addWidget(header(title, sub), 1); return h

    def _pg_inic(self):
        w, v = page_box()
        v.addWidget(header("Inicialização", "O que liga junto com o Windows. Desativar não apaga nada; remover apaga só a entrada de inicialização, com restauração disponível na aba Programas.", btn("Atualizar", "ghost", self.reload_startup, "refresh")))
        tabs = QTabWidget(); self.su_tabs = tabs; v.addWidget(tabs, 1)
        p1 = QWidget(); l1 = QVBoxLayout(p1); l1.setContentsMargins(0, 10, 0, 0); l1.setSpacing(8)
        self.su_search = self._search_box("Buscar programa de inicialização…", self._su_filter); l1.addWidget(self.su_search)
        self.su_count = lbl("", "muted"); l1.addWidget(self.su_count)
        sa1, self.su_lay = scroll_page(); l1.addWidget(sa1, 1); tabs.addTab(p1, "Programas")
        p2 = QWidget(); l2 = QVBoxLayout(p2); l2.setContentsMargins(0, 10, 0, 0); l2.setSpacing(8)
        self.st_count = lbl("Alterar tarefas agendadas exige o app como administrador.", "muted"); l2.addWidget(self.st_count)
        sa2, self.st_lay = scroll_page(); l2.addWidget(sa2, 1); tabs.addTab(p2, "Tarefas agendadas")
        p3 = QWidget(); l3 = QVBoxLayout(p3); l3.setContentsMargins(0, 10, 0, 0)
        self.sv_table = make_table(["Estado", "Serviço", "Modo", "Alterado aqui"], stretch=(1,)); l3.addWidget(self.sv_table, 1)
        r3 = QHBoxLayout(); r3.addWidget(btn("Mudar para Manual", "ghost", lambda: self.sv_change(True))); r3.addWidget(btn("Restaurar modo original", "ghost", lambda: self.sv_change(False))); r3.addStretch(); l3.addLayout(r3)
        tabs.addTab(p3, "Serviços de terceiros")
        # cada aba só carrega quando é aberta: tarefas e serviços usam consultas lentas
        tabs.currentChanged.connect(lambda i: self._load_startup_tab(i))
        return w

    def _load_startup_tab(self, i, force=False):
        if i in self.su_loaded and not force: return
        self.su_loaded.add(i)
        if i == 0: bg(M.list_startup, self._on_su)
        elif i == 1: bg(M.list_startup_tasks, self._on_st)
        elif i == 2: bg(lambda: M.list_startup_services(list((self.cfg.get("services_changed") or {}).keys())), self._on_sv)

    def reload_startup(self):
        atual = self.su_tabs.currentIndex() if hasattr(self, "su_tabs") else 0
        self.su_loaded = {atual}
        self._load_startup_tab(atual, force=True)

    @staticmethod
    def _clear_layout(lay):
        while lay.count():
            it = lay.takeAt(0); wd = it.widget()
            if wd is not None: wd.setParent(None); wd.deleteLater()

    def _toggle_row(self, title, sub, detail, on, on_flip, on_remove=None):
        c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
        col = QVBoxLayout(); col.setSpacing(2); col.addWidget(lbl(title, bold=True, size=14, wrap=True))
        if sub: col.addWidget(lbl(sub, "muted", size=12))
        if detail:
            d = lbl(detail if len(detail) <= 110 else detail[:107] + "…", "muted", size=12); d.setToolTip(detail); col.addWidget(d)
        h.addLayout(col, 1)
        st = lbl("", size=12); st.setFixedWidth(84); st.setAlignment(Qt.AlignRight | Qt.AlignVCenter); h.addWidget(st)
        tg = Toggle(bool(on), 44, 24); h.addWidget(tg, 0, Qt.AlignVCenter)
        if on_remove is not None:
            trash = SoftButton("", "ghost"); trash.setFixedSize(44, 40); trash.setCursor(Qt.PointingHandCursor)
            trash.setToolTip("Remover da inicialização")
            tl = QHBoxLayout(trash); tl.setContentsMargins(0, 0, 0, 0); tl.setAlignment(Qt.AlignCenter)
            tl.addWidget(square_icon("trash", T["tile"], 36, 18))
            trash.clicked.connect(lambda _=False: on_remove(trash))
            h.addWidget(trash, 0, Qt.AlignVCenter)
        def paint(val): st.setText("Ativo" if val else "Desativado"); st.setStyleSheet(f"color:{T['ok'] if val else T['muted']};font-size:12px;font-weight:700")
        paint(bool(on)); tg.mudou.connect(lambda val: on_flip(val, tg, paint)); return c

    def _on_su(self, res):
        self.su_rows = [] if isinstance(res, Exception) else res
        self._clear_layout(self.su_lay); self.su_cards = []; self.su_removed_cards = []
        for r in self.su_rows:
            c = self._toggle_row(r["name"], r["origin"], r["cmd"], r["enabled"],
                                 lambda val, tg, paint, rr=r: self._su_flip(rr, val, tg, paint),
                                 on_remove=lambda trash, rr=r: self._su_remove(rr, trash))
            self.su_lay.addWidget(c); self.su_cards.append((r, c))
        if not self.su_rows: self.su_lay.addWidget(lbl("Nenhum programa de inicialização encontrado.", "muted"))
        removidos = M.list_removed_startup(self.cfg)
        if removidos:
            self.su_lay.addWidget(lbl("Removidos", "cat"))
            self.su_lay.addWidget(lbl("Entradas removidas da inicialização. O programa continua instalado; Restaurar devolve a entrada ao estado anterior.", "muted", wrap=True))
            for rec in removidos:
                c = cartao(); h = QHBoxLayout(c); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
                col = QVBoxLayout(); col.setSpacing(2)
                col.addWidget(lbl(rec.get("name", ""), bold=True, size=14, wrap=True))
                col.addWidget(lbl(f"{rec.get('origin', '')} · removido em {rec.get('removed_at', '')}", "muted", size=12))
                if rec.get("cmd"):
                    d = lbl(rec["cmd"] if len(rec["cmd"]) <= 110 else rec["cmd"][:107] + "…", "muted", size=12)
                    d.setToolTip(rec["cmd"]); col.addWidget(d)
                h.addLayout(col, 1)
                rb = btn("Restaurar", "ghost", lambda rr=rec: self._su_restore(rr), "refresh")
                h.addWidget(rb, 0, Qt.AlignVCenter)
                self.su_lay.addWidget(c); self.su_removed_cards.append((rec, c))
        self.su_lay.addStretch(); self._su_filter(); self._su_count()

    def _su_count(self):
        n_on = sum(1 for r in self.su_rows if r["enabled"])
        n_rem = len(M.list_removed_startup(self.cfg))
        base = f"{n_on} ativo(s) · {len(self.su_rows) - n_on} desativado(s)" if self.su_rows else ""
        self.su_count.setText(base + (f" · {n_rem} removido(s) restaurável(is)" if n_rem else ""))

    def _su_filter(self):
        q = norm(self.su_search.text().strip())
        for r, c in self.su_cards: c.setVisible(not q or q in norm(f"{r['name']} {r['origin']} {r['cmd']}"))
        for rec, c in self.su_removed_cards:
            c.setVisible(not q or q in norm(f"{rec.get('name', '')} {rec.get('origin', '')} {rec.get('cmd', '')}"))

    def _su_flip(self, r, on, tg, paint):
        tg.setEnabled(False)
        def done(res):
            tg.setEnabled(True)
            ok = (not isinstance(res, Exception)) and bool(res[0])
            if ok: r["enabled"] = on; self._su_count()
            else:
                tg.set_on(not on); paint(not on)
                self.info(f"Não foi possível alterar: {res if isinstance(res, Exception) else res[1]}", "err")
        bg(lambda: M.set_startup_enabled(r, on), done)

    def _su_remove(self, r, trash):
        if r.get("needs_admin") and not M.IS_ADMIN:
            self.info("Item de todos os usuários: abrir o app como administrador para remover.", "warn"); return
        if not self.ask(f'Remover "{r["name"]}" da inicialização?\n\n'
                        "Só a entrada de inicialização é apagada: o programa continua instalado e pode ser aberto normalmente. "
                        "A entrada removida fica guardada e pode ser restaurada na seção Removidos desta aba."):
            return
        trash.setEnabled(False)
        def done(res):
            self.cfg = M.load_config()
            if isinstance(res, Exception) or not res[0]:
                trash.setEnabled(True)
                self.info(res[1] if not isinstance(res, Exception) else f"Não foi possível remover: {res}", "err")
                return
            self.lbl_status.setText(res[1]); self._load_startup_tab(0, force=True)
        bg(lambda: M.remove_startup(r, self.cfg), done)

    def _su_restore(self, rec):
        def done(res):
            self.cfg = M.load_config()
            if isinstance(res, Exception) or not res[0]:
                self.info(res[1] if not isinstance(res, Exception) else f"Não foi possível restaurar: {res}", "err")
                return
            self.lbl_status.setText(res[1]); self._load_startup_tab(0, force=True)
        bg(lambda: M.restore_startup(rec.get("id"), self.cfg), done)

    def _on_st(self, res):
        self.st_rows = [] if isinstance(res, Exception) else res
        self._clear_layout(self.st_lay); self.st_cards = []
        for r in self.st_rows:
            c = self._toggle_row(r["name"], r["when"], r["cmd"], r["enabled"], lambda val, tg, paint, rr=r: self._st_flip(rr, val, tg, paint))
            self.st_lay.addWidget(c); self.st_cards.append((r, c))
        if not self.st_rows: self.st_lay.addWidget(lbl("Nenhuma tarefa de inicialização encontrada.", "muted"))
        self.st_lay.addStretch()

    def _st_flip(self, r, on, tg, paint):
        if not M.IS_ADMIN:
            tg.set_on(not on); paint(not on); self.info("Abra o app como administrador para alterar tarefas agendadas.", "warn"); return
        tg.setEnabled(False)
        def done(res):
            if isinstance(res, Exception): self.info(f"Não foi possível alterar: {res}", "err")
            bg(M.list_startup_tasks, self._on_st)
        bg(lambda: M.set_task_enabled(r["path"], r["name"], on), done)

    def _on_sv(self, res):
        self.sv_rows = [] if isinstance(res, Exception) else res
        fill_table(self.sv_table, [(r["state"], r["display"], ("Atrasado" if r["delayed"] else r["mode"]), "sim" if r["changed"] else "") for r in self.sv_rows])

    def _sel(self, table, rows):
        i = table.currentRow()
        if i < 0 or i >= len(rows): self.info("Clique em um item da lista primeiro."); return None
        return rows[i]

    def sv_change(self, to_manual):
        r = self._sel(self.sv_table, self.sv_rows)
        if not r: return
        if not M.IS_ADMIN: self.info("Abra o app como administrador para alterar serviços.", "warn"); return
        saved = self.cfg.setdefault("services_changed", {})
        if to_manual:
            if r["changed"] or not r["auto"]: self.info("Esse serviço já não está em início automático."); return
            if not self.ask(f'Mudar "{r["display"]}" para início Manual?\n\nO serviço deixa de iniciar sozinho; se algum programa precisar, o Windows o inicia. Dá para restaurar aqui.'): return
            orig = "Delayed" if r["delayed"] else "Auto"; work = lambda: M.set_service_mode(r["name"], "Manual"); after = lambda: saved.__setitem__(r["name"], orig)
        else:
            if not r["changed"]: self.info("Só dá para restaurar os serviços que foram mudados por aqui."); return
            orig = saved.get(r["name"], "Auto"); work = lambda: M.set_service_mode(r["name"], orig); after = lambda: saved.pop(r["name"], None)
        def done(res):
            if isinstance(res, Exception): self.info(f"Não foi possível alterar: {res}", "err")
            else: after(); M.save_config(self.cfg)
            bg(lambda: M.list_startup_services(list((self.cfg.get("services_changed") or {}).keys())), self._on_sv)
        bg(work, done)

    # ---------------------------------------------------------- AGENDAMENTOS
    def _pg_agenda(self):
        w, v = page_box(12); v.addLayout(self._sub_header("Manutenção automática", "Roda um perfil sozinho, sem janela, pelo Agendador de Tarefas. Só entram itens seguros (Tranquilo/Intermediário)."))
        c = cartao(); g = QGridLayout(c); g.setContentsMargins(16, 12, 16, 12); g.setHorizontalSpacing(12)
        g.addWidget(lbl("Perfil", "muted"), 0, 0); self.ag_prof = QComboBox(); g.addWidget(self.ag_prof, 1, 0)
        g.addWidget(lbl("Dia", "muted"), 0, 1); self.ag_day = QComboBox(); self.ag_day.addItems([d for d, _ in M.DAYS_PT]); g.addWidget(self.ag_day, 1, 1)
        g.addWidget(lbl("Hora (HH:MM)", "muted"), 0, 2); self.ag_time = QLineEdit("20:00"); self.ag_time.setMaximumWidth(90); g.addWidget(self.ag_time, 1, 2)
        g.addWidget(lbl("Avisar ao terminar", "muted"), 0, 3); self.ag_notify = Toggle(bool(self.cfg.get("notify", True))); g.addWidget(self.ag_notify, 1, 3)
        g.addWidget(btn("Agendar", "primary", self.ag_create, "calendar"), 1, 4); g.setColumnStretch(5, 1); v.addWidget(c)
        self.ag_table = make_table(["Perfil", "Quando", "Próxima", "Última", "Resultado"], stretch=(1,)); v.addWidget(self.ag_table, 1)
        r = QHBoxLayout(); r.addWidget(btn("Rodar agora", "ghost", self.ag_run, "play")); r.addWidget(btn("Remover selecionado", "danger", self.ag_remove, "trash")); r.addWidget(btn("Atualizar", "ghost", self.reload_sched, "refresh")); r.addStretch(); v.addLayout(r); return w

    def reload_sched(self):
        cur = self.ag_prof.currentText(); self.ag_prof.clear(); self.ag_prof.addItems(list(M.get_profiles(self.cfg).keys()))
        if cur: self.ag_prof.setCurrentText(cur)
        bg(M.list_schedules, self._on_sched)

    def _on_sched(self, res):
        self.sc_rows = [] if isinstance(res, Exception) else res
        fill_table(self.ag_table, [(r["profile"], r["when"] + ("" if r["notify"] else " (sem aviso)"), r["next"], r["last"], r["result"]) for r in self.sc_rows])

    def ag_create(self):
        prof = self.ag_prof.currentText(); at = self.ag_time.text().strip()
        if not prof: self.info("Salve um perfil primeiro (barra inferior das páginas de seleção)."); return
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at): self.info("Hora inválida. Use o formato HH:MM, por exemplo 20:00.", "warn"); return
        label = self.ag_day.currentText(); day = dict(M.DAYS_PT)[label]; self.cfg["notify"] = self.ag_notify.isOn(); M.save_config(self.cfg)
        self.run_adhoc("Agendar manutenção", M.make_schedule_run("create", M.sched_task_name(prof, day, at), prof, day, label, at, self.ag_notify.isOn()), "agendador", self.reload_sched)

    def ag_run(self):
        r = self._sel(self.ag_table, self.sc_rows)
        if r: self.run_adhoc("Rodar agendamento agora", M.make_schedule_run("runnow", r["name"]), "agendador", self.reload_sched)

    def ag_remove(self):
        r = self._sel(self.ag_table, self.sc_rows)
        if r and self.ask(f'Remover o agendamento do perfil "{r["profile"]}" ({r["when"]})?'):
            self.run_adhoc("Remover agendamento", M.make_schedule_run("remove", r["name"]), "agendador", self.reload_sched)

    # ---------------------------------------------------------- execução
    def ask(self, text):
        return QMessageBox.question(self, M.APP_NAME, text, QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes

    def info(self, text, kind="info"):
        {"info": QMessageBox.information, "warn": QMessageBox.warning, "err": QMessageBox.critical}[kind](self, M.APP_NAME, text)

    def selected(self):
        if self.reco_armed and self.page == "otim": return self._reco_batch_tasks()
        return self._selected_normal()

    def _selected_normal(self):
        out = []
        for t in M.ALL_TASKS:
            want = bool(self.want.get(t.key, False))
            if t.key == "dns_set":
                if want: out.append(t)
                continue
            if t.tab == "ajustes":
                st = self.states.get(t.key, "unknown")
                if want and st != "on": out.append(t)
                elif not want and st == "on": out.append(M.revert_variant(t))
            elif want: out.append(t)
        return M.run_order(out)

    def start(self, dry, only=None):
        if dry and self.page != "limpeza": return
        if self.worker and self.worker.is_alive(): return
        tasks = self.selected()
        if only: tasks = [t for t in tasks if t.cat == only]
        batch = (not dry) and not only and self.reco_armed and self.page == "otim"
        if batch and not any(t.tab == "ajustes" for t in tasks):
            self.info("O lote não tem nenhum ajuste pendente marcado. Marcar ao menos um ajuste ou usar Limpar lote."); return
        if dry:
            tasks = [t for t in tasks if t.analyzable]
            if not tasks: self.info("Marque ao menos uma tarefa de Limpeza para analisar."); return
        else:
            if not tasks: self.info("Marque ao menos uma tarefa."); return
            iso = self.iso_edit.text().strip().strip('"')
            if any(t.key == "dism_iso" for t in tasks) and not os.path.isfile(iso):
                self.info("Para o reparo via ISO, escolha o arquivo .iso (ou install.wim/.esd) no campo da tarefa, com o botão Procurar…", "warn"); return
            app_tasks = [t for t in tasks if t.tab == "apps"]; action = self._apps_action
            if app_tasks:
                if any(t.key == "app_custom" for t in app_tasks) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]{1,100}", self.custom_id.text().strip()):
                    self.info("Digite um ID válido do winget no campo 'Outro' (exemplo: Brave.Brave).", "warn"); return
                if action == "uninstall":
                    shown = [t.name for t in app_tasks][:12]; more = f"\n  … e mais {len(app_tasks) - 12}" if len(app_tasks) > 12 else ""
                    if not self.ask(f"DESINSTALAR {len(app_tasks)} programa(s) via winget?\n\n  • " + "\n  • ".join(shown) + more): return
            slow = [t.name for t in tasks if t.slow]; red = [t.name for t in tasks if t.risk == "red"]
            msg = f"Executar {len(tasks)} item(ns)?"
            n_aj = sum(1 for t in tasks if t.tab == "ajustes" and not t.revert); n_rv = sum(1 for t in tasks if t.revert)
            if batch:
                msg = f"Executar o lote 'Otimizações recomendadas' ({len(tasks)} itens)?"
                msg += ("\n\nEste lote inclui:\n  1. Ponto de restauração, criado ANTES de qualquer ajuste. Se o Windows não confirmar a criação, o lote é interrompido e nenhum ajuste é aplicado.\n"
                        f"  2. {n_aj} otimização(ões) recomendada(s) ainda não aplicadas (alteram configurações do sistema).")
                unk = [t.name for t in tasks if t.tab == "ajustes" and self.states.get(t.key, "unknown") == "unknown"]
                if unk: msg += "\n\nEstado não verificado (será aplicado mesmo assim):\n  • " + "\n  • ".join(unk)
                outside = [t for t in self._selected_normal() if t.key not in {x.key for x in tasks}]
                if outside: msg += f"\n\n{len(outside)} outro(s) item(ns) marcado(s) NÃO entram neste lote (continuam marcados, nada será executado deles agora)."
                msg += "\n\nO ponto de restauração não é um backup completo e não cobre todos os efeitos dos ajustes."
            else:
                if n_aj: msg += f"\n\n{n_aj} ajuste(s) do Windows serão aplicados (alteram configurações do sistema)."
                if n_rv: msg += f"\n\n{n_rv} ajuste(s) serão REVERTIDOS (voltam ao valor anterior)."
            if app_tasks:
                verbo = {"install": "instalados", "upgrade": "atualizados", "uninstall": "DESINSTALADOS"}[action]
                msg += f"\n\n{len(app_tasks)} programa(s) serão {verbo} via winget."
            if red: msg += "\n\nItens CRÍTICOS selecionados (leia a descrição de cada um):\n  • " + "\n  • ".join(red)
            if slow: msg += "\n\nAlgumas podem demorar bastante:\n  • " + "\n  • ".join(slow) + "\n\nSe uma tarefa demorar demais, usar 'Pular tarefa atual'."
            if any(t.risk != "green" for t in tasks) and not batch and not any(t.key == "restore" for t in tasks):
                msg += "\n\nDica: há opções com risco. É recomendável criar um ponto de restauração antes (botão \"Ponto de restauração\", no topo)."
            if not self.ask(msg): return
        self.rb_note.hide()
        if batch:
            in_batch = {t.key for t in tasks}; keep = {}
            for tw in M.TWEAKS:
                if tw.key in in_batch or tw.key in M.MEUS_PEDIDOS_KEYS: continue
                w = bool(self.want.get(tw.key)); on = self.states.get(tw.key) == "on"
                if w != on: keep[tw.key] = w
            self._reco_keep = keep or None; self._reco_run = {"restore_before": self._reco_restore_before}; self.reco_armed = False
        self.cancel.clear(); self.results.clear(); self.last_dry = dry
        self.res_table.setRowCount(0); self.rows = {}; self.detail.clear(); self.log_view.clear(); self.last_report = ""; self.btn_export.setEnabled(False)
        for t in tasks:
            r = self.res_table.rowCount(); self.res_table.insertRow(r); self.rows[t.key] = r
            self.res_table.setItem(r, 0, QTableWidgetItem("Aguardando"))
            it = QTableWidgetItem(t.name); it.setData(Qt.UserRole, ""); self.res_table.setItem(r, 1, it)
            self.res_table.setItem(r, 2, QTableWidgetItem("")); self.res_table.setItem(r, 3, QTableWidgetItem(""))
        self.progress.setMaximum(len(tasks)); self.progress.setValue(0); self.run_started = time.time()
        self.set_busy(True); self.show_page("logs"); self.tabs.setCurrentIndex(0); self._update_summary(len(tasks), dry)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S"); M.ensure_log_dir()
        while os.path.exists(os.path.join(M.LOG_DIR, f"relatorio_{stamp}.txt")): stamp += "b"
        log_path = os.path.join(M.LOG_DIR, f"{'analise' if dry else 'manutencao'}_{stamp}.log")
        self.ctx = M.Ctx(Q, dry, self.cancel, log_path)
        self.ctx.opts = {"iso": self.iso_edit.text().strip().strip('"'), "choices": {}, "apps_action": self._apps_action, "custom_id": self.custom_id.text().strip()}
        for t in tasks:
            if t.choices:
                vals = list(t.choices)
                if t.revert: idx = M.revert_index(t)
                else:
                    cb = self.combos.get(t.key); cur = cb.currentText() if cb else ""; idx = vals.index(cur) if cur in vals else 0
                self.ctx.opts["choices"][t.key] = (idx, vals[idx])
        self.cfg["iso"] = self.ctx.opts["iso"]; self.cfg["choices"] = {k: cb.currentText() for k, cb in self.combos.items()}; M.save_config(self.cfg)
        self.worker = threading.Thread(target=self._worker, args=(tasks, dry, stamp, "restore" if batch else None), daemon=True); self.worker.start()

    def _worker(self, tasks, dry, stamp, gate=None):
        ctx = self.ctx; free0, _ = M.disk_info(); t_start = time.time(); results = []; gate_failed = False
        ctx.log("head", f"=== {'ANÁLISE' if dry else 'MANUTENÇÃO'} iniciada · v{M.APP_VERSION} · {platform.platform()} · {'administrador' if M.IS_ADMIN else 'sem administrador'} ===")
        try:
            for i, t in enumerate(tasks):
                if self.cancel.is_set(): res = M.Result(M.SKIP, "Cancelado pelo usuário")
                elif gate_failed: res = M.Result(M.SKIP, "Não executado: o ponto de restauração não foi confirmado, então nenhum ajuste foi aplicado")
                elif t.admin and not M.IS_ADMIN: res = M.Result(M.SKIP, "Requer administrador (abra o app como administrador)")
                else:
                    ctx.skip.clear(); ctx.skip_hooks.clear(); ctx.current_name = t.name
                    ctx.choice, ctx.choice_text = ctx.opts.get("choices", {}).get(t.key, (0, ""))
                    Q.put(("start", t.key)); ctx.log("head", f"--- {t.name} ---"); t0 = time.time()
                    try: res = t.run(ctx)
                    except Exception as e:
                        ctx.log("err", traceback.format_exc()); res = M.Result(M.FAIL, f"Erro inesperado: {e}")
                    res.seconds = time.time() - t0
                    if ctx.skip.is_set():
                        who = "Cancelada" if self.cancel.is_set() else "Pulada"
                        extra = f" (parcial: {res.detail})" if res.status == M.OK and res.detail else ""
                        res = M.Result(M.SKIP, f"{who} pelo usuário{extra}", freed=res.freed if res.status == M.OK else 0, seconds=res.seconds)
                    if res.status == M.OK and t.after and not dry: res.detail += " · " + t.after
                if gate and t.key == gate and res.status != M.OK:
                    gate_failed = True; ctx.log("err", "Lote interrompido: o ponto de restauração não foi confirmado. Nenhum ajuste será aplicado.")
                lvl = {M.OK: "ok", M.WARN: "warn", M.FAIL: "err", M.SKIP: "info"}[res.status]
                ctx.log(lvl, f"{M.STATUS_LABEL[res.status]}  {t.name}: {res.detail}")
                for l in (res.full or "").splitlines(): ctx.log("info", "    " + l)
                results.append((t, res)); Q.put(("done", t.key, res, i + 1))
        finally:
            free1, _ = M.disk_info(); reboot = M.pending_reboot() if not dry else False
            report = M.build_report(results, dry, free0, free1, reboot, time.time() - t_start, ctx.log_path)
            rpath = os.path.join(M.LOG_DIR, f"relatorio_{stamp}.txt")
            try:
                with open(rpath, "w", encoding="utf-8") as f: f.write(report)
            except Exception: rpath = ""
            ctx.log("head", "=== Finalizado ==="); ctx.close(); Q.put(("finished", report, rpath, reboot, dry))

    def run_adhoc(self, title, func, slug="ferramenta", on_done=None):
        if self.worker and self.worker.is_alive(): self.info("Aguarde a tarefa em andamento terminar (ou cancele) e tente de novo."); return False
        M.ensure_log_dir(); stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        ctx = M.Ctx(Q, False, self.cancel, os.path.join(M.LOG_DIR, f"{slug}_{stamp}.log")); self.cancel.clear(); self.ctx = ctx
        self.run_started = time.time(); self.log_view.clear(); self.adhoc_cb = on_done; self.set_busy(True); self.lbl_status.setText(f"{title} …")
        def work():
            ctx.log("head", f"--- {title} ---")
            try: res = func(ctx)
            except Exception as e:
                ctx.log("err", traceback.format_exc()); res = M.Result(M.FAIL, f"Erro inesperado: {e}")
            if ctx.skip.is_set(): res = M.Result(M.SKIP, "Interrompido pelo usuário")
            lvl = {M.OK: "ok", M.WARN: "warn", M.FAIL: "err", M.SKIP: "info"}[res.status]
            ctx.log(lvl, f"{M.STATUS_LABEL[res.status]}  {title}: {res.detail}")
            for l in (res.full or "").splitlines(): ctx.log("info", "    " + l)
            ctx.close(); Q.put(("adhoc_done", title, res))
        self.worker = threading.Thread(target=work, daemon=True); self.worker.start(); return True

    def _poll(self):
        try:
            while True:
                ev = Q.get_nowait(); k = ev[0]
                if k == "log": self._append_log(ev[1], ev[2])
                elif k == "status": self.lbl_status.setText(ev[1])
                elif k == "start":
                    r = self.rows.get(ev[1])
                    if r is not None: self.res_table.item(r, 0).setText("Executando"); self.res_table.scrollToItem(self.res_table.item(r, 0))
                    self.lbl_status.setText(f"Executando: {M.TASK_BY_KEY[ev[1]].name} …")
                elif k == "done":
                    _, key, res, count = ev; self.results[key] = res; r = self.rows.get(key)
                    if r is not None:
                        col = QColor({M.OK: T["ok"], M.WARN: T["warn"], M.FAIL: T["bad"], M.SKIP: T["muted"]}[res.status])
                        self.res_table.item(r, 0).setText(STX[res.status]); self.res_table.item(r, 0).setForeground(col)
                        self.res_table.item(r, 2).setText(res.detail); self.res_table.item(r, 3).setText(M.fmt_time(res.seconds) if res.seconds else "")
                        self.res_table.item(r, 1).setData(Qt.UserRole, f"{M.TASK_BY_KEY[key].name}\n{res.detail}\n\n{res.full}".strip())
                    self.progress.setValue(count); self._update_summary(self.res_table.rowCount(), self.ctx.dry if self.ctx else False)
                elif k == "finished": self._on_finished(*ev[1:])
                elif k == "adhoc_done": self._on_adhoc_done(ev[1], ev[2])
                elif k == "call":
                    try: ev[1]()
                    except Exception: traceback.print_exc()
        except queue.Empty:
            pass
        if self.worker and self.worker.is_alive(): self.lbl_elapsed.setText(M.fmt_time(time.time() - self.run_started))

    def _update_summary(self, total, dry):
        n = {M.OK: 0, M.WARN: 0, M.FAIL: 0, M.SKIP: 0}; freed = 0
        for r in self.results.values(): n[r.status] += 1; freed += r.freed
        txt = f"OK {n[M.OK]}    Avisos {n[M.WARN]}    Falhas {n[M.FAIL]}    Ignoradas {n[M.SKIP]}      ({len(self.results)}/{total})"
        if not dry: txt += f"      Liberado: {M.fmt_size(freed)}"
        self.lbl_summary.setText(txt)

    def _on_finished(self, report, rpath, reboot, dry):
        self.last_report, self.last_report_path = report, rpath; self.btn_export.setEnabled(True)
        gate_msg = ""
        if self._reco_run is not None:
            rr = self.results.get("restore")
            if rr is None or rr.status != M.OK:
                gate_msg = ("Lote interrompido: o ponto de restauração não foi confirmado e NENHUM ajuste foi aplicado.\n\n"
                            + (rr.detail if rr is not None else "A criação do ponto não chegou a rodar.")
                            + "\n\nO limite de 24 h e a Proteção do Sistema não são alterados neste lote. Para seguir sem ponto novo, usar a seleção rápida 'Meus pedidos' e Executar selecionados.")
            v = bool(self._reco_run.get("restore_before")); self.want["restore"] = v
            if "restore" in self.toggles: self.toggles["restore"].set_on(v)
            self._reco_run = None
        self.set_busy(False); self.lbl_elapsed.setText(M.fmt_time(time.time() - self.run_started)); self._refresh_live(); self._refresh_history(); self.refresh_disks()
        if not dry: self.refresh_states()
        if not dry:
            cl = [(k, r) for k, r in self.results.items() if k in M.TASK_BY_KEY and M.TASK_BY_KEY[k].cat == "Limpeza"]
            if cl:
                done_cl = [r for _, r in cl if r.status in (M.OK, M.WARN)]
                if done_cl: M.record_clean_history(sum(r.freed for r in done_cl), len(done_cl))
                self.cfg = M.load_config(); self._refresh_clean_history(); self.scan_clean(True)
        msg = "Análise concluída." if dry else "Manutenção concluída."
        if self.cancel.is_set(): msg = "Cancelado."
        if reboot: msg += "  É recomendável reiniciar o PC para concluir as alterações."
        if rpath: msg += "  Relatório salvo em: " + rpath
        if gate_msg: msg = "Lote interrompido: ponto de restauração não confirmado. " + msg
        self.lbl_status.setText(msg)
        if gate_msg: self.info(gate_msg, "warn")
        note = self._restart_notice(reboot, dry)
        if note and not self.cancel.is_set(): self.rb_note_txt.setText(note); self.rb_note.show()

    def _restart_notice(self, reboot, dry=False):
        """Só um AVISO (nunca inicia reinício): o app não reinicia o PC e não pergunta."""
        if dry: return ""
        need_pc = bool(reboot) or any("reinicie o pc" in (r.detail or "").lower() for r in self.results.values() if r.status in (M.OK, M.WARN))
        if need_pc: return "É recomendável reiniciar o PC para concluir as alterações, quando for conveniente."
        if any(k in self.results and self.results[k].status == M.OK for k in M.EXPLORER_TWEAKS):
            return "Alguns ajustes só aparecem depois de reiniciar o Explorer (em Ferramentas) ou o PC."
        return ""

    def _on_adhoc_done(self, title, res):
        self.set_busy(False); self.lbl_status.setText(f"{title}: {res.detail}"); self._refresh_history()
        body = res.detail + (("\n\n" + res.full) if res.full else "")
        self.info(f"{title}\n\n{body}", {M.OK: "info", M.SKIP: "info", M.WARN: "warn", M.FAIL: "err"}[res.status])
        cb, self.adhoc_cb = self.adhoc_cb, None
        if cb: cb()

    def set_busy(self, busy):
        self.busy = busy; self.btn_skip.setEnabled(busy); self.btn_cancel.setEnabled(busy); self._update_runbar()
        if hasattr(self, "db_btn_remove"): self._db_refresh_bar()
        if not busy: self.progress.setValue(self.progress.maximum())

    def on_cancel(self):
        if self.worker and self.worker.is_alive() and self.ask("Cancelar a execução?"):
            self.cancel.set()
            if self.ctx: self.ctx.request_skip()

    def on_skip(self):
        if self.worker and self.worker.is_alive() and self.ctx: self.ctx.request_skip()

    def closeEvent(self, e):
        if self.worker and self.worker.is_alive() and not self.ask("Há uma tarefa em andamento. Sair mesmo assim?"): e.ignore(); return
        self.cancel.set()
        if getattr(self, "arq_cancel", None) is not None:
            self.arq_cancel.set()
        e.accept()

# ---------------------------------------------------------------- início
def main():
    if not M.IS_WIN:
        print("Este aplicativo funciona apenas no Windows."); return
    auto = next((a for a in sys.argv[1:] if a == "--auto" or a.startswith("--auto=")), None)
    if auto is not None:
        M.IS_ADMIN = M.is_admin()
        try: M.run_headless((auto.split("=", 1)[1] if "=" in auto else "").strip() or M.PROFILE_AUTO_DEFAULT, toast="--no-toast" not in sys.argv[1:])
        except Exception:
            try:
                M.ensure_log_dir()
                with open(os.path.join(M.LOG_DIR, "erro_fatal.log"), "a", encoding="utf-8") as f: f.write(traceback.format_exc() + "\n")
            except Exception: pass
        return
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(M.app_user_model_id())
    except Exception: pass
    M.IS_ADMIN = M.is_admin()
    if not M.IS_ADMIN and "--no-elevate" not in sys.argv and M.relaunch_as_admin(): return
    M.ensure_log_dir()
    try: QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception: pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in ((QPalette.Window, T["bg"]), (QPalette.Base, T["card"]),
                        (QPalette.AlternateBase, T["side"]), (QPalette.Button, T["card"]),
                        (QPalette.WindowText, T["text"]), (QPalette.Text, T["text"]),
                        (QPalette.ButtonText, T["text"]), (QPalette.ToolTipBase, T["card"]),
                        (QPalette.ToolTipText, T["text"]), (QPalette.Highlight, T["btn"]),
                        (QPalette.HighlightedText, T["onacc"]), (QPalette.PlaceholderText, T["muted"])):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(qss()); app.setWindowIcon(app_icon())
    j = Janela(); j.show(); sys.exit(app.exec())

if __name__ == "__main__":
    try: main()
    except SystemExit: raise
    except Exception:
        err = traceback.format_exc()
        try:
            os.makedirs(M.LOG_DIR, exist_ok=True)
            with open(os.path.join(M.LOG_DIR, "erro_fatal.log"), "a", encoding="utf-8") as f: f.write(err + "\n")
        except Exception: pass
        ctypes.windll.user32.MessageBoxW(0, "Erro inesperado:\n\n" + err[-1200:], "Shiro Boost", 0x10)
