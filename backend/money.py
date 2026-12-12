import re
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy import CheckConstraint, Index, update

from backend.app import db
from backend.catalog import clean_text, paginate, require_id
from backend.identity import (
    Household, IdentityError, authenticated, body, handle_identity_error, now, writable,
)


money = Blueprint("money", __name__, url_prefix="/api/v1/money")
money.register_error_handler(IdentityError, handle_identity_error)


class MoneyAccount(db.Model):
    __tablename__ = "money_accounts"
    __table_args__ = (
        CheckConstraint("kind IN ('bank', 'credit', 'cash')"),
        Index("ix_money_accounts_household", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    opening_cents = db.Column(db.BigInteger, nullable=False)
    opening_date = db.Column(db.Date, nullable=False)
    opening_timezone = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    version = db.Column(db.Integer, nullable=False, default=1)


class MoneySettings(db.Model):
    __tablename__ = "money_settings"
    household_id = db.Column(
        db.Integer, db.ForeignKey("households.id"), primary_key=True
    )
    default_account_id = db.Column(db.Integer, db.ForeignKey("money_accounts.id"))


class AccountRevision(db.Model):
    __tablename__ = "money_account_revisions"
    __table_args__ = (Index("ix_money_account_revision", "account_id"),)
    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey("money_accounts.id"), nullable=False)
    previous = db.Column(db.JSON, nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)


class MoneyCategory(db.Model):
    __tablename__ = "money_categories"
    __table_args__ = (Index("ix_money_categories_household", "household_id"),)
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)


class Transaction(db.Model):
    __tablename__ = "money_transactions"
    __table_args__ = (
        CheckConstraint("kind IN ('income', 'expense')"),
        CheckConstraint("amount_cents >= 0"),
        Index("ix_money_transactions_household_date", "household_id", "date"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("money_accounts.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("money_categories.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    amount_cents = db.Column(db.BigInteger, nullable=False)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Time)
    timezone = db.Column(db.String(64), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    source = db.Column(db.String(100), nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    modified_at = db.Column(db.DateTime, nullable=False, default=now)
    version = db.Column(db.Integer, nullable=False, default=1)
    account = db.relationship("MoneyAccount")
    category = db.relationship("MoneyCategory")
    recurring_occurrence = db.relationship("RecurringOccurrence", uselist=False)


class TransactionRevision(db.Model):
    __tablename__ = "money_transaction_revisions"
    __table_args__ = (Index("ix_money_revision_transaction", "transaction_id"),)
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(
        db.Integer, db.ForeignKey("money_transactions.id"), nullable=False
    )
    previous = db.Column(db.JSON, nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)


class Transfer(db.Model):
    __tablename__ = "money_transfers"
    __table_args__ = (
        CheckConstraint("source_account_id != destination_account_id"),
        CheckConstraint("amount_cents >= 0"),
        Index("ix_money_transfers_household_date", "household_id", "date"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    source_account_id = db.Column(
        db.Integer, db.ForeignKey("money_accounts.id"), nullable=False
    )
    destination_account_id = db.Column(
        db.Integer, db.ForeignKey("money_accounts.id"), nullable=False
    )
    amount_cents = db.Column(db.BigInteger, nullable=False)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Time)
    timezone = db.Column(db.String(64), nullable=False)
    description = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    version = db.Column(db.Integer, nullable=False, default=1)


class TransferRevision(db.Model):
    __tablename__ = "money_transfer_revisions"
    __table_args__ = (Index("ix_money_transfer_revision", "transfer_id"),)
    id = db.Column(db.Integer, primary_key=True)
    transfer_id = db.Column(db.Integer, db.ForeignKey("money_transfers.id"), nullable=False)
    previous = db.Column(db.JSON, nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)


@money.before_request
def lock_household_for_writes():
    if request.method in ("GET", "HEAD", "OPTIONS") or g.user is None:
        return
    if g.user.role != "read-and-write":
        return
    household_id = g.user.household_id
    locked = db.session.execute(
        update(Household)
        .where(Household.id == household_id, Household.merged_into_id.is_(None))
        .values(id=Household.id)
    )
    db.session.refresh(g.user)
    if locked.rowcount != 1 or g.user.household_id != household_id:
        db.session.rollback()
        raise IdentityError("Household changed; reload and try again.", 409)
    if g.user.role != "read-and-write":
        db.session.rollback()
        raise IdentityError("Read-and-write permission required.", 403)


def parse_amount(value, *, signed=False):
    if not isinstance(value, str) or not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,6})?", value):
        raise IdentityError("Amount must be a decimal string with at most six decimal places.")
    amount = Decimal(value)
    if not signed and amount < 0:
        raise IdentityError("Amount must not be negative.")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def amount_json(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def parse_date(value):
    if not isinstance(value, str):
        raise IdentityError("Date must use YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise IdentityError("Date must use YYYY-MM-DD.") from exc
    if parsed.isoformat() != value:
        raise IdentityError("Date must use YYYY-MM-DD.")
    return parsed


def parse_time(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d\d:\d\d(?::\d\d)?", value):
        raise IdentityError("Time must use HH:MM or HH:MM:SS.")
    try:
        return time.fromisoformat(value)
    except ValueError as exc:
        raise IdentityError("Invalid time.") from exc


def validate_event_time(day, clock, timezone_name):
    if clock is None:
        return
    zone = ZoneInfo(timezone_name)
    local = datetime.combine(day, clock)
    candidates = []
    for fold in (0, 1):
        candidate = local.replace(tzinfo=zone, fold=fold)
        instant = candidate.astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == local:
            candidates.append(instant)
    if not candidates or len(set(candidates)) > 1:
        raise IdentityError("That local time is ambiguous or does not exist in your timezone.")


def scoped(model, object_id, label):
    obj = db.session.get(model, require_id(object_id, label))
    if obj is None or obj.household_id != g.user.household_id:
        raise IdentityError(f"{label.capitalize()} not found.", 404)
    return obj


def account_json(account, balance=None):
    return {
        "id": account.id, "name": account.name, "kind": account.kind,
        "opening_amount": amount_json(account.opening_cents),
        "opening_date": account.opening_date.isoformat(),
        "opening_timezone": account.opening_timezone,
        "version": account.version,
        "balance": amount_json(balance) if balance is not None else None,
    }


def transaction_json(transaction):
    return {
        "id": transaction.id, "kind": transaction.kind,
        "account_id": transaction.account_id, "account": transaction.account.name,
        "category_id": transaction.category_id, "category": transaction.category.name,
        "amount": amount_json(transaction.amount_cents),
        "date": transaction.date.isoformat(),
        "time": transaction.time.isoformat() if transaction.time else None,
        "timezone": transaction.timezone, "description": transaction.description,
        "source": transaction.source, "created_by_id": transaction.created_by_id,
        "created_at": transaction.created_at.isoformat() + "Z",
        "modified_at": transaction.modified_at.isoformat() + "Z",
        "version": transaction.version,
        "recurring_rule_id": (transaction.recurring_occurrence.rule_id
                              if transaction.recurring_occurrence else None),
    }


def transfer_json(transfer):
    return {
        "id": transfer.id, "source_account_id": transfer.source_account_id,
        "destination_account_id": transfer.destination_account_id,
        "amount": amount_json(transfer.amount_cents), "date": transfer.date.isoformat(),
        "time": transfer.time.isoformat() if transfer.time else None,
        "timezone": transfer.timezone, "description": transfer.description,
        "created_at": transfer.created_at.isoformat() + "Z",
        "version": transfer.version,
    }


@money.get("/accounts")
@authenticated
def list_accounts():
    accounts, next_page = paginate(
        db.select(MoneyAccount).where(MoneyAccount.household_id == g.user.household_id)
        .order_by(MoneyAccount.id)
    )
    return jsonify(accounts=[account_json(account) for account in accounts], next_page=next_page)


@money.post("/accounts")
@writable
def create_account():
    data = body()
    kind = data.get("kind")
    if kind not in ("bank", "credit", "cash"):
        raise IdentityError("Account type must be bank, credit, or cash.")
    if kind == "cash":
        if db.session.execute(
            db.select(MoneyAccount.id).where(
                MoneyAccount.household_id == g.user.household_id, MoneyAccount.kind == "cash"
            ).limit(1)
        ).first():
            raise IdentityError("This household already has a cash balance.", 409)
    account = MoneyAccount(
        household_id=g.user.household_id, kind=kind,
        name=clean_text(data.get("name"), "Name", 100),
        opening_cents=parse_amount(data.get("opening_amount"), signed=True),
        opening_date=parse_date(data.get("opening_date")), opening_timezone=g.user.timezone,
    )
    db.session.add(account)
    db.session.commit()
    return jsonify(account=account_json(account)), 201


@money.patch("/accounts/<int:account_id>")
@writable
def correct_account(account_id):
    account = scoped(MoneyAccount, account_id, "account")
    data = body()
    if type(data.get("version")) is not int or data["version"] != account.version:
        raise IdentityError("Account changed; reload and try again.", 409)
    name = clean_text(data.get("name"), "Name", 100)
    opening = parse_amount(data.get("opening_amount"), signed=True)
    opening_date = parse_date(data.get("opening_date"))
    db.session.add(AccountRevision(account_id=account.id, previous=account_json(account),
                                   changed_by_id=g.user.id, timezone=g.user.timezone))
    if opening_date != account.opening_date:
        account.opening_timezone = g.user.timezone
    account.name, account.opening_cents, account.opening_date = name, opening, opening_date
    account.version += 1
    db.session.commit()
    return jsonify(account=account_json(account))


@money.get("/accounts/<int:account_id>/revisions")
@authenticated
def account_revisions(account_id):
    account = scoped(MoneyAccount, account_id, "account")
    rows, next_page = paginate(
        db.select(AccountRevision).where(AccountRevision.account_id == account.id)
        .order_by(AccountRevision.id.desc())
    )
    return jsonify(revisions=[{"previous": row.previous,
                               "changed_at": row.changed_at.isoformat() + "Z",
                               "changed_by_id": row.changed_by_id,
                               "timezone": row.timezone} for row in rows], next_page=next_page)


@money.get("/categories")
@authenticated
def list_categories():
    categories, next_page = paginate(
        db.select(MoneyCategory).where(MoneyCategory.household_id == g.user.household_id)
        .order_by(MoneyCategory.name, MoneyCategory.id)
    )
    return jsonify(categories=[{"id": item.id, "name": item.name} for item in categories],
                   next_page=next_page)


@money.post("/categories")
@writable
def create_category():
    category = MoneyCategory(household_id=g.user.household_id,
                             name=clean_text(body().get("name"), "Name", 100))
    db.session.add(category)
    db.session.commit()
    return jsonify(category={"id": category.id, "name": category.name}), 201


@money.get("/default-payment")
@authenticated
def get_default_payment():
    settings = db.session.get(MoneySettings, g.user.household_id)
    return jsonify(account_id=settings.default_account_id if settings else None)


@money.patch("/default-payment")
@writable
def set_default_payment():
    account_id = body().get("account_id")
    if account_id is not None:
        account_id = scoped(MoneyAccount, account_id, "account").id
    settings = db.session.get(MoneySettings, g.user.household_id)
    if settings is None:
        settings = MoneySettings(household_id=g.user.household_id)
        db.session.add(settings)
    settings.default_account_id = account_id
    db.session.commit()
    return jsonify(account_id=account_id)


def transaction_values(data):
    kind = data.get("kind")
    if kind not in ("income", "expense"):
        raise IdentityError("Transaction type must be income or expense.")
    day, clock = parse_date(data.get("date")), parse_time(data.get("time"))
    return {
        "kind": kind, "account_id": scoped(MoneyAccount, data.get("account_id"), "account").id,
        "category_id": scoped(MoneyCategory, data.get("category_id"), "category").id,
        "amount_cents": parse_amount(data.get("amount")),
        "date": day, "time": clock,
        "timezone": g.user.timezone,
        "description": clean_text(data.get("description"), "Description", 255),
        "source": clean_text(data.get("source"), "Source", 100),
    }


@money.get("/transactions")
@authenticated
def list_transactions():
    statement = db.select(Transaction).where(Transaction.household_id == g.user.household_id)
    rows, next_page = paginate(statement.order_by(Transaction.date.desc(), Transaction.id.desc()))
    return jsonify(transactions=[transaction_json(row) for row in rows], next_page=next_page)


@money.post("/transactions")
@writable
def create_transaction():
    values = transaction_values(body())
    validate_event_time(values["date"], values["time"], values["timezone"])
    transaction = Transaction(household_id=g.user.household_id, created_by_id=g.user.id, **values)
    db.session.add(transaction)
    db.session.commit()
    return jsonify(transaction=transaction_json(transaction)), 201


@money.patch("/transactions/<int:transaction_id>")
@writable
def correct_transaction(transaction_id):
    from backend.shopping import PurchaseItem

    transaction = scoped(Transaction, transaction_id, "transaction")
    data = body()
    if type(data.get("version")) is not int or data["version"] != transaction.version:
        raise IdentityError("Transaction changed; reload and try again.", 409)
    values = transaction_values(data)
    if values["kind"] != "expense" and db.session.execute(
        db.select(PurchaseItem.id).where(PurchaseItem.transaction_id == transaction.id).limit(1)
    ).first():
        raise IdentityError("An expense with purchase items cannot be changed to income.", 409)
    if values["date"] == transaction.date and values["time"] == transaction.time:
        values["timezone"] = transaction.timezone
    validate_event_time(values["date"], values["time"], values["timezone"])
    old = transaction_json(transaction)
    db.session.add(TransactionRevision(transaction_id=transaction.id, previous=old,
                                       changed_by_id=g.user.id, timezone=g.user.timezone))
    for key, value in values.items():
        setattr(transaction, key, value)
    transaction.modified_at = now()
    transaction.version += 1
    db.session.commit()
    db.session.expire(transaction)
    return jsonify(transaction=transaction_json(transaction))


@money.get("/transactions/<int:transaction_id>/revisions")
@authenticated
def transaction_revisions(transaction_id):
    transaction = scoped(Transaction, transaction_id, "transaction")
    rows, next_page = paginate(
        db.select(TransactionRevision).where(TransactionRevision.transaction_id == transaction.id)
        .order_by(TransactionRevision.id.desc())
    )
    return jsonify(revisions=[{"previous": row.previous,
                               "changed_at": row.changed_at.isoformat() + "Z",
                               "changed_by_id": row.changed_by_id,
                               "timezone": row.timezone} for row in rows], next_page=next_page)


@money.get("/transfers")
@authenticated
def list_transfers():
    rows, next_page = paginate(
        db.select(Transfer).where(Transfer.household_id == g.user.household_id)
        .order_by(Transfer.date.desc(), Transfer.id.desc())
    )
    return jsonify(transfers=[transfer_json(row) for row in rows], next_page=next_page)


def transfer_values(data):
    source = scoped(MoneyAccount, data.get("source_account_id"), "source account")
    destination = scoped(MoneyAccount, data.get("destination_account_id"), "destination account")
    if source.id == destination.id:
        raise IdentityError("Choose different source and destination accounts.")
    if source.kind == "cash" and destination.kind == "cash":
        raise IdentityError("A transfer must involve at least one bank or credit account.")
    day, clock = parse_date(data.get("date")), parse_time(data.get("time"))
    return {
        "source_account_id": source.id, "destination_account_id": destination.id,
        "amount_cents": parse_amount(data.get("amount")), "date": day, "time": clock,
        "timezone": g.user.timezone,
        "description": clean_text(data.get("description"), "Description", 255, False),
    }


@money.post("/transfers")
@writable
def create_transfer():
    values = transfer_values(body())
    validate_event_time(values["date"], values["time"], values["timezone"])
    transfer = Transfer(household_id=g.user.household_id, created_by_id=g.user.id, **values)
    db.session.add(transfer)
    db.session.commit()
    return jsonify(transfer=transfer_json(transfer)), 201


@money.patch("/transfers/<int:transfer_id>")
@writable
def correct_transfer(transfer_id):
    transfer = scoped(Transfer, transfer_id, "transfer")
    data = body()
    if type(data.get("version")) is not int or data["version"] != transfer.version:
        raise IdentityError("Transfer changed; reload and try again.", 409)
    values = transfer_values(data)
    if values["date"] == transfer.date and values["time"] == transfer.time:
        values["timezone"] = transfer.timezone
    validate_event_time(values["date"], values["time"], values["timezone"])
    db.session.add(TransferRevision(transfer_id=transfer.id, previous=transfer_json(transfer),
                                    changed_by_id=g.user.id, timezone=g.user.timezone))
    for key, value in values.items():
        setattr(transfer, key, value)
    transfer.version += 1
    db.session.commit()
    return jsonify(transfer=transfer_json(transfer))


@money.get("/transfers/<int:transfer_id>/revisions")
@authenticated
def transfer_revisions(transfer_id):
    transfer = scoped(Transfer, transfer_id, "transfer")
    rows, next_page = paginate(
        db.select(TransferRevision).where(TransferRevision.transfer_id == transfer.id)
        .order_by(TransferRevision.id.desc())
    )
    return jsonify(revisions=[{"previous": row.previous,
                               "changed_at": row.changed_at.isoformat() + "Z",
                               "changed_by_id": row.changed_by_id,
                               "timezone": row.timezone} for row in rows], next_page=next_page)


def shift_year(day):
    try:
        return day.replace(year=day.year - 1)
    except ValueError as exc:
        if day.month == 2 and day.day == 29 and day.year > 1:
            return day.replace(year=day.year - 1, day=28)
        raise IdentityError("Date range is too early to compare.") from exc


def shift_month(day):
    year, month = (day.year - 1, 12) if day.month == 1 else (day.year, day.month - 1)
    try:
        return date(year, month, 1)
    except ValueError as exc:
        raise IdentityError("Date range is too early to compare.") from exc


def period_range():
    period = request.args.get("period", "custom")
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(g.user.timezone)).date()
    month = today.replace(day=1)
    year = today.replace(month=1, day=1)
    if period == "current_month":
        start, end = month, today
    elif period == "previous_month":
        start, end = shift_month(month), month - timedelta(days=1)
    elif period == "month":
        value = request.args.get("month", "")
        if not re.fullmatch(r"\d{4}-\d{2}", value):
            raise IdentityError("Month must use YYYY-MM.")
        start = parse_date(value + "-01")
        if start.year == 9999 and start.month == 12:
            end = date.max
        elif start.month == 12:
            end = date(start.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = date(start.year, start.month + 1, 1) - timedelta(days=1)
    elif period == "current_year":
        start, end = year, today
    elif period == "previous_year":
        start, end = shift_year(year), year - timedelta(days=1)
    elif period == "custom":
        start, end = parse_date(request.args.get("start")), parse_date(request.args.get("end"))
    else:
        raise IdentityError("Invalid period.")
    if end < start:
        raise IdentityError("End date must not precede start date.")
    try:
        if period in ("current_month", "previous_month", "month"):
            previous_start = shift_month(start)
            if end == date.max or end.day == (
                date(end.year + (end.month == 12), end.month % 12 + 1, 1)
                - timedelta(days=1)
            ).day:
                previous_end = start - timedelta(days=1)
            else:
                previous_end = min(previous_start + timedelta(days=(end - start).days),
                                   start - timedelta(days=1))
        elif period in ("current_year", "previous_year"):
            previous_start, previous_end = shift_year(start), shift_year(end)
        else:
            previous_end = start - timedelta(days=1)
            previous_start = previous_end - (end - start)
        year_start, year_end = shift_year(start), shift_year(end)
    except (OverflowError, ValueError) as exc:
        raise IdentityError("Date range cannot be compared.") from exc
    return start, end, previous_start, previous_end, year_start, year_end


def totals(transactions, start, end):
    rows = [item for item in transactions if start <= item.date <= end]
    income = sum(item.amount_cents for item in rows if item.kind == "income")
    expenses = sum(item.amount_cents for item in rows if item.kind == "expense")
    return {"start": start.isoformat(), "end": end.isoformat(), "has_data": bool(rows),
            "income": amount_json(income), "expenses": amount_json(expenses),
            "savings": amount_json(income - expenses),
            "savings_rate": str((Decimal(income - expenses) * 100 / income).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)) if income > 0 else None}


def comparison(current, previous):
    if not previous["has_data"]:
        return None
    changes = {}
    for key in ("income", "expenses", "savings"):
        before, after = Decimal(previous[key]), Decimal(current[key])
        changes[key] = (str(((after - before) * 100 / abs(before)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)) if before else None)
    return {"period": previous, "percent_change": changes}


def opening_instant(account):
    return datetime.combine(account.opening_date, time.min,
                            tzinfo=ZoneInfo(account.opening_timezone)).astimezone(timezone.utc)


def event_interval(item):
    zone = ZoneInfo(item.timezone)
    start = datetime.combine(item.date, item.time or time.min, tzinfo=zone).astimezone(timezone.utc)
    if item.time is not None:
        return start, None
    try:
        following_day = item.date + timedelta(days=1)
    except OverflowError as exc:
        raise IdentityError("Date is too late to calculate balances.") from exc
    return start, datetime.combine(following_day, time.min, tzinfo=zone).astimezone(timezone.utc)


@money.get("/overview")
@authenticated
def overview():
    start, end, prev_start, prev_end, year_start, year_end = period_range()
    household_id = g.user.household_id
    try:
        latest_date = end + timedelta(days=2)
    except OverflowError:
        latest_date = date.max
    accounts = db.session.execute(db.select(MoneyAccount).where(
        MoneyAccount.household_id == household_id).order_by(MoneyAccount.id)).scalars().all()
    transactions = db.session.execute(db.select(Transaction).where(
        Transaction.household_id == household_id, Transaction.date <= latest_date)).scalars().all()
    transfers = db.session.execute(db.select(Transfer).where(
        Transfer.household_id == household_id, Transfer.date <= latest_date)).scalars().all()
    by_id = {account.id: account for account in accounts}
    changes = defaultdict(int)
    account_changes = defaultdict(int)
    uncertain = defaultdict(list)
    view_timezone = ZoneInfo(g.user.timezone)
    opening_instants = {account.id: opening_instant(account) for account in accounts}
    opening_days = {
        account.id: opening_instants[account.id].astimezone(view_timezone).date()
        for account in accounts
    }
    for account in accounts:
        changes[opening_days[account.id]] += account.opening_cents

    def add_event(account, item, delta):
        start_time, end_time = event_interval(item)
        opening = opening_instants[account.id]
        if end_time is None:
            if start_time < opening:
                return
            first_day = last_day = start_time.astimezone(view_timezone).date()
        else:
            if end_time <= opening:
                return
            if start_time < opening:
                uncertain[account.id].append((opening_days[account.id], None))
                return
            first_day = start_time.astimezone(view_timezone).date()
            last_day = (end_time - timedelta(microseconds=1)).astimezone(view_timezone).date()
            if first_day != last_day:
                uncertain[account.id].append((first_day, last_day - timedelta(days=1)))
        changes[last_day] += delta
        if last_day <= end:
            account_changes[account.id] += delta

    for item in transactions:
        account = by_id[item.account_id]
        delta = item.amount_cents if item.kind == "income" else -item.amount_cents
        add_event(account, item, delta)
    for transfer in transfers:
        for account_id, sign in ((transfer.source_account_id, -1),
                                 (transfer.destination_account_id, 1)):
            account = by_id[account_id]
            add_event(account, transfer, sign * transfer.amount_cents)
    dates, prefix = [], []
    running = 0
    for day, delta in sorted(changes.items()):
        dates.append(day)
        running += delta
        prefix.append(running)

    def balance_at(day):
        if not accounts or any(not account_known(account, day) for account in accounts):
            return None
        index = bisect_right(dates, day)
        return prefix[index - 1] if index else 0

    def account_known(account, day):
        return opening_days[account.id] <= day and not any(
            first <= day and (last is None or day <= last)
            for first, last in uncertain[account.id]
        )

    current = totals(transactions, start, end)
    previous = totals(transactions, prev_start, prev_end)
    yearly = totals(transactions, year_start, year_end)
    span = (end.year - start.year) * 12 + end.month - start.month
    annual = span > 120
    cursor = start
    series = []
    while True:
        if annual:
            boundary = date(cursor.year, 12, 31)
        elif cursor.month == 12:
            boundary = date(cursor.year, 12, 31)
        else:
            boundary = date(cursor.year, cursor.month + 1, 1) - timedelta(days=1)
        last = min(boundary, end)
        point = totals(transactions, cursor, last)
        balance = balance_at(last)
        point["balance"] = amount_json(balance) if balance is not None else None
        series.append(point)
        if last == end:
            break
        cursor = last + timedelta(days=1)
    balance = balance_at(end)
    return jsonify(
        period=current, previous=comparison(current, previous),
        year_over_year=comparison(current, yearly), series=series,
        balance=amount_json(balance) if balance is not None else None,
        accounts=[account_json(account, account.opening_cents + account_changes[account.id]
                               if account_known(account, end) else None) for account in accounts],
    )
