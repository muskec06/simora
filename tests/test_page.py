# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The page is served as one file joined from simora/web/page/."""
import re

from simora.serve import WEB, page


def test_the_page_joins_every_part_once():
    parts = re.findall(r"(?m)^@@include (\S+)$", WEB.read_text())
    on_disk = {p.relative_to(WEB.parent).as_posix() for d in ("page", "vendor") for p in (WEB.parent / d).rglob("*")
               if p.is_file() and p.name != "LICENSE"}
    assert set(parts) == on_disk and len(parts) == len(on_disk)
    text = page()
    assert "@@include" not in text
    assert text[:text.index("<body>")].count("</head>") == 1   # the servers mark the first <body>: the page's own, not a script's
    for f in parts:
        assert (WEB.parent / f).read_text() in text


def test_the_page_names_no_other_server():
    """Nothing is loaded from elsewhere: every src and href is inside the page (checks/web_page.py journey sees the requests)."""
    assert re.findall(r"""<(?:script|link|img|iframe)[^>]*(?:src|href)=["'](https?:[^"']*)""", page()) == []
    assert not re.search(r"@import|url\(['\"]?https?:", "".join(re.findall(r"(?s)<style>.*?</style>", page())))
