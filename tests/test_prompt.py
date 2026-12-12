from aster.engine.prompt import HARD_RULES, PromptContext, build_messages, system_block
from aster.engine.state import Mood


def test_system_block_layers_in_order():
    ctx = PromptContext(
        persona_card="You are Maren.",
        mood=Mood(),
        facts={"editor": "nvim", "timezone": "Asia/Karachi"},
        tasks=[{"goal": "ship prototype", "next_step": "wire lanes"}],
        scene="late night",
        max_words=60,
    )
    block = system_block(ctx)
    assert block.index("You are Maren.") < block.index("[state]")
    assert block.index("[state]") < block.index("[what you know about him]")
    assert block.index("[open work]") < block.index(HARD_RULES)
    assert "nvim" in block and "wire lanes" in block
    assert "Length follows the moment" in block.rstrip()
    assert "no padding" in block


def test_facts_are_capped():
    ctx = PromptContext(facts={f"k{i}": "v" for i in range(50)})
    assert system_block(ctx).count("- k") == 20


def test_messages_append_user_once():
    history = [{"role": "user", "text": "hey"}]
    msgs = build_messages(history, "hey")
    assert len(msgs) == 1
    msgs = build_messages(history, "again")
    assert msgs[-1] == {"role": "user", "content": "again"}


def test_anchors_sit_before_hard_rules():
    ctx = PromptContext(
        persona_card="You are Maren.\n\n[how you actually sound]\nYou: yo\nMaren: Nice.",
        mood=Mood(),
        max_words=60,
    )
    block = system_block(ctx)
    assert "[how you actually sound]" in block
    assert block.index("[how you actually sound]") < block.index(HARD_RULES)
