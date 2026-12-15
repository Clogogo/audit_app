"""Library: textbooks and which teacher holds them."""
import pytest

from models import AuditLog, Class, Staff


@pytest.fixture
def teacher(db_session):
    staff = Staff(full_name="Ada Obi", role="Teacher", monthly_gross=90000)
    db_session.add(staff)
    db_session.commit()
    return staff.id


def add_book(client, **over):
    body = {"title": "New General Mathematics", "subject": "Mathematics", "class_level": "JSS 1", "copies": 3, **over}
    response = client.post("/library/books", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def lend(client, book_id, teacher_id, quantity=1):
    return client.post("/library/loans", json={"book_id": book_id, "staff_id": teacher_id, "quantity": quantity})


def test_a_loan_reduces_what_is_available_and_a_return_restores_it(client, teacher):
    book = add_book(client)

    loan = lend(client, book["id"], teacher, 2)

    assert loan.status_code == 201, loan.text
    assert (loan.json()["teacher_name"], loan.json()["book_title"]) == ("Ada Obi", "New General Mathematics")
    listed = client.get("/library/books").json()[0]
    assert (listed["copies"], listed["on_loan"], listed["available"]) == (3, 2, 1)

    returned = client.post(f"/library/loans/{loan.json()['id']}/return")

    assert returned.json()["returned_on"]
    assert client.get("/library/books").json()[0]["available"] == 3
    assert client.get("/library/loans", params={"open_only": True}).json() == []
    assert len(client.get("/library/loans").json()) == 1


def test_cannot_lend_more_than_is_on_the_shelf(client, teacher):
    book = add_book(client, copies=1)

    response = lend(client, book["id"], teacher, 2)

    assert (response.status_code, response.json()["detail"]) == (409, "Only 1 copy is available")


def test_a_loan_cannot_be_returned_twice(client, teacher):
    loan = lend(client, add_book(client)["id"], teacher).json()
    client.post(f"/library/loans/{loan['id']}/return")

    assert client.post(f"/library/loans/{loan['id']}/return").status_code == 409


def test_copies_cannot_drop_below_the_number_on_loan(client, teacher):
    book = add_book(client)
    lend(client, book["id"], teacher, 2)

    response = client.put(f"/library/books/{book['id']}", json={**book, "copies": 1})

    assert response.status_code == 409


def test_a_book_with_loan_history_cannot_be_deleted(client, teacher):
    lent, unused = add_book(client), add_book(client, title="Unused")
    lend(client, lent["id"], teacher)

    assert client.delete(f"/library/books/{lent['id']}").status_code == 409
    assert client.delete(f"/library/books/{unused['id']}").status_code == 204


@pytest.mark.parametrize("bad", [{"title": "   "}, {"copies": -1}])
def test_rejects_bad_books(client, bad):
    assert client.post("/library/books", json={"title": "Ok", "copies": 1, **bad}).status_code == 422


def test_teacher_list_gives_names_only(client, teacher):
    assert client.get("/library/teachers").json() == [{"id": teacher, "full_name": "Ada Obi"}]


def test_loans_are_audited(client, teacher, db_session):
    loan = lend(client, add_book(client)["id"], teacher).json()
    client.post(f"/library/loans/{loan['id']}/return")

    actions = [a.action for a in db_session.query(AuditLog).filter(AuditLog.entity_type == "library_loan")]

    assert actions == ["issue", "return"]


def test_needs_the_inventory_permission(anon_client):
    assert anon_client.get("/library/books").status_code in (401, 403)


def test_classes_to_choose_from_are_the_active_ones_in_school_order(client, db_session):
    db_session.query(Class).delete()
    db_session.add_all([Class(code="P1", name="Primary 1"), Class(code="J1", name="JSS 1"), Class(code="OLD", name="Closed", is_active=False)])
    db_session.commit()

    assert client.get("/library/classes").json() == ["Primary 1", "JSS 1"]
