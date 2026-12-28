"""The mix review takes its colours and fonts from the shared theme, and keeps none of its own."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_review import TEMPLATE, write_zip  # noqa: E402
from pages import theme_css, with_theme  # noqa: E402


def test_the_review_page_uses_the_shared_theme_only():
    source, built = TEMPLATE.read_text(), with_theme(TEMPLATE.read_text())
    assert theme_css() in built and "font-family:Michroma" in built and "function record(" in built
    assert not re.search(r"#[0-9a-fA-F]{6}\b|rgb\(\d|font-family:(?!var)|--(serif|sans):", source)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source.split("<style>")[1].split("</style>")[0])


def test_the_embedded_font_is_not_taken_for_private_text(tmp_path, monkeypatch):
    monkeypatch.setattr("getpass.getuser", lambda: "qzx")
    assert write_zip(tmp_path / "a.zip", "a", "url(data:font/woff2;base64,AAqzxAA)", [])
    assert write_zip(tmp_path / "b.zip", "b", "by qzx", []) is None
