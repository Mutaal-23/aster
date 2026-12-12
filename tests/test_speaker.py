from aster.engine.audio import Speaker
from aster.engine.text_tags import ParsedText


class FakeSynth:
    def __init__(self):
        self.seen = []

    def synthesize(self, parsed: ParsedText):
        self.seen.append(parsed.text)
        return b"RIFF" + b"0" * 40


def test_clauses_are_spoken_in_order():
    synth = FakeSynth()
    played = []
    speaker = Speaker(synth, player=played.append, min_chars=5)
    speaker.feed("Hey there. ")
    speaker.feed("Long day? ")
    speaker.feed("Tell me.")
    speaker.close()
    speaker.wait(5)
    assert synth.seen == ["Hey there.", "Long day?", "Tell me."]
    assert len(played) == 3


def test_partial_clause_is_flushed_at_close():
    synth = FakeSynth()
    speaker = Speaker(synth, player=lambda d: None, min_chars=50)
    speaker.feed("no full stop here")
    speaker.close()
    speaker.wait(5)
    assert synth.seen == ["no full stop here"]
