"""把录屏讲解稿和引用的源码片段合成单文件，离线双击即可排练。"""
from html import escape
from pathlib import Path
import re
from textwrap import dedent
from urllib.parse import unquote

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
HOST = ROOT / "嵌入式上位机实训起步包12.23" / "03_上位机最小工程底座"


def build():
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    article = md.render((DOCS / "05-code-walkthrough.md").read_text(encoding="utf8"))
    sections, samples = [], {}
    labels = ("录屏讲稿", "通信与界面", "报警判定", "机械臂控制", "演出与查库", "录前核对")

    def heading(match):
        title = match[1]
        ident = "section" + str(len(sections))
        number = title.split("　", 1)[0]
        sections.append(f'<a href="#{ident}">{number} {labels[len(sections)]}</a>')
        return f'<h2 id="{ident}">{title}</h2>'

    def snippet(match):
        link, start, end, label = match.groups()
        path = (DOCS / unquote(link)).resolve()
        a, b = int(start), int(end)
        if path.parent != HOST or path.suffix != ".py" or label != f"{path.name} {a}–{b}":
            raise ValueError(f"请检查源码链接 {label}")
        lines = path.read_text(encoding="utf8").splitlines()
        if not 1 <= a <= b <= len(lines):
            raise ValueError(f"源码范围已改变 {label}")
        key = f"{path.stem}-{a}-{b}"
        if key not in samples:
            part = dedent("\n".join(lines[a-1:b]))
            rows = []
            for i, line in enumerate(part.split("\n"), a):
                css = ' class="note"' if line.lstrip().startswith("#") else ""
                rows.append(f'<div{css}><i>{i}</i><code>{escape(line)}</code></div>')
            samples[key] = "".join(rows)
        return f'<button class="jump" data-id="{key}" aria-haspopup="dialog">{label}</button>'

    article = re.sub(r"<h2>(.*?)</h2>", heading, article)
    article = re.sub(r'<a href="([^"]+\.py)#L(\d+)-L(\d+)">([^<]+)</a>', snippet, article)
    if "<a href=" in article or not samples:
        raise ValueError("有未转换的源码引用，请核对讲解稿。")
    article = article.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
    templates = "".join(f'<template id="{key}">{code}</template>' for key, code in samples.items())
    html = (DOCS / "walkthrough.template.html").read_text(encoding="utf8")
    html = html.replace("{{nav}}", "".join(sections)).replace("{{article}}", article)
    target = ROOT / "ICU-404-代码讲解.html"
    target.write_text(html.replace("{{samples}}", templates), encoding="utf8")
    print(f"已生成 {target.name}，共 {len(sections)} 节、{len(samples)} 处独立源码片段。")


if __name__ == "__main__":
    build()
