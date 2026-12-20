"""Activate optional comparison tools before timing starts."""
import os
import sys

NODE = "node@26.15.1"
TOOLS = {
    "go": ("go@1.26.12",),
    "node": (NODE,),
    "typescript": ("npm:typescript@5.9.3", NODE),
    "csharp": ("dotnet@10.0.405",),
    "java": ("java@graalvm-community-25.0.2",),
}


def mise_tools(languages):
    return list(dict.fromkeys(tool for lang in languages for tool in TOOLS.get(lang, ())))


def activate(languages):
    tools = mise_tools(languages)
    if tools:
        flags = [arg for arg in sys.argv[1:] if arg != "--mise"]
        os.execvp("mise", ["mise", "exec", *tools, "--", "python3", "-B", sys.argv[0], *flags])
