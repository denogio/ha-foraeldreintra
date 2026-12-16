"""Which monthly plans the integration shows."""

from datetime import date

from foraeldreintra import Link, MonthlyPlanRef

from custom_components.foraeldreintra.extras import select_plan_refs

TODAY = date(2026, 12, 16)


def _ref(year, month, kind="SFO"):
    return MonthlyPlanRef(
        child_id="1", child_name="Barn", attachment=Link(f"{kind}-{year}-{month}.pdf", f"https://x/{kind}{year}{month}.pdf"),
        message_id=1, thread_id="1", subject="Månedsplan", sender=kind, sent_text="", sent_at=None,
        year=year, month=month, kind=kind,
    )


def test_keeps_this_month_and_later():
    refs = [_ref(2027, 1), _ref(2026, 12), _ref(2026, 11)]
    assert [(r.year, r.month) for r in select_plan_refs(refs, TODAY)] == [(2027, 1), (2026, 12)]


def test_an_old_plan_is_not_shown_when_nothing_is_current():
    assert select_plan_refs([_ref(2026, 5, "Café"), _ref(2026, 4, "Café")], TODAY) == []


def test_an_undated_plan_is_kept_only_when_nothing_is_dated():
    undated = _ref(None, None)
    assert select_plan_refs([undated], TODAY) == [undated]
    assert select_plan_refs([undated, _ref(2026, 5)], TODAY) == []
    assert select_plan_refs([], TODAY) == []
