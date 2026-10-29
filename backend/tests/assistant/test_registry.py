import pytest
from app.assistant.registry import ToolRegistry, default_registry
from app.assistant.tools.base import Tool
from app.core.config import Settings


def tool(name, group='read'):
    return Tool(name=name, group=group, label=name, description='description', parameters={'type': 'object', 'properties': {}}, run=lambda env, args: None)


def test_duplicate_names_refused():
    with pytest.raises(ValueError): ToolRegistry([tool('same'), tool('same')])


def test_read_always_offered_and_groups_follow_switches():
    registry = ToolRegistry([tool('read'), tool('run', 'run_control'), tool('try', 'try_prompt')])
    settings = Settings()
    settings.assistant.groups.run_control = False
    assert [t.name for t in registry.offered(settings)] == ['read', 'try']
    assert registry.get('run').name == 'run'
    assert registry.get('missing') is None
    settings.assistant.groups.run_control = True
    assert [t.name for t in registry.offered(settings)] == ['read', 'run', 'try']


def test_wire_shape_is_openai_function_tools():
    assert ToolRegistry([tool('find')]).wire(Settings()) == [{'type': 'function', 'function': {'name': 'find', 'description': 'description', 'parameters': {'type': 'object', 'properties': {}}}}]


def test_every_writing_tool_requires_reason_in_its_schema():
    for t in default_registry().offered(Settings()):
        if t.writes:
            assert 'reason' in t.parameters['required']
            assert t.parameters['properties']['reason']['type'] == 'string'
