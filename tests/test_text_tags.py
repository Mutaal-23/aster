from aster.engine.text_tags import (
    REGISTERS,
    parse,
    sfx_to_speech,
    split_clauses,
)


def test_register_tag_removed_and_used():
    parsed = parse("[intimate] come here.")
    assert parsed.text == "come here."
    assert parsed.register == "intimate"
    assert parsed.length_scale > REGISTERS["casual"]


def test_unknown_tag_dropped():
    parsed = parse("[nonsense] fine.")
    assert parsed.text == "fine."
    assert parsed.register == "casual"


def test_sfx_extracted():
    parsed = parse("【sigh】 rough day.")
    assert parsed.sfx == ["sigh"]
    assert parsed.text == "rough day."
    assert "…" in sfx_to_speech(parsed.sfx)


def test_markdown_stripped():
    parsed = parse("**bold** and `code` and __under__")
    assert "*" not in parsed.text and "`" not in parsed.text
    assert parsed.markdown == 2


def test_split_clauses_keeps_short_sentences_together():
    chunks = split_clauses("Hey. Long day? Tell me.")
    assert len(chunks) == 1
    assert chunks[0] == "Hey. Long day? Tell me."


def test_split_clauses_breaks_long_text():
    text = "a " * 200
    chunks = split_clauses(text.strip(), max_len=60)
    assert len(chunks) > 1
    assert all(len(c) <= 70 for c in chunks)


def test_empty_text_has_no_clauses():
    assert split_clauses("   ") == []
