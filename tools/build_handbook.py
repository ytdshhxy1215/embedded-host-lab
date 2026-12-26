"""Build the offline review copy from docs/*.md with markdown-it-py 4.0.0."""
import hashlib
import re
from pathlib import Path

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parents[1]
NAMES = ["README", "01-system", "02-linkage", "03-acceptance", "04-review"]
SECTIONS = ["项目与交付", "系统与协议", "界面与演出", "逐项验收", "阶段评估"]
DOCS = ROOT / "docs"


def render():
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    cases, parts = [], []
    for index, name in enumerate(NAMES):
        source = (DOCS / f"{name}.md").read_text(encoding="utf-8")
        html = md.render(source)
        for i, filename in enumerate(NAMES):
            html = html.replace(f'href="{filename}.md"', f'href="#part{i}"')
        if index == 3:
            groups = re.findall(r"<td>([A-Z]+-\d+)</td>", html)
            for code in groups:
                html = html.replace(f"<td>{code}</td>", f'<td data-code="{code}">{code}</td>')
            cases.extend(groups)
        parts.append(f'<article id="part{index}">{html}</article>')
    if len(cases) != len(set(cases)) or not cases:
        raise ValueError("Missing or duplicate test IDs")
    version = hashlib.sha256(parts[3].encode()).hexdigest()[:12]
    nav = "".join(f'<a href="#part{i}">0{i}　{name}</a>' for i, name in enumerate(SECTIONS))
    page = (DOCS / "handbook.template.html").read_text(encoding="utf-8")
    page = page.replace("{{nav}}", nav).replace("{{content}}", "\n".join(parts))
    page = page.replace("{{version}}", version).replace("{{total}}", str(len(cases)))
    target = ROOT / "ICU-404.html"
    target.write_text(page, encoding="utf-8")
    print(target.name, len(cases), "cases", version)


if __name__ == "__main__":
    render()
