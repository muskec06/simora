# Phase 4 / 05d — Split the page

**Goal:** a session can change one topic of simora/web/index.html (1802 lines, 150 KB) without loading the whole file.

**To do**
- One served file for the user: the server joins the parts, no build tool.
- Pure move, as in 05a: compare the definitions before and after with `ast.dump`, keep old import paths working.

**Done when:** check.sh is green and `checks/web_page.py` (needs a browser) passes as before.

**Out of scope:** new features, style changes, other files.
