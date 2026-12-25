"""Render the small set of block formats used in a HalfBlue answer."""
import re
from textwrap import dedent

from markdown_it import MarkdownIt

from .reply_writing import reply_emphasis


# Only block structure is Markdown. Text from OCR and quoted material can
# contain links, HTML, images or code and must not turn into active elements.
_BLOCKS = MarkdownIt("zero").enable(["list", "table"])
_LITERAL_BULLET = re.compile(r"^([ \t\u3000\u00a0]*)•(?:[ \t\u3000\u00a0]+|$)")
_FIELD = re.compile(
    r"^(行程|时间|拍摄目标|现场确认|材料约定|机位|拍摄时段|日落时间|日落方位|总云量|降水概率|设备与档位)"
    r"(?:\t+|　+| {2,})(\S.*)$"
)


def _format_field_runs(lines):
    # Recover only recognizable adjacent planner rows, leaving quotations and
    # lone or unrelated whitespace alone.
    i = 0
    while i < len(lines):
        end = i
        rows = []
        while end < len(lines) and (field := _FIELD.fullmatch(lines[end])):
            rows.append(field.groups())
            end += 1
        if len({key for key, _ in rows}) >= 2:
            lines[i:end] = [f"- {key}：{value}" for key, value in rows]
            if end < len(lines) and lines[end].strip():
                lines.insert(end, "")
        i = max(i + 1, end)


def _markdown_bullet(match):
    indent = match[1].replace("　", "  ").replace("\u00a0", " ")
    return indent + "- "


def reply_layout(text: str, *, opening: bool = False, field_rows: bool = True,
                 multiple_emphasis: bool = False) -> tuple[str, str]:
    """Return clipboard Markdown and escaped, semantic HTML for the same reply."""
    lines = [_LITERAL_BULLET.sub(_markdown_bullet, line) for line in text.splitlines()]
    if field_rows:
        _format_field_runs(lines)
    tokens = _BLOCKS.parse("\n".join(lines))
    markup = []
    next_numbers = []
    emphasized = False
    for i, token in enumerate(tokens):
        kind = token.type
        if kind == "inline":
            content = "\n".join(line.strip() for line in token.content.splitlines())
            _, inline = reply_emphasis(content, multiple_emphasis=multiple_emphasis)
            if emphasized and not multiple_emphasis:
                inline = inline.replace("<strong>", "").replace("</strong>", "")
            emphasized |= "<strong>" in inline
            markup.append(inline)
            continue
        if kind in ("ordered_list_open", "bullet_list_open"):
            if not next_numbers:
                first, end = token.map
                # Retain the author's Markdown markers and relative nesting in the copy.
                lines[first:end] = dedent("\n".join(lines[first:end])).split("\n")
            next_numbers.append(int(token.attrs.get("start", 1)) if token.tag == "ol" else None)
            token.attrSet("role", "list")
        elif kind in ("ordered_list_close", "bullet_list_close"):
            next_numbers.pop()
        elif kind == "list_item_open":
            number = next_numbers[-1]
            marker = "•" if number is None else f"{number}."
            if number is not None:
                next_numbers[-1] += 1
            markup.append(_BLOCKS.renderer.renderToken(tokens, i, _BLOCKS.options, {}))
            markup.append(f'<span class="chat-list-marker" aria-hidden="true">{marker}</span>'
                          '<div class="chat-list-content">')
            continue
        elif kind == "list_item_close":
            markup.append("</div>")
        elif kind == "paragraph_open" and not next_numbers:
            for row in range(*token.map):
                lines[row] = lines[row].strip()
            if opening:
                token.attrSet("class", "chat-plan-summary")
        elif kind == "table_open":
            markup.append('<div class="chat-reply-table">')
        elif kind == "th_open":
            token.attrSet("scope", "col")
        markup.append(_BLOCKS.renderer.renderToken(tokens, i, _BLOCKS.options, {}))
        if kind == "table_close":
            markup.append("</div>")
    clipboard, _ = reply_emphasis("\n".join(lines))
    return clipboard, "".join(markup)


def metrics_markdown(metrics: tuple[tuple[str, str], ...]) -> str:
    def cell(value):
        return " ".join(value.splitlines()).replace("\\", "\\\\").replace("|", "\\|")

    return "\n".join(["| 项目 | 内容 |", "| --- | --- |",
                      *(f"| {cell(label)} | {cell(value)} |" for label, value in metrics)])
