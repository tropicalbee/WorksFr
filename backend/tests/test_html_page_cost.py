import subprocess
import sys

import pytest

from app.extract.blocks import RawBlock
from app.extract.html_page import parse_html_blocks


@pytest.mark.parametrize("kind", ["class", "depth", "depth_prefix"])
def test_hostile_html_finishes_quickly(kind: str) -> None:
    script = """
import sys, time
from app.extract.html_page import parse_html_blocks
if sys.argv[1] == 'class':
    page = ('<div class="' + 'x ' * 50000 + '">' + '<p>hello world</p>' * 10000
            + '</div><pre>print(1)</pre>')
elif sys.argv[1] == 'depth':
    page = '<blockquote>' * 1000 + 'word ' * 40000 + '</blockquote>' * 1000 + '<pre>print(1)</pre>'
else:
    page = '<blockquote>x' * 1000 + 'word ' * 40000 + '</blockquote>' * 1000 + '<pre>print(1)</pre>'
start = time.perf_counter()
parse_html_blocks(page)
print(time.perf_counter() - start)
"""
    try:
        result = subprocess.run(
            [sys.executable, "-c", script, kind],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"{kind} exceeded 20 seconds")
    assert float(result.stdout.strip()) < 2


def test_navigation_chrome_and_code_blocks() -> None:
    page = """<nav><p>Skip</p><pre>skip()</pre></nav>
    <div class="sidebar"><p>Skip too</p><pre>skip2()</pre></div>
    <p>First paragraph.</p><p>Second <b>paragraph.</b></p>
    <pre><code class="language-python">print(1)</code></pre>
    <blockquote>Before <pre>print(2)</pre> after</blockquote>
    <ul><li><p>List text</p></li></ul><pre>print(3)</pre>"""
    assert parse_html_blocks(page) == [
        RawBlock(text="print(1)", hint="python", context="First paragraph.\n\nSecond paragraph."),
        RawBlock(text="print(2)", context="Before print(2) after"),
        RawBlock(text="print(3)", context="List text"),
    ]
