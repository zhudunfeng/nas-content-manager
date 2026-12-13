"""与Go执行端一致地压缩固定内嵌桥接，保持JSON标准输入协议。"""
from __future__ import annotations

import base64
import zlib


def compact_fixed_bridge_source(source: str) -> str:
    """删除字符串外注释与独立单行文档字符串，跨行字符串一律保留原文。"""
    lines: list[str] = source.split("\n")
    if any(line.count(quote) % 2 for line in lines for quote in ('"""', "'''")):
        return source
    result: list[str] = []
    for line in lines:
        text: str = line.strip()
        standalone: bool = len(text) >= 6 and any(text.startswith(quote) and text.endswith(quote) for quote in ('"""', "'''"))
        result.append("" if text.startswith("#") or standalone else compact_fixed_bridge_line(line))
    return "\n".join(result)


def compact_fixed_bridge_line(line: str) -> str:
    """逐字符移除字符串外注释，保留引号、转义和原行号。"""
    quote: str = ""
    escaped: bool = False
    for index, char in enumerate(line):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
        elif char in ('"', "'"):
            quote = char
        elif char == "#":
            return line[:index].rstrip(" \t\r")
    return line


def fixed_bridge_program(source: str) -> str:
    """优先生成兼容旧版的base64程序，必要时使用无引号转义的base85程序。"""
    packed: bytes = zlib.compress(compact_fixed_bridge_source(source).encode("utf-8"), 9)
    program: str = "import base64,zlib;exec(zlib.decompress(base64.b64decode('" + base64.b64encode(packed).decode("ascii") + "')))"
    if len(program) > 22000:
        encoded: str = base64.b85encode(packed).decode("ascii")
        program = "import base64,zlib;exec(zlib.decompress(base64.b85decode('" + encoded + "')))"
    if len(program) > 24000:
        raise ValueError("固定插件程序超过Windows命令预算")
    return program
