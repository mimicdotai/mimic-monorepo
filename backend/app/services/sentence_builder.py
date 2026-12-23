"""Sentence builder: a sentence for a word typed in English with the places the learner's songs
sing it, and short sentences made from the words a learner has saved."""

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
    "number of short, natural sentences in that language, of the kind the \"topic\" asks for: "
    "what someone would really say or think there. Each sentence uses at "
    "least one of the saved words (two when it stays natural), in any correct form, and "
    "otherwise only very common words a beginner knows. If a saved word does not fit the "
    "topic, use the ones that do. Keep each sentence to 3-8 words. "
    'Answer in JSON: {"sentences": [{"pieces": [...], "translation": "...", "uses": [...]}]}. '
    '"pieces" is the sentence cut into its words in order, without punctuation; for a '
    "language written without spaces, cut it into words with particles as their own pieces. "
    'Each piece is {"text": the word as written, "base": its dictionary form, "reading": how '
    'the base is read (kana for Japanese, pinyin for Chinese) or "", "meaning": its meaning '
    "in English in a few words}. "
    '"translation" is natural English. "uses" lists the saved words used, written exactly as '
    "given. Do not quote song lyrics."
)


_WORD_PROMPT = (
    "You help someone learning a language through songs. You get the language code and a "
    "word, short phrase or whole sentence in English. For a word or phrase, give the most "
    "common everyday word for it in that language, and one short, natural, everyday sentence "
    "(3-8 words) that uses it, with only very common words around it. For a whole sentence, "
    'translate it naturally: "sentence" is the translation and "word" is the same sentence. '
    "Answer in JSON: "
    '{"word": "...", "reading": "...", "forms": [...], "sentence": "...", "translation": "...", "words": [...]}. '
    '"word" is the dictionary form. "reading" is how it is read (kana for Japanese, pinyin '
    'for Chinese), or "" when the writing already shows it. "forms" lists the word as '
    "written in the sentence plus up to four other common written forms of it (inflected, "
    "or in another script), for finding it in song lyrics. \"translation\" is the sentence in "
    "natural English. \"words\" lists every word of the sentence in order, particles too, each as "
    '{"text": the word as written in the sentence, "base": its dictionary form, "reading": how '
    'the base is read or "", "meaning": its meaning in English in a few words}. '
    "Do not quote song lyrics. If the English is not a word or phrase that "
    'can be translated, answer {"word": ""}.'
)
MAX_FORMS = 6
MAX_LYRIC_PLACES = 6


# A card made here from a word that is in none of the learner's songs has this in place of a
# song: its example is the sentence that was built.
SENTENCE_SOURCE_ID = "mimic.sentence"
SENTENCE_SOURCE_NAME = "Sentence builder"
MAX_SENTENCE_WORDS = 14
PLACES_A_WORD = 3


@dataclass
class SentenceWord:
    text: str
    base: str
    reading: str | None
    meaning: str


@dataclass
class WordSentence:
    word: str
    reading: str | None
    forms: list[str]
    sentence: str
    translation: str
    romanization: str | None = None
    # The sentence word by word, each of which can be made a card.
    words: list[SentenceWord] = field(default_factory=list)


def _sentence_words(items: object, sentence: str) -> list[SentenceWord]:
    words: list[SentenceWord] = []
    if not isinstance(items, list):
        return words
    for item in items:
        if not isinstance(item, dict):
            continue
        text, meaning = item.get("text"), item.get("meaning")
        if not isinstance(text, str) or not isinstance(meaning, str):
            continue
        text, meaning = _EDGE_PUNCTUATION.sub("", text), meaning.strip()
        # Only words that really stand in the sentence, with something to say about them.
        if not text or not meaning or len(text) > MAX_PIECE_LENGTH or text.lower() not in sentence.lower():
            continue
        base = item.get("base")
        base = base.strip()[:MAX_PIECE_LENGTH] if isinstance(base, str) and base.strip() else text
        reading = item.get("reading")
        reading = reading.strip()[:80] if isinstance(reading, str) and reading.strip() else None
        words.append(
            SentenceWord(text=text, base=base, reading=reading if reading != base else None, meaning=meaning[:160])
        )
        if len(words) >= MAX_SENTENCE_WORDS:
            break
    return words


@dataclass
class LyricPlace:
    spotify_track_id: str
    track_name: str
    artist_name: str
    line: str
    # The form of the word as it stands in the line.
    found: str


def clean_word_sentence(answer: object, language: str) -> WordSentence | None:
    """What the model wrote for one English word, or None when it cannot be shown."""
    if not isinstance(answer, dict):
        return None
    word = answer.get("word")
    sentence = answer.get("sentence")
    translation = answer.get("translation")
    if not all(isinstance(value, str) and value.strip() for value in (word, sentence, translation)):
        return None
    word, sentence = word.strip()[:200], sentence.strip()[:200]
    forms = [word]
    for form in answer.get("forms") or []:
        if isinstance(form, str) and form.strip() and len(form.strip()) <= MAX_PIECE_LENGTH:
            forms.append(form.strip())
    forms = list(dict.fromkeys(forms))[:MAX_FORMS]
    reading = answer.get("reading")
    reading = reading.strip()[:80] if isinstance(reading, str) and reading.strip() else None
    romanization = romanize_line(sentence, language) if language in ROMANIZED_LANGUAGES else None
    return WordSentence(
        word=word,
        reading=reading if reading != word else None,
        forms=forms,
        sentence=sentence,
        translation=translation.strip()[:300],
        romanization=romanization if romanization and romanization.lower() != sentence.lower() else None,
        words=_sentence_words(answer.get("words"), sentence),
    )


async def sentence_for(english: str, language: str) -> WordSentence | None:
    """The word in the study language with a sentence that uses it; None when the model could
    not be asked or had nothing."""
    answer = await openai_client._ask_json(
        _WORD_PROMPT, {"language": language, "english": english}, "Sentence for a word"
    )
    return clean_word_sentence(answer, language)


def _stands_in(form: str, line: str, language: str) -> bool:
    if language in UNSPACED or language == "ko":
        return form in line  # written together with what follows
    return re.search(rf"(?<!\w){re.escape(form.lower())}(?!\w)", line.lower()) is not None


def lyric_places(
    songs: list[tuple[str, str, str, str]], forms: list[str], language: str, limit: int = MAX_LYRIC_PLACES
) -> list[LyricPlace]:
    """Lines of the learner's songs that hold the word. ``songs`` are (track id, name, artist,
    lyrics). One line a song first, so several songs are shown before one song twice."""
    # A one-letter form of an unspaced language is in nearly every line; the longest forms decide.
    wanted = sorted({form for form in forms if form}, key=len, reverse=True)
    first: list[LyricPlace] = []
    more: list[LyricPlace] = []
    for track_id, name, artist, lyrics in songs:
        seen: set[str] = set()
        for raw in (lyrics or "").split("\n"):
            line = raw.strip()
            if not line or line in seen or len(line) > 200:
                continue
            found = next((form for form in wanted if _stands_in(form, line, language)), None)
            if found is None:
                continue
            place = LyricPlace(track_id, name, artist, line, found)
            (more if seen else first).append(place)
            seen.add(line)
            if len(seen) >= 2:
                break
    return (first + more)[:limit]


# The kinds of sentences a learner can ask for, each with what the model is told.
TOPICS: dict[str, str] = {
    "Everyday": "everyday life: home, weather, plans, small talk",
    "Thoughts": "inner thoughts and reflections, the way someone talks to themselves",
    "Feelings": "saying how you feel, and asking how someone else feels",
    "Friends": "casual talk between friends",
    "Grocery store": "shopping for food at a grocery store: asking, finding, paying",
    "Restaurant": "eating out: ordering, asking about the food, paying",
    "Airport": "at the airport: check-in, security, boarding, luggage",
    "Travel": "travelling: directions, trains and buses, hotels, sightseeing",
    "Work": "at work: colleagues, meetings, tasks",
    "School": "at school or in class: studying, questions, homework",
}
DEFAULT_TOPIC = "Everyday"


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
    # The sentence word by word, where the model said what each word is.
    parts: list["SentenceWord"] = field(default_factory=list)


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
        # A piece is the word alone, or the word with what it is.
        raw = [piece.get("text") if isinstance(piece, dict) else piece for piece in item["pieces"]]
        pieces = [_EDGE_PUNCTUATION.sub("", piece) for piece in raw if isinstance(piece, str)]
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
                parts=_sentence_words([piece for piece in item["pieces"] if isinstance(piece, dict)], text),
            )
        )
        if len(built) >= count:
            break
    return built


async def build_sentences(
    words: list[SavedWord], language: str, count: int, topic: str = DEFAULT_TOPIC
) -> list[BuiltSentence] | None:
    """Sentences from the saved words; None when the model could not be asked."""
    answer = await openai_client._ask_json(
        _PROMPT,
        {
            "language": language,
            "topic": TOPICS.get(topic, TOPICS[DEFAULT_TOPIC]),
            "sentences": count + 2,  # a few to spare: some are dropped on checking
            "saved_words": [{"word": saved.word, "meaning": saved.meaning} for saved in words],
        },
        "Practice sentences",
    )
    if answer is None:
        return None
    return clean_sentences(answer, words, language, count)
