/** One piece of a sentence on the screen; ``id`` tells two pieces with the same text apart. */
export type Tile = { id: number; text: string };

/**
 * The pieces in a mixed-up order that is never the right one (unless every order is right).
 * ``random`` returns a number from 0 up to 1, like Math.random.
 */
export function shuffledTiles(pieces: string[], random: () => number = Math.random): Tile[] {
  const tiles = pieces.map((text, id) => ({ id, text }));
  for (let attempt = 0; attempt < 8; attempt += 1) {
    const mixed = [...tiles];
    for (let index = mixed.length - 1; index > 0; index -= 1) {
      const other = Math.floor(random() * (index + 1));
      [mixed[index], mixed[other]] = [mixed[other], mixed[index]];
    }
    if (!isRightOrder(mixed, pieces)) {
      return mixed;
    }
  }
  // Still in order by chance: turn it round, which only stays right if all pieces are alike.
  return [...tiles].reverse();
}

/** Whether the chosen pieces read as the sentence; alike pieces may stand in for each other. */
export function isRightOrder(chosen: Tile[], pieces: string[]): boolean {
  return chosen.length === pieces.length && chosen.every((tile, index) => tile.text === pieces[index]);
}
