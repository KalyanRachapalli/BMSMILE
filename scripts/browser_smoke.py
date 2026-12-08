"""Optional browser smoke run. Install Playwright separately and use an available Edge channel."""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from core.demo import build


def login(page, url, credentials):
    page.goto(url)
    expect(page.get_by_role("heading",name="BMSMiles",exact=True)).to_be_visible()
    page.get_by_label("College email").fill(credentials[0])
    page.get_by_label("Password",exact=True).fill(credentials[1])
    page.get_by_role("button",name="Sign in",exact=True).click()


def select(page, label):
    page.get_by_text(label,exact=True).locator("..").click()


def check_registration(page, url, domain):
    email = f"new-smoke-account@{domain}"
    password = token_urlsafe(24)
    page.goto(url)
    expect(page.get_by_role("heading",name="Sign in",exact=True)).to_be_visible()
    select(page,"Register")
    expect(page.get_by_role("heading",name="Create a commuter account")).to_be_visible()
    email_input = page.get_by_label("College email")
    password_input = page.get_by_label("Password",exact=True)
    confirmation = page.get_by_label("Confirm password")
    email_input.fill(email)
    password_input.fill(password)
    confirmation.fill(password+"wrong")
    page.get_by_text("I have read the privacy notice",exact=False).click()
    page.get_by_role("button",name="Create account").click()
    expect(page.get_by_text("The passwords do not match.")).to_be_visible()
    expect(email_input).to_have_value(email)
    expect(password_input).to_have_value("")
    expect(confirmation).to_have_value("")
    password_input.fill(password)
    confirmation.fill(password)
    page.get_by_role("button",name="Create account").click()
    expect(page.get_by_text("Account created. You’re signed in.")).to_be_visible()
    expect(page.get_by_role("heading",name="Plan your campus commute")).to_be_visible()
    page.get_by_role("button",name="Log out").click()
    expect(page.get_by_role("heading",name="Sign in",exact=True)).to_be_visible()
    email_input.fill(email.upper())
    password_input.fill(password+"wrong")
    page.get_by_role("button",name="Sign in",exact=True).click()
    expect(page.get_by_text("Sign-in failed.",exact=False)).to_be_visible()
    expect(email_input).to_have_value(email.upper())
    expect(password_input).to_have_value("")
    password_input.fill(password)
    page.get_by_role("button",name="Sign in",exact=True).click()
    expect(page.get_by_role("heading",name="Plan your campus commute")).to_be_visible()


def main():
    expect.set_options(timeout=25_000)
    with TemporaryDirectory(prefix="bmsmiles-browser-") as temp, socket.socket() as reservation:
        db = Path(temp)/"smoke.db"
        admin,driver,rider = build(db)
        reservation.bind(("127.0.0.1",0))
        port = reservation.getsockname()[1]
        reservation.close()
        url = f"http://127.0.0.1:{port}"
        env = dict(os.environ,MOBILITY_DB_PATH=str(db),BMSMILES_DEMO="1",BMSMILES_SECRET=token_urlsafe(40))
        with (Path(temp)/"server.log").open("w+",encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable,"-m","streamlit","run","archive/streamlit_app/app.py","--server.port",str(port)],
                                       cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                for _ in range(60):
                    try:
                        with urlopen(url+"/_stcore/health",timeout=1) as health:
                            if health.status == 200:
                                break
                    except OSError:
                        time.sleep(0.3)
                else:
                    raise RuntimeError("The isolated Streamlit server never became healthy.")
                with sync_playwright() as browser_api:
                    browser = browser_api.chromium.launch(channel="msedge",headless=True)
                    registration = browser.new_page(viewport={"width":1440,"height":900})
                    check_registration(registration,url,driver[0].rsplit("@",1)[1])
                    registration.close()
                    desktop = browser.new_page(viewport={"width":1440,"height":900})
                    desktop.set_default_timeout(15_000)
                    login(desktop,url,driver)
                    expect(desktop.get_by_role("heading",name="Plan your campus commute")).to_be_visible()
                    select(desktop,"Tools and information")
                    select(desktop,"Account and verification")
                    desktop.get_by_role("button",name="Generate demo verification code").click()
                    expect(desktop.get_by_text("Demo code generated for this session.")).to_be_visible()
                    code = desktop.locator("pre").filter(has_text=re.compile(r"^\s*\d{6}\s*$")).inner_text().strip()
                    desktop.get_by_label("Six-digit verification code").fill(code)
                    desktop.get_by_role("button",name="Verify",exact=True).click()
                    expect(desktop.get_by_text("Your account can participate in dated commutes.")).to_be_visible()
                    select(desktop,"Vehicles")
                    expect(desktop.get_by_role("heading",name="My vehicles")).to_be_visible()
                    desktop.get_by_label("Make and model").fill("Synthetic Browser Car")
                    desktop.get_by_label("Colour").fill("Grey")
                    desktop.get_by_label("Registration identifier (private)").fill("SMOKE2026")
                    desktop.get_by_role("button",name="Add vehicle").click()
                    expect(desktop.get_by_text("Synthetic Browser Car",exact=True)).to_be_visible()

                    desktop_admin = browser.new_page(viewport={"width":1440,"height":900})
                    login(desktop_admin,url,admin)
                    expect(desktop_admin.get_by_role("heading",name="Transport dashboard")).to_be_visible()
                    select(desktop_admin,"Campus operations")
                    desktop_admin.get_by_role("tab",name="Vehicle reviews").click()
                    expect(desktop_admin.get_by_text("Record manual review",exact=True)).to_be_visible()
                    desktop_admin.get_by_text("Vehicle review was completed",exact=True).click()
                    desktop_admin.get_by_text("Licence review was completed",exact=True).click()
                    desktop_admin.get_by_role("button",name="Save review status").click()
                    expect(desktop_admin.get_by_text("Your changes were saved.")).to_be_visible()

                    mobile = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,
                                              device_scale_factor=2)
                    login(mobile,url,rider)
                    expect(mobile.get_by_role("heading",name="Plan your campus commute")).to_be_visible()
                    expect(mobile.get_by_text("Your next confirmed journey will appear here.")).to_be_visible()
                    assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                    expand_sidebar = mobile.get_by_role("button",name="Expand sidebar")
                    expect(expand_sidebar).to_be_visible()
                    expand_sidebar.click()
                    expect(mobile.get_by_text("Find a Ride",exact=True)).to_be_in_viewport()
                    select(mobile,"Find a Ride")
                    expect(mobile.get_by_role("heading",name="Find a ride",exact=True)).to_be_visible()
                    expect(mobile.get_by_text("Save your commute profile and finish campus verification",exact=False)).to_be_visible()
                    for page in (desktop,desktop_admin,mobile):
                        assert page.get_by_test_id("stException").count()==0
                    browser.close()
                print("Desktop smoke passed: registration, sign-out and sign-in, demo verification, vehicle creation and administrator review.")
                print("390px mobile smoke passed: login, empty home, navigation and verification gate.")
            finally:
                process.terminate()
                process.wait(timeout=15)


if __name__ == "__main__":
    main()

