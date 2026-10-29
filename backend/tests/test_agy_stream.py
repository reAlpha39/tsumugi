import json

import pytest

from app.agy_stream import describe

CID = "0018bed5-d149-453d-a3dd-cce64d893f61"


def step(**fields) -> str:
    return json.dumps({"event": "step_update", "step_update": {"conversation_id": CID, "step_index": 2, **fields}})


def tool(state: str, name: str, parameters: dict, **extra) -> str:
    info = {"name": name, "parameters": parameters, **({"output": extra.pop("output")} if "output" in extra else {})}
    return step(state=state, step_type="tool", tool_name=name, tool_info=info, **extra)


@pytest.mark.parametrize(
    "line",
    [
        json.dumps({"event": "init", "conversation_id": CID, "init": {"cwd": "C:\\a", "tools": ["read_file"]}}),
        step(state="DONE", step_type="user_input"),
        step(state="DONE", step_type="system_message", duration_seconds=0.001),
    ],
)
def test_lines_with_nothing_to_read_are_dropped(line):
    assert describe(line) is None


def test_a_tool_call_is_a_decision_that_names_its_command_path_or_query():
    command = 'Get-ChildItem "D:\\Code\\tools"'
    assert describe(tool("ACTIVE", "run_command", {"CommandLine": command})) == ("tool", f"run_command: {command}", None)
    assert describe(tool("ACTIVE", "read_file", {"Path": "C:\\a\\INSTRUCTIONS.md"})) == (
        "tool",
        "read_file: C:\\a\\INSTRUCTIONS.md",
        None,
    )
    assert describe(tool("ACTIVE", "search_web", {"query": '"GARbro" Hxv4'})) == ("tool", 'search_web: "GARbro" Hxv4', None)


def test_a_tool_call_with_other_parameters_shows_them_compactly():
    line = tool("ACTIVE", "manage_task", {"Action": "kill", "TaskId": "t-51"})
    assert describe(line) == ("tool", "manage_task: Action=kill, TaskId=t-51", None)


def test_a_multi_line_command_shows_its_first_line_and_keeps_the_rest_in_the_detail():
    command = 'python -c "\nwith open(r\'x.dll\', \'rb\') as f:\n    print(f.read(4))"'
    kind, message, data = describe(tool("ACTIVE", "run_command", {"CommandLine": command}))
    assert kind == "tool"
    assert message == 'run_command: python -c " …'
    assert data == {"detail": command}


def test_a_finished_tool_shows_the_first_line_of_its_output_and_the_rest_as_detail():
    output = "Command exited with code 0.\n\nCommand output:\n\r\n    Directory: D:\\Code\\tools\r\n"
    line = tool("DONE", "run_command", {"CommandLine": "dir"}, output=output, duration_seconds=0.395269)
    assert describe(line) == ("output", "run_command done in 0.4 s: Command exited with code 0.", {"detail": output.strip()})


def test_a_finished_tool_with_a_one_line_output_has_no_detail():
    line = tool("DONE", "read_file", {"Path": "a.md"}, output="46 lines, 3674 bytes", duration_seconds=0.035)
    assert describe(line) == ("output", "read_file done in 0.0 s: 46 lines, 3674 bytes", None)


def test_a_failed_tool_says_its_state():
    line = tool("ERROR", "run_command", {"CommandLine": "x"}, output="boom")
    assert describe(line) == ("output", "run_command error: boom", None)


def test_an_agent_turn_shows_its_time_and_tokens():
    usage = {"input_tokens": 30187, "output_tokens": 419, "thinking_tokens": 329, "total_tokens": 30606}
    line = step(state="DONE", step_type="agent_response", duration_seconds=5.7614731, usage=usage)
    assert describe(line) == ("output", "Agent turn, 5.8 s: 30187 tokens in, 419 out, 329 thinking", None)


def test_a_long_detail_is_cut():
    _, message, data = describe(tool("DONE", "run_command", {"CommandLine": "x"}, output="a\n" + "b" * 5000))
    assert message == "run_command: a"
    assert len(data["detail"]) == 4000


def test_the_final_result_says_how_the_agent_ended_and_folds_its_reply():
    reply = "The story scripts for **D.C.5 Future Link** have been extracted.\n\n283 files in dump."
    line = json.dumps({"event": "result", "result": {"conversation_id": CID, "status": "SUCCESS", "response": reply}})
    assert describe(line) == ("output", "Agent finished: SUCCESS", {"detail": reply})


def test_a_result_with_no_reply_has_no_detail():
    line = json.dumps({"event": "result", "result": {"conversation_id": CID, "status": "ERROR"}})
    assert describe(line) == ("output", "Agent finished: ERROR", None)


def test_a_long_reply_is_cut():
    line = json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "r" * 5000}})
    assert len(describe(line)[2]["detail"]) == 4000


@pytest.mark.parametrize("line", ["plain text from agy", '{"type": "init"}', "[1, 2]", '{"event": "unknown"}'])
def test_anything_else_is_kept_as_it_came(line):
    assert describe(line) == ("output", line, None)
