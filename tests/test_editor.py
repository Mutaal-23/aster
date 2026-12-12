from aster.engine.editor import edit


def test_strips_owner_banned_phrases():
    result = edit("As an AI, I'd be happy to help you here. Let's dive in!")
    assert "as an ai" not in result.text.lower()
    assert "let's dive in" not in result.text.lower()
    assert any(r.startswith("banned:") for r in result.reasons)


def test_drops_day_to_day_apology():
    result = edit("I'm so sorry for the confusion. The answer is 42.")
    assert "sorry" not in result.text.lower()
    assert "42" in result.text
    assert "apology" in result.reasons


def test_emoji_collapsed_to_one_allowed():
    result = edit("sure 😀😀😀 nice 👀")
    assert result.text.count("😀") == 0
    assert "👀" in result.text
    assert "emoji" in result.reasons


def test_bullets_flattened_in_chat():
    result = edit("Steps:\n- one\n- two\n- three")
    assert "- one" not in result.text
    assert "one, two, three" in result.text
    assert "bullets" in result.reasons


def test_length_is_clamped_on_sentence_boundary():
    text = "One two three. " * 20
    result = edit(text, max_words=12)
    assert len(result.text.split()) <= 12
    assert result.text.endswith(".")
    assert "length" in result.reasons


def test_clean_text_untouched():
    text = "Rough. Leave the code alone tonight, we'll fix it tomorrow."
    result = edit(text)
    assert result.text == text
    assert not result.changed
