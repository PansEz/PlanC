"""Check every page in a real browser and take the README screenshots.

Uses a throwaway account and simulated data.

Needs requirements-dev.txt and an installed Google Chrome or Microsoft Edge.
"""
import logging
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import Error, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from planc import create_app  # noqa: E402

OUTPUT = ROOT / "docs" / "screenshots"
DESKTOP = {"width": 1280, "height": 940}
SMALL = {"width": 1024, "height": 752}  # same shape as DESKTOP, so the README images match
PHONE = {"width": 390, "height": 844}


def launch(playwright):
    for channel in ("chrome", "msedge"):
        try:
            return playwright.chromium.launch(channel=channel)
        except Error:
            continue
    raise SystemExit("Install Google Chrome or Microsoft Edge first.")


def capture(base: str) -> list[str]:
    problems = []

    def check(page, name, save=False):
        width, visible = page.evaluate(
            "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        if width > visible:
            problems.append(f"{name}: page is {width - visible}px too wide")
        if save:
            page.screenshot(path=OUTPUT / f"{name}.png")

    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport=DESKTOP, device_scale_factor=2, reduced_motion="reduce", locale="en-GB")
        page.on("pageerror", lambda error: problems.append(f"script error: {error}"))
        page.on("console", lambda message: message.type == "error"
                and problems.append(f"console: {message.text}"))
        page.on("response", lambda response: response.status >= 400
                and problems.append(f"{response.status} {response.url}"))

        page.goto(base, wait_until="networkidle")
        check(page, "landing", save=True)
        page.goto(f"{base}/login")
        check(page, "login")
        page.goto(f"{base}/register?next=/dashboard")
        page.fill("#email", "demo@example.com")
        page.fill("#password", "demo-password")
        check(page, "register")
        page.click("text=Next")
        check(page, "checkout")
        page.check("#agree")
        page.click("#payBtn")
        page.wait_for_url("**/dashboard")
        page.click("#sampleBtn")
        page.wait_for_selector("#adsBody tr")
        page.reload(wait_until="networkidle")  # without the sign-up message
        check(page, "dashboard", save=True)
        page.set_viewport_size(SMALL)
        page.goto(f"{base}/account")
        check(page, "account", save=True)

        page.set_viewport_size(PHONE)
        for name, path in (("landing", "/"), ("dashboard", "/dashboard"), ("account", "/account")):
            page.goto(base + path, wait_until="networkidle")
            check(page, f"mobile-{name}")
        page.click(".nav-toggle")
        check(page, "mobile-menu")
        browser.close()
    return problems


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as folder:
        app = create_app({
            "DATABASE": str(Path(folder) / "demo.db"), "SECRET_KEY": "screenshots",
            # Never photograph the owner's real payment details.
            "PROMPTPAY_NUMBER": "000-000-0000", "PROMPTPAY_NAME": "Demo Account", "PROMPTPAY_QR": "",
        })
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            problems = capture(f"http://127.0.0.1:{server.port}")
        finally:
            server.shutdown()
    print("\n".join(problems) or f"Saved to {OUTPUT}")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
