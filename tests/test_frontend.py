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


def test_aggregate_marks_do_not_use_a_category_colour(css):
    """Daily-spend bars and the size histogram are totals, not categories.

    They used to be --accent, which measures ~5 dE from --series-1 (Food)
    -- far below the 15 dE floor -- so a reader glancing between cards
    read the blue bars as Food. They must stay on the neutral.
    """
    bar_rule = re.search(r"\.timechart \.bar \{(.*?)\}", css, re.S)
    assert bar_rule, "could not find the .timechart .bar rule"
    assert "var(--aggregate)" in bar_rule.group(1), (
        "aggregate chart bars must use --aggregate, not a series or accent colour"
    )


def test_border_tiers_are_both_defined(css):
    """--border is decorative; --border-strong carries meaning at 3:1+."""
    assert "--border:" in css
    assert "--border-strong:" in css


# --- Focus visibility ---------------------------------------------------


def test_focus_visible_style_exists(css):
    assert ":focus-visible" in css, "no focus-visible style -- keyboard users get no ring"
    assert "--focus" in css, "focus ring should use the --focus token"


def test_dropzone_has_its_own_focus_style(css):
    assert "#dropzone:focus-visible" in css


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
    assert "skel-chart" in html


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
