"""Optional browser smoke check using real Flask routes and an in-memory test double.

Build/copy UI assets first. Requires Playwright and Chromium; no MongoDB connection.
"""
import argparse
import json
from pathlib import Path
import threading
from types import SimpleNamespace

from playwright.sync_api import sync_playwright, expect
from pymongo.errors import DuplicateKeyError
from werkzeug.serving import make_server

from app import create_app


class Cursor(list):
    def sort(self, key, order):
        return Cursor(sorted(self, key=lambda row: row[key], reverse=order < 0))
    def skip(self, count):
        return Cursor(self[count:])
    def limit(self, count):
        return Cursor(self[:count])


class Catalog:
    def __init__(self):
        self.rows = {"0000000000000":{"isbn":"0000000000000","title":"Example catalog entry","category":"Demo","year":2026}}
        for record in json.loads((Path(__file__).resolve().parents[1] / "scripts/demo_records.json").read_text()):
            self.rows[record["isbn"]] = record
    def find(self,*args):
        return Cursor(self.rows.values())
    def find_one(self,q,*args):
        return self.rows.get(q["isbn"])
    def insert_one(self,record):
        if record["isbn"] in self.rows:
            raise DuplicateKeyError("duplicate")
        self.rows[record["isbn"]] = record
    def find_one_and_update(self,q,changes,**kwargs):
        row=self.rows.get(q["isbn"])
        if row:
            row.update(changes["$set"])
        return row
    def delete_one(self,q):
        return SimpleNamespace(deleted_count=int(self.rows.pop(q["isbn"],None) is not None))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    args=parser.parse_args()
    server=make_server("127.0.0.1",0,create_app(collection=Catalog(),ping=lambda: True,write_token="browser-test-token"),threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=args.chromium,headless=True)
            page=browser.new_page(viewport={"width":1440,"height":950},color_scheme="light")
            failures=[]
            page.on("pageerror",lambda error:failures.append(str(error)))
            page.goto(url)
            expect(page.get_by_text("API healthy")).to_be_visible()
            expect(page.get_by_text("Example catalog entry")).to_be_visible()
            expect(page.get_by_text("Applied Machine Learning")).to_be_visible()
            expect(page.locator(".nav-lens svg")).to_have_count(1)
            page.get_by_role("button",name="Switch to dark theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme","dark")
            page.reload()
            expect(page.locator("html")).to_have_attribute("data-theme","dark")
            expect(page.get_by_role("button",name="Switch to light theme")).to_be_visible()
            page.get_by_role("button",name="Switch to light theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme","light")
            page.get_by_role("button",name="Add book").click()
            page.get_by_label("ISBN *",exact=True).fill("9780000000002")
            page.get_by_label("Title *",exact=True).fill("Browser smoke test")
            page.get_by_label("Price",exact=True).fill("12.5")
            page.get_by_role("button",name="Create book").click()
            expect(page.get_by_role("alert")).to_contain_text("token")
            page.get_by_label("API write token").fill("browser-test-token")
            page.get_by_role("button",name="Create book").click()
            expect(page.get_by_text("Browser smoke test")).to_be_visible()
            page.get_by_label("Filter this page").fill("Browser smoke")
            expect(page.get_by_text("Example catalog entry")).to_have_count(0)
            page.get_by_role("button",name="Edit Browser smoke test",exact=True).click()
            page.get_by_label("Title *",exact=True).fill("Updated browser test")
            page.get_by_role("button",name="Save changes").click()
            page.get_by_label("Filter this page").fill("")
            expect(page.get_by_text("Updated browser test")).to_be_visible()
            if args.screenshot:
                page.get_by_label("API write token").fill("")
                page.get_by_role("button",name="Add book").click()
                page.wait_for_timeout(500)
                page.screenshot(path=args.screenshot,full_page=True)
                page.get_by_role("button",name="Close editor").click()
                page.get_by_role("button",name="Switch to dark theme").click()
                page.wait_for_timeout(500)
                page.screenshot(path=str(Path(args.screenshot).with_name("UI-PREVIEW-DARK.png")),full_page=True)
                page.get_by_role("button",name="Switch to light theme").click()
                page.get_by_role("button",name="Add book").click()
                page.get_by_role("button",name="Close editor").click()
                page.get_by_label("API write token").fill("browser-test-token")
            page.get_by_label("Filter this page").fill("Updated browser test")
            page.get_by_role("button",name="Delete Updated browser test",exact=True).click()
            expect(page.get_by_role("dialog")).to_be_visible()
            page.get_by_role("button",name="Cancel",exact=True).click()
            expect(page.get_by_role("dialog")).not_to_be_visible()
            page.get_by_role("button",name="Delete Updated browser test",exact=True).click()
            page.get_by_role("button",name="Delete book",exact=True).click()
            expect(page.get_by_text("Updated browser test")).to_have_count(0)
            page.get_by_role("link",name="API docs").click()
            expect(page.get_by_role("heading",name="Bookstore API",exact=False)).to_be_visible(timeout=15000)
            page.goto(url)
            page.set_viewport_size({"width":390,"height":844})
            page.emulate_media(reduced_motion="reduce")
            expect(page.get_by_role("heading",name="Book catalog")).to_be_visible()
            expect(page.locator(".nav-lens")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"Horizontal page overflow"
            if args.screenshot:
                page.wait_for_timeout(400)
                page.screenshot(path=str(Path(args.screenshot).with_name("UI-PREVIEW-MOBILE.png")),full_page=True)
            assert not failures, failures
            browser.close()
        print("PASS: browser CRUD, authorization prompt, filtering, theme persistence, Liquid Glass render, custom delete confirmation, Swagger rendering, mobile and reduced-motion layout (in-memory test double).")
    finally:
        server.shutdown()
        thread.join(timeout=5)


if __name__=="__main__":
    main()
