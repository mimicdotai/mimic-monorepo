from types import SimpleNamespace

from app.services.sentence_builder import SavedWord, clean_sentences, join_pieces, pick_words


def _card(word, meaning="meaning", state="review"):
    return SimpleNamespace(front_word=word, meaning=meaning, srs_state=state)


def test_words_still_being_learned_come_first_and_each_once() -> None:
    cards = [_card("旅"), _card("旅"), _card("言い訳", state="learning"), _card("", "x"), _card("頭", "")]
    words = pick_words(cards, seed=1)
    assert [saved.word for saved in words] == ["言い訳", "旅"]


def test_a_round_is_at_most_twelve_words() -> None:
    assert len(pick_words([_card(f"w{i}") for i in range(40)], seed=2)) == 12


def test_pieces_are_joined_the_way_the_language_is_written() -> None:
    assert join_pieces(["私", "は", "旅", "が", "好き"], "ja") == "私は旅が好き"
    assert join_pieces(["Amo", "la", "musica"], "it") == "Amo la musica"


def test_only_playable_sentences_are_kept() -> None:
    words = [SavedWord("旅", "journey"), SavedWord("頭", "head")]
    answer = {
        "sentences": [
            {"pieces": ["私", "は", "旅", "が", "好き", "です。"], "translation": "I like travelling.", "uses": ["旅"]},
            {"pieces": ["はい"], "translation": "Yes.", "uses": ["旅"]},  # too short
            {"pieces": ["今日", "は", "寒い"], "translation": "It is cold today.", "uses": []},  # no saved word
            {"pieces": ["頭", "が", "痛い"], "translation": "", "uses": ["頭"]},  # no translation
            {"pieces": ["頭", "が", "痛い"], "translation": "My head hurts.", "uses": []},  # found in the text
            {"pieces": ["私", "は", "旅", "が", "好き", "です"], "translation": "Again.", "uses": ["旅"]},  # twice
            "nonsense",
        ]
    }
    built = clean_sentences(answer, words, "ja", 5)
    assert [sentence.text for sentence in built] == ["私は旅が好きです", "頭が痛い"]
    assert built[0].pieces[-1] == "です"
    assert [saved.word for saved in built[0].words] == ["旅"]
    assert built[0].romanization and built[0].romanization.startswith("watashi wa tabi")
    assert [saved.word for saved in built[1].words] == ["頭"]


def test_a_broken_answer_gives_nothing() -> None:
    assert clean_sentences(None, [], "ja", 5) == []
    assert clean_sentences({"sentences": "no"}, [], "ja", 5) == []


def test_no_more_than_asked_for() -> None:
    words = [SavedWord("casa", "house")]
    answer = {
        "sentences": [
            {"pieces": ["La", "casa", "è", str(i)], "translation": f"The house is {i}.", "uses": ["casa"]}
            for i in range(6)
        ]
    }
    built = clean_sentences(answer, words, "it", 3)
    assert len(built) == 3 and built[0].romanization is None


def test_a_word_typed_in_english() -> None:
    from app.services.sentence_builder import clean_word_sentence

    made = clean_word_sentence(
        {"word": "水", "reading": "みず", "forms": ["水", "水を", "お水", ""], "sentence": "私は水を見る。", "translation": "I look at the water."},
        "ja",
    )
    assert made.word == "水" and made.reading == "みず"
    assert made.forms == ["水", "水を", "お水"]
    assert made.sentence == "私は水を見る。" and made.romanization.startswith("watashi wa mizu")
    assert clean_word_sentence({"word": ""}, "ja") is None
    assert clean_word_sentence({"word": "水", "sentence": "", "translation": "x"}, "ja") is None
    assert clean_word_sentence("no", "ja") is None


def test_where_the_songs_sing_the_word() -> None:
    from app.services.sentence_builder import lyric_places

    songs = [
        ("a", "Uta", "Kashu", "水を飲んで\n空を見る\n水を飲んで\nお水がほしい\n水の中"),
        ("b", "Sora", "Hito", "空だけ\n青い空"),
        ("c", "Umi", "Dare", "冷たい水"),
    ]
    places = lyric_places(songs, ["水", "お水"], "ja")
    # One line of each song first, then a second line of the first song; never a line twice.
    assert [(place.spotify_track_id, place.line) for place in places] == [
        ("a", "水を飲んで"), ("c", "冷たい水"), ("a", "お水がほしい"),
    ]  # fmt: skip
    assert places[2].found == "お水"


def test_a_spaced_language_matches_whole_words() -> None:
    from app.services.sentence_builder import lyric_places

    songs = [("a", "Canzone", "Artista", "L'acqua è fredda\nUn acquario grande\nBevo acqua, sempre")]
    places = lyric_places(songs, ["acqua"], "it")
    assert [place.line for place in places] == ["L'acqua è fredda", "Bevo acqua, sempre"]


def test_the_sentence_word_by_word() -> None:
    from app.services.sentence_builder import clean_word_sentence

    made = clean_word_sentence(
        {
            "word": "楽しみ", "reading": "たのしみ", "forms": ["楽しみ"],
            "sentence": "明日が楽しみです。", "translation": "I look forward to tomorrow.",
            "words": [
                {"text": "明日", "base": "明日", "reading": "あした", "meaning": "tomorrow"},
                {"text": "が", "base": "が", "reading": "", "meaning": "subject marker"},
                {"text": "楽しみ", "base": "楽しみ", "reading": "たのしみ", "meaning": "looking forward to"},
                {"text": "です。", "meaning": "is (polite)"},
                {"text": "昨日", "base": "昨日", "meaning": "yesterday"},  # not in the sentence
                {"text": "明日", "meaning": ""},  # nothing to say
                "nonsense",
            ],
        },
        "ja",
    )  # fmt: skip
    assert [(word.text, word.base, word.reading) for word in made.words] == [
        ("明日", "明日", "あした"), ("が", "が", None), ("楽しみ", "楽しみ", "たのしみ"), ("です", "です", None),
    ]  # fmt: skip
    assert made.words[0].meaning == "tomorrow"


def test_suggested_sentences_come_word_by_word() -> None:
    words = [SavedWord("旅", "journey")]
    answer = {
        "sentences": [
            {
                "pieces": [
                    {"text": "旅", "base": "旅", "reading": "たび", "meaning": "trip"},
                    {"text": "に", "base": "に", "reading": "", "meaning": "to"},
                    {"text": "行こう", "base": "行く", "reading": "いく", "meaning": "let's go"},
                ],
                "translation": "Let's go on a trip.",
                "uses": ["旅"],
            }
        ]
    }
    built = clean_sentences(answer, words, "ja", 5)
    assert built[0].text == "旅に行こう" and built[0].pieces == ["旅", "に", "行こう"]
    assert [(part.text, part.base, part.reading) for part in built[0].parts] == [
        ("旅", "旅", "たび"), ("に", "に", None), ("行こう", "行く", "いく"),
    ]  # fmt: skip


def test_every_kind_of_sentence_says_what_it_is() -> None:
    from app.services.sentence_builder import DEFAULT_TOPIC, TOPICS

    assert DEFAULT_TOPIC in TOPICS and {"Thoughts", "Grocery store", "Airport"} <= set(TOPICS)
    assert all(hint.strip() for hint in TOPICS.values())
