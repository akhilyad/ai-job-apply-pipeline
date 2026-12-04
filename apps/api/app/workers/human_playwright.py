"""Isolated per-tenant, per-run human-like Playwright & Workday SPA helpers."""

from __future__ import annotations

import json
import random
import tempfile
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import BrowserContext, Locator, Page, sync_playwright

NEARBY_KEYS = {
    "a": "sqw", "b": "vgn", "c": "xvd", "d": "sfc", "e": "wrd",
    "f": "dgv", "g": "fhb", "h": "gjn", "i": "uok", "j": "hkm",
    "k": "jlm", "l": "kop", "m": "njk", "n": "bmh", "o": "ipl",
    "p": "ol", "q": "wa", "r": "etf", "s": "adw", "t": "ryg",
    "u": "yij", "v": "cbf", "w": "qes", "x": "zcd", "y": "tuh",
    "z": "xs",
}

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


@contextmanager
def isolated_human_context(
    cookies_json: str | None = None,
    proxy_url: str | None = None,
    headless: bool = True,
    browser_ws_endpoint: str | None = None,
):
    """Spin up an isolated ephemeral context per tenant run so cookies/sessions never leak."""
    with tempfile.TemporaryDirectory(prefix="onyx_run_") as tmp_dir, sync_playwright() as p:
        remote_browser = None
        ctx: BrowserContext | None = None
        if browser_ws_endpoint:
            remote_browser = p.chromium.connect_over_cdp(browser_ws_endpoint)
            ctx_kwargs: dict = {
                "viewport": {"width": random.randint(1280, 1440), "height": random.randint(860, 960)},
                "locale": "en-US",
                "timezone_id": "Europe/Berlin",
                "user_agent": DEFAULT_USER_AGENT,
            }
            if proxy_url:
                ctx_kwargs["proxy"] = {"server": proxy_url}
            ctx = remote_browser.new_context(**ctx_kwargs)
        else:
            kwargs = {
                "user_data_dir": str(Path(tmp_dir) / "profile"),
                "headless": headless,
                "viewport": {"width": random.randint(1280, 1440), "height": random.randint(860, 960)},
                "locale": "en-US",
                "timezone_id": "Europe/Berlin",
                "user_agent": DEFAULT_USER_AGENT,
                "args": ["--disable-blink-features=AutomationControlled", "--no-default-browser-check"],
            }
            if proxy_url:
                kwargs["proxy"] = {"server": proxy_url}

            for channel in ("msedge", "chrome"):
                try:
                    ctx = p.chromium.launch_persistent_context(channel=channel, **kwargs)
                    break
                except Exception:
                    continue
            if ctx is None:
                ctx = p.chromium.launch_persistent_context(**kwargs)

        ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        if cookies_json:
            try:
                cookies = json.loads(cookies_json)
                if isinstance(cookies, list) and cookies:
                    ctx.add_cookies(cookies)
            except Exception:
                pass
        try:
            yield ctx
        finally:
            try:
                ctx.close()
            finally:
                if remote_browser is not None:
                    remote_browser.close()


def human_pause(page: Page, min_s: float = 1.5, max_s: float = 4.5) -> None:
    page.wait_for_timeout(int(random.uniform(min_s, max_s) * 1000))


def human_scroll_page(page: Page, delta_y: int) -> None:
    remaining = abs(delta_y)
    direction = 1 if delta_y >= 0 else -1
    while remaining > 0:
        step = min(remaining, random.randint(120, 260))
        page.mouse.wheel(0, direction * step)
        remaining -= step
        page.wait_for_timeout(random.randint(35, 110))


def human_move_and_click(page: Page, locator: Locator, force_fallback: bool = True) -> None:
    locator.wait_for(state="visible", timeout=15000)
    try:
        locator.scroll_into_view_if_needed(timeout=4000)
    except Exception:
        pass
    box = locator.bounding_box()
    if not box:
        locator.click(force=force_fallback)
        return
    tx = box["x"] + box["width"] * random.uniform(0.3, 0.7)
    ty = box["y"] + box["height"] * random.uniform(0.3, 0.7)
    sx = getattr(page, "_cursor_x", random.uniform(100, 400))
    sy = getattr(page, "_cursor_y", random.uniform(100, 400))
    cx = (sx + tx) / 2 + random.uniform(-60, 60)
    cy = (sy + ty) / 2 + random.uniform(-60, 60)
    steps = random.randint(10, 18)
    for i in range(1, steps + 1):
        t = i / steps
        u = 1 - t
        x = (u * u * sx) + (2 * u * t * cx) + (t * t * tx) + random.uniform(-1.5, 1.5)
        y = (u * u * sy) + (2 * u * t * cy) + (t * t * ty) + random.uniform(-1.5, 1.5)
        page.mouse.move(x, y)
        page.wait_for_timeout(random.randint(8, 20))
    page._cursor_x, page._cursor_y = tx, ty
    page.wait_for_timeout(random.randint(120, 320))
    page.mouse.down()
    page.wait_for_timeout(random.randint(40, 100))
    page.mouse.up()


def safe_workday_click(page: Page, locator: Locator) -> None:
    """Click Workday buttons cleanly even when click_filter overlays intercept DOM clicks."""
    locator.wait_for(state="visible", timeout=15000)
    try:
        locator.scroll_into_view_if_needed(timeout=4000)
    except Exception:
        pass
    try:
        human_move_and_click(page, locator)
    except Exception:
        locator.click(force=True, timeout=8000)


def wait_for_workday_ready(page: Page, timeout_ms: int = 25000) -> None:
    """Wait for Workday SPA spinners/skeletons to disappear and controls to hydrate."""
    try:
        page.wait_for_load_state("domcontentloaded", timeout=min(10000, timeout_ms))
    except Exception:
        pass

    spinner_sel = (
        "[data-automation-id='loadingSpinner'], "
        "[data-automation-id='spinner'], "
        "[role='progressbar']"
    )
    ready_sel = (
        "[data-automation-id='jobTitle'], "
        "[data-automation-id='adventureButton'], "
        "[data-automation-id='autofillWithResume'], "
        "[data-automation-id='email'], "
        "input[type='password'], "
        "[data-automation-id='signInLink'], "
        "[data-automation-id='file-upload-input-ref'], "
        "[data-automation-id='formField'], "
        "[data-automation-id='pageFooterNextButton'], "
        "[data-automation-id='bottom-navigation-next-button'], "
        "[data-automation-id='errorMessage']"
    )

    slices = max(1, timeout_ms // 400)
    for _ in range(slices):
        page.wait_for_timeout(400)
        try:
            if page.locator(spinner_sel).first.is_visible():
                continue
        except Exception:
            pass
        try:
            if page.locator(ready_sel).count() > 0:
                page.wait_for_timeout(400)
                return
        except Exception:
            pass
    page.wait_for_timeout(500)


def dismiss_workday_cookies(page: Page) -> None:
    for sel in (
        "button[data-automation-id='legalNoticeAcceptButton']",
        "button:has-text('Accept Cookies')",
        "button:has-text('Decline')",
        "button:has-text('Accept All')",
    ):
        try:
            btn = page.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click(force=True)
                page.wait_for_timeout(300)
                return
        except Exception:
            pass


def human_type(page: Page, locator: Locator, text: str, allow_typo: bool = True, clear_first: bool = True) -> None:
    human_move_and_click(page, locator)
    if clear_first:
        page.keyboard.press("Control+A")
        page.wait_for_timeout(random.randint(50, 120))
        page.keyboard.press("Backspace")
        page.wait_for_timeout(random.randint(70, 150))
    for idx, ch in enumerate(text):
        if allow_typo and ch.lower() in NEARBY_KEYS and random.random() < 0.02 and idx > 0:
            page.keyboard.type(random.choice(NEARBY_KEYS[ch.lower()]), delay=random.randint(45, 140))
            page.wait_for_timeout(random.randint(140, 300))
            page.keyboard.press("Backspace")
            page.wait_for_timeout(random.randint(80, 180))
        page.keyboard.type(ch, delay=random.randint(45, 180))
        if ch in (" ", ",", ".") and random.random() < 0.35:
            page.wait_for_timeout(random.randint(250, 600))
