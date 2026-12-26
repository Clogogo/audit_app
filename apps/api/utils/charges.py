"""Which charges a student owes, what each costs them after a discount, and how
much of each has been paid."""
import json

from sqlalchemy.orm import Session

from models import Charge, Enrollment, FamilyMember, StudentPayment, Term, Transaction
from utils.transaction_splits import effective_transaction_filter


def applies_to(charge: Charge, enrollment: Enrollment) -> bool:
    return charge.term_id == enrollment.term_id and (
        charge.class_code == enrollment.class_code or charge.student_id == enrollment.student_id
    )


def _school_fee_first(charges: list[Charge]) -> list[Charge]:
    return sorted(charges, key=lambda c: (c.payment_type != "school_fee", c.id))


def discounted_amounts(enrollment: Enrollment, own: list[Charge]) -> dict[int, float]:
    """{charge_id: what this student owes for it}. A fixed discount comes off
    once across the ticked charges, school fee first."""
    due = {c.id: c.amount for c in own}
    if not enrollment.discount_type:
        return due
    ticked = set(json.loads(enrollment.discount_charge_ids or "[]"))
    left = enrollment.discount_value
    for charge in _school_fee_first([c for c in own if c.id in ticked]):
        if enrollment.discount_type == "percent":
            due[charge.id] = round(charge.amount * (1 - enrollment.discount_value / 100), 2)
        else:
            cut = min(left, charge.amount)
            due[charge.id], left = round(charge.amount - cut, 2), round(left - cut, 2)
    return due


def full_ledger(db: Session) -> dict[int, dict]:
    """{enrollment_id: entry} for every enrollment, worked out across all terms.

    Money recorded against a charge counts toward it first. A student's other
    money then fills their unpaid charges, earliest term first (within a term:
    same payment type, then school fees), so old balances are cleared before new
    ones and anything over carries forward as credit. A family's money does the
    same for its members, one child at a time within each term, children with a
    discount that term last. No charge shows more than its amount and only
    income counts. ponytail: computed per request over all terms; store the
    allocation if this gets slow."""
    term_order = {t.id: n for n, t in enumerate(db.query(Term).order_by(Term.start_date, Term.id))}
    charges = db.query(Charge).order_by(Charge.id).all()
    enrollments = sorted(db.query(Enrollment).all(), key=lambda e: (term_order.get(e.term_id, 0), e.id))
    by_id = {e.id: e for e in enrollments}

    own = {e.id: [c for c in charges if applies_to(c, e)] for e in enrollments}
    due = {e.id: discounted_amounts(e, own[e.id]) for e in enrollments}
    paid = {(e.id, c.id): 0.0 for e in enrollments for c in own[e.id]}

    # lots of money not yet used: [payment id, payment type, left, enrollment it was recorded under]
    student_lots: dict[int, list[list]] = {}
    family_lots: dict[int, list[list]] = {}
    received: dict[int, list] = {}
    family_received: dict[int, list] = {}
    paid_by: dict[int, dict[tuple[int, int], float]] = {}
    sources: dict[tuple[int, int], list] = {}  # (enrollment, charge) -> [(family?, recorded under, amount)]

    def apply(lot: list, enrollment_id: int, charge_id: int, family: bool) -> None:
        # to kobo each time, or float crumbs spill onto fees nobody paid
        share = round(min(lot[2], max(due[enrollment_id][charge_id] - paid[enrollment_id, charge_id], 0)), 2)
        if not share:
            return
        lot[2] = round(lot[2] - share, 2)
        paid[enrollment_id, charge_id] = round(paid[enrollment_id, charge_id] + share, 2)
        used = paid_by.setdefault(lot[0], {})
        used[enrollment_id, charge_id] = round(used.get((enrollment_id, charge_id), 0) + share, 2)
        sources.setdefault((enrollment_id, charge_id), []).append((family, lot[3], share))

    for payment, tx in (
        db.query(StudentPayment, Transaction)
        .join(Transaction, StudentPayment.transaction_id == Transaction.id)
        .filter(Transaction.type == "income", effective_transaction_filter())
        .order_by(StudentPayment.id)
    ):
        enrollment = by_id.get(payment.enrollment_id)
        if not enrollment:
            continue
        lot = [payment.id, payment.payment_type, tx.amount, payment.enrollment_id]
        if payment.family_id:
            family_received.setdefault(payment.family_id, []).append((payment, tx))
            family_lots.setdefault(payment.family_id, []).append(lot)
            continue
        received.setdefault(enrollment.id, []).append((payment, tx))
        student_lots.setdefault(enrollment.student_id, []).append(lot)
        if payment.charge_id in due[enrollment.id]:
            apply(lot, enrollment.id, payment.charge_id, False)

    families: dict[int, list[int]] = {}
    for member in db.query(FamilyMember).order_by(FamilyMember.position, FamilyMember.id):
        families.setdefault(member.family_id, []).append(member.student_id)

    for term_id in sorted(term_order, key=term_order.get):
        this_term = {e.student_id: e for e in enrollments if e.term_id == term_id}
        for enrollment in this_term.values():
            lots = student_lots.get(enrollment.student_id, [])
            for charge in own[enrollment.id]:
                for lot in lots:
                    if lot[1] == charge.payment_type:
                        apply(lot, enrollment.id, charge.id, False)
            for charge in _school_fee_first(own[enrollment.id]):
                for lot in lots:
                    apply(lot, enrollment.id, charge.id, False)
        for family_id, members in families.items():
            here = [this_term[s] for s in members if s in this_term]
            for enrollment in sorted(here, key=lambda e: bool(e.discount_type)):  # stable: list order kept
                for charge in _school_fee_first(own[enrollment.id]):
                    for lot in family_lots.get(family_id, []):
                        apply(lot, enrollment.id, charge.id, True)

    ledger, owed_before = {}, {}
    for enrollment in enrollments:
        eid = enrollment.id
        from_sources = [s for c in own[eid] for s in sources.get((eid, c.id), [])]
        total = round(sum(due[eid].values()), 2)
        settled = round(sum(paid[eid, c.id] for c in own[eid]), 2)
        ledger[eid] = {
            "enrollment": enrollment,
            "charges": [(c, paid[eid, c.id]) for c in own[eid]],
            "due": due[eid],
            "total_due": total,
            "paid": settled,
            "amount_paid": round(sum(tx.amount for _, tx in received.get(eid, [])), 2),
            "receipts": received.get(eid, []),
            "paid_by": paid_by,
            "brought_forward": owed_before.get(enrollment.student_id, 0.0),
            "credit": round(sum(lot[2] for lot in student_lots.get(enrollment.student_id, [])), 2),
            "from_family": round(sum(a for family, _, a in from_sources if family), 2),
            "from_other_terms": round(sum(a for family, src, a in from_sources
                                          if not family and by_id[src].term_id != enrollment.term_id), 2),
            "family_receipts": family_received,
            "family_lots": family_lots,
        }
        owed_before[enrollment.student_id] = round(owed_before.get(enrollment.student_id, 0) + total - settled, 2)
    return ledger


def term_ledger(db: Session, term_id: int) -> dict[int, dict]:
    """The entries of one term's enrollments."""
    return {k: v for k, v in full_ledger(db).items() if v["enrollment"].term_id == term_id}
