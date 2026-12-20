"""Copy the parser driver's relative imports into one editable benchmark directory."""
import re
from pathlib import Path


def copy_parser(source: Path, destination: Path):
    pending = [source / "main.nx"]
    seen = {}
    while pending:
        file = pending.pop().resolve()
        if file.name in seen:
            if seen[file.name] != file:
                raise ValueError(f"duplicate parser fixture name: {file.name}")
            continue
        seen[file.name] = file

        def local(match):
            dependency = file.parent / match[1]
            pending.append(dependency)
            return f"from './{dependency.name}';"

        body = re.sub(r"(?m)(?<=\} )from '(\.[^']+\.nx)';$", local, file.read_text())
        (destination / file.name).write_text(body)
