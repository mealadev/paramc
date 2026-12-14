"""Deterministic lexer and recursive-descent parser for .loom configuration files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from paramc.errors import LoomSyntaxError


@dataclass(frozen=True)
class Token:
    kind: str
    value: Any
    line: int
    col: int


@dataclass
class LoomDocument:
    source_path: Path | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    includes: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    param_locations: dict[str, tuple[Path | None, int]] = field(default_factory=dict)


def tokenize(text: str, file_path: str = "<string>") -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(text)
    line = 1
    col = 1

    while i < n:
        ch = text[i]

        # Whitespace
        if ch in " \t\r":
            i += 1
            col += 1
            continue

        if ch == "\n":
            i += 1
            line += 1
            col = 1
            continue

        # Comments
        if ch == "#":
            while i < n and text[i] != "\n":
                i += 1
                col += 1
            continue

        # Single-character punctuation
        if ch in "{}[]=:,":
            tokens.append(Token(ch, ch, line, col))
            i += 1
            col += 1
            continue

        # String literal
        if ch == '"':
            start_line, start_col = line, col
            i += 1
            col += 1
            chars: list[str] = []
            closed = False
            while i < n:
                c = text[i]
                if c == "\\":
                    i += 1
                    col += 1
                    if i >= n:
                        raise LoomSyntaxError("Unterminated escape sequence in string", file_path, start_line, start_col)
                    esc = text[i]
                    escape_map = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r"}
                    chars.append(escape_map.get(esc, esc))
                    i += 1
                    col += 1
                    continue
                if c == '"':
                    closed = True
                    i += 1
                    col += 1
                    break
                if c == "\n":
                    raise LoomSyntaxError("Unterminated string literal", file_path, start_line, start_col)
                chars.append(c)
                i += 1
                col += 1
            if not closed:
                raise LoomSyntaxError("Unterminated string literal", file_path, start_line, start_col)
            tokens.append(Token("STRING", "".join(chars), start_line, start_col))
            continue

        # Numbers (int or float, optional leading minus)
        if ch.isdigit() or (ch == "-" and i + 1 < n and text[i + 1].isdigit()):
            start_line, start_col = line, col
            start = i
            is_float = False
            if ch == "-":
                i += 1
                col += 1
            while i < n and text[i].isdigit():
                i += 1
                col += 1
            if i < n and text[i] == ".":
                is_float = True
                i += 1
                col += 1
                if i >= n or not text[i].isdigit():
                    raise LoomSyntaxError("Invalid float literal", file_path, start_line, start_col)
                while i < n and text[i].isdigit():
                    i += 1
                    col += 1
            if i < n and text[i] in "eE":
                is_float = True
                i += 1
                col += 1
                if i < n and text[i] in "+-":
                    i += 1
                    col += 1
                if i >= n or not text[i].isdigit():
                    raise LoomSyntaxError("Invalid scientific notation literal", file_path, start_line, start_col)
                while i < n and text[i].isdigit():
                    i += 1
                    col += 1
            raw = text[start:i]
            val: int | float = float(raw) if is_float else int(raw)
            tokens.append(Token("NUMBER", val, start_line, start_col))
            continue

        # Identifiers & Booleans
        if ch.isalpha() or ch == "_":
            start_line, start_col = line, col
            start = i
            while i < n and (text[i].isalnum() or text[i] in "_-."):
                i += 1
                col += 1
            ident = text[start:i]
            if ident == "true":
                tokens.append(Token("BOOL", True, start_line, start_col))
            elif ident == "false":
                tokens.append(Token("BOOL", False, start_line, start_col))
            else:
                tokens.append(Token("IDENT", ident, start_line, start_col))
            continue

        raise LoomSyntaxError(f"Unexpected character {ch!r}", file_path, line, col)

    tokens.append(Token("EOF", None, line, col))
    return tokens


class _Parser:
    def __init__(self, tokens: list[Token], file_path: str):
        self.tokens = tokens
        self.file_path = file_path
        self.pos = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def consume(self, kind: str | None = None) -> Token:
        tok = self.current
        if kind is not None and tok.kind != kind:
            raise LoomSyntaxError(
                f"Expected {kind}, got {tok.kind} ({tok.value!r})",
                self.file_path,
                tok.line,
                tok.col,
            )
        self.pos += 1
        return tok

    def parse_document(self, source_path: Path | None = None) -> LoomDocument:
        doc = LoomDocument(source_path=source_path)

        while self.current.kind != "EOF":
            tok = self.consume("IDENT")
            name = tok.value

            if name == "include":
                self.consume("=")
                arr = self.parse_array()
                for item in arr:
                    if not isinstance(item, str):
                        raise LoomSyntaxError(
                            "Elements of 'include' must be string file paths",
                            self.file_path,
                            tok.line,
                            tok.col,
                        )
                    doc.includes.append(item)
            elif name == "meta":
                block = self.parse_block(source_path=source_path, track_locations=False)
                doc.meta.update(block[0])
            elif name == "params":
                block, locs = self.parse_block(source_path=source_path, track_locations=True)
                for k, v in block.items():
                    if k in doc.params:
                        raise LoomSyntaxError(
                            f"Duplicate parameter {k!r} within the same params block",
                            self.file_path,
                            locs[k][1],
                            1,
                        )
                    doc.params[k] = v
                    doc.param_locations[k] = locs[k]
            else:
                raise LoomSyntaxError(
                    f"Unknown top-level directive or block {name!r}; expected 'meta', 'include', or 'params'",
                    self.file_path,
                    tok.line,
                    tok.col,
                )

            if self.current.kind == ",":
                self.consume(",")

        return doc

    def parse_block(
        self,
        source_path: Path | None = None,
        track_locations: bool = False,
    ) -> tuple[dict[str, Any], dict[str, tuple[Path | None, int]]]:
        self.consume("{")
        entries: dict[str, Any] = {}
        locations: dict[str, tuple[Path | None, int]] = {}

        while self.current.kind != "}":
            if self.current.kind == "EOF":
                raise LoomSyntaxError("Unclosed block '{'", self.file_path, self.current.line, self.current.col)
            key_tok = self.consume("IDENT")
            if key_tok.value in entries:
                raise LoomSyntaxError(
                    f"Duplicate parameter {key_tok.value!r} within the same block",
                    self.file_path,
                    key_tok.line,
                    key_tok.col,
                )
            self.consume("=")
            val = self.parse_value()
            entries[key_tok.value] = val
            if track_locations:
                locations[key_tok.value] = (source_path, key_tok.line)
            if self.current.kind == ",":
                self.consume(",")

        self.consume("}")
        return entries, locations

    def parse_array(self) -> list[Any]:
        self.consume("[")
        items: list[Any] = []
        while self.current.kind != "]":
            if self.current.kind == "EOF":
                raise LoomSyntaxError("Unclosed array '['", self.file_path, self.current.line, self.current.col)
            items.append(self.parse_value())
            if self.current.kind == ",":
                self.consume(",")
            elif self.current.kind != "]":
                raise LoomSyntaxError(
                    f"Expected ',' or ']' in array, got {self.current.kind}",
                    self.file_path,
                    self.current.line,
                    self.current.col,
                )
        self.consume("]")
        return items

    def parse_value(self) -> Any:
        tok = self.current
        if tok.kind in ("STRING", "NUMBER", "BOOL"):
            self.consume()
            return tok.value
        if tok.kind == "[":
            return self.parse_array()
        raise LoomSyntaxError(
            f"Expected literal value (string, number, bool, or array), got {tok.kind}",
            self.file_path,
            tok.line,
            tok.col,
        )


def parse_loom_text(text: str, file_path: str = "<string>", source_path: Path | None = None) -> LoomDocument:
    tokens = tokenize(text, file_path=file_path)
    parser = _Parser(tokens, file_path=file_path)
    return parser.parse_document(source_path=source_path)


def parse_loom_file(path: str | Path) -> LoomDocument:
    p = Path(path).resolve()
    text = p.read_text(encoding="utf-8")
    return parse_loom_text(text, file_path=str(p), source_path=p)
