"""Exercise the built site against a disposable, labelled synthetic database."""
import argparse
from datetime import timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import os
import re
import socket
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import auth, campus, trips
from core.demo import build
from core.profiles import CommuteProfile, save_profile


def ready(url, process):
    start=time.monotonic()
    while time.monotonic()-start < 25:
        if process.poll() is not None:
            raise RuntimeError("The isolated FastAPI process exited.")
        try:
            with urlopen(url+"/api/health",timeout=1) as response:
                if response.status == 200:
                    return (time.monotonic()-start)*1000
        except OSError:
            time.sleep(.25)
    raise RuntimeError("The isolated FastAPI process did not become ready.")


def login(page,url,account):
    page.goto(url+"/signin")
    page.get_by_label("College email").fill(account[0])
    page.get_by_label("Password",exact=True).fill(account[1])
    page.get_by_role("button",name="Sign in",exact=True).click()


def verify(page, url, identity, label):
    page.get_by_role("link",name="Open ride access").click()
    expect(page).to_have_url(url+"/account?panel=verification")
    page.get_by_role("button",name="Generate demo code").click()
    output=page.locator(".code").first
    expect(output).to_be_visible()
    code=output.inner_text().strip()
    assert re.fullmatch(r"\d{6}",code)
    page.get_by_label("Verification code",exact=True).fill(code)
    page.get_by_role("button",name="Verify code",exact=True).click()
    expect(page.get_by_text("Demo code verified",exact=True)).to_be_visible()
    page.get_by_label(label).fill(identity)
    page.get_by_role("button",name="Verify campus ID").click()
    expect(page.get_by_text("Campus ID matched",exact=True)).to_be_visible()
    expect(page.get_by_label(label)).to_have_count(0)


def complete_setup(page,role="both"):
    expect(page.get_by_role("heading",name="How do you commute?")).to_be_visible()
    expect(page.get_by_role("list",name="Commute setup progress").get_by_role("listitem")).to_have_count(5)
    expect(page.get_by_label("Verification code")).to_have_count(0)
    expect(page.get_by_role("heading",name="Campus verification")).to_have_count(0)
    if role!="both":
        page.get_by_role("button",name=role.capitalize()+(" — find rides" if role=="rider" else " — offer rides")).click()
    page.get_by_role("button",name="Next").click()
    page.get_by_label("Residential zone").select_option(label="Hebbal")
    page.get_by_label("Preferred campus point").select_option(label="Synthetic campus meeting point")
    page.get_by_role("button",name="Back").click()
    expect(page.get_by_role("heading",name="How do you commute?")).to_be_visible()
    page.get_by_role("button",name="Next").click()
    assert page.get_by_label("Preferred campus point").locator("option:checked").inner_text() == "Synthetic campus meeting point"
    for heading in ("When do you commute?","Travel preferences","Review and complete"):
        page.get_by_role("button",name="Next").click()
        expect(page.get_by_role("heading",name=heading)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        if heading == "When do you commute?":
            today = ("Mon","Tue","Wed","Thu","Fri","Sat","Sun")[trips.today().weekday()]
            today_button = page.get_by_role("button",name=today,exact=True)
            if today_button.get_attribute("aria-pressed") == "false":
                today_button.click()
        if heading == "Travel preferences" and role == "rider":
            expect(page.get_by_label("Vehicle available")).to_have_count(0)
        if heading == "Travel preferences" and role == "driver":
            expect(page.get_by_label("Seats needed")).to_have_count(0)
    page.get_by_role("button",name="Complete setup").click()
    expect(page).to_have_url(re.compile(r"/home$" if role=="both" else r"/find$" if role=="rider" else r"/offer$"))


def add_pickup_stops(page):
    page.get_by_role("button",name="Next").click()
    zone = page.get_by_label("Residential zone")
    zone.select_option(label="Jakkur")
    for area,name in (("Jakkur","Synthetic Jakkur meeting point"),
                      ("Yelahanka New Town","Synthetic Yelahanka meeting point")):
        page.get_by_role("button",name="Add pickup stop",exact=True).click()
        dialog = page.get_by_role("dialog",name="Add a pickup stop")
        dialog.get_by_label("Pickup zone").select_option(label=area)
        dialog.get_by_label("Public landmark name").fill(name)
        dialog.get_by_role("button",name="Save pickup stop").click()
        expect(dialog).to_have_count(0)
        expect(page.get_by_text(f"Pickup stop available in {area}.")).to_be_visible()
    assert zone.input_value() == "jakkur"
    stop = page.get_by_label("Preferred residential stop")
    assert stop.locator("option:checked").inner_text() == "Synthetic Jakkur meeting point (commuter added)"
    zone.select_option(label="Yelahanka New Town")
    assert "Synthetic Yelahanka meeting point (commuter added)" in stop.locator("option").all_text_contents()
    page.get_by_role("button",name="Back").click()


def capture(page,output,name):
    if output:
        full_page=page.get_by_role("dialog").count()==0
        page.screenshot(path=output/f"{name}.png",full_page=full_page,animations="disabled")


def fill_time(page, field, minute):
    page.get_by_label(field,exact=True).fill(f"{minute//60:02d}:{minute%60:02d}")


def browser_run(url,accounts,output,channel):
    expect.set_options(timeout=15_000)
    admin,driver,rider=accounts
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(channel=channel)
        desk=browser.new_page(viewport={"width":1440,"height":960})
        errors=[]
        desk.on("pageerror",lambda e:errors.append(str(e)))
        desk.goto(url)
        expect(desk.get_by_role("heading",name="Your campus. Your community. Your ride.")).to_be_visible()
        capture(desk,output,"01-landing")
        for width in (360,390,768,1024,1440):
            desk.set_viewport_size({"width":width,"height":960})
            assert desk.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), width
        desk.goto(url+"/signin")
        expect(desk.get_by_role("heading",name="Welcome back")).to_be_visible()
        capture(desk,output,"02-sign-in")
        newcomer=browser.new_page()
        newcomer.goto(url+"/register")
        expect(newcomer.get_by_role("heading",name="Create an account")).to_be_visible()
        capture(newcomer,output,"02a-registration")
        newcomer.get_by_label("College email").fill("synthetic.new@"+driver[0].split("@")[1])
        password=token_urlsafe(20)
        newcomer.get_by_label("Password",exact=True).fill(password)
        newcomer.get_by_label("Confirm password").fill(password)
        newcomer.get_by_text("I agree to the privacy notice and terms.").click()
        newcomer.get_by_role("button",name="Create account").click()
        expect(newcomer).to_have_url(url+"/onboarding")
        expect(newcomer.get_by_role("heading",name="How do you commute?")).to_be_visible()
        capture(newcomer,output,"02b-onboarding")
        add_pickup_stops(newcomer)
        complete_setup(newcomer)
        expect(newcomer.get_by_role("link",name="Open ride access")).to_be_visible()
        newcomer.close()
        login(desk,url,driver)
        expect(desk).to_have_url(url+"/onboarding")
        complete_setup(desk,"driver")
        verify(desk,url,"SYNTHETIC1","Employee ID")
        desk.goto(url+"/home")
        expect(desk.get_by_role("heading",name="Hello, Synthetic Driver")).to_be_visible()
        capture(desk,output,"02c-commute-setup-complete")
        expect(desk.get_by_role("heading",name="Plan a ride")).to_be_visible()
        capture(desk,output,"03-commuter-home")
        desk.goto(url+"/account")
        expect(desk.get_by_role("heading",name="Profile and settings")).to_be_visible()
        capture(desk,output,"04-profile")
        desk.goto(url+"/vehicles")
        desk.get_by_label("Make and model").fill("Synthetic demo hatchback")
        desk.get_by_label("Colour").fill("Silver")
        desk.get_by_label("Registration identifier (private)").fill("TEST2026")
        desk.get_by_label("Passenger seats",exact=True).fill("2")
        desk.get_by_role("button",name="Add vehicle").click()
        expect(desk.get_by_text("Synthetic demo hatchback",exact=True)).to_be_visible()

        admin_page=browser.new_page(viewport={"width":1440,"height":960})
        login(admin_page,url,admin)
        expect(admin_page.get_by_role("heading",name="Transport dashboard")).to_be_visible()
        expect(admin_page.get_by_role("heading",name="Commuters by zone")).to_be_visible()
        capture(admin_page,output,"05-admin-demand")
        admin_page.get_by_role("button",name="Demand map",exact=True).click()
        expect(admin_page.get_by_role("button",name="Recenter map")).to_be_visible()
        capture(admin_page,output,"05a-admin-map")
        admin_page.get_by_role("button",name="Shuttle planning",exact=True).click()
        expect(admin_page.get_by_text("Approx. commuters",exact=True)).to_be_visible()
        capture(admin_page,output,"06-shuttle-planning")
        admin_page.get_by_role("button",name="Driver reviews").click()
        admin_page.get_by_text("Synthetic demo hatchback · Silver · car",exact=True).click()
        expires=(trips.today()+timedelta(days=90)).isoformat()
        admin_page.get_by_label("Vehicle review valid through").fill(expires)
        admin_page.get_by_label("Licence review valid through").fill(expires)
        admin_page.get_by_role("button",name="Save reviews").click()
        expect(admin_page.get_by_text("Changes saved.")).to_be_visible()

        now=trips.campus_now()
        start,end=510,550
        desk.goto(url+"/offer")
        expect(desk.get_by_role("heading",name="Offer a ride",exact=True)).to_be_visible()
        day_label=("Mon","Tue","Wed","Thu","Fri","Sat","Sun")[now.weekday()]
        desk.get_by_role("button",name=day_label,exact=True).click()
        fill_time(desk,"Window start",start)
        fill_time(desk,"Window end",end)
        capture(desk,output,"07-offer-ride")
        desk.get_by_role("button",name="Continue",exact=True).click()
        desk.get_by_label("Passenger seats").fill("2")
        desk.get_by_role("button",name="Continue",exact=True).click()
        expect(desk.get_by_role("button",name="Publish ride")).to_be_visible()
        desk.get_by_role("button",name="Publish ride").click()
        expect(desk.get_by_role("heading",name="My trips")).to_be_visible()
        desk.get_by_role("button",name="Offered",exact=True).click()
        expect(desk.get_by_text("Synthetic demo hatchback · 2 passenger seats").first).to_be_visible()

        passenger=browser.new_page(viewport={"width":1440,"height":960})
        login(passenger,url,rider)
        passenger.set_viewport_size({"width":390,"height":844})
        complete_setup(passenger,"rider")
        verify(passenger,url,"SYNTHETIC2","University Seat Number (USN)")
        passenger.goto(url+"/find")
        assert passenger.get_by_label("Campus point").locator("option:checked").inner_text() == "Synthetic campus meeting point"
        passenger.goto(url+"/home")
        expect(passenger.get_by_role("navigation",name="Mobile navigation")).to_be_visible()
        expect(passenger.get_by_role("heading",name="Hello, Synthetic Rider")).to_be_visible()
        expect(passenger.get_by_role("button",name="Recenter map")).to_be_visible()
        assert passenger.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        capture(passenger,output,"08-mobile-home")
        passenger.set_viewport_size({"width":1440,"height":960})
        passenger.goto(url+"/find")
        fill_time(passenger,"Window start",start)
        fill_time(passenger,"Window end",end)
        passenger.get_by_role("button",name="Search rides").click()
        expect(passenger.get_by_text("Synthetic Driver",exact=True)).to_be_visible()
        capture(passenger,output,"09-find-a-ride")
        passenger.get_by_text("Saved search filters",exact=True).click()
        expect(passenger.get_by_text("New-ride alerts are not sent",exact=False)).to_be_visible()
        passenger.get_by_label("Filter name").fill("Synthetic commute")
        passenger.get_by_role("button",name="Save search filters",exact=True).click()
        expect(passenger.get_by_role("button",name="Synthetic commute",exact=True)).to_be_visible()
        passenger.get_by_role("button",name="View details").click()
        expect(passenger.get_by_role("dialog",name="Ride details")).to_be_visible()
        expect(passenger.get_by_role("button",name="Request a seat")).to_be_visible()
        capture(passenger,output,"10-ride-details")
        passenger.get_by_role("button",name="Request a seat").click()
        expect(passenger.get_by_role("dialog",name="Review seat request")).to_be_visible()
        capture(passenger,output,"11-booking-review")
        passenger.get_by_role("button",name="Send seat request").click()
        expect(passenger.get_by_text("Seat request sent.",exact=False)).to_be_visible()
        desk.goto(url+"/trips?tab=requests")
        desk.get_by_role("button",name="View trip").click()
        expect(desk.get_by_text("Pickup: Synthetic Hebbal meeting point · stop 1 of 1 along the route",exact=True)).to_be_visible()
        desk.get_by_role("button",name="Accept seat").click()
        expect(desk.get_by_text("Changes saved.",exact=True)).to_be_visible()
        passenger.goto(url+"/trips?tab=requests")
        passenger.get_by_role("button",name="View trip").click()
        passenger.get_by_text("I agree to this ride and contribution estimate.").click()
        passenger.get_by_role("button",name="Confirm booking").click()
        expect(passenger.get_by_role("dialog")).to_have_count(0)
        passenger.goto(url+"/trips")
        passenger.get_by_role("button",name="View trip").click()
        passenger.get_by_role("button",name="Consent to share email").click()
        expect(passenger.get_by_role("button",name="Withdraw email consent")).to_be_visible()
        desk.goto(url+"/trips")
        desk.get_by_role("button",name="View trip").click()
        desk.get_by_role("button",name="Consent to share email").click()
        desk.get_by_role("button",name="Check shared email").click()
        expect(desk.get_by_text(rider[0],exact=True)).to_be_visible()
        capture(desk,output,"12-confirmed-trip")
        desk.get_by_role("button",name="Withdraw email consent").click()
        expect(desk.get_by_text(rider[0],exact=True)).to_have_count(0)
        passenger.get_by_role("button",name="Get boarding code").click()
        code=passenger.locator(".code").inner_text().strip()
        desk.get_by_label("Passenger code").fill(code)
        desk.get_by_role("button",name="Confirm boarding").click()
        expect(desk.get_by_role("button",name="Confirm arrival")).to_be_visible()
        desk.get_by_role("button",name="Confirm arrival").click()
        passenger.goto(url+"/trips")
        passenger.get_by_role("button",name="View trip").click()
        passenger.get_by_role("button",name="Confirm arrival").click()
        expect(passenger.get_by_role("dialog")).to_have_count(0)
        passenger.goto(url+"/trips")
        passenger.get_by_role("button",name="Past").click()
        passenger.get_by_role("button",name="View trip").click()
        passenger.get_by_role("button",name="Submit rating").click()
        expect(passenger.get_by_text("Changes saved.",exact=True)).to_be_visible()
        capture(passenger,output,"13-my-trips")
        passenger.get_by_text("Report a concern",exact=True).click()
        passenger.get_by_label("What happened?").fill("Synthetic browser review case.")
        passenger.get_by_role("button",name="Send report").click()
        expect(passenger.get_by_text("Report sent to the restricted review queue.")).to_be_visible()
        admin_page.get_by_role("button",name="Restricted reports").click()
        expect(admin_page.get_by_text("Unsafe driving · submitted",exact=True)).to_be_visible()
        capture(admin_page,output,"14a-restricted-reports")
        passenger.get_by_role("button",name="Block this commuter").click()
        passenger.get_by_role("button",name="Confirm block").click()
        expect(passenger.get_by_text("Changes saved.",exact=True)).to_be_visible()
        passenger.goto(url+"/safety")
        expect(passenger.get_by_role("heading",name="Safety centre")).to_be_visible()
        capture(passenger,output,"14-safety-centre")
        passenger.goto(url+"/impact")
        passenger.get_by_role("button",name="Calculate estimate").click()
        expect(passenger.get_by_text("Tailpipe CO₂ avoided",exact=True)).to_be_visible()
        capture(passenger,output,"15-personal-impact")
        assert not errors,errors
        browser.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots",type=Path)
    parser.add_argument("--channel",default=None)
    args=parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="bmsmiles-web-smoke-") as temporary:
        db=Path(temporary)/"demo.db"
        accounts=build(db)
        admin_id=auth.authenticate(*accounts[0],db)
        campus.import_roster(admin_id,f"identity_id,email,category,active\nSYNTHETIC1,{accounts[1][0]},faculty,1",db)
        # These 16 accounts belong only to this explicitly labelled test fixture.
        domain=accounts[0][0].split("@")[1]
        for index in range(16):
            uid=auth.register_commuter(f"synthetic.analytics{index}@{domain}",token_urlsafe(20),True,db)
            save_profile(uid,CommuteProfile(f"Synthetic cohort {index}","student","hebbal",510,540,960,990,"bus"),db)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=s.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        env=dict(os.environ,MOBILITY_DB_PATH=str(db),BMSMILES_DEMO="1",BMSMILES_SECRET=token_urlsafe(40),
                 BMSMILES_SESSION_SECRET=token_urlsafe(40),BMSMILES_ORIGINS=url)
        log_path=Path(temporary)/"server.log"
        with log_path.open("w",encoding="utf-8") as log:
            launcher = """
import sys
import uvicorn
from core import bookings, safety, trips
now = trips.campus_now().replace(hour=8, minute=35, second=0, microsecond=0)
trips.campus_now = bookings.campus_now = safety.campus_now = lambda: now
uvicorn.run('backend.main:app', host='127.0.0.1', port=int(sys.argv[1]), access_log=False)
"""
            process=subprocess.Popen([sys.executable,"-c",launcher,str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
            try:
                startup=ready(url,process)
                browser_run(url,accounts,args.screenshots,args.channel)
                print(f"Chromium E2E passed. Health ready after {startup:.0f} ms. Layout widths 360/390/768/1024/1440 checked.")
            finally:
                process.terminate()
                process.wait(timeout=15)


if __name__=="__main__":
    main()

