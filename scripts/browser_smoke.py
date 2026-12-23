"""Exercise the running local UI. Use a disposable database for these tests."""

import argparse
from pathlib import Path
import json

from playwright.sync_api import sync_playwright, expect


def exercise(page, url):
    console = []
    page.on("pageerror", lambda error: console.append(str(error)))
    page.goto(url)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def click(name):
        button(name).click()

    expect(
        page.get_by_role("heading", name="Repair booking", exact=True)
    ).to_be_visible()
    expect(page.locator(".bars i").first).to_be_visible()
    click("Play call")
    for _ in range(40):
        if page.locator("audio").evaluate("el=>el.currentTime") > 0.12:
            break
        page.wait_for_timeout(100)
    else:
        raise AssertionError("Playback did not advance")
    click("Pause call")
    click("Play flagged moment")
    assert page.locator("audio").evaluate("el=>el.currentTime") > 14
    click("Pause call")
    page.locator(".evidence button").first.click()
    expect(page.locator(".tool-data")).to_contain_text("missing")
    page.locator(".tool summary").click()
    click("Generate repair")
    click("Listen")
    expect(button("Stop")).to_be_visible()
    click("Stop")
    click("Run regression tests")
    expect(page.locator(".scores")).to_contain_text("6 / 6")
    page.locator(".test-grid").nth(1).click()
    expect(page.locator(".test-detail").first).to_contain_text("try again")
    click("Try a custom case")
    expect(page.locator(".trial-output")).to_contain_text("Guard intervened")
    click("Valid ID")
    expect(page.locator(".trial-output")).to_contain_text("Reply unchanged")
    click("API error")
    expect(page.locator(".trial-output")).to_contain_text("Guard intervened")
    click("Close")
    with page.expect_download() as d:
        page.get_by_text("Export report").click()
    assert (
        json.loads(Path(d.value.path()).read_text(encoding="utf8"))["runs"][0]["after"]
        == 6
    )
    click("Edit repair")
    page.locator("#reply").fill("Your repair is confirmed.")
    click("Run regression tests")
    expect(page.locator(".scores strong").last).to_contain_text("2 / 6")
    click("Test runs")
    page.locator(".history button").first.click()
    expect(page.get_by_role("dialog")).to_contain_text("Original incident")
    click("Close")
    click("Policies")
    expect(page.locator(".policies section")).to_have_count(5)
    click("Call review")
    for name in [
        "Headphone return",
        "Refund request",
        "Delivery status",
        "Warranty check",
    ]:
        page.locator(".call-item").filter(has_text=name).click()
        expect(page.locator("h1")).to_have_text(name)
        click("Generate repair")
        click("Run regression tests")
        expect(page.locator(".scores strong").last).to_contain_text("6 / 6")
    page.locator(".call-item").filter(has_text="Speaker repair").click()
    expect(page.locator(".analysis")).to_contain_text("No issues detected")
    click("Import call")
    click("Load example")
    click("Import and analyze")
    expect(page.locator("h1")).to_have_text("Tablet service visit")
    expect(page.locator(".issue-title")).to_contain_text("False confirmation")
    click("Delete imported call")
    click("Delete local copy")
    expect(page.locator("h1")).to_have_text("Repair booking")
    page.get_by_label("Search calls").fill("Speaker")
    expect(page.locator(".call-item")).to_have_count(1)
    click("Clear search")
    for width in (1366, 1024, 768, 390, 360):
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(300)
        assert page.evaluate(
            "document.documentElement.scrollWidth<=window.innerWidth"
        ), width
    click("Open inbox")
    page.locator(".call-item").filter(has_text="Headphone return").click()
    expect(page.locator("h1")).to_have_text("Headphone return")
    assert not console, console
    print(
        "Browser checks passed. Playback, trial, edited regression, reports, imports, mobile."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--browser", help="Optional Chromium executable")
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=args.browser, args=["--disable-gpu"]
        )
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(12000)
        exercise(page, args.url)
        browser.close()


if __name__ == "__main__":
    main()
