from datetime import date

from foraeldreintra.models import (
    HomeworkItem,
    Lesson,
    LessonPlan,
    Link,
    Timetable,
    WeekPlan,
    WeekPlanDay,
)

from custom_components.foraeldreintra.api import (
    Child,
    homework_to_legacy,
    timetable_to_legacy,
    weekplan_to_legacy,
)
from custom_components.foraeldreintra.homework_ids import build_homework_id


def test_child_uses_preserved_path_name_for_urls():
    child = Child(id="123", name="Anna Bøgh", path_name="Anna_B%C3%B8gh")
    assert child.url_name == "Anna_B%C3%B8gh"
    assert child.to_lib().slug == "Anna_B%C3%B8gh"


def test_child_builds_encoded_url_name_from_display_name():
    child = Child(id="123", name="Anna Bøgh")
    assert child.url_name == "Anna_B%C3%B8gh"


def test_homework_keeps_legacy_fields_and_stable_id():
    item = HomeworkItem(
        child_id="1",
        child_name="Anna Bøgh",
        date=date(2026, 12, 15),
        date_text="Tirsdag, 15. dec. 2026",
        subject="Matematik",
        text="Løs opgave 1\nLøs opgave 2",
        raw_text="Løs opgave 1 Løs opgave 2",
        links=[Link("Ark", "https://demo.m.skoleintra.dk/file/1/ark.pdf")],
    )
    legacy = homework_to_legacy(item)
    assert legacy["dato"] == "2026-12-15"
    assert legacy["fag"] == "Matematik"
    # 2.x flattened text keeps homework ids (and "done" marks) stable.
    assert legacy["tekst"] == "Løs opgave 1 Løs opgave 2"
    assert legacy["tekst_linjer"] == "Løs opgave 1\nLøs opgave 2"
    assert legacy["links"] == [
        {"tekst": "Ark", "url": "https://demo.m.skoleintra.dk/file/1/ark.pdf"}
    ]
    assert build_homework_id(
        child_name="Anna Bøgh",
        date_text=legacy["dato"],
        subject=legacy["fag"],
        title="",
        description=legacy["tekst"],
        source="homework",
    ) == build_homework_id("anna bøgh", "2026-12-15", "MATEMATIK", "", "løs opgave 1  løs opgave 2", "homework")


def test_weekplan_maps_to_2x_shape():
    plan = WeekPlan(
        child_id="1",
        child_name="Jonas Bøgh",
        week="51-2026",
        title="Ugeplan",
        class_name="4B",
        url="https://demo.m.skoleintra.dk/x",
        general=[LessonPlan("Dansk", "Læs 20 min hver dag")],
        days=[
            WeekPlanDay(
                date=date(2026, 12, 14),
                weekday="Mandag",
                formatted_date="14. dec.",
                lessons=[LessonPlan("Matematik", "Brøker")],
            )
        ],
    )
    legacy = weekplan_to_legacy(plan)
    assert legacy["title"] == "Ugeplan for 4B - uge 51-2026"
    assert legacy["items"][0] == {
        "type": "general", "subject": "Dansk", "content_text": "Læs 20 min hver dag",
    }
    assert legacy["days"][0]["date"] == "2026-12-14"
    assert legacy["items"][1]["type"] == "day"


def test_timetable_maps_to_2x_shape():
    table = Timetable(
        child_id="1",
        child_name="Lars Bøgh",
        week_start=date(2026, 12, 14),
        url="u",
        lessons=[
            Lesson(
                date=date(2026, 12, 14), weekday="Mandag", start="08:05", end="09:05",
                subject="HDS", teacher="FF", room="B07", raw="FF HDS B07",
                teacher_absent=True, has_substitute=True,
                substitute_text="VV er vikar for FF", substitute_teacher="VV", absent_teacher="FF",
            )
        ],
    )
    legacy = timetable_to_legacy(table)
    assert legacy["week"] == "51-2026"
    assert legacy["title"] == "Skoleskema - uge 51"
    assert legacy["lessons"][0]["time"] == "08:05 - 09:05"
    assert legacy["lessons"][0]["has_substitute"] is True
    assert legacy["days"][0]["date"] == "2026-12-14"
