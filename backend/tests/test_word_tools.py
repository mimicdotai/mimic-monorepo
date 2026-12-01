from app.services.lyric_tokens import tokenize_japanese_line, tokenize_lyrics
from app.services.word_match import find_translation_matches


def texts(line: str) -> list[str]:
    return [token.text for token in tokenize_japanese_line(line)]


def test_tokens_rebuild_the_line_exactly() -> None:
    for line in ["一人で暮らす生活だって", "「ただいま」ってこぼれて気がつく", "未来への希望 胸に抱いて", "Stay with me 今夜"]:
        assert "".join(texts(line)) == line


def test_verbs_keep_their_endings_and_carry_the_dictionary_form() -> None:
    tokens = tokenize_japanese_line("「ただいま」ってこぼれて気がつく")
    spilled = next(token for token in tokens if token.text == "こぼれて")
    assert spilled.base == "こぼれる"
    assert spilled.tappable
    assert not next(token for token in tokens if token.text == "「").tappable


def test_real_words_are_not_split_at_kanji_boundaries() -> None:
    assert "暮らす" in texts("一人で暮らす生活だって")
    assert "生活" in texts("一人で暮らす生活だって")


def test_tokenize_lyrics_only_for_japanese_and_once_per_line() -> None:
    body = "夢を語り合ったね\n\n夢を語り合ったね\n君と"
    assert [line["source"] for line in tokenize_lyrics(body, "ja")] == ["夢を語り合ったね", "君と"]
    assert tokenize_lyrics("Che confusione", "it") == []


def highlighted(translation: str, glosses: list[str]) -> list[str]:
    return [translation[item["start"] : item["end"]] for item in find_translation_matches(translation, glosses)]


def test_match_handles_inflected_english() -> None:
    assert highlighted("Even living on your own...", ["to live", "to get along"]) == ["living"]
    assert highlighted("I blurt out, “I’m home,” and then realize it", ["to notice", "to realize"]) == ["realize"]
    assert highlighted("We talked about our dreams", ["dream", "vision"]) == ["dreams"]


def test_adjacent_matches_merge_into_one_phrase() -> None:
    assert highlighted("A train whistle echoes far away", ["steam whistle", "train whistle"]) == ["train whistle"]


def test_no_match_highlights_nothing() -> None:
    assert highlighted("What you want to say is important", ["warm", "to heat"]) == []
    assert highlighted("It is the one", ["the", "to be"]) == []
