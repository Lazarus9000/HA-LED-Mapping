"""Settings of the effects, found in the effect scripts themselves.

A setting is a plain value given a name at the top of an effect, before its functions,
classes and loops, like

    starColor = (150, 220, 255)      #warm yellow-white
    starSize = 4                     #radius of the twinkling stars in pixels

The comment on the line (or the comment lines just above it) becomes the description.
Names in CAPITALS are left out, they are constants and not meant to be changed.

Saved values are put into a copy of the script when the effect starts, in place of the
values written in it. The script itself is never changed.
"""
import ast
import io
import json
import tokenize
from pathlib import Path

# Where a setting section ends: the first of these at the top level of the script
_END_OF_SETTINGS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.For, ast.While,
                    ast.If, ast.With, ast.Try)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_color(value) -> bool:
    return (isinstance(value, (tuple, list)) and len(value) == 3
            and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in value))


def _kind(value) -> str | None:
    """What sort of input a value gets in the web page, or None when it gets none."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "text"
    if _is_color(value):
        return "color"
    if isinstance(value, (tuple, list)) and value and all(_is_color(c) for c in value):
        return "colors"
    if isinstance(value, (tuple, list)) and value and all(_is_number(c) for c in value):
        return "numbers"
    return None


def _comments(source: str) -> tuple[dict[int, str], set[int]]:
    """Comment text per line number, and the lines that hold nothing but a comment."""
    found, alone = {}, set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                found[token.start[0]] = token.string.lstrip("#").strip()
                if not token.line[:token.start[1]].strip():
                    alone.add(token.start[0])
    except (tokenize.TokenError, SyntaxError):
        pass
    return found, alone


def _settings_nodes(source: str):
    """The assignments that are settings, with their names and values."""
    tree = ast.parse(source)
    # Names the script changes with += and the like are running state, not settings
    changed = {node.target.id for node in ast.walk(tree)
               if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name)}
    for node in tree.body:
        if isinstance(node, _END_OF_SETTINGS):
            break
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        name = node.targets[0].id
        if name.isupper() or name.startswith("_") or name in changed:
            continue
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, SyntaxError, TypeError):
            continue
        if _kind(value) is None:
            continue
        yield node, name, value


def find_settings(script: Path) -> list[dict]:
    """The settings of an effect script, in the order they are written."""
    try:
        source = script.read_text(encoding="utf-8")
        nodes = list(_settings_nodes(source))
    except (OSError, SyntaxError, ValueError):
        return []
    comments, alone = _comments(source)
    settings = []
    for node, name, value in nodes:
        description = comments.get(node.lineno, "")
        if not description:
            # Comment lines just above, like "#Letter colors, used in turn (...)"
            line, above = node.lineno - 1, []
            while line in alone and not comments[line].lower().startswith("change these"):
                above.insert(0, comments[line])
                line -= 1
            description = " ".join(above)
        settings.append({"name": name, "kind": _kind(value), "default": value,
                         "description": description})
    return settings


def check_value(kind: str, default, value):
    """The value from the web page in the same form as the default, or ValueError."""
    if kind == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError("must be on or off")
    if kind == "int":
        if isinstance(value, bool) or not _is_number(value) or float(value) != int(value):
            raise ValueError("must be a whole number")
        return int(value)
    if kind == "float":
        if isinstance(value, bool) or not _is_number(value):
            raise ValueError("must be a number")
        return float(value)
    if kind == "text":
        if not isinstance(value, str):
            raise ValueError("must be text")
        return value
    same = tuple if isinstance(default, tuple) else list
    if not isinstance(value, list) or len(value) != len(default):
        raise ValueError(f"must have {len(default)} values")
    if kind == "color":
        if not _is_color(value):
            raise ValueError("must be a color")
        return same(int(c) for c in value)
    if kind == "colors":
        return same(check_value("color", d, list(v) if isinstance(v, (list, tuple)) else v)
                    for d, v in zip(default, value))
    if kind == "numbers":
        return same(check_value("int" if isinstance(d, int) else "float", d, v)
                    for d, v in zip(default, value))
    raise ValueError("unknown kind of setting")


def apply_settings(source: str, values: dict) -> str:
    """The script with the saved values written in place of its own."""
    changes = [(node, values[name]) for node, name, _ in _settings_nodes(source) if name in values]
    # ast counts columns in UTF-8 bytes, so æ, ø and å count double: work on bytes
    lines = source.encode("utf-8").splitlines(keepends=True)
    # From the bottom up, so earlier replacements do not move later ones
    for node, value in sorted(changes, key=lambda c: (c[0].value.lineno, c[0].value.col_offset), reverse=True):
        v = node.value
        start, end = v.lineno - 1, v.end_lineno - 1
        before = lines[start][:v.col_offset]
        after = lines[end][v.end_col_offset:]
        lines[start:end + 1] = [before + repr(value).encode("utf-8") + after]
    return b"".join(lines).decode("utf-8")


class SettingsStore:
    """Saved values per effect, in one JSON file."""

    def __init__(self, path: Path):
        self.path = path

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def saved(self, effect: str, settings: list[dict]) -> dict:
        """The saved values that still fit the effect as it is written now."""
        stored = self._load().get(effect, {})
        values = {}
        for setting in settings:
            if setting["name"] in stored:
                try:
                    value = check_value(setting["kind"], setting["default"], stored[setting["name"]])
                except ValueError:
                    continue
                if value != setting["default"]:
                    values[setting["name"]] = value
        return values

    def save(self, effect: str, values: dict) -> None:
        data = self._load()
        if values:
            data[effect] = values
        else:
            data.pop(effect, None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
