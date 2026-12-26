"""A student stays on the roll for every term of the school year until deactivated."""
from datetime import date, timedelta

from sqlalchemy import event
from sqlalchemy.engine import Engine

from models import Enrollment


def _term(client, number, year=2026, start=None):
    start = start or date.today() + timedelta(days=100 * number)
    resp = client.post("/terms/", json={"name": f"T{number} {year}", "start_date": str(start),
                                        "end_date": str(start + timedelta(days=90)),
                                        "term_number": number, "academic_year": year})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _student(client, term_id, name="Ada Obi", class_code="N1"):
    resp = client.post("/students/", json={"name": name, "enroll": {"term_id": term_id, "class_code": class_code}})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _roll(client, term_id):
    rows = client.get("/students/enrollments", params={"term_id": term_id}).json()
    return [(r["student_name"], r["class_code"], r["serial_number"]) for r in rows]


def test_a_new_term_takes_the_students_of_the_one_before(client, db_session):
    first = _term(client, 1)
    _student(client, first, "Ada Obi")
    _student(client, first, "Bola Ade", "PS")

    second = _term(client, 2)

    assert _roll(client, second) == _roll(client, first) == [("Ada Obi", "N1", 1), ("Bola Ade", "PS", 1)]


def test_a_new_school_year_is_not_filled_in(client, db_session):
    _student(client, _term(client, 1))

    assert _roll(client, _term(client, 1, year=2027, start=date.today() + timedelta(days=500))) == []


def test_a_student_added_later_joins_the_terms_that_follow(client, db_session):
    first, second = _term(client, 1), _term(client, 2)

    _student(client, first)

    assert _roll(client, second) == [("Ada Obi", "N1", 1)]


def test_deactivating_takes_a_student_off_terms_that_have_not_started(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=30))
    student = _student(client, first)
    second = _term(client, 2)

    resp = client.patch(f"/students/{student}", json={"name": "Ada Obi", "is_active": False})

    assert resp.status_code == 200
    assert _roll(client, second) == []
    assert _roll(client, first) == [("Ada Obi", "N1", 1)]
    assert _roll(client, _term(client, 3)) == []

    client.patch(f"/students/{student}", json={"name": "Ada Obi", "is_active": True})
    assert _roll(client, second) == [("Ada Obi", "N1", 1)]


def _enrol(client, student, term, class_code):
    return client.post(f"/students/{student}/enrollments", json={"term_id": term, "class_code": class_code})


def test_enrolling_again_in_the_same_class_returns_the_existing_place(client, db_session):
    first, second = _term(client, 1), _term(client, 2)
    student = _student(client, first)

    resp = _enrol(client, student, second, "N1")

    assert resp.status_code == 201, resp.text
    assert _roll(client, second) == [("Ada Obi", "N1", 1)]


def test_the_class_can_be_changed_before_the_term_starts(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=30))
    student = _student(client, first)
    second = _term(client, 2)

    assert _enrol(client, student, second, "N2").status_code == 201
    assert _roll(client, second) == [("Ada Obi", "N2", 1)]
    assert _enrol(client, student, first, "N2").status_code == 400  # that term has started


def _promote(client, term, class_code, *students):
    return client.post("/students/promote", json={"term_id": term, "class_code": class_code,
                                                 "student_ids": list(students)})


def test_students_are_promoted_into_a_new_school_year(client, db_session):
    last_year = _term(client, 3, start=date.today() - timedelta(days=200))
    up = _student(client, last_year, "Ada Obi")
    stays = _student(client, last_year, "Bola Ade")
    first = _term(client, 1, year=2027, start=date.today() + timedelta(days=30))
    second = _term(client, 2, year=2027, start=date.today() + timedelta(days=130))

    assert _promote(client, first, "N2", up).json() == {"moved": 1, "skipped": 0}
    assert _promote(client, first, "N1", stays).json() == {"moved": 1, "skipped": 0}

    assert sorted((n, c) for n, c, _ in _roll(client, first)) == [("Ada Obi", "N2"), ("Bola Ade", "N1")]
    assert _roll(client, second) == _roll(client, first)


def test_a_wrong_promotion_can_be_corrected_in_every_term(client, db_session):
    first = _term(client, 1, year=2027, start=date.today() + timedelta(days=30))
    second = _term(client, 2, year=2027, start=date.today() + timedelta(days=130))
    student = _student(client, _term(client, 3, start=date.today() - timedelta(days=200)))
    _promote(client, first, "N2", student)

    _promote(client, first, "B2", student)

    assert [c for _, c, _ in _roll(client, first) + _roll(client, second)] == ["B2", "B2"]


def test_promotion_is_only_into_a_first_term(client, db_session):
    first = _term(client, 1)
    student = _student(client, first)

    resp = _promote(client, _term(client, 2), "N2", student)

    assert resp.status_code == 400, resp.text


def test_the_student_list_shows_each_childs_latest_class(client, db_session):
    _student(client, _term(client, 1), class_code="PS")

    (row,) = client.get("/students/").json()

    assert row["current_class"] == "PS"


def test_promotion_moves_each_child_one_class_up(client, db_session):
    last_year = _term(client, 3, start=date.today() - timedelta(days=200))
    ada = _student(client, last_year, "Ada Obi", class_code="N1")
    bola = _student(client, last_year, "Bola Ade", class_code="J3")
    first = _term(client, 1, year=2027, start=date.today() + timedelta(days=30))

    assert _promote(client, first, None, ada, bola).json() == {"moved": 2, "skipped": 0}

    assert sorted((n, c) for n, c, _ in _roll(client, first)) == [("Ada Obi", "N2"), ("Bola Ade", "S1")]


def test_promoting_again_moves_nobody_a_second_time(client, db_session):
    last_year = _term(client, 3, start=date.today() - timedelta(days=200))
    ada = _student(client, last_year, class_code="N1")
    kept = _student(client, last_year, "Bola Ade", class_code="N1")
    first = _term(client, 1, year=2027, start=date.today() + timedelta(days=30))
    _promote(client, first, "N1", kept)
    _promote(client, first, None, ada)

    assert _promote(client, first, None, ada, kept).json() == {"moved": 0, "skipped": 2}

    assert sorted(c for _, c, _ in _roll(client, first)) == ["N1", "N2"]


def test_the_last_class_and_new_children_have_no_class_above(client, db_session):
    leaver = _student(client, _term(client, 3, start=date.today() - timedelta(days=200)), class_code="S3")
    new = client.post("/students/", json={"name": "New Child"}).json()["id"]
    first = _term(client, 1, year=2027, start=date.today() + timedelta(days=30))

    assert _promote(client, first, None, leaver, new).json() == {"moved": 0, "skipped": 2}


def test_reactivating_does_not_fill_terms_that_have_ended(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=300))
    student = _student(client, first)
    client.patch(f"/students/{student}", json={"name": "Ada Obi", "is_active": False})
    ended = _term(client, 2, start=date.today() - timedelta(days=200))
    now = _term(client, 3, start=date.today() - timedelta(days=10))

    client.patch(f"/students/{student}", json={"name": "Ada Obi", "is_active": True})

    assert _roll(client, ended) == []
    assert _roll(client, now) == [("Ada Obi", "N1", 1)]


def test_a_mistaken_coming_term_can_be_deleted(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=60))
    _student(client, first)
    mistake = _term(client, 2)

    assert client.delete(f"/terms/{mistake}").status_code == 204
    assert _roll(client, first) == [("Ada Obi", "N1", 1)]


def test_a_coming_term_with_a_discount_cannot_be_deleted(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=60))
    student = _student(client, first)
    second = _term(client, 2)
    enrollment = db_session.query(Enrollment).filter_by(student_id=student, term_id=second).one()
    enrollment.discount_type, enrollment.discount_value, enrollment.discount_charge_ids = "percent", 100, "[1]"
    db_session.commit()

    assert client.delete(f"/terms/{second}").status_code == 400
    assert len(_roll(client, second)) == 1


def test_a_coming_term_can_be_renumbered(client, db_session):
    first = _term(client, 1, start=date.today() - timedelta(days=60))
    _student(client, first)
    term = _term(client, 3, start=date.today() + timedelta(days=100))
    row = next(t for t in client.get("/terms/").json() if t["id"] == term)

    resp = client.put(f"/terms/{term}", json={"name": "T2 2026", "start_date": row["start_date"],
                                              "end_date": row["end_date"], "term_number": 2, "academic_year": 2026})

    assert resp.status_code == 200, resp.text
    assert _roll(client, term) == [("Ada Obi", "N1", 1)]


def test_promotion_needs_a_term_with_an_academic_year(client, db_session):
    student = _student(client, _term(client, 3, start=date.today() - timedelta(days=200)))
    start = date.today() + timedelta(days=30)
    term = client.post("/terms/", json={"name": "No year", "term_number": 1, "start_date": str(start),
                                        "end_date": str(start + timedelta(days=90))}).json()["id"]

    resp = _promote(client, term, None, student)

    assert resp.status_code == 400, resp.text


def test_a_class_change_is_refused_when_a_later_term_cannot_follow(client, db_session):
    first, second = _term(client, 1), _term(client, 2)
    student = _student(client, first)
    enrollment = db_session.query(Enrollment).filter_by(student_id=student, term_id=second).one()
    enrollment.discount_type, enrollment.discount_value, enrollment.discount_charge_ids = "percent", 100, "[1]"
    db_session.commit()

    resp = _enrol(client, student, first, "N2")

    assert resp.status_code == 400, resp.text
    assert [c for _, c, _ in _roll(client, first) + _roll(client, second)] == ["N1", "N1"]


def test_the_student_list_does_not_query_once_per_student(client, db_session):
    term = _term(client, 1)

    def queries():
        seen = []
        record = lambda *args: seen.append(1)
        event.listen(Engine, "before_cursor_execute", record)
        try:
            assert client.get("/students/").status_code == 200
        finally:
            event.remove(Engine, "before_cursor_execute", record)
        return len(seen)

    _student(client, term, "Ada Obi")
    one = queries()
    _student(client, term, "Bola Ade")
    _student(client, term, "Chi Eze")

    assert queries() == one
