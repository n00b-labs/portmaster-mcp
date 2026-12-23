"""The recorder must start without a window and without the packages of the virtual environment."""

import ast
import struct
import subprocess
from pathlib import Path

from portmaster_mcp import __main__, api, history


def test_it_is_started_by_a_program_without_a_console():
    exe, *_, script = __main__.recorder_command()
    data = Path(exe).read_bytes()
    header = struct.unpack_from("<I", data, 60)[0]
    assert struct.unpack_from("<H", data, header + 92)[0] == 2  # 2 = window program, 3 = console program
    assert Path(script).is_file()
    assert len(subprocess.list2cmdline(__main__.recorder_command())) <= 260  # the limit of the Run key


def test_it_needs_only_the_standard_library():
    import sys

    for module in (api, history):
        for node in ast.walk(ast.parse(Path(module.__file__).read_text("utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            assert all(n.split(".")[0] in sys.stdlib_module_names for n in names), names
