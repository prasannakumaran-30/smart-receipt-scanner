"""Structural checks on the frontend.

These do not need a browser. They guard the handful of things that broke
silently during the UI build and would break silently again: a chart
mark wearing a category's colour, a control with no focus style, a page
with no skip link, an aria-label that hides the visible text from screen
readers.

The deeper audit (axe-core in headless Chrome) is a manual step -- see
docs/Testing.md -- because it needs Node and a browser. What's here is
the subset that can run anywhere pytest runs, so CI catches a
regression even on a machine with no Chrome.
"""
import os
import re

import pytest

FRONTEND = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend"
)
PAGES = ("index.html", "scan.html", "analytics.html")


def read(name):
    with open(os.path.join(FRONTEND, name), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def css():
    return read("style.css")


# --- Colour tokens ------------------------------------------------------


def test_series_palette_has_all_eight_slots(css):
    """The categorical ramp is fixed at eight, one per category."""
    for i in range(1, 9):
        assert f"--series-{i}:" in css, f"--series-{i} is missing"


def test_accent_is_not_a_category_colour(css):
    """The accent must never equal a series hue.

    An earlier theme's accent sat ~5 dE from series-1 (Food) for normal
    vision -- far below the 15 dE floor -- so chart bars painted with it
    read as that category. The neon accent is measured at 23.8 dE from
    the nearest series hue (Utilities); this test guards the cheap half
    of that, which is that the two tokens never collapse onto one value.
    """
    for block in re.findall(r":root\s*\{(.*?)\n\s*\}", css, re.S):
        accent = re.search(r"--accent:\s*(#[0-9a-fA-F]{3,8})", block)
        if not accent:
            continue
        series = re.findall(r"--series-\d:\s*(#[0-9a-fA-F]{3,8})", block)
        assert series, "a :root block defines --accent but no series ramp"
        assert accent.group(1).lower() not in [c.lower() for c in series], (
            f"--accent {accent.group(1)} is also a series colour"
        )


def test_rule_tiers_are_both_defined(css):
    """--rule is a decorative hairline; --rule-strong carries meaning."""
    assert "--rule:" in css
    assert "--rule-strong:" in css


# --- Focus visibility ---------------------------------------------------


def test_focus_visible_style_exists(css):
    assert ":focus-visible" in css, "no focus-visible style -- keyboard users get no ring"
    assert "--focus" in css, "focus ring should use the --focus token"


def test_focus_rule_covers_tabindex_elements(css):
    """The dropzone is a div with tabindex, not a button.

    It gets its ring from the shared :focus-visible rule rather than a
    selector of its own, so that rule has to keep matching [tabindex].
    """
    rule = re.search(r":where\(([^)]*)\):focus-visible", css)
    assert rule, "no shared :focus-visible rule"
    assert "[tabindex]" in rule.group(1), (
        "the shared focus rule must match [tabindex] or the dropzone loses its ring"
    )


# --- Per-page structure -------------------------------------------------


@pytest.mark.parametrize("page", PAGES)
def test_page_has_a_skip_link(page):
    html = read(page)
    assert 'class="skip-link"' in html, f"{page} has no skip link"
    assert 'href="#main"' in html, f"{page} skip link does not target #main"
    assert 'id="main"' in html, f"{page} has no #main landmark to skip to"


@pytest.mark.parametrize("page", PAGES)
def test_page_declares_a_language(page):
    assert '<html lang="en">' in read(page)


@pytest.mark.parametrize("page", PAGES)
def test_page_has_a_viewport_meta(page):
    assert 'name="viewport"' in read(page)


def test_dropzone_does_not_override_its_visible_name():
    """aria-label on the dropzone hid its visible text from screen readers.

    axe flags this as label-content-name-mismatch: the accessible name
    must contain the visible text, so use aria-describedby for the hint
    rather than replacing the whole name.
    """
    html = read("scan.html")
    dropzone = re.search(r'<div id="dropzone".*?>', html, re.S)
    assert dropzone, "dropzone element not found"
    assert "aria-label" not in dropzone.group(0), (
        "aria-label on the dropzone hides its visible text from screen readers; "
        "use aria-describedby"
    )


def test_range_chips_expose_pressed_state():
    """Class-only state is invisible to assistive tech."""
    html = read("analytics.html")
    chips = re.findall(r'<button class="chip[^"]*" data-range="[^"]+"[^>]*>', html)
    assert len(chips) == 4, f"expected 4 range chips, found {len(chips)}"
    for chip in chips:
        assert "aria-pressed" in chip, f"chip missing aria-pressed: {chip}"


def test_actions_column_header_is_labelled():
    """An empty <th> is an axe violation; it needs a screen-reader label."""
    html = read("analytics.html")
    assert "<th><span class=\"sr-only\">Actions</span></th>" in html


# --- Empty and loading states -------------------------------------------


def test_analytics_has_both_empty_states():
    """Nothing-scanned and nothing-matching-the-filter are different states
    and need different copy -- one offers a scan, the other clears filters.
    """
    html = read("analytics.html")
    assert 'id="emptyFirstRun"' in html
    assert 'id="emptyFiltered"' in html
    assert 'id="clearFilters"' in html


def test_analytics_has_skeleton_placeholders():
    html = read("analytics.html")
    assert 'id="skeleton"' in html
    assert "skel-plot" in html


def test_scan_page_has_a_live_region_and_progress_bar():
    html = read("scan.html")
    assert 'aria-live="polite"' in html, "batch progress is not announced"
    assert 'role="progressbar"' in html
    assert 'id="progressFill"' in html


# --- Motion -------------------------------------------------------------


def test_reduced_motion_is_respected(css):
    """Every animation added here has to have an opt-out."""
    assert "prefers-reduced-motion" in css
    blocks = re.findall(
        r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}", css, re.S
    )
    assert blocks, "no reduced-motion block found"
    combined = " ".join(blocks)
    for name in ("shimmer", "settle", "progress-fill"):
        assert name in combined or "animation: none" in combined, (
            f"{name} has no reduced-motion opt-out"
        )


def test_no_chartjs_reference_remains():
    """The charts are hand-built SVG; a stale CDN tag would be dead weight."""
    for page in PAGES:
        assert "chart.js" not in read(page).lower()


# --- Redesign invariants -------------------------------------------------


def test_fonts_are_vendored_not_fetched_from_a_cdn(css):
    """The app's pitch is that nothing leaves your machine.

    A webfont pulled from a CDN at page load quietly breaks that, and
    breaks the page entirely when offline.
    """
    assert "fonts.googleapis.com" not in css
    assert "fonts.gstatic.com" not in css
    for page in PAGES:
        html = read(page)
        assert "fonts.googleapis.com" not in html
        assert "fonts.gstatic.com" not in html

    faces = re.findall(r'src:\s*url\("([^"]+)"\)', css)
    assert faces, "no @font-face src found"
    for src in faces:
        assert src.startswith("fonts/"), f"font not served locally: {src}"
        assert os.path.isfile(os.path.join(FRONTEND, src)), f"missing font file: {src}"


def test_dark_theme_has_one_validated_ramp(css):
    """The site is black by design, not a dark mode bolted onto a light
    one. That means exactly one categorical ramp -- the dark set,
    validated against #000 -- and no auto-inversion shortcut."""
    blocks = re.findall(r":root\s*\{(.*?)\n\s*\}", css, re.S)
    ramps = [b for b in blocks if "--series-1:" in b]
    assert len(ramps) == 1, f"expected one ramp, found {len(ramps)}"
    found = re.findall(r"--series-(\d):", ramps[0])
    assert sorted(found) == [str(i) for i in range(1, 9)]
    assert "--paper: #000000" in ramps[0], "the ramp was validated against pure black"
    assert "color-scheme: dark" in ramps[0]
    assert "filter: invert" not in css.replace(" ", "")


def test_buttons_are_pills(css):
    """Every button shares the pill shape; a square one would be a
    leftover from the previous design."""
    button_rule = re.search(r"\nbutton, \.button \{(.*?)\}", css, re.S)
    assert button_rule, "could not find the button rule"
    assert "border-radius: var(--pill)" in button_rule.group(1)
    assert "--pill: 9999px" in css


def test_category_select_offers_every_category():
    """An earlier version skipped Others in the edit dropdown, so a
    record could never be moved back to it by hand."""
    html = read("analytics.html")
    loop = re.search(r"for \(const c of ([^)]+)\) \{", html)
    assert loop, "could not find the category option loop"
    assert loop.group(1).strip() == "CATEGORIES", (
        "the edit dropdown must iterate the full CATEGORIES list"
    )


def test_line_items_close_with_a_ruled_total():
    """The receipt structure is the design; the closing total is the part
    that makes it read as one."""
    html = read("analytics.html")
    assert 'id="itemsTotal"' in html
    css_text = read("style.css")
    total_rule = re.search(r"\.ledger-total \{(.*?)\}", css_text, re.S)
    assert total_rule, "no .ledger-total rule"
    assert "double" in total_rule.group(1), "the closing total should carry a double rule"


# --- Landing page claims -------------------------------------------------
# The landing page quotes benchmark figures. If results.md is re-measured
# and the page is not updated, the project ships a claim it cannot back,
# which is worse than quoting no figure at all.

BENCHMARK = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "benchmark", "results.md"
)


@pytest.fixture(scope="module")
def benchmark_text():
    with open(BENCHMARK, encoding="utf-8") as fh:
        return fh.read()


@pytest.mark.parametrize(
    "claim",
    ["13.4%", "61.4%", "85.3%", "14.7%", "83.3%", "46.1%", "54.7%", "96.0%", "86.5%"],
)
def test_landing_figures_appear_in_the_benchmark(claim, benchmark_text):
    """Every percentage quoted on the landing page must be in results.md."""
    html = read("index.html")
    if claim not in html:
        pytest.skip(f"{claim} is not currently quoted on the landing page")
    assert claim in benchmark_text, (
        f"the landing page claims {claim} but benchmark/results.md does not"
    )


def test_landing_benchmark_bars_are_on_a_true_axis():
    """Bar width must equal the percentage it is labelled with.

    They were first drawn normalised to the ceiling, so 61.4% rendered at
    72% of the track -- a reader takes bar length as the number.
    """
    html = read("index.html")
    rows = re.findall(
        r'bar-(?:was|now|max)"\s+style="width:([\d.]+)%".*?'
        r'item-amount">([\d.]+)%',
        html,
        re.S,
    )
    assert len(rows) == 3, f"expected 3 benchmark bars, found {len(rows)}"
    for width, label in rows:
        assert abs(float(width) - float(label)) < 0.05, (
            f"bar drawn at {width}% but labelled {label}%"
        )


def test_landing_states_what_the_tool_gets_wrong():
    """An honest limits section is the point of quoting a ceiling at all."""
    html = read("index.html")
    assert "What it gets wrong" in html
    assert "in-sample" in html, "the in-sample caveat should survive edits"


# --- Black + neon redesign ------------------------------------------------


@pytest.mark.parametrize("page", PAGES)
def test_page_loads_the_shared_script(page):
    """Reveals, the wordmark and the live dot live in site.js."""
    assert '<script src="site.js"></script>' in read(page)
    assert os.path.isfile(os.path.join(FRONTEND, "site.js"))


@pytest.mark.parametrize("page", PAGES)
def test_page_signs_off_with_the_wordmark(page):
    assert 'class="wordmark-giant' in read(page)


def test_new_animations_have_a_reduced_motion_opt_out(css):
    block = re.search(
        r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}", css, re.S
    ).group(1)
    for selector in (".word-inner", ".letter-inner", ".blinking-dot", "#bg-video"):
        assert selector in block, f"{selector} has no reduced-motion opt-out"


def test_landing_video_is_a_muted_local_loop():
    """Autoplay only works muted and inline on phones; the poster covers
    reduced motion and slow connections. Both files ship in the repo --
    nothing is streamed from elsewhere."""
    html = read("index.html")
    video = re.search(r"<video[^>]*>", html, re.S).group(0)
    for attr in ("autoplay", "muted", "loop", "playsinline", 'poster="media/app-loop-poster.jpg"'):
        assert attr in video, f"hero video is missing {attr}"
    assert '<source src="media/app-loop.mp4"' in html
    for name in ("app-loop.mp4", "app-loop-poster.jpg"):
        assert os.path.isfile(os.path.join(FRONTEND, "media", name)), f"missing media/{name}"


def test_no_custom_cursor():
    """Removed on request: a pill trailing the pointer got in the way.
    The system cursor is the only cursor."""
    for name in ("index.html", "site.js", "style.css"):
        text = read(name)
        for leftover in ("cursor-ring", "glass-cursor", "data-cursor", "cursor: none"):
            assert leftover not in text, f"{name} still has {leftover}"


def test_live_dot_is_backed_by_the_health_check():
    """The pulsing dot claims the scanner is ready, so it has to check."""
    assert "data-health" in read("index.html")
    js = read("site.js")
    assert "/health" in js and "is-offline" in js


def test_no_reference_template_content_leaked():
    """The look came from a reference page; none of its brand, copy or
    hosted assets should have come with it."""
    for page in PAGES:
        html = read(page).lower()
        for leak in ("loopstack", "getlayers", "closed beta", "book a demo", "say</span> hello"):
            assert leak not in html, f"{page} still contains '{leak}'"


@pytest.mark.parametrize("page", PAGES)
def test_internal_links_resolve(page):
    html = read(page)
    for href in re.findall(r'href="([^"#:]+\.html)(?:#[^"]*)?"', html):
        assert os.path.isfile(os.path.join(FRONTEND, href)), f"{page} links to missing {href}"
    for anchor in re.findall(r'href="#([^"]+)"', html):
        assert f'id="{anchor}"' in html, f"{page} links to missing #{anchor}"
