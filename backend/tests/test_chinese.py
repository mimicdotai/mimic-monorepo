import asyncio

from app.services.chinese import chinese_reading, lookup_chinese, tokenize_chinese_line


def words(line: str) -> list[str]:
    return [token.text for token in tokenize_chinese_line(line) if token.tappable]


def test_a_line_is_split_into_words_and_joins_back_exactly() -> None:
    line = "月亮代表我的心，Baby"
    tokens = tokenize_chinese_line(line)
    assert "".join(token.text for token in tokens) == line
    # The splitter's own list has "月亮代表" as one word; the dictionary splits it.
    assert words(line) == ["月亮", "代表", "我", "的", "心", "Baby"]
    assert words("我爱你") == ["我", "爱", "你"]


def test_traditional_characters_are_split_like_simplified_ones() -> None:
    assert words("後來我學會了愛") == ["後來", "我", "學會", "了", "愛"]


def test_words_carry_pinyin_and_a_class() -> None:
    tokens = {token.text: token for token in tokenize_chinese_line("我学会了爱 Baby")}
    assert tokens["我"].kind == "pronoun" and tokens["我"].reading == "wǒ"
    assert tokens["学会"].kind == "verb" and tokens["学会"].reading == "xué huì"
    assert tokens["了"].kind == "particle" and not tokens["了"].content
    assert tokens["爱"].kind == "verb" and tokens["爱"].content
    assert tokens["Baby"].reading is None and not tokens["Baby"].content


def test_reading_follows_the_dictionary_inside_words() -> None:
    assert chinese_reading("月亮") == "yuè liang"
    assert chinese_reading("银行") == "yín háng"  # not "xíng", the usual reading of 行 alone
    assert chinese_reading("的") == "de"
    assert chinese_reading("Baby") is None


def test_meaning_is_the_usual_word_not_a_rare_reading() -> None:
    assert lookup_chinese("的").first_sense == "of"  # not "bull's-eye" (dì)
    assert lookup_chinese("爱").first_sense == "to love"
    assert lookup_chinese("愛").first_sense == "to love"
    assert lookup_chinese("月亮").meaning == "the moon"
    assert lookup_chinese("不是词的东西") is None


def test_chinese_is_wired_into_the_shared_services() -> None:
    from app.data.supported_languages import validate_language_code
    from app.services.dictionary import lookup_word
    from app.services.key_words import pick_key_words
    from app.services.lyric_tokens import tokenize_lyrics
    from app.services.lyrics_language import detect_lyrics_language
    from app.services.song_knowledge import song_words
    from app.services.translation import DEEPL_SOURCE_LANGUAGES

    assert validate_language_code("zh") == "zh" and DEEPL_SOURCE_LANGUAGES["zh"] == "ZH"
    body = "月亮代表我的心\n我爱你有几分\n你去想一想 你去看一看"
    assert detect_lyrics_language(body) == "zh"
    first = tokenize_lyrics(body, "zh")[0]["tokens"][0]
    assert first == {
        "text": "月亮", "base": "月亮", "reading": "yuè liang", "tappable": True, "content": True, "kind": "noun",
        "ease": "clear",
    }
    assert frozenset({"月亮"}) in song_words(body, "zh")
    picked = [key_word.word for key_word in pick_key_words(body, "zh", {"月亮"})]
    assert "月亮" not in picked and "爱" in picked
    assert asyncio.run(lookup_word("心", "zh")).first_sense == "heart"


def test_chinese_words_are_rated_by_how_plain_their_dictionary_entry_is() -> None:
    from app.services.chinese import chinese_word_ease

    assert chinese_word_ease("月亮") == "clear"
    assert chinese_word_ease("我们") == "clear"  # "we", "us", "our" are one meaning
    assert chinese_word_ease("看") == "several"  # two readings
    assert chinese_word_ease("做") == "several"  # many meanings
    assert chinese_word_ease("不是词的东西") == "unknown"
    assert chinese_word_ease("Baby") is None
    tokens = {token.text: token for token in tokenize_chinese_line("我看月亮, Baby")}
    assert tokens["月亮"].ease == "clear" and tokens["Baby"].ease is None and tokens[","].ease is None


def test_a_word_comes_before_a_name_an_abbreviation_or_a_sound() -> None:
    # The sweep of common words found these led by what the dictionary happens to list first.
    assert lookup_chinese("日").first_sense == "sun"  # was "abbr. for 日本, Japan"
    assert lookup_chinese("中").first_sense == "within"  # was "China"
    assert lookup_chinese("新").first_sense == "new"  # was "abbr. for Xinjiang or Singapore"
    assert lookup_chinese("美").first_sense == "beautiful"  # was "the Americas (abbr. for 美洲)"
    assert lookup_chinese("夏").first_sense == "summer"  # was "the Xia or Hsia dynasty"
    assert lookup_chinese("当").first_sense == "to be"  # was "dong", the sound of a bell
    # A word that is only a name, or only a sound, keeps its meaning.
    assert lookup_chinese("中国").first_sense == "China"
    assert lookup_chinese("当当").first_sense == "ding dong"
    assert lookup_chinese("我").first_sense == "I"


def test_two_characters_the_dictionary_lacks_are_split_at_a_small_word_of_grammar() -> None:
    # 一个, 很大, 看着, 脸上 and 不敢 had no dictionary entry at all: tapping them found nothing.
    line = "我看着你的脸上有一个很大的梦想谁都不敢说"
    words = [token.text for token in tokenize_chinese_line(line)]
    assert "".join(words) == line
    for pair in ("看着", "脸上", "一个", "很大", "不敢"):
        assert pair not in words
        assert all(piece in words and lookup_chinese(piece) is not None for piece in pair)
    # A pair the dictionary knows stays one word, and so does one with no word of grammar in it.
    assert "梦想" in words
    assert [token.text for token in tokenize_chinese_line("来说")] == ["来说"]
