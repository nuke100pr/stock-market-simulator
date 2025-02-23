"""Run against a disposable live server at BASE_URL."""

from playwright.sync_api import sync_playwright, expect
import os, secrets

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    for width in (1440, 390):
        p = browser.new_page(viewport=dict(width=width, height=900))
        p.set_default_timeout(5000)
        p.on("pageerror", lambda e: print(e))
        p.goto(os.getenv("BASE_URL", "http://127.0.0.1:8000"))
        p.fill("[name=login]", "user" + secrets.token_hex(5))
        p.fill("[name=password]", secrets.token_hex(12))
        p.click("#auth .accent")
        p.click("#newReplay")
        expect(p.locator("#step")).to_be_visible()
        p.click("#send")
        expect(p.locator("#toast")).to_contain_text("FILLED")
        p.click("[data-page=Portfolio]")
        expect(p.locator("#positions")).to_contain_text("NILA")
        p.click("#step")
        expect(p.locator("#sessions")).to_contain_text("min 1")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.click("#user")
        p.click("#logout")
        expect(p.locator("#auth")).to_be_visible()
        print(width, "OK")
    browser.close()
