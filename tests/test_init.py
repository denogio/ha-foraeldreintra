"""End-to-end: set up the integration in a real Home Assistant with a fake school."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from foraeldreintra import (
    CalendarEvent,
    Child,
    CommunicationError,
    Conversation,
    HomeworkItem,
    InvalidCredentialsError,
    Lesson,
    LessonPlan,
    Link,
    Message,
    MonthlyPlan,
    MonthlyPlanDay,
    MonthlyPlanRef,
    Recipient,
    Timetable,
    WeekPlan,
    WeekPlanDay,
)
import pytest
import voluptuous as vol
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from homeassistant.config_entries import ConfigEntryState, SOURCE_REAUTH
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.foraeldreintra.const import DOMAIN, EVENT_NEW_ITEM

TZ = ZoneInfo("Europe/Copenhagen")
TODAY = datetime.now(TZ).date()
MONDAY = TODAY - timedelta(days=TODAY.weekday())
ANNA = Child(id="101", slug="Anna_B%C3%B8gh", class_name="1A")
JONAS = Child(id="102", slug="Jonas_B%C3%B8gh", class_name="4B")


class FakeSchool:
    """Stands in for foraeldreintra.ForaeldreIntraClient."""

    instances: list[FakeSchool] = []
    fail_login = False

    def __init__(self, school_url, username, password, **kwargs):
        self.base_url = "https://demo.m.skoleintra.dk"
        self.conversations_by_child = {
            "101": [self._conv("1", "Juleklip", "Lise Lærer", unread=True)],
            "102": [self._conv("2", "Månedsplan januar", "SFO", attachments=True)],
        }
        self.thread_calls = 0
        self.marked: list[tuple[str, str, int, bool]] = []
        self.downloads: list[str] = []
        self.recipient_calls = 0
        self.replies: list[tuple[str, str, int, str]] = []
        self.sent: list[tuple[str, list[str], str, str]] = []
        self.send_error: Exception | None = None
        FakeSchool.instances.append(self)

    @staticmethod
    def _conv(thread, subject, sender, unread=False, attachments=False):
        return Conversation(
            thread_id=thread, subject=subject, latest_message_id=int(thread) * 10,
            date_text="15. dec.", sender=sender, is_unread=unread,
            has_attachments=attachments, preview="Hej forældre",
            latest_inbox_message_id=int(thread) * 10 - 1,
        )

    async def close(self):
        return None

    async def login(self):
        if FakeSchool.fail_login:
            raise InvalidCredentialsError("bad password")

    async def children(self, refresh=False):
        if FakeSchool.fail_login:
            raise InvalidCredentialsError("bad password")
        return [ANNA, JONAS]

    async def homework(self, child):
        return [
            HomeworkItem(
                child_id=child.id, child_name=child.name, date=TODAY + timedelta(days=1),
                date_text="", subject="Dansk", text=f"Læs side 4 ({child.first_name})",
                raw_text=f"Læs side 4 ({child.first_name})",
                links=[Link("Ark", "https://demo.m.skoleintra.dk/file/1/ark.pdf")],
            )
        ]

    async def weekplan(self, child, week=None):
        if child.id != "101":
            return None
        return WeekPlan(
            child_id=child.id, child_name=child.name,
            week=f"{MONDAY.isocalendar().week}-{MONDAY.year}", title="Ugeplan",
            class_name="1A", url="u",
            general=[LessonPlan("Dansk", "Husk idrætstøj om fredagen.")],
            days=[
                WeekPlanDay(
                    date=MONDAY + timedelta(days=i), weekday="", formatted_date="",
                    lessons=[LessonPlan("Matematik", "Lektie: Øv 5-tabellen til torsdag.")]
                    if i == 0 else [],
                )
                for i in range(5)
            ],
        )

    async def timetable(self, child, week_of=None):
        return Timetable(
            child_id=child.id, child_name=child.name, week_start=MONDAY, url="u",
            lessons=[Lesson(date=MONDAY, weekday="Mandag", start="08:00", end="09:00",
                            subject="DAN", teacher="LL", room="A1", raw="LL DAN A1")],
        )

    async def conversations(self, child):
        return self.conversations_by_child[child.id]

    async def calendar_events(self, child, start, end):
        day = TODAY + timedelta(days=3)
        return [
            CalendarEvent(
                id=f"0_{child.id}", title="Juleafslutning",
                start=datetime(day.year, day.month, day.day, tzinfo=TZ),
                end=datetime(day.year, day.month, day.day, 23, 55, tzinfo=TZ),
                all_day=True,
            )
        ]

    async def monthly_plans(self, child, **kwargs):
        if child.id != "102":
            return []
        return [
            MonthlyPlanRef(
                child_id=child.id, child_name=child.name,
                attachment=Link("SFO-plan.pdf", "https://demo.m.skoleintra.dk/file/messageattach/9/SFO-plan.pdf"),
                message_id=20, thread_id="2", subject="Månedsplan", sender="SFO",
                sent_text="", sent_at=None, year=TODAY.year, month=TODAY.month, kind="SFO",
            )
        ]

    async def thread(self, child, conversation):
        self.thread_calls += 1
        return [
            Message(
                id=conversation.latest_message_id, thread_id=conversation.thread_id,
                subject=conversation.subject, sender="Lise Lærer",
                sent_text="Mandag, 14. dec. 2026 11:25",
                sent_at=datetime(2026, 12, 14, 11, 25, tzinfo=TZ),
                body_html="<p>Hej forældre</p>", body_text="Hej forældre",
                attachments=[
                    Link("pakkeliste.pdf", "https://demo.m.skoleintra.dk/file/messageattach/7/pakkeliste.pdf"),
                    Link("side.html", "https://demo.m.skoleintra.dk/file/messageattach/8/side.html"),
                ],
                recipients=["1A"],
            )
        ]

    async def mark_read(self, child, conversation, *, read=True):
        self.marked.append(
            (child.id, conversation.thread_id, conversation.latest_inbox_message_id, read)
        )

    async def message_recipients(self, child):
        self.recipient_calls += 1
        return [
            Recipient(id="KH", name="Karen Holm", group="Staff"),
            Recipient(id="MM", name="Mette Madsen", group="Staff"),
            Recipient(id="LL", name="Lise Leder", group="SchoolManagement"),
        ]

    async def reply(self, child, conversation, text):
        if self.send_error:
            raise self.send_error
        self.replies.append(
            (child.id, conversation.thread_id, conversation.latest_inbox_message_id, text)
        )

    async def send_message(self, child, recipients, subject, text):
        if self.send_error:
            raise self.send_error
        self.sent.append((child.id, [r.id for r in recipients], subject, text))

    async def download(self, attachment):
        self.downloads.append(attachment.url)
        return b"%PDF-1.4 fake"


def _fake_plan(data, ref):
    return MonthlyPlan(
        title="Månedsplan", year=TODAY.year, month=TODAY.month, kind="SFO",
        days=[MonthlyPlanDay(date=TODAY, weekday="", text="Juleklip",
                             activities=["Juleklip"], extra=["Lars"])],
        other_pages=["Kære forældre"],
    )


@pytest.fixture
def school():
    FakeSchool.instances = []
    FakeSchool.fail_login = False
    with (
        patch("custom_components.foraeldreintra.api.ForaeldreIntraClient", FakeSchool),
        patch("custom_components.foraeldreintra.extras._parse_pdf", _fake_plan),
    ):
        yield FakeSchool


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    e = MockConfigEntry(
        domain=DOMAIN,
        data={"school_url": "demo", "username": "forælder", "password": "hemmelig"},
        options={"weekplan_derived_homework_enabled": True},
        unique_id="demo::forælder",
    )
    e.add_to_hass(hass)
    return e


async def _setup(hass, entry):
    hass.config.language = "da"
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_creates_entities(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    reg = er.async_get(hass)
    ids = {e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    assert "sensor.foraeldreintra_anna_bogh_beskeder" in ids
    assert "sensor.foraeldreintra_jonas_bogh_manedsplan" in ids
    assert "sensor.foraeldreintra_anna_bogh_ugeplan_opgaver" in ids
    assert "calendar.foraeldreintra_anna_bogh_skolekalender" in ids
    assert "calendar.foraeldreintra_jonas_bogh_manedsplan" in ids
    assert "event.foraeldreintra_nyt" in ids
    assert "sensor.foraeldreintra_lektier_alle" in ids
    assert "sensor.foraeldreintra_anna_bogh_lektier" in ids
    assert "calendar.foraeldreintra_anna_bogh_skoleskema" in ids

    messages = hass.states.get("sensor.foraeldreintra_anna_bogh_beskeder")
    assert messages.state == "1"
    assert messages.attributes["seneste_emne"] == "Juleklip"

    plan = hass.states.get("sensor.foraeldreintra_jonas_bogh_manedsplan")
    assert plan.state == "SFO: Juleklip"
    assert plan.attributes["pdfs"][0]["pdf_path"].startswith(f"/api/foraeldreintra/{entry.entry_id}/pdf/")

    tasks = hass.states.get("sensor.foraeldreintra_anna_bogh_ugeplan_opgaver")
    kinds = {t["type"] for t in tasks.attributes["tasks"]}
    assert kinds == {"homework", "reminder"} or kinds <= {"homework", "reminder"}

    # Homework from the weekly plan is merged into the homework list when enabled.
    homework = [
        s for s in hass.states.async_all("sensor") if s.attributes.get("items") is not None
    ]
    assert any(i.get("source") == "weekplan" for s in homework for i in s.attributes["items"])


async def test_pdf_view_requires_auth_and_serves_pdf(
    hass, enable_integration, school, entry, hass_client, hass_client_no_auth
):
    await _setup(hass, entry)
    path = hass.states.get("sensor.foraeldreintra_jonas_bogh_manedsplan").attributes["pdfs"][0]["pdf_path"]

    anonymous = await hass_client_no_auth()
    assert (await anonymous.get(path)).status == 401

    client = await hass_client()
    resp = await client.get(path)
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "application/pdf"
    assert await resp.read() == b"%PDF-1.4 fake"
    assert (await client.get(path + "x")).status == 404


async def test_new_message_fires_event(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    captured = async_capture_events(hass, EVENT_NEW_ITEM)

    coordinator = hass.data[DOMAIN][entry.entry_id]
    school.instances[-1].conversations_by_child["101"].insert(
        0, FakeSchool._conv("3", "Ny besked", "Lise Lærer", unread=True)
    )
    await coordinator.extras.async_refresh()
    await hass.async_block_till_done()

    seen = [e.data for e in captured]
    assert [e["type"] for e in seen] == ["new_message"]
    assert seen[0]["emne"] == "Ny besked"
    state = hass.states.get("event.foraeldreintra_nyt")
    assert state.attributes["event_type"] == "new_message"


async def test_invalid_credentials_start_reauth(hass, enable_integration, school, entry):
    school.fail_login = True
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == SOURCE_REAUTH for f in flows)


async def test_reauth_flow_updates_password(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "forælder", "password": "ny"}
    )
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "ny"


async def test_user_flow(hass, enable_integration, school):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"school_url": "demo", "username": "u", "password": "p"}
    )
    assert result["type"] == "create_entry"


async def test_diagnostics_has_no_names_or_credentials(hass, enable_integration, school, entry):
    from custom_components.foraeldreintra.diagnostics import async_get_config_entry_diagnostics

    await _setup(hass, entry)
    await hass.data[DOMAIN][entry.entry_id].extras.async_refresh()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = repr(diag)
    for secret in ("hemmelig", "forælder", "Anna", "Jonas", "Bøgh"):
        assert secret not in text
    assert diag["children"][0]["homework_items"] == 1
    assert diag["extras"]["messages"] == {"child_1": 1, "child_2": 1}


async def test_selecting_children_keeps_all_their_entities(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    reg = er.async_get(hass)
    before = {e.entity_id: e.id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "selected_children": ["Anna Bøgh"],
                        "show_weekplan_general_sensors": True}
    )
    await hass.async_block_till_done()
    after = {e.entity_id: e.id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    assert not any("jonas" in e for e in after)
    # The selected child keeps all of its entities (same registry entries).
    assert {k: v for k, v in before.items() if "anna" in k}.items() <= after.items()
    assert "sensor.foraeldreintra_anna_bogh_ugeplan_generelt" in after


async def test_cards_are_loaded_automatically(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    urls = list(hass.data[DATA_EXTRA_MODULE_URL].urls)
    assert any("foraeldreintra-family-card.js?v=3.4.1" in u for u in urls)
    client_files = {u.split("?")[0].rsplit("/", 1)[-1] for u in urls}
    assert {"foraeldreintra-homework-card.js", "foraeldreintra-messages-card.js", "foraeldreintra-homework-card-editor.js"} <= client_files


async def test_message_thread_view_and_attachments(
    hass, enable_integration, school, entry, hass_client, hass_client_no_auth
):
    await _setup(hass, entry)
    conv = hass.states.get("sensor.foraeldreintra_anna_bogh_beskeder").attributes["conversations"][0]
    path = conv["thread_path"]
    assert path == f"/api/foraeldreintra/{entry.entry_id}/messages/101/1"

    anonymous = await hass_client_no_auth()
    assert (await anonymous.get(path)).status == 401

    client = await hass_client()
    resp = await client.get(path)
    assert resp.status == 200
    thread = await resp.json()
    assert thread["subject"] == "Juleklip"
    message = thread["messages"][0]
    assert message["text"] == "Hej forældre"
    assert message["sender"] == "Lise Lærer"
    assert message["sent"].startswith("2026-12-14T11:25")

    # A second read comes from the cache.
    assert (await client.get(path)).status == 200
    assert school.instances[-1].thread_calls == 1

    pdf, html = message["attachments"]
    resp = await client.get(pdf["path"])
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "application/pdf"
    assert resp.headers["Content-Disposition"].startswith("inline")
    # Anything a browser could run is only offered as a download.
    resp = await client.get(html["path"])
    assert resp.headers["Content-Type"] == "application/octet-stream"
    assert resp.headers["Content-Disposition"].startswith("attachment")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"

    # Only listed threads and known attachments can be fetched.
    assert (await client.get(f"/api/foraeldreintra/{entry.entry_id}/messages/101/999")).status == 404
    assert (await client.get(f"/api/foraeldreintra/{entry.entry_id}/messages/102/1")).status == 404
    assert (await client.get(f"/api/foraeldreintra/{entry.entry_id}/attachment/nope")).status == 404
    assert (await anonymous.get(pdf["path"])).status == 401


async def test_messages_are_admin_only(
    hass, enable_integration, school, entry, hass_client, hass_read_only_user, hass_read_only_access_token
):
    """Messages can be sensitive: a non-admin user gets neither threads nor attachments."""
    await _setup(hass, entry)
    conv = hass.states.get("sensor.foraeldreintra_anna_bogh_beskeder").attributes["conversations"][0]
    admin = await hass_client()
    thread = await (await admin.get(conv["thread_path"])).json()
    attachment = thread["messages"][0]["attachments"][0]["path"]

    user = await hass_client(hass_read_only_access_token)
    assert (await user.get(conv["thread_path"])).status == 403
    assert (await user.get(attachment)).status == 403

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "get_message",
            {"thread_id": "2"},
            blocking=True,
            return_response=True,
            context=Context(user_id=hass_read_only_user.id),
        )


async def test_get_message_service(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    result = await hass.services.async_call(
        DOMAIN, "get_message", {"thread_id": "2"}, blocking=True, return_response=True
    )
    assert result["child"] == "Jonas Bøgh"
    assert result["messages"][0]["text"] == "Hej forældre"

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "get_message", {"thread_id": "999"}, blocking=True, return_response=True
        )


async def test_mark_message_read_service(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    sensor = "sensor.foraeldreintra_anna_bogh_beskeder"
    assert hass.states.get(sensor).state == "1"

    await hass.services.async_call(DOMAIN, "mark_message_read", {"thread_id": "1"}, blocking=True)
    await hass.async_block_till_done()
    assert school.instances[-1].marked == [("101", "1", 9, True)]
    state = hass.states.get(sensor)
    assert state.state == "0"
    assert state.attributes["conversations"][0]["is_unread"] is False
    assert state.attributes["conversations"][0]["unread_count"] == 0

    await hass.services.async_call(
        DOMAIN, "mark_message_read", {"thread_id": "1", "read": False}, blocking=True
    )
    await hass.async_block_till_done()
    assert school.instances[-1].marked[-1] == ("101", "1", 9, False)
    assert hass.states.get(sensor).state == "1"
    # The other child's list is left alone.
    assert hass.states.get("sensor.foraeldreintra_jonas_bogh_beskeder").state == "0"

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "mark_message_read", {"thread_id": "999"}, blocking=True
        )


async def test_mark_message_read_marks_every_child_with_the_thread(
    hass, enable_integration, school, entry
):
    await _setup(hass, entry)
    fake = school.instances[-1]
    fake.conversations_by_child["102"] = [fake._conv("1", "Juleklip", "Lise Lærer", unread=True)]
    coordinator = hass.data[DOMAIN][entry.entry_id]
    await coordinator.extras.async_refresh()
    await hass.async_block_till_done()
    await hass.services.async_call(DOMAIN, "mark_message_read", {"thread_id": "1"}, blocking=True)
    assert sorted(m[0] for m in fake.marked) == ["101", "102"]
    assert hass.states.get("sensor.foraeldreintra_jonas_bogh_beskeder").state == "0"


async def test_mark_message_read_is_admin_only(
    hass, enable_integration, school, entry, hass_read_only_user
):
    await _setup(hass, entry)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "mark_message_read",
            {"thread_id": "1"},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert school.instances[-1].marked == []


# ----------------------------------------------------------------------------- writing messages


async def _call(hass, service, data, user=None):
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=True,
        context=Context(user_id=user.id) if user else None,
    )


async def test_get_message_recipients(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    result = await _call(hass, "get_message_recipients", {"child": "anna"})
    assert result["child"] == "Anna Bøgh"
    assert result["child_id"] == "101"
    assert [r["id"] for r in result["recipients"]] == ["KH", "MM", "LL"]
    assert result["recipients"][2] == {"id": "LL", "name": "Lise Leder", "group": "SchoolManagement"}
    await _call(hass, "get_message_recipients", {"child": "101"})
    assert school.instances[-1].recipient_calls == 1  # cached
    with pytest.raises(ServiceValidationError):
        await _call(hass, "get_message_recipients", {"child": "Lars"})


async def test_reply_message(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    fake = school.instances[-1]
    result = await _call(hass, "reply_message", {"thread_id": "1", "text": "Tak!"})
    assert result == {"child": "Anna Bøgh"}
    assert fake.replies == [("101", "1", 9, "Tak!")]
    with pytest.raises(ServiceValidationError):
        await _call(hass, "reply_message", {"thread_id": "999", "text": "Tak"})
    with pytest.raises(ServiceValidationError):
        await _call(hass, "reply_message", {"thread_id": "2", "text": "Tak", "child": "Anna"})
    with pytest.raises(vol.Invalid):
        await _call(hass, "reply_message", {"thread_id": "1", "text": ""})
    assert len(fake.replies) == 1


async def test_reply_to_a_shared_thread_is_sent_once(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    fake = school.instances[-1]
    fake.conversations_by_child["102"] = [fake._conv("1", "Juleklip", "Lise Lærer", unread=True)]
    await hass.data[DOMAIN][entry.entry_id].extras.async_refresh()
    await _call(hass, "reply_message", {"thread_id": "1", "text": "Tak"})
    assert [r[0] for r in fake.replies] == ["101"]
    await _call(hass, "reply_message", {"thread_id": "1", "text": "Tak", "child": "Jonas"})
    assert [r[0] for r in fake.replies] == ["101", "102"]


async def test_send_message(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    fake = school.instances[-1]
    result = await _call(
        hass,
        "send_message",
        {"child": "Jonas", "recipients": ["kh", "Mette Madsen", "KH"], "subject": " Syg ",
         "text": "Jonas er syg i dag."},
    )
    assert result == {"child": "Jonas Bøgh", "recipients": ["Karen Holm", "Mette Madsen"]}
    assert fake.sent == [("102", ["KH", "MM"], "Syg", "Jonas er syg i dag.")]


async def test_send_message_refuses_bad_input(hass, enable_integration, school, entry):
    await _setup(hass, entry)
    fake = school.instances[-1]
    ok = {"child": "Anna", "recipients": "KH", "subject": "Syg", "text": "Anna er syg."}
    with pytest.raises(ServiceValidationError, match="Ole"):
        await _call(hass, "send_message", {**ok, "recipients": ["KH", "Ole"]})
    with pytest.raises(ServiceValidationError):
        await _call(hass, "send_message", {**ok, "child": "Lars"})
    for bad in ({"subject": "x" * 51}, {"subject": "  "}, {"text": ""}, {"recipients": []}):
        with pytest.raises(vol.Invalid):
            await _call(hass, "send_message", {**ok, **bad})
    assert fake.sent == []
    await _call(hass, "send_message", ok)
    assert fake.sent == [("101", ["KH"], "Syg", "Anna er syg.")]


async def test_failed_send_tells_you_to_check_before_retrying(
    hass, enable_integration, school, entry
):
    await _setup(hass, entry)
    school.instances[-1].send_error = CommunicationError("HTTP 500")
    for service, data in (
        ("send_message", {"child": "Anna", "recipients": "KH", "subject": "S", "text": "T"}),
        ("reply_message", {"thread_id": "1", "text": "T"}),
    ):
        with pytest.raises(HomeAssistantError, match="Tjek Sendte beskeder") as err:
            await _call(hass, service, data)
        assert not isinstance(err.value, ServiceValidationError)


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("get_message_recipients", {"child": "Anna"}),
        ("reply_message", {"thread_id": "1", "text": "Tak"}),
        ("send_message", {"child": "Anna", "recipients": "KH", "subject": "S", "text": "T"}),
    ],
)
async def test_writing_services_are_admin_only(
    hass, enable_integration, school, entry, hass_read_only_user, service, data
):
    await _setup(hass, entry)
    with pytest.raises(Unauthorized):
        await _call(hass, service, data, hass_read_only_user)
    fake = school.instances[-1]
    assert (fake.replies, fake.sent, fake.recipient_calls) == ([], [], 0)
