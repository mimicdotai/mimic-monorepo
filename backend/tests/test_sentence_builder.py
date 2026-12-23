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
