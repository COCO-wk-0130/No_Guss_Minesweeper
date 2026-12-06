const appearances = {
  HIDDEN: ["", "Covered"],
  FLAGGED: ["⚑", "Flagged"],
  EXPLODED: ["✹", "Triggered mine"],
  MINE: ["✹", "Mine"],
  WRONG_FLAG: ["×", "Incorrect flag"],
};

const moves = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

export class BoardView {
  constructor(element, play) {
    this.element = element;
    this.tiles = [];
    this.focusIndex = 0;
    const tileFrom = event => event.target.closest(".tile");
    element.addEventListener("focusin", event => {
      const tile = tileFrom(event);
      if (tile) this.select(Number(tile.dataset.index));
    });
    element.addEventListener("click", event => {
      const tile = tileFrom(event);
      if (tile) play("reveal", this.position(tile), tile.dataset.state);
    });
    element.closest(".board-area").addEventListener("contextmenu", event => {
      event.preventDefault();
      const tile = tileFrom(event);
      if (tile && event.button === 2) play("flag", this.position(tile), tile.dataset.state);
    });
    element.addEventListener("keydown", event => {
      const tile = tileFrom(event);
      if (!tile) return;
      const position = this.position(tile);
      if (event.key.toLowerCase() === "f") {
        event.preventDefault();
        if (!event.repeat) play("flag", position, tile.dataset.state);
        return;
      }
      const move = moves[event.key];
      if (!move) return;
      event.preventDefault();
      const row = position[0] + move[0];
      const column = position[1] + move[1];
      if (row < 0 || row >= this.rows || column < 0 || column >= this.columns) return;
      const next = this.tiles[row * this.columns + column];
      next.focus({ preventScroll: true });
      next.scrollIntoView({ block: "nearest", inline: "nearest" });
    });
  }

  position(tile) {
    const index = Number(tile.dataset.index);
    return [Math.floor(index / this.columns), index % this.columns];
  }

  select(index) {
    this.tiles[this.focusIndex].tabIndex = -1;
    this.focusIndex = index;
    this.tiles[index].tabIndex = 0;
  }

  resize(rows, columns) {
    this.rows = rows;
    this.columns = columns;
    this.focusIndex = 0;
    this.element.style.setProperty("--rows", rows);
    this.element.style.setProperty("--columns", columns);
    this.element.dataset.columns = columns;
    this.tiles = Array.from({ length: rows * columns }, (_, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "tile";
      button.dataset.index = index;
      button.tabIndex = index === 0 ? 0 : -1;
      return button;
    });
    this.element.replaceChildren(...this.tiles);
    this.element.parentElement.scrollTo(0, 0);
  }

  render(snapshot, available, busy) {
    this.element.setAttribute("aria-busy", String(busy));
    if (!snapshot) return;
    const { rows, columns, cells } = snapshot;
    if (rows !== this.rows || columns !== this.columns) this.resize(rows, columns);
    for (const [index, tile] of this.tiles.entries()) {
      const { state = "HIDDEN", clue = null } = cells?.[index] ?? {};
      const number = clue === null ? "" : String(clue);
      if (tile.dataset.state !== state || tile.dataset.clue !== number) {
        const [symbol, label] = state === "REVEALED"
          ? [clue ? number : "", clue ? `Revealed, ${number} adjacent mines` : "Revealed, empty"]
          : appearances[state];
        const [row, column] = this.position(tile);
        tile.dataset.state = state;
        tile.dataset.clue = number;
        tile.textContent = symbol;
        tile.setAttribute("aria-label", `Row ${row + 1}, column ${column + 1}. ${label}`);
      }
      tile.setAttribute("aria-disabled", String(!available));
    }
  }
}
