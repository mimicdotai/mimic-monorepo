import asyncio

import httpx
import pytest

from app.services import dictionary, flashcard_generation, translation
from app.services.dictionary import WordEntry, parse_jisho, parse_wiktionary
from app.services.readings import japanese_reading

JISHO_PAYLOAD = {
    "data": [
        {
            "slug": "語り合う",
            "japanese": [{"word": "語り合う", "reading": "かたりあう"}],
            "senses": [{"english_definitions": ["to talk together"], "parts_of_speech": ["Godan verb"]}],
        }
    ]
}
WIKTIONARY_PAYLOAD = {
    "fr": [
        {
            "partOfSpeech": "Noun",
            "language": "French",
            "definitions": [
                {"definition": '<a href="/wiki/suffering">suffering</a>, pain'},
                {"definition": "<span>sufferance</span>&nbsp;(dated)"},
            ],
        }
    ],
    "en": [{"partOfSpeech": "Noun", "definitions": [{"definition": "not this one"}]}],
}


def test_parse_jisho_returns_meaning_reading_and_dictionary_form() -> None:
    entry = parse_jisho(JISHO_PAYLOAD)
    assert entry == WordEntry(
        meaning="to talk together",
        reading="かたりあう",
        dictionary_form="語り合う",
        source="Jisho",
        glosses=("to talk together",),
        kinds=("verb",),
    )


def test_parse_jisho_handles_no_results() -> None:
    assert parse_jisho({"data": []}) is None
    assert parse_jisho("unexpected") is None


def test_parse_wiktionary_picks_the_study_language_and_strips_markup() -> None:
    entry = parse_wiktionary(WIKTIONARY_PAYLOAD, "fr")
    assert entry is not None
    assert entry.meaning == "suffering, pain; sufferance (dated)"


def test_parse_wiktionary_norwegian_uses_bokmal_entries() -> None:
    payload = {"nb": [{"definitions": [{"definition": "heart"}]}]}
    entry = parse_wiktionary(payload, "no")
    assert entry is not None and entry.meaning == "heart"
    assert parse_wiktionary(payload, "it") is None


def test_japanese_reading_only_for_text_with_kanji() -> None:
    assert japanese_reading("汽笛") == "きてき"
    assert japanese_reading("ラララ") is None
    assert japanese_reading("hello") is None


def _mymemory_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_mymemory_translates_and_stops_when_the_allowance_runs_out() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        text = request.url.params["q"]
        calls.append(text)
        if text == "deux":
            return httpx.Response(
                429,
                json={"responseStatus": 429, "responseData": {"translatedText": "MYMEMORY WARNING: YOU USED ALL"}},
            )
        return httpx.Response(200, json={"responseStatus": 200, "responseData": {"translatedText": f"EN {text}"}})

    async def run() -> list[str | None]:
        async with _mymemory_client(handler) as client:
            return await translation._translate_mymemory(client, ["un", "deux", "trois"], "fr")

    assert asyncio.run(run()) == ["EN un", None, None]
    assert calls == ["un", "deux"]  # nothing more is sent once the service says stop


def test_deepl_maps_translations_back_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"].startswith("DeepL-Auth-Key ")
        return httpx.Response(200, json={"translations": [{"text": "one"}, {"text": " "}]})

    async def run() -> list[str | None]:
        async with _mymemory_client(handler) as client:
            return await translation._translate_deepl(client, ["a", "b"], "ja")

    monkeypatch.setenv("DEEPL_API_KEY", "k")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        assert asyncio.run(run()) == ["one", None]
    finally:
        monkeypatch.delenv("DEEPL_API_KEY")
        get_settings.cache_clear()


def test_word_card_uses_dictionary_then_translation(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_lookup(word: str, language: str) -> WordEntry | None:
        return WordEntry(meaning="to talk together", reading="かたりあう", dictionary_form="語り合う", source="Jisho")

    async def fake_translate(text: str, language: str | None) -> str | None:
        return "We talked about our dreams"

    async def fake_translate_word(word: str, language: str | None, *, context: str | None = None) -> str | None:
        raise AssertionError("the dictionary answered, so the translator is not needed")

    monkeypatch.setattr(flashcard_generation, "lookup_word", fake_lookup)
    monkeypatch.setattr(flashcard_generation, "translate_text", fake_translate)
    monkeypatch.setattr(flashcard_generation, "translate_word", fake_translate_word)

    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word", selected_text="語り合った", context_line="夢を語り合ったね", language="ja"
        )
    )
    assert content["meaning"] == "to talk together"
    # The reading is that of the form on the card, not of the dictionary form.
    assert content["reading"] == "かたりあった"
    assert content["notes"] == "Dictionary form: 語り合う"
    assert content["example_translation"] == "We talked about our dreams"


def test_card_is_left_blank_when_every_service_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing(*args: object) -> None:
        return None

    monkeypatch.setattr(flashcard_generation, "lookup_word", nothing)
    monkeypatch.setattr(flashcard_generation, "translate_text", nothing)

    async def no_word(word: str, language: str | None, *, context: str | None = None) -> None:
        return None

    monkeypatch.setattr(flashcard_generation, "translate_word", no_word)

    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word", selected_text="amore", context_line="Che confusione", language="it"
        )
    )
    assert content["front_word"] == "amore"
    assert content["meaning"] == ""
    assert content["example_translation"] == ""
    assert content["example_lyric"] == "Che confusione"


def test_word_without_dictionary_entry_is_translated_in_context(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str | None] = {}

    async def no_entry(word: str, language: str) -> None:
        return None

    async def in_context(word: str, language: str | None, *, context: str | None = None) -> str | None:
        seen["context"] = context
        return "penny"

    async def line(text: str, language: str | None) -> str | None:
        return "I love you, a penny"

    monkeypatch.setattr(flashcard_generation, "lookup_word", no_entry)
    monkeypatch.setattr(flashcard_generation, "translate_word", in_context)
    monkeypatch.setattr(flashcard_generation, "translate_text", line)

    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word", selected_text="soldo", context_line="Ti amo, un soldo", language="it"
        )
    )
    assert content["meaning"] == "penny"
    assert content["reading"] is None  # Italian needs no reading
    assert seen["context"] == "Ti amo, un soldo"


def test_translate_word_rejects_an_unchanged_result(monkeypatch: pytest.MonkeyPatch) -> None:
    async def echo(texts: list[str], language: str | None, *, context: str | None = None) -> list[str | None]:
        return [texts[0].capitalize()]

    monkeypatch.setattr(translation, "translate_texts", echo)
    assert asyncio.run(translation.translate_word("soldo", "it", context="Ti amo, un soldo")) is None


def test_deepl_sends_the_line_as_context() -> None:
    sent: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json as json_module

        sent.update(json_module.loads(request.content))
        return httpx.Response(200, json={"translations": [{"text": "penny"}]})

    async def run() -> list[str | None]:
        async with _mymemory_client(handler) as client:
            return await translation._translate_deepl(client, ["soldo"], "it", "Ti amo, un soldo")

    assert asyncio.run(run()) == ["penny"]
    assert sent["context"] == "Ti amo, un soldo"


def test_new_study_languages_are_supported_everywhere() -> None:
    from app.data.supported_languages import SUPPORTED_LANGUAGE_CODES, SUPPORTED_LANGUAGES, validate_language_code
    from app.services.dictionary import WIKTIONARY_LANGUAGE_KEYS, korean_stems
    from app.services.lyrics_language import detect_lyrics_language
    from app.services.translation import DEEPL_SOURCE_LANGUAGES

    added = {"es", "pt", "de", "ru", "uk", "ko"}
    assert added <= SUPPORTED_LANGUAGE_CODES == {language.code for language in SUPPORTED_LANGUAGES}
    for code in added:
        assert validate_language_code(code) == code
        assert code in DEEPL_SOURCE_LANGUAGES and code in WIKTIONARY_LANGUAGE_KEYS

    assert korean_stems("사랑을") == ["사랑"]
    assert "학교" in korean_stems("학교에서")
    assert detect_lyrics_language("Quiero bailar contigo toda la noche bajo la luna llena de la ciudad") == "es"
    assert detect_lyrics_language("Ich will mit dir durch die Nacht gehen und nie wieder nach Hause kommen") == "de"
    assert detect_lyrics_language("Я хочу быть с тобой, я так хочу быть с тобой, и я буду с тобой") == "ru"
    assert detect_lyrics_language("Я не здамся без бою, я хочу бути з тобою, що ж ти робиш зі мною") == "uk"
    assert detect_lyrics_language("Eu sei que vou te amar, por toda a minha vida eu vou te amar, não vou esquecer") == "pt"
    assert detect_lyrics_language("너를 사랑해 영원히 내 곁에 있어줘 오늘 밤 우리 함께 춤을 춰요") == "ko"


def test_cards_keep_only_the_first_sense() -> None:
    from app.services.dictionary import WordEntry, first_sense

    long = "to go, to move (towards), to head (towards); to move through, to walk along (e.g. a road); to proceed"
    assert WordEntry(meaning=long).first_sense == "to go, to move (towards), to head (towards)"
    assert first_sense("warmth") == "warmth"


def test_card_meaning_follows_the_translated_line():
    from app.services.flashcard_generation import sense_for_line

    # "laisse" is a leash in the dictionary, but this line sings the verb "leave".
    assert sense_for_line(("leash", "lead"), "leash", "Leave") == "Leave"
    # The line agrees with a later sense: that sense is the meaning.
    assert sense_for_line(("leash", "to leave, to let"), "leash", "Leave") == "to leave, to let"
    # The line agrees with the first sense, or says nothing: keep the first sense.
    assert sense_for_line(("girl", "daughter"), "girl", "girl") == "girl"
    assert sense_for_line(("girl", "daughter"), "girl", None) == "girl"


def test_card_meaning_without_a_marked_word_uses_the_whole_translated_line():
    from app.services.flashcard_generation import sense_in_translation

    # Nepali has no marked translation: a later sense wins only when the line agrees with it.
    assert sense_in_translation(("leash", "to leave"), "leash", "Leave his alone") == "to leave"
    assert sense_in_translation(("girl", "daughter"), "girl", "The girl smiles") == "girl"
    assert sense_in_translation(("leash", "lead"), "leash", "Take mine") == "leash"
    assert sense_in_translation(("leash", "to leave"), "leash", "") == "leash"


def test_word_missing_from_the_dictionary_takes_the_translated_lines_wording(monkeypatch):
    async def no_entry(word, language):
        return None

    async def said(word, line, language):
        return "Why"

    async def out_of_context(word, language, context=None):
        return "Because"

    async def line(text, language):
        return "Why Are You Leaving?"

    monkeypatch.setattr(flashcard_generation, "lookup_word", no_entry)
    monkeypatch.setattr(flashcard_generation, "word_in_line", said)
    monkeypatch.setattr(flashcard_generation, "translate_word", out_of_context)
    monkeypatch.setattr(flashcard_generation, "translate_text", line)

    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word",
            selected_text="Porque",
            context_line="Porque te vas",
            language="fr",
        )
    )
    assert content["meaning"] == "Why"


def test_round_one_languages_are_supported_everywhere() -> None:
    from app.data.supported_languages import SUPPORTED_LANGUAGE_CODES, SUPPORTED_LANGUAGES, validate_language_code
    from app.services.dictionary import WIKTIONARY_LANGUAGE_KEYS
    from app.services.lyrics_language import detect_lyrics_language
    from app.services.starter_playlists import starter_playlist_id
    from app.services.translation import DEEPL_SOURCE_LANGUAGES, MYMEMORY_SOURCE_LANGUAGES
    from app.services.word_types import LANGUAGE_SECTIONS

    added = {"nl", "pl", "tr", "vi", "sv", "da", "id", "fi"}
    assert added <= SUPPORTED_LANGUAGE_CODES == {language.code for language in SUPPORTED_LANGUAGES}
    for code in added:
        assert validate_language_code(code) == code
        assert code in DEEPL_SOURCE_LANGUAGES and code in MYMEMORY_SOURCE_LANGUAGES
        assert code in WIKTIONARY_LANGUAGE_KEYS and code in LANGUAGE_SECTIONS
        assert starter_playlist_id(code) is None  # none is built in yet

    samples = {
        "nl": "Ik wil alleen maar bij jou zijn vannacht, we lopen door de stad en kijken naar de lichten",
        "pl": "Chcę być tylko z tobą tej nocy, idziemy przez miasto i patrzymy na światła",
        "tr": "Bu gece sadece seninle olmak istiyorum, şehrin içinden yürüyoruz ışıklara bakıyoruz",
        "vi": "Anh chỉ muốn ở bên em đêm nay, chúng ta đi qua thành phố và ngắm những ánh đèn",
        "sv": "Jag vill bara vara med dig i natt, vi går genom staden och tittar på ljusen",
        "da": "Jeg vil bare være sammen med dig i nat, vi går gennem byen og kigger på lysene",
        "id": "Aku hanya ingin bersamamu malam ini, kita berjalan melewati kota dan melihat lampu-lampu",
        "fi": "Haluan vain olla kanssasi tänä yönä, kävelemme kaupungin läpi ja katsomme valoja",
        # Danish joining the study languages must not pull Norwegian songs over to it.
        "no": "Jeg vil bare være med deg i natt, vi går gjennom byen og ser på lysene, hjertet mitt banker",
    }
    for code, text in samples.items():
        assert detect_lyrics_language(text) == code
