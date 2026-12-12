import calendar
import logging
import signal
import threading
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, update

from backend.app import db
from backend.catalog import clean_text, paginate
from backend.identity import Household, IdentityError, authenticated, body, now, writable
from backend.money import (
    MoneyAccount, MoneyCategory, Transaction, amount_json, lock_household_for_writes,
    parse_amount, parse_date, parse_time, scoped,
)


recurring = Blueprint("recurring", __name__, url_prefix="/api/v1/money")
recurring.register_error_handler(IdentityError, lambda error: (jsonify(
    error={"message": str(error)}
), error.status))
recurring.before_request(lock_household_for_writes)
log = logging.getLogger(__name__)


class RecurringRule(db.Model):
    __tablename__ = "recurring_rules"
    __table_args__ = (
        CheckConstraint("kind IN ('income', 'expense')"),
        CheckConstraint("frequency IN ('weekly', 'monthly', 'yearly')"),
        CheckConstraint("amount_cents >= 0"),
        CheckConstraint("day >= 1 AND day <= 31"),
        CheckConstraint("month >= 1 AND month <= 12"),
        Index("ix_recurring_rules_household", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("money_accounts.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("money_categories.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    amount_cents = db.Column(db.BigInteger, nullable=False)
    frequency = db.Column(db.String(10), nullable=False)
    day = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    time = db.Column(db.Time, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    active = db.Column(db.Boolean, nullable=False)
    next_slot = db.Column(db.Date, nullable=False)
    effective_at = db.Column(db.DateTime)
    version = db.Column(db.Integer, nullable=False, default=1)
    owner = db.relationship("User")


class RecurringOccurrence(db.Model):
    __tablename__ = "recurring_occurrences"
    __table_args__ = (
        UniqueConstraint("rule_id", "frequency", "slot", name="uq_recurring_occurrence_slot"),
        UniqueConstraint("transaction_id", name="uq_recurring_occurrence_transaction"),
        CheckConstraint(
            "(skipped AND transaction_id IS NULL) OR "
            "(NOT skipped AND transaction_id IS NOT NULL)"
        ),
        Index("ix_recurring_occurrences_rule", "rule_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    rule_id = db.Column(db.Integer, db.ForeignKey("recurring_rules.id"), nullable=False)
    frequency = db.Column(db.String(10), nullable=False)
    slot = db.Column(db.Date, nullable=False)
    transaction_id = db.Column(db.Integer, db.ForeignKey("money_transactions.id"))
    skipped = db.Column(db.Boolean, nullable=False, default=False)


def first_slot(frequency, day, start):
    if frequency == "weekly":
        return start + timedelta(days=(day - 1 - start.weekday()) % 7)
    if frequency == "monthly":
        return start.replace(day=1)
    return start.replace(month=1, day=1)


def next_slot(rule, slot):
    if rule.frequency == "weekly":
        return slot + timedelta(days=7)
    if rule.frequency == "monthly":
        return (slot.replace(day=28) + timedelta(days=4)).replace(day=1)
    return slot.replace(year=slot.year + 1)


def scheduled_day(rule, slot):
    if rule.frequency == "weekly":
        return slot
    month = slot.month if rule.frequency == "monthly" else rule.month
    # A missing day is placed on the first valid day after the nominal date.
    last_day = calendar.monthrange(slot.year, month)[1]
    return date(slot.year, month, min(rule.day, last_day)) + timedelta(
        days=1 if rule.day > last_day else 0
    )


def resolve_local(day, clock, timezone_name):
    zone = ZoneInfo(timezone_name)
    local = datetime.combine(day, clock)
    while True:
        instants = set()
        for fold in (0, 1):
            candidate = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
            if candidate.astimezone(zone).replace(tzinfo=None) == local:
                instants.add(candidate)
        if instants:
            return min(instants), local
        local += timedelta(seconds=1)


def process_rule(rule, cutoff):
    """Process under the household write lock; the caller commits atomically."""
    if not rule.active:
        return
    timezone_name = rule.owner.timezone
    while True:
        slot = rule.next_slot
        day = scheduled_day(rule, slot)
        if day < rule.start_date:
            rule.next_slot = next_slot(rule, slot)
            continue
        if rule.end_date and day > rule.end_date:
            break
        existing = db.session.execute(db.select(RecurringOccurrence).where(
            RecurringOccurrence.rule_id == rule.id,
            RecurringOccurrence.frequency == rule.frequency, RecurringOccurrence.slot == slot
        )).scalar_one_or_none()
        if existing is not None:
            rule.next_slot = next_slot(rule, slot)
            continue
        instant, local = resolve_local(day, rule.time, timezone_name)
        if instant.replace(tzinfo=None) > cutoff:
            break
        if rule.effective_at is None or instant.replace(tzinfo=None) >= rule.effective_at:
            transaction = Transaction(
                household_id=rule.household_id, account_id=rule.account_id,
                category_id=rule.category_id, kind=rule.kind, amount_cents=rule.amount_cents,
                date=local.date(), time=local.time(), timezone=timezone_name,
                description=rule.name, source="Recurring", created_by_id=rule.owner_id,
            )
            db.session.add(transaction)
            db.session.flush()
            db.session.add(RecurringOccurrence(
                rule_id=rule.id, frequency=rule.frequency, slot=slot,
                transaction_id=transaction.id, skipped=False
            ))
        rule.next_slot = next_slot(rule, slot)


def process_all(app):
    with app.app_context():
        ids = db.session.execute(db.select(RecurringRule.id).where(
            RecurringRule.active.is_(True)
        )).scalars().all()
        db.session.rollback()
        for rule_id in ids:
            try:
                household_id = db.session.execute(db.select(RecurringRule.household_id).where(
                    RecurringRule.id == rule_id
                )).scalar_one_or_none()
                db.session.rollback()
                if household_id is None:
                    continue
                locked = db.session.execute(update(Household).where(
                    Household.id == household_id, Household.merged_into_id.is_(None)
                ).values(id=Household.id))
                if locked.rowcount:
                    rule = db.session.get(RecurringRule, rule_id)
                    if rule and rule.household_id == household_id:
                        process_rule(rule, now())
                db.session.commit()
            except Exception:
                db.session.rollback()
                log.exception("Recurring rule %s could not be processed; will retry", rule_id)
            finally:
                db.session.remove()


def rule_json(rule):
    return {
        "id": rule.id, "owner_id": rule.owner_id, "owner_timezone": rule.owner.timezone,
        "account_id": rule.account_id, "category_id": rule.category_id, "kind": rule.kind,
        "name": rule.name, "amount": amount_json(rule.amount_cents),
        "frequency": rule.frequency, "day": rule.day, "month": rule.month,
        "time": rule.time.isoformat(), "start_date": rule.start_date.isoformat(),
        "end_date": rule.end_date.isoformat() if rule.end_date else None,
        "active": rule.active, "next_slot": rule.next_slot.isoformat(), "version": rule.version,
    }


def rule_values(data):
    frequency = data.get("frequency")
    if frequency not in ("weekly", "monthly", "yearly"):
        raise IdentityError("Frequency must be weekly, monthly, or yearly.")
    day, month = data.get("day"), data.get("month", 1)
    if type(day) is not int or not 1 <= day <= (7 if frequency == "weekly" else 31):
        raise IdentityError("Invalid scheduled day.")
    if type(month) is not int or not 1 <= month <= 12:
        raise IdentityError("Invalid scheduled month.")
    clock = parse_time(data.get("time"))
    if clock is None:
        raise IdentityError("Scheduled time is required.")
    start = parse_date(data.get("start_date"))
    end = parse_date(data["end_date"]) if data.get("end_date") else None
    if end and end < start:
        raise IdentityError("End date must not precede the start date.")
    kind = data.get("kind")
    if kind not in ("income", "expense"):
        raise IdentityError("Transaction type must be income or expense.")
    active = data.get("active")
    if type(active) is not bool:
        raise IdentityError("Active must be true or false.")
    return {
        "account_id": scoped(MoneyAccount, data.get("account_id"), "account").id,
        "category_id": scoped(MoneyCategory, data.get("category_id"), "category").id,
        "kind": kind, "name": clean_text(data.get("name"), "Name", 255),
        "amount_cents": parse_amount(data.get("amount")), "frequency": frequency,
        "day": day, "month": month, "time": clock, "start_date": start,
        "end_date": end, "active": active,
    }


@recurring.get("/recurring-rules")
@authenticated
def list_rules():
    rows, next_page = paginate(db.select(RecurringRule).where(
        RecurringRule.household_id == g.user.household_id
    ).order_by(RecurringRule.id))
    return jsonify(rules=[rule_json(row) for row in rows], next_page=next_page)


@recurring.post("/recurring-rules")
@writable
def create_rule():
    values = rule_values(body())
    rule = RecurringRule(household_id=g.user.household_id, owner_id=g.user.id,
                         next_slot=first_slot(values["frequency"], values["day"],
                                              values["start_date"]), **values)
    db.session.add(rule)
    db.session.flush()
    process_rule(rule, now())
    db.session.commit()
    return jsonify(rule=rule_json(rule)), 201


@recurring.patch("/recurring-rules/<int:rule_id>")
@writable
def edit_rule(rule_id):
    rule = scoped(RecurringRule, rule_id, "recurring rule")
    data = body()
    if type(data.get("version")) is not int or data["version"] != rule.version:
        raise IdentityError("Rule changed; reload and try again.", 409)
    values = rule_values(data)
    cutoff = now()
    process_rule(rule, cutoff)
    for key, value in values.items():
        setattr(rule, key, value)
    local_today = cutoff.replace(tzinfo=timezone.utc).astimezone(
        ZoneInfo(rule.owner.timezone)
    ).date()
    lookback = timedelta(days=3) if rule.frequency == "monthly" else timedelta()
    rule.next_slot = first_slot(
        rule.frequency, rule.day, max(rule.start_date, local_today - lookback)
    )
    rule.effective_at = cutoff
    rule.version += 1
    db.session.commit()
    return jsonify(rule=rule_json(rule))


@recurring.post("/recurring-rules/<int:rule_id>/skip")
@writable
def skip_next(rule_id):
    rule = scoped(RecurringRule, rule_id, "recurring rule")
    data = body()
    if type(data.get("version")) is not int or data["version"] != rule.version:
        raise IdentityError("Rule changed; reload and try again.", 409)
    process_rule(rule, now())
    if not rule.active:
        raise IdentityError("Only active rules can skip an occurrence.")
    slot = rule.next_slot
    if rule.end_date and scheduled_day(rule, slot) > rule.end_date:
        raise IdentityError("The rule has no remaining occurrence.")
    existing = db.session.execute(db.select(RecurringOccurrence).where(
        RecurringOccurrence.rule_id == rule.id, RecurringOccurrence.frequency == rule.frequency,
        RecurringOccurrence.slot == slot
    )).scalar_one_or_none()
    if existing is None:
        db.session.add(RecurringOccurrence(
            rule_id=rule.id, frequency=rule.frequency, slot=slot, skipped=True
        ))
    rule.next_slot = next_slot(rule, slot)
    rule.version += 1
    db.session.commit()
    return jsonify(rule=rule_json(rule))


def run_worker():
    from backend.app import create_app

    app = create_app()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    while not stop.is_set():
        process_all(app)
        stop.wait(30)


if __name__ == "__main__":
    run_worker()
