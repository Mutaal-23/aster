from aster.engine.toolcall import parse_tool_call, strip_tool_call


def test_parses_bare_json():
    call = parse_tool_call('{"tool": "system.status", "args": {}}')
    assert call is not None
    assert call.name == "system.status"
    assert call.args == {}


def test_parses_fenced_json_with_prose_around():
    text = 'Let me check.\n```json\n{"tool": "memory.recall", "args": {"query": "build"}}\n```'
    call = parse_tool_call(text)
    assert call is not None
    assert call.name == "memory.recall"
    assert call.args == {"query": "build"}
    assert "```" not in strip_tool_call(text)


def test_accepts_arguments_key_and_string_args():
    call = parse_tool_call('{"name": "memory.remember", "arguments": "{\\"key\\": \\"a\\", \\"value\\": \\"b\\"}"}')
    assert call is not None
    assert call.args == {"key": "a", "value": "b"}


def test_rejects_non_tool_json_and_plain_text():
    assert parse_tool_call('{"foo": 1}') is None
    assert parse_tool_call("just talking") is None
    assert parse_tool_call("") is None
