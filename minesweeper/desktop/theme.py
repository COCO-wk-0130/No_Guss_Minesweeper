"""Color and control styles for the two desktop themes."""

from dataclasses import dataclass
from tkinter import ttk

from .settings import ThemeName


@dataclass(frozen=True, slots=True)
class Palette:
    background: str
    surface: str
    board: str
    text: str
    muted: str
    border: str
    hidden: str
    raised: str
    revealed: str
    accent: str
    on_accent: str
    accent_hover: str
    flag: str
    loss: str
    loss_fill: str
    badge: str
    numbers: tuple[str, ...]


LIGHT = Palette(
    "#edf2ef", "#f9fcfa", "#e1ebe6", "#172b28", "#415953", "#9eb1a9",
    "#c4d7d0", "#edf7f2", "#f4f8f5", "#18604e", "#ffffff", "#124a3d",
    "#903910", "#90232c", "#f6d6d5", "#d4e9e0",
    ("#244a91", "#19603a", "#a02934", "#573785", "#813d13", "#126270", "#71304a", "#2b4944"),
)
DARK = Palette(
    "#152220", "#1e302c", "#192825", "#edf7f2", "#bdd0c8", "#4f6c63",
    "#385149", "#5d7a70", "#20332e", "#9fe3c7", "#142d25", "#b7eed6",
    "#ffc38d", "#ffc0c0", "#542d32", "#304940",
    ("#9ecaff", "#aae9b5", "#ffaeac", "#dfbdfc", "#f7cd94", "#90e5f1", "#f3b1ce", "#d0e5dc"),
)


def apply_theme(style: ttk.Style, name: ThemeName) -> Palette:
    palette = DARK if name is ThemeName.DARK else LIGHT
    style.theme_use("clam")
    style.configure(".", background=palette.background, foreground=palette.text, bordercolor=palette.border,
                    lightcolor=palette.border, darkcolor=palette.border, troughcolor=palette.board,
                    fieldbackground=palette.surface, selectbackground=palette.accent,
                    selectforeground=palette.on_accent)
    style.configure("TButton", background=palette.surface, padding=(11, 6), focuscolor=palette.accent)
    style.map("TButton", background=[("active", palette.badge)], foreground=[("disabled", palette.muted)])
    style.configure("Accent.TButton", background=palette.accent, foreground=palette.on_accent)
    style.map("Accent.TButton", background=[("active", palette.accent_hover)],
              foreground=[("!disabled", palette.on_accent)])
    style.map("TCombobox", fieldbackground=[("readonly", palette.surface), ("disabled", palette.board)],
              foreground=[("disabled", palette.muted)], arrowcolor=[("!disabled", palette.text)])
    style.configure("Board.TFrame", background=palette.board)
    style.configure("Card.TFrame", background=palette.surface)
    style.configure("Card.TLabel", background=palette.surface)
    style.configure("Muted.Card.TLabel", background=palette.surface, foreground=palette.muted)
    style.configure("Muted.TLabel", foreground=palette.muted)
    style.configure("Badge.TLabel", background=palette.badge, foreground=palette.text, padding=(10, 5))
    style.configure("Notice.TLabel", foreground=palette.flag)
    style.configure("Error.TLabel", foreground=palette.loss)
    return palette
