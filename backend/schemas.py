from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

Direction = Literal["inbound","outbound"]
VehicleKind = Literal["car","bike"]
Fuel = Literal["petrol","diesel"]
Mode = Literal["car","bike","bus","metro","walk","cycle"]
ImpactMode = Literal["carpool","bus","metro","walk","cycle"]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Login(Payload):
    email: str = Field(max_length=254)
    password: SecretStr = Field(min_length=1,max_length=72)


class Register(Login):
    consent: bool


class Email(Payload):
    email: str = Field(max_length=254)


class Code(Payload):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Recovery(Email, Code):
    password: SecretStr = Field(min_length=10,max_length=72)


class Identity(Payload):
    identity_id: str = Field(min_length=3,max_length=32)


class Password(Payload):
    password: SecretStr = Field(min_length=1,max_length=72)
    new_password: SecretStr | None = Field(default=None,max_length=72)


class Phone(Payload):
    phone: str | None = Field(default=None,max_length=32)


class CommuteDetails(Payload):
    zone_id: str = Field(max_length=80)
    arrival_start: int = Field(ge=0,lt=1440)
    arrival_end: int = Field(ge=1,le=1440)
    departure_start: int = Field(ge=0,lt=1440)
    departure_end: int = Field(ge=1,le=1440)
    current_mode: Mode
    vehicle_type: VehicleKind | None = None
    fuel_type: Fuel | None = None
    mileage_km_per_litre: float | None = None
    seats_offered: int = Field(default=0,ge=0,le=8)
    seats_needed: int = Field(default=0,ge=0,le=8)
    willing_to_switch: bool = False


class Profile(CommuteDetails):
    alias: str = Field(min_length=1,max_length=40)
    campus_role: Literal["student","staff"]


class Preferences(Payload):
    role: Literal["rider","driver","both"]
    weekdays: int = Field(ge=1,le=127)
    vehicle_kind: VehicleKind | None = None
    wait_minutes: int = Field(default=10,ge=0,le=60)
    no_smoking: bool = True
    preferred_stop_id: int | None = None
    preferred_campus_id: int | None = None
    preferred_detour_km: float | None = Field(default=None, ge=0, le=30)


class CommuteSetup(Payload):
    profile: CommuteDetails
    preferences: Preferences


class Vehicle(Payload):
    kind: VehicleKind
    model: str = Field(min_length=1,max_length=80)
    colour: str = Field(min_length=1,max_length=32)
    registration: str = Field(min_length=4,max_length=26)
    seats: int = Field(ge=1,le=8)
    fuel: Fuel
    mileage: float = Field(gt=0,le=200)


class Leg(Payload):
    vehicle_id: int
    stop_id: int
    campus_id: int
    direction: Direction
    start_min: int = Field(ge=0,lt=1440)
    end_min: int = Field(ge=1,le=1440)
    deadline: int | None = Field(default=None,ge=1,le=1440)
    seats: int = Field(ge=1,le=8)
    helmets: bool = False
    detour_km: float = Field(default=0,ge=0,le=30)
    stop_ids: tuple[int, ...] = Field(default=(), max_length=4)


class Offer(Leg):
    day: date
    weekdays: int = Field(default=0,ge=0,le=127)


class EditOffer(Leg):
    cancel_request_ids: tuple[int, ...] = ()


class Window(Payload):
    start: int = Field(ge=0,lt=1440)
    end: int = Field(ge=1,le=1440)


class Seat(Window):
    stop_id: int
    vehicle_kind: VehicleKind | None = None
    helmets: bool = False


class SeatRequest(Seat):
    request_token: str | None = Field(default=None, min_length=16, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class Search(Seat):
    day: date
    direction: Direction
    campus_id: int | None = None
    minimum_seats: int = Field(default=1,ge=1,le=8)
    maximum_paise: int | None = Field(default=None,ge=0,le=1000000)
    sort: Literal["match","earliest","cost","distance"] = "match"
    page: int = Field(default=0,ge=0,le=100)


class Reason(Payload):
    reason: str = Field(default="",max_length=180)


class BookingAction(Reason):
    action: Literal["accept","decline","confirm","cancel","no_show"]
    agree: bool = False


class Consent(Payload):
    share: bool


class Interest(Window):
    direction: Direction
    weekdays: int = Field(ge=1,le=127)


class Day(Payload):
    day: date


class Toggle(Payload):
    active: bool


class Report(Payload):
    category: str = Field(max_length=64)
    description: str = Field(min_length=1,max_length=1000)


class Rating(Payload):
    score: int = Field(ge=1,le=5)


class Settlement(Payload):
    action: Literal["payer_marked","receipt_confirmed","disputed"]
    method: Literal["cash","upi"] | None = None


class Reminders(Payload):
    reminders: bool
    email_notifications: bool = True
    quiet_start: int | None = Field(default=None,ge=0,lt=1440)
    quiet_end: int | None = Field(default=None,ge=0,lt=1440)


class Estimate(Payload):
    mode: ImpactMode
    occupants: int = Field(default=2,ge=2,le=9)
    reported: bool = False


class CSV(Payload):
    content: str = Field(min_length=1,max_length=512000)


class PickupStop(Payload):
    name: str = Field(min_length=1, max_length=80)
    zone_id: str = Field(min_length=1, max_length=80)


class Stop(Payload):
    name: str = Field(min_length=1,max_length=80)
    zone_id: str | None = None
    lat: float | None = Field(default=None,ge=-90,le=90)
    lon: float | None = Field(default=None,ge=-180,le=180)


class StopCheck(Stop):
    zone_id: str


class StopMerge(Payload):
    source_id: int
    target_id: int


class Review(Payload):
    vehicle_until: date | None = None
    licence_until: date | None = None


class Calendar(Day):
    label: str = Field(min_length=1,max_length=100)
    kind: Literal["holiday","exam","event","special","placement"]


class Moderation(Payload):
    state: Literal["under_review","resolved","referred","closed"]
    outcome: str = Field(min_length=1,max_length=500)
    restrict_days: int = Field(default=0,ge=0,le=30)

