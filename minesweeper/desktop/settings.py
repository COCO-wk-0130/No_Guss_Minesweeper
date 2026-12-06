"""Validated desktop preferences and rendering limits."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from ..board import BoardConfig, BoardPreset
from ..difficulty import Difficulty


class Mode(str, Enum):
    NO_GUESS = "No-guess"
    TRADITIONAL = "Traditional"


class ThemeName(str, Enum):
    LIGHT = "Light"
    DARK = "Dark"


MAX_ROWS = 48
MAX_COLUMNS = 64


@dataclass(frozen=True, slots=True)
class Settings:
    config: BoardConfig = BoardPreset.SMALL.config
    difficulty: Difficulty = Difficulty.ANY
    mode: Mode = Mode.NO_GUESS
    theme: ThemeName = ThemeName.LIGHT
    seed: int | None = None
    max_attempts: int = 100
    max_seconds: float = 5.0
    cell_size: int | None = None
    collect_statistics: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "difficulty", Difficulty(self.difficulty))
        object.__setattr__(self, "mode", Mode(self.mode))
        object.__setattr__(self, "theme", ThemeName(self.theme))
        if self.config.rows > MAX_ROWS or self.config.columns > MAX_COLUMNS:
            raise ValueError(f"The desktop board supports up to {MAX_ROWS} rows and {MAX_COLUMNS} columns.")
        if self.mode is Mode.TRADITIONAL and self.difficulty is not Difficulty.ANY:
            raise ValueError("Traditional mode uses Any difficulty.")
        if self.seed is not None and type(self.seed) is not int:
            raise ValueError("Seed must be an integer or empty.")
        if type(self.max_attempts) is not int or not 1 <= self.max_attempts <= 1000:
            raise ValueError("Attempts must be between 1 and 1000.")
        if type(self.max_seconds) not in (int, float) or not isfinite(self.max_seconds) or not 0.1 <= self.max_seconds <= 60:
            raise ValueError("Generation time must be between 0.1 and 60 seconds.")
        if self.cell_size is not None and (type(self.cell_size) is not int or not 18 <= self.cell_size <= 48):
            raise ValueError("Cell size must be between 18 and 48 or empty for automatic sizing.")

    @property
    def tile_size(self) -> int:
        if self.cell_size is not None:
            return self.cell_size
        span = max(self.config.rows, self.config.columns)
        return 42 if span <= 11 else 34 if span <= 20 else 27

    @property
    def game_choices(self) -> tuple[BoardConfig, Difficulty, Mode, int | None]:
        return self.config, self.difficulty, self.mode, self.seed


def difficulty_notice(settings: Settings) -> str:
    if settings.mode is not Mode.NO_GUESS:
        return ""
    if settings.config == BoardPreset.SMALL.config and settings.difficulty is Difficulty.HARD:
        return "Small Hard can reach the attempt limit. Retry or choose Any for a quicker verified start."
    if settings.config != BoardPreset.LARGE.config:
        return ""
    if settings.difficulty is Difficulty.EASY:
        return "Large Easy is rare with uniform placement. Choose Any for a quicker verified start."
    if settings.difficulty in (Difficulty.NORMAL, Difficulty.EXPERT):
        return "This combination may exhaust the generation budget."
    if settings.difficulty is Difficulty.HARD:
        return "Large Hard boards can take several seconds to verify."
    return ""
