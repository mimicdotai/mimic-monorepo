/** What a block of a song's lyrics is: the part that comes back, or one of the parts between. */
export type SongPart = { kind: "chorus" | "verse"; label: string };

const normalize = (line: string) =>
  line
    .toLowerCase()
    .replace(/[\s\p{P}\p{S}]/gu, "")
    .trim();

/** Share of the shorter block's lines that the other block also has. */
function overlap(a: Set<string>, b: Set<string>): number {
  const small = a.size <= b.size ? a : b;
  const large = small === a ? b : a;
  let shared = 0;
  for (const line of small) {
    if (large.has(line)) {
      shared += 1;
    }
  }
  return small.size > 0 ? shared / small.size : 0;
}

/**
 * Labels for the blocks of a song: "Chorus" for the block that is sung again and again,
 * "Verse 1", "Verse 2", ... for the others. Lyrics carry no such marks, so the chorus is
 * found as the block that repeats most. Null when the lyrics are not split into blocks or
 * nothing repeats: a guess there would be wrong more often than right.
 */
export function songParts(stanzas: string[]): (SongPart | null)[] | null {
  if (stanzas.length < 3) {
    return null;
  }
  const blocks = stanzas.map(
    (stanza) => new Set(stanza.split("\n").map(normalize).filter((line) => line.length > 0)),
  );
  // Blocks that are the same, give or take a changed line, form a group.
  const group: number[] = blocks.map(() => -1);
  let groups = 0;
  blocks.forEach((block, index) => {
    if (group[index] >= 0 || block.size < 2) {
      return;
    }
    group[index] = groups;
    for (let other = index + 1; other < blocks.length; other += 1) {
      const sizes = [block.size, blocks[other].size];
      const alike = Math.min(...sizes) / Math.max(...sizes) >= 0.6;
      if (group[other] < 0 && alike && overlap(block, blocks[other]) >= 0.6) {
        group[other] = groups;
      }
    }
    groups += 1;
  });
  // The chorus is the group sung most often; among equals, the one with the most lines.
  let chorus = -1;
  let best = [1, 0];
  for (let id = 0; id < groups; id += 1) {
    const members = group.map((value, index) => (value === id ? index : -1)).filter((i) => i >= 0);
    const score = [members.length, blocks[members[0]].size];
    if (score[0] > best[0] || (score[0] === best[0] && score[0] > 1 && score[1] > best[1])) {
      best = score;
      chorus = id;
    }
  }
  if (chorus < 0) {
    return null;
  }
  let verse = 0;
  // A verse sung a second time keeps its number.
  const numberOf = new Map<number, number>();
  return blocks.map((block, index) => {
    if (group[index] === chorus) {
      return { kind: "chorus", label: "Chorus" };
    }
    // A stray line between blocks ("oh oh") is left unmarked.
    if (block.size < 2) {
      return null;
    }
    let number = numberOf.get(group[index]);
    if (number === undefined) {
      verse += 1;
      number = verse;
      numberOf.set(group[index], number);
    }
    return { kind: "verse", label: `Verse ${number}` };
  });
}
