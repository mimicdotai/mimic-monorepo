"""A song's words and its romanisation are asked for at the same moment."""

from concurrent.futures import ThreadPoolExecutor

from app.services.lyric_tokens import tokenize_lyrics

LINES = "\n".join(
    ["大きな声で呼んでみたよ", "力を抜いて聞いててよ", "二秒前の静かな光", "夜が明けるまで歩いた"] * 20
)


def test_many_requests_can_split_japanese_lines_at_once():
    expected = tokenize_lyrics(LINES, "ja")

    with ThreadPoolExecutor(max_workers=12) as pool:
        answers = list(pool.map(lambda _: tokenize_lyrics(LINES, "ja"), range(60)))

    assert all(answer == expected for answer in answers)
    assert any(token["kind"] for line in expected for token in line["tokens"])
