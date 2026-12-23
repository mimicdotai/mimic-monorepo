"""Sentence builder: short sentences made from the words a learner has saved, cut into pieces
to put back in order."""

import random
import re
from dataclasses import dataclass, field

from app.services import openai_client
from app.services.romanization import ROMANIZED_LANGUAGES, romanize_line

# Languages written without spaces between words.
UNSPACED = frozenset({"ja", "zh"})
# How many saved words one round is built from, and how few make a round possible.
WORDS_A_ROUND = 12
FEWEST_WORDS = 3
MIN_PIECES = 3
MAX_PIECES = 10
MAX_PIECE_LENGTH = 40

_EDGE_PUNCTUATION = re.compile(r"^[\s.,!?;:。、！？…「」『』\"“”()（）]+|[\s.,!?;:。、！？…「」『』\"“”()（）]+$")

_PROMPT = (
    "You write practice sentences for someone learning a language through songs. You get the "
    "language code and words the learner has saved, each with its meaning. Write the asked "
    "number of short, natural, everyday sentences in that language. Each sentence uses at "
    "least one of the saved words (two when it stays natural), in any correct form, and "
    "otherwise only very common words a beginner knows. Keep each sentence to 3-8 words. "
    'Answer in JSON: {"sentences": [{"pieces": [...], "translation": "...", "uses": [...]}]}. '
    '"pieces" is the sentence cut into its words in order, without punctuation; for a '
    "language written without spaces, cut it into words with particles as their own pieces. "
    '"translation" is natural English. "uses" lists the saved words used, written exactly as '
    "given. Do not quote song lyrics."
)


@dataclass
class SavedWord:
    word: str
    meaning: str


@dataclass
class BuiltSentence:
    pieces: list[str]
    text: str
    translation: str
    romanization: str | None = None
    words: list[SavedWord] = field(default_factory=list)


def pick_words(cards: list, seed: int | None = None) -> list[SavedWord]:
    """The saved words a round is built from: the ones still being learned first, then by
    chance, each word once."""
    chance = random.Random(seed)
    seen: set[str] = set()
    learning: list[SavedWord] = []
    others: list[SavedWord] = []
    for card in cards:
        word = (card.front_word or "").strip()
        meaning = (card.meaning or "").strip()
        if not word or not meaning or word.lower() in seen or len(word) > MAX_PIECE_LENGTH:
            continue
        seen.add(word.lower())
        saved = SavedWord(word=word, meaning=meaning.split("\n")[0][:120])
        (learning if card.srs_state in ("new", "learning") else others).append(saved)
    chance.shuffle(learning)
    chance.shuffle(others)
    return (learning + others)[:WORDS_A_ROUND]


def join_pieces(pieces: list[str], language: str) -> str:
    return ("" if language in UNSPACED else " ").join(pieces)


def clean_sentences(answer: object, words: list[SavedWord], language: str, count: int) -> list[BuiltSentence]:
    """What the model wrote, kept only where it can be played: enough pieces, a translation,
    and a saved word in it."""
    if not isinstance(answer, dict) or not isinstance(answer.get("sentences"), list):
        return []
    by_word = {saved.word.lower(): saved for saved in words}
    built: list[BuiltSentence] = []
    seen: set[str] = set()
    for item in answer["sentences"]:
        if not isinstance(item, dict) or not isinstance(item.get("pieces"), list):
            continue
        pieces = [
            _EDGE_PUNCTUATION.sub("", piece) for piece in item["pieces"] if isinstance(piece, str)
        ]
        pieces = [piece for piece in pieces if piece]
        translation = item.get("translation")
        if not isinstance(translation, str) or not translation.strip():
            continue
        if not MIN_PIECES <= len(pieces) <= MAX_PIECES or any(len(piece) > MAX_PIECE_LENGTH for piece in pieces):
            continue
        if len(set(pieces)) < 2:
            continue
        text = join_pieces(pieces, language)
        if text.lower() in seen:
            continue
        named = [use.strip().lower() for use in item.get("uses") or [] if isinstance(use, str)]
        used = [by_word[use] for use in dict.fromkeys(named) if use in by_word]
        # A saved word the model did not name but that stands in the sentence counts too.
        for key, saved in by_word.items():
            if saved not in used and key in text.lower():
                used.append(saved)
        if not used:
            continue
        seen.add(text.lower())
        romanization = romanize_line(text, language) if language in ROMANIZED_LANGUAGES else None
        built.append(
            BuiltSentence(
                pieces=pieces,
                text=text,
                translation=translation.strip()[:300],
                romanization=romanization if romanization and romanization.lower() != text.lower() else None,
                words=used[:3],
            )
        )
        if len(built) >= count:
            break
    return built


async def build_sentences(words: list[SavedWord], language: str, count: int) -> list[BuiltSentence] | None:
    """Sentences from the saved words; None when the model could not be asked."""
    answer = await openai_client._ask_json(
        _PROMPT,
        {
            "language": language,
            "sentences": count + 2,  # a few to spare: some are dropped on checking
            "saved_words": [{"word": saved.word, "meaning": saved.meaning} for saved in words],
        },
        "Practice sentences",
    )
    if answer is None:
        return None
    return clean_sentences(answer, words, language, count)
