from app.assistant.tools.base import Tool
from app.core.config import Settings


class ToolRegistry:
    def __init__(self, tools):
        self._tools = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f'duplicate tool: {tool.name}')
            self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def offered(self, settings: Settings) -> list[Tool]:
        return [tool for tool in self._tools.values()
                if tool.group == 'read' or getattr(settings.assistant.groups, tool.group, False)]

    def wire(self, settings: Settings) -> list[dict]:
        return [{'type': 'function', 'function': {'name': tool.name, 'description': tool.description,
                                                  'parameters': tool.parameters}}
                for tool in self.offered(settings)]


def default_registry() -> ToolRegistry:
    from app.assistant.tools.line_edit import line_edit_tools
    from app.assistant.tools.line_repair import line_repair_tools
    from app.assistant.tools.read import read_tools
    from app.assistant.tools.run_control import run_control_tools
    from app.assistant.tools.setup_names import setup_names_tools
    from app.assistant.tools.spot_check import spot_check_tools
    from app.assistant.tools.try_prompt import try_prompt_tools
    return ToolRegistry([*read_tools(), *run_control_tools(), *setup_names_tools(), *line_repair_tools(),
                         *line_edit_tools(),
                         *spot_check_tools(), *try_prompt_tools()])
