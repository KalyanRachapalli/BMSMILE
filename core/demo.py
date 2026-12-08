"""Create a dedicated synthetic walkthrough database with random passwords."""

import argparse
import os
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

import config
from core import campus
from core.auth import create_admin, normalize_email, register_commuter
from core.db import database, initialize_database
from core.profiles import CommuteProfile, save_profile


def build(destination):
    destination = destination.resolve()
    if destination.exists() or destination == config.ORIGINAL_DB_PATH.resolve():
        raise FileExistsError("Choose a new destination for synthetic data.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    credentials = [(normalize_email(f"synthetic.{role}@{config.COLLEGE_EMAIL_DOMAIN}"), token_urlsafe(24))
                   for role in ("admin","driver","rider")]
    with TemporaryDirectory(prefix=".synthetic-",dir=destination.parent) as temp:
        path = Path(temp)/"demo.db"
        initialize_database(path)
        admin = create_admin(*credentials[0],True,path)
        driver = register_commuter(*credentials[1],True,path,phone="+919000000001")
        rider = register_commuter(*credentials[2],True,path,phone="+919000000002")
        for uid,name,mode in ((driver,"Synthetic Driver","car"),(rider,"Synthetic Rider","bus")):
            save_profile(uid,CommuteProfile(name,"student","hebbal",510,540,960,990,mode),path)
        campus.import_roster(admin,"identity_id,email,category,active\n" +
                             "\n".join(f"SYNTHETIC{index},{email},student,1"
                                       for index,(email,_) in enumerate(credentials[1:],1)),path)
        campus.save_stop(admin,"Synthetic Hebbal meeting point","hebbal",db_path=path)
        campus.save_stop(admin,"Synthetic campus meeting point",None,db_path=path)
        with database(path) as conn:
            conn.execute("INSERT INTO moderators VALUES (?)",(admin,))
            conn.execute("INSERT INTO app_metadata VALUES ('dataset','synthetic')")
        os.link(path,destination)
    return credentials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True,type=Path)
    args = parser.parse_args()
    # Ensure interactive delivery is available before provisioning credentials.
    with open("CONOUT$" if os.name=="nt" else "/dev/tty","w",encoding="utf-8") as terminal:
        terminal.write("Creating synthetic demo accounts. Save the following credentials privately.\n")
        for email,password in build(args.db):
            terminal.write(f"{email}  {password}\n")
    print("Synthetic database created. Enable demo mode when launching it.")


if __name__ == "__main__":
    main()

