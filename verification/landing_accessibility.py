"""Run against a local production frontend with python verification/landing_accessibility.py PORT."""
import shutil
import sys

from playwright.sync_api import expect, sync_playwright


def verify(port: int):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        for width, height in [(320, 480), (375, 812), (720, 360), (768, 1024), (1366, 820)]:
            page.set_viewport_size(dict(width=width, height=height))
            page.emulate_media(reduced_motion="reduce" if width < 800 else "no-preference")
            page.goto(f"http://127.0.0.1:{port}/")
            expect(page.locator("h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.keyboard.press("Tab")
            expect(page.get_by_text("Skip to content")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("#main-content")).to_be_focused()
            if width < 768:
                trigger = page.get_by_test_id("navbar-mobile-toggle")
                trigger.press("Enter")
                expect(trigger).to_have_attribute("aria-expanded", "true")
                drawer = page.locator("#mobile-navigation")
                expect(drawer).to_be_in_viewport(ratio=0.99)
                drawer.locator("a").first.press("Escape")
                expect(trigger).to_be_focused()
                expect(trigger).to_have_attribute("aria-expanded", "false")
                trigger.press("Enter")
                page.get_by_test_id("navbar-mobile-signin-btn").click()
            else:
                trigger = page.get_by_test_id("hero-get-started-btn")
                trigger.press("Enter")
            expect(page.get_by_test_id("signin-modal-close-btn")).to_be_focused()
            assert page.evaluate("document.body.style.overflow === 'hidden'")
            page.keyboard.press("Escape")
            expect(trigger).to_be_focused()
            assert page.evaluate("document.body.style.overflow !== 'hidden'")
            page.get_by_role("button", name="Next Citation").click()
            expect(page.get_by_test_id("hero-citation-pill-2")).to_have_attribute("aria-pressed", "true")
            if width < 800:
                assert page.evaluate("getComputedStyle(document.documentElement).scrollBehavior !== 'smooth'")
            print(width, height, "navigation, focus, dialog and citation verified")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    verify(int(sys.argv[1]))
