from app.services.romanization import romanize_line, romanize_lyrics


def test_japanese_is_written_in_romaji_with_particles_as_they_are_said():
    assert romanize_line("私は東京へ行って、ラーメンを食べたい", "ja") == (
        "watashi wa toukyou e itte, raamen o tabetai"
    )


def test_japanese_keeps_words_already_in_latin_letters():
    assert romanize_line("I love you 君が好きだ", "ja") == "I love you kimi ga suki da"


def test_chinese_is_written_in_pinyin():
    assert romanize_line("你问我爱你有多深", "zh") == "nǐ wèn wǒ ài nǐ yǒu duō shēn"


def test_korean_follows_how_the_words_are_said():
    assert romanize_line("사랑해요 한국어를 읽는다", "ko") == "saranghaeyo hangugeoreul ingneunda"
    assert romanize_line("설날 신라 같이 먹었어요", "ko") == "seollal silla gachi meogeosseoyo"


def test_russian_and_ukrainian_use_their_own_letters():
    assert romanize_line("Я тебя люблю, Москва", "ru") == "Ya tebya lyublyu, Moskva"
    assert romanize_line("Ще не вмерла України", "uk") == "Shche ne vmerla Ukrayiny"


def test_nepali_drops_the_unsaid_last_vowel():
    assert romanize_line("म नेपाली हुँ। रेशम फिरिरी", "ne") == "ma nepaali hun. resham phiriri"


def test_a_line_without_the_script_has_no_romanisation():
    assert romanize_line("Hello only", "ko") is None
    assert romanize_line("Bonjour", "fr") is None


def test_lyrics_give_one_entry_per_distinct_line_that_needs_one():
    lines = romanize_lyrics("사랑해요\nYeah yeah\n\n사랑해요\n좋아", "ko")
    assert lines == [
        {"source": "사랑해요", "text": "saranghaeyo"},
        {"source": "좋아", "text": "joa"},
    ]
    assert romanize_lyrics("Hallo wereld", "nl") == []


def test_a_card_front_is_romanised_from_its_reading_or_its_own_letters():
    from app.services.romanization import romanize_card

    assert romanize_card("置", "おく", "ja") == "oku"
    assert romanize_card("사랑", None, "ko") == "sarang"
    assert romanize_card("любовь", None, "ru") == "lyubov"
    # Pinyin is the reading already, and Latin-script languages need nothing.
    assert romanize_card("爱", "ài", "zh") is None
    assert romanize_card("amour", None, "fr") is None
