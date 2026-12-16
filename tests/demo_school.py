"""A rich, invented school used for demo states, dashboards and screenshots.

Everything here is made up: the Bøgh family (Anna 1A, Jonas 4B, Lars 6A) at
``demo.m.skoleintra.dk``. Dates are relative to ``DEMO_NOW`` (Tuesday 15 Dec
2026, 15:30), so screenshots are reproducible.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from foraeldreintra import (
    CalendarEvent,
    Child,
    Conversation,
    HomeworkItem,
    Lesson,
    LessonPlan,
    Link,
    Message,
    MonthlyPlan,
    MonthlyPlanDay,
    MonthlyPlanRef,
    Timetable,
    WeekPlan,
    WeekPlanDay,
)

TZ = ZoneInfo("Europe/Copenhagen")
DEMO_NOW = datetime(2026, 12, 15, 15, 30, tzinfo=TZ)
TODAY = DEMO_NOW.date()
MONDAY = TODAY - timedelta(days=TODAY.weekday())
BASE = "https://demo.m.skoleintra.dk"

ANNA = Child(id="101", slug="Anna_B%C3%B8gh", class_name="1A")
JONAS = Child(id="102", slug="Jonas_B%C3%B8gh", class_name="4B")
LARS = Child(id="103", slug="Lars_B%C3%B8gh", class_name="6A")
CHILDREN = [ANNA, JONAS, LARS]


# thread id -> messages (sender, (day, hour, minute), text, attachment names), oldest first.
DEMO_THREADS: dict[str, list[tuple[str, tuple[int, int, int], str, list[str]]]] = {
    "11": [("Lise Lærer", (14, 11, 25),
            "Kære forældre\n\nPå fredag klipper vi julepynt i 1A. Giv gerne jeres barn en kop med "
            "til gløgg og æbleskiver.\n\nGlædelig jul\nLise", [])],
    "12": [("Skolens kontor", (11, 9, 0),
            "Vi holder forældremøde for indskolingen tirsdag den 12. januar kl. 19.00 i salen.\n\n"
            "Tilmelding på https://demo.m.skoleintra.dk/tilmelding", [])],
    "21": [("SFO", (15, 8, 10), "Hermed januarplanen for SFO. Husk tøj til udeleg hver dag.",
            ["SFO-januar.pdf"])],
    "22": [("Per Pedersen", (10, 14, 5),
            "Svømning i 4B flyttes fra onsdag til torsdag i uge 2. Husk badetøj og håndklæde.", [])],
    "31": [("Mette Madsen", (14, 16, 40),
            "Kære forældre i 6A\n\nSe den vedhæftede pakkeliste til lejrskolen på Bornholm. "
            "Vi mødes ved skolen kl. 7.30.", ["Pakkeliste.pdf"]),
           ("Mette Madsen", (15, 7, 55),
            "Husk også sovepose og madpakke til første dag.", [])],
    "32": [("Ulla Ulriksen", (9, 12, 0),
            "6A har tysk prøve fredag i uge 3. Øv gloserne fra kapitel 4.", [])],
}


WEEKDAY_NAMES = ["Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag"]


def d(offset: int) -> date:
    return TODAY + timedelta(days=offset)


HOMEWORK = {
    "101": [
        (1, "Dansk", "Læs 15 minutter i læsebogen og tegn det, du har læst."),
        (2, "Matematik", "Arbejdsbog side 24-25."),
    ],
    "102": [
        (1, "Matematik", "Gør 7-tabellen færdig på arket."),
        (1, "Engelsk", "Lær de 10 gloser om vinter."),
        (3, "Natur/teknologi", "Svar på spørgsmålene på side 12."),
    ],
    "103": [
        (1, "Tysk", "Øv præsentationen af dig selv på 1 minut."),
        (2, "Dansk", "Aflever novelleanalysen på Classroom."),
        (6, "Matematik", "Opgave 4.1-4.8 i Kontext."),
    ],
}

TIMETABLE = {
    "101": ["DAN", "DAN", "MAT", "IDR", "MUS"],
    "102": ["MAT", "ENG", "DAN", "N/T", "BIL", "IDR"],
    "103": ["TYS", "MAT", "DAN", "DAN", "HIS", "FYS", "VAL"],
}
SLOTS = [
    ("08:00", "08:45"), ("08:45", "09:30"), ("10:00", "10:45"), ("10:45", "11:30"),
    ("12:00", "12:45"), ("12:45", "13:30"), ("13:30", "14:15"),
]


class DemoSchool:
    """Drop-in for ``foraeldreintra.ForaeldreIntraClient``."""

    def __init__(self, school_url: str = "", username: str = "", password: str = "", **kwargs):
        self.base_url = BASE

    async def close(self) -> None:
        return None

    async def login(self) -> None:
        return None

    async def children(self, refresh: bool = False) -> list[Child]:
        return CHILDREN

    async def homework(self, child: Child) -> list[HomeworkItem]:
        out = []
        for offset, subject, text in HOMEWORK[child.id]:
            links = []
            if subject == "Matematik" and child.id == "102":
                links = [Link("7-tabellen.pdf", f"{BASE}/file/1/7-tabellen.pdf")]
            out.append(
                HomeworkItem(
                    child_id=child.id, child_name=child.name, date=d(offset), date_text="",
                    subject=subject, text=text, raw_text=text, links=links,
                )
            )
        return out

    async def weekplan(self, child: Child, week: str | None = None) -> WeekPlan | None:
        if child.id != "101":
            return None
        lessons = {
            0: [LessonPlan("Dansk", "Vi arbejder med bogstavet F.")],
            1: [LessonPlan("Matematik", "Tal til 20. Lektie: Øv tælleremsen til torsdag.")],
            2: [LessonPlan("Idræt", "Husk idrætstøj og håndklæde.")],
            3: [LessonPlan("Dansk", "Lektie: Læs 'Mis med de blå øjne' til fredag.")],
            4: [LessonPlan("Klassens tid", "Juleklip og æbleskiver. Husk en kop.")],
        }
        return WeekPlan(
            child_id=child.id, child_name=child.name,
            week=f"{MONDAY.isocalendar().week}-{MONDAY.year}", title="Ugeplan",
            class_name="1A", url=f"{BASE}/parent/101/Anna_B%C3%B8gh/item/class/51-2026",
            general=[LessonPlan("Generelt", "Fredag er sidste skoledag før juleferien.")],
            days=[
                WeekPlanDay(date=MONDAY + timedelta(days=i), weekday=WEEKDAY_NAMES[i],
                            formatted_date=f"{(MONDAY + timedelta(days=i)).day}. dec.",
                            lessons=lessons[i])
                for i in range(5)
            ],
        )

    async def timetable(self, child: Child, week_of: date | None = None) -> Timetable:
        monday = week_of - timedelta(days=week_of.weekday()) if week_of else MONDAY
        lessons = []
        for day in range(5):
            subjects = TIMETABLE[child.id][: len(TIMETABLE[child.id]) - (day % 2)]
            for (start, end), subject in zip(SLOTS, subjects, strict=False):
                lessons.append(
                    Lesson(
                        date=monday + timedelta(days=day), weekday=WEEKDAY_NAMES[day],
                        start=start, end=end,
                        subject=subject, teacher="LL", room="A1", raw=f"LL {subject} A1",
                    )
                )
        return Timetable(child_id=child.id, child_name=child.name, week_start=monday,
                         url="", lessons=lessons)

    async def conversations(self, child: Child) -> list[Conversation]:
        rows = {
            "101": [("11", "Juleklip på fredag", "Lise Lærer", True, False, "Husk en kop til gløgg"),
                    ("12", "Forældremøde i januar", "Skolens kontor", False, False, None)],
            "102": [("21", "Månedsplan januar", "SFO", True, True, "Hermed januarplanen"),
                    ("22", "Svømning flyttes", "Per Pedersen", False, False, None)],
            "103": [("31", "Pakkeliste til lejrskolen", "Mette Madsen", True, True, "Se vedhæftet"),
                    ("32", "Tysk prøve", "Ulla Ulriksen", False, False, None)],
        }[child.id]
        return [
            Conversation(thread_id=t, subject=s, latest_message_id=int(t) * 10,
                         date_text="15. dec.", sender=sender, is_unread=unread,
                         has_attachments=att, preview=preview,
                         messages_count=len(DEMO_THREADS.get(t, [])) or 1)
            for t, s, sender, unread, att, preview in rows
        ]

    async def thread(self, child: Child, conversation: Conversation) -> list[Message]:
        out = []
        for i, (sender, when, text, files) in enumerate(DEMO_THREADS[conversation.thread_id]):
            sent = datetime(2026, 12, when[0], when[1], when[2], tzinfo=TZ)
            out.append(Message(
                id=conversation.latest_message_id - i, thread_id=conversation.thread_id,
                subject=conversation.subject, sender=sender,
                sent_text=f"{WEEKDAY_NAMES[sent.weekday()]}, {sent.day}. dec. 2026 {sent:%H:%M}",
                sent_at=sent, body_html="<p>" + text.replace("\n", "<br>") + "</p>", body_text=text,
                attachments=[Link(f, f"{BASE}/file/messageattach/{conversation.thread_id}{i}/{f}") for f in files],
                recipients=[child.class_name or ""],
            ))
        return out

    async def calendar_events(self, child: Child, start: datetime, end: datetime):
        def allday(offset: int, title: str, eid: str) -> CalendarEvent:
            day = d(offset)
            return CalendarEvent(
                id=eid, title=title, start=datetime(day.year, day.month, day.day, tzinfo=TZ),
                end=datetime(day.year, day.month, day.day, 23, 55, tzinfo=TZ), all_day=True,
            )

        events = {
            "101": [allday(3, "Juleafslutning i kirken", "e1")],
            "102": [allday(3, "Juleafslutning i kirken", "e2"),
                    allday(1, "Klassens time: pakkeleg", "e3")],
            "103": [allday(3, "Juleafslutning i kirken", "e4"),
                    allday(22, "Lejrskole til Bornholm", "e5")],
        }
        return events[child.id]

    async def monthly_plans(self, child: Child, **kwargs) -> list[MonthlyPlanRef]:
        if child.id not in ("101", "102"):
            return []
        kind = "SFO" if child.id == "101" else "Klub"
        return [
            MonthlyPlanRef(
                child_id=child.id, child_name=child.name,
                attachment=Link(f"{kind}-december.pdf",
                                f"{BASE}/file/messageattach/9{child.id}/{kind}-december.pdf"),
                message_id=int(child.id) * 100, thread_id="21", subject=f"{kind} december",
                sender=kind, sent_text="", sent_at=None, year=TODAY.year, month=TODAY.month,
                kind=kind,
            )
        ]

    async def download(self, attachment: Link) -> bytes:
        return b"%PDF-1.4 demo"


def demo_plan(data: bytes, ref: MonthlyPlanRef) -> MonthlyPlan:
    acts = {
        "SFO": ["Juleklip i værkstedet", "Bålhygge med snobrød", "Julefilm i salen",
                "Pakkeleg", "Lukket, juleferie"],
        "Klub": ["Brætspilsturnering", "Bagning af pebernødder", "Fodbold i hallen",
                 "Juleafslutning med disko", "Lukket, juleferie"],
    }[ref.kind]
    days = [
        MonthlyPlanDay(date=MONDAY + timedelta(days=i), weekday=WEEKDAY_NAMES[i], text=acts[i],
                       activities=[acts[i]], extra=[])
        for i in range(5)
    ]
    return MonthlyPlan(title=f"{ref.kind} december", year=TODAY.year, month=TODAY.month,
                       kind=ref.kind, days=days, other_pages=["Kære forældre …"])
