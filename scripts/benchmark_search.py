"""Benchmark commute search against a disposable, synthetic 5,000-trip database."""

import argparse
import os
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

os.environ["BMSMILES_ENABLE_REAL_TRIPS"] = "1"

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import config
from core import bookings, campus, profiles
from core.auth import create_admin, register_commuter
from core.clock import campus_today
from core.db import database, initialize_database
from core.trips import TRIP_SELECT
from core.zones import CommuteNetwork, load_network


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--trips",type=int,default=5000)
    parser.add_argument("--searches",type=int,default=100)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bmsmiles-search-bench-") as directory:
        path=Path(directory)/"benchmark.db"
        initialize_database(path)
        admin=create_admin("benchmark.admin@"+config.COLLEGE_EMAIL_DOMAIN.strip(),"BenchAdminPassphrase!2040",True,path)
        driver=register_commuter("benchmark.driver@"+config.COLLEGE_EMAIL_DOMAIN.strip(),"BenchDriverPassphrase!2040",True,path)
        rider=register_commuter("benchmark.rider@"+config.COLLEGE_EMAIL_DOMAIN.strip(),"BenchRiderPassphrase!2040",True,path)
        roster="identity_id,email,category,active\nBENCHDRV,benchmark.driver@"+config.COLLEGE_EMAIL_DOMAIN.strip()+",staff,1\nBENCHRID,benchmark.rider@"+config.COLLEGE_EMAIL_DOMAIN.strip()+",student,1\n"
        campus.import_roster(admin,roster,path)
        for user in (driver,rider):
            with database(path) as conn:
                conn.execute("INSERT INTO account_security(user_id,email_verified_at,adult_attested_at) VALUES (?,1,1)",(user,))
        defaults=dict(campus_role="student",zone_id="hebbal",arrival_start=500,arrival_end=570,
                      departure_start=950,departure_end=1010,current_mode="bus")
        profiles.save_profile(driver,profiles.CommuteProfile(alias="Benchmark driver",**defaults),path)
        profiles.save_profile(rider,profiles.CommuteProfile(alias="Benchmark rider",**defaults),path)
        stop=campus.save_stop(admin,"Benchmark pickup","hebbal",db_path=path)
        hub=campus.save_stop(admin,"Benchmark campus",None,db_path=path)
        vehicle=campus.add_vehicle(driver,"car","Synthetic test car","Blue","BENCH123",3,"petrol",15,path)
        trip_day=(campus_today()+timedelta(days=7)).isoformat()
        campus.review_vehicle(admin,vehicle,trip_day,trip_day,path)
        with database(path) as conn:
            conn.execute("INSERT INTO campus_roster(identity_id,email,category,active) VALUES ('BENCHADM',?,'staff',1)",
                         ("benchmark.admin@"+config.COLLEGE_EMAIL_DOMAIN.strip(),))
            conn.executemany("""INSERT INTO trips(driver_id,vehicle_id,stop_id,campus_id,direction,day,start_min,end_min,
                               deadline,seats,helmets,detour_km,status) VALUES (?,?,?,?,?,?,510,560,NULL,3,0,0,'open')""",
                             ((driver,vehicle,stop,hub,"inbound",trip_day) for _ in range(args.trips)))
            conn.execute("INSERT INTO ride_stops(ride_id,stop_id,sequence) SELECT id,?,1 FROM trips",(stop,))
            discovery_sql=TRIP_SELECT+"""
                JOIN ride_stops candidate ON candidate.ride_id=t.id AND candidate.stop_id=?
                JOIN campus_stops pick ON pick.id=candidate.stop_id AND pick.active=1
                WHERE t.day=? AND t.direction=? AND t.status='open'
                  AND (? IS NULL OR t.campus_id=?) AND (? IS NULL OR t.id=?)
                  AND t.start_min<=? AND t.end_min>=? AND NOT EXISTS
                  (SELECT 1 FROM bookings b WHERE b.trip_id=t.id AND b.rider_id=?
                   AND b.state IN ('requested','accepted','confirmed','boarded'))
                ORDER BY t.start_min,t.id"""
            plan=conn.execute("EXPLAIN QUERY PLAN "+discovery_sql,
                 (stop,trip_day,"inbound",None,None,None,None,560-config.MIN_ARRIVAL_OVERLAP,
                  510+config.MIN_ARRIVAL_OVERLAP,rider)).fetchall()
        network=CommuteNetwork.from_config(*load_network())
        timings=[]
        for _ in range(args.searches):
            start=time.perf_counter()
            bookings.discover(rider,date.fromisoformat(trip_day),"inbound",stop,510,560,None,False,network,db_path=path)
            timings.append((time.perf_counter()-start)*1000)
        timings.sort()
        pct=lambda value:round(timings[min(len(timings)-1,round((len(timings)-1)*value))],2)
        print(f"database: disposable synthetic data; {args.trips} trips; {args.searches} searches")
        print(f"p50_ms={pct(.50)} p95_ms={pct(.95)} max_ms={max(timings):.2f}")
        print("query_plan:")
        for row in plan:
            print("  "+row["detail"])


if __name__=="__main__":
    main()
