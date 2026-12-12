import re
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy import CheckConstraint, Index, UniqueConstraint

from backend.app import db
from backend.catalog import (
    Category, GroceryItem, Product, Rating, RatingObservation, active_object, clean_text,
    paginate, require_id,
)
from backend.identity import (
    IdentityError, User, authenticated, body, handle_identity_error, now, writable,
)
from backend.money import (
    Transaction, amount_json, lock_household_for_writes, parse_amount, parse_date, scoped,
)
from backend.recurring import resolve_local


shopping = Blueprint("shopping", __name__, url_prefix="/api/v1/shopping")
shopping.register_error_handler(IdentityError, handle_identity_error)
shopping.before_request(lock_household_for_writes)
UNITS = ("count", "package", "g", "kg", "ml", "l")


class ShoppingList(db.Model):
    __tablename__ = "shopping_lists"
    __table_args__ = (Index("ix_shopping_lists_household", "household_id"),)
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    archived = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)


class ShoppingItem(db.Model):
    __tablename__ = "shopping_items"
    __table_args__ = (
        CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                        "(item_id IS NULL AND product_id IS NOT NULL)"),
        CheckConstraint("quantity_micros > 0"),
        CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
        Index("ix_shopping_items_list_category", "list_id", "category_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    list_id = db.Column(db.Integer, db.ForeignKey("shopping_lists.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    category_id = db.Column(db.Integer, db.ForeignKey("grocery_categories.id"), nullable=False)
    quantity_micros = db.Column(db.BigInteger, nullable=False)
    unit = db.Column(db.String(10), nullable=False)
    note = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    completed_at = db.Column(db.DateTime)
    archived = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    item = db.relationship("GroceryItem")
    product = db.relationship("Product")
    category = db.relationship("Category")


class PurchaseItem(db.Model):
    __tablename__ = "purchase_items"
    __table_args__ = (
        CheckConstraint("quantity_micros > 0"),
        CheckConstraint("total_cents >= 0"),
        CheckConstraint("unit_price_cents IS NULL OR unit_price_cents >= 0"),
        CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
        UniqueConstraint("shopping_item_id", name="uq_purchase_shopping_item"),
        Index("ix_purchase_product", "product_id"),
        Index("ix_purchase_transaction", "transaction_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey("money_transactions.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    category_id = db.Column(db.Integer, db.ForeignKey("grocery_categories.id"))
    shopping_item_id = db.Column(db.Integer, db.ForeignKey("shopping_items.id"))
    description = db.Column(db.String(255), nullable=False)
    quantity_micros = db.Column(db.BigInteger, nullable=False)
    unit = db.Column(db.String(10), nullable=False)
    unit_price_cents = db.Column(db.BigInteger)
    total_cents = db.Column(db.BigInteger, nullable=False)
    adjustment_cents = db.Column(db.BigInteger)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    version = db.Column(db.Integer, nullable=False, default=1)
    transaction = db.relationship("Transaction")
    product = db.relationship("Product")


class PurchaseRevision(db.Model):
    __tablename__ = "purchase_revisions"
    __table_args__ = (Index("ix_purchase_revisions_item", "purchase_id"),)
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchase_items.id"), nullable=False)
    previous = db.Column(db.JSON, nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)


def parse_quantity(value, unit):
    if unit not in UNITS:
        raise IdentityError("Choose a supported unit.")
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,9}(?:\.\d{1,6})?", value):
        raise IdentityError("Quantity must be a positive decimal with at most six decimal places.")
    quantity = Decimal(value)
    if quantity <= 0 or (unit in ("count", "package") and quantity != quantity.to_integral()):
        raise IdentityError("Quantity must be positive; count and package must be whole numbers.")
    return int(quantity * 1000000)


def quantity_json(micros):
    return format(Decimal(micros) / Decimal(1000000), "f")


def list_json(row):
    return {"id": row.id, "name": row.name, "version": row.version, "archived": row.archived,
            "created_at": row.created_at.isoformat() + "Z"}


def item_json(row):
    return {
        "id": row.id, "list_id": row.list_id, "item_id": row.item_id,
        "product_id": row.product_id, "name": row.product.name if row.product else row.item.name,
        "category_id": row.category_id, "category": row.category.name,
        "quantity": quantity_json(row.quantity_micros), "unit": row.unit, "note": row.note,
        "created_at": row.created_at.isoformat() + "Z",
        "completed_at": row.completed_at.isoformat() + "Z" if row.completed_at else None,
        "archived": row.archived, "version": row.version,
    }


def purchase_json(row):
    transaction = row.transaction
    return {
        "id": row.id, "transaction_id": row.transaction_id, "product_id": row.product_id,
        "item_id": row.item_id, "category_id": row.category_id,
        "shopping_item_id": row.shopping_item_id, "description": row.description,
        "quantity": quantity_json(row.quantity_micros), "unit": row.unit,
        "unit_price": amount_json(row.unit_price_cents) if row.unit_price_cents is not None else None,
        "total": amount_json(row.total_cents),
        "adjustment": amount_json(row.adjustment_cents) if row.adjustment_cents is not None else None,
        "date": transaction.date.isoformat(),
        "time": transaction.time.isoformat() if transaction.time else None,
        "timezone": transaction.timezone, "created_at": row.created_at.isoformat() + "Z",
        "version": row.version,
    }


def scoped_item(item_id):
    item = db.session.get(ShoppingItem, require_id(item_id, "shopping item"))
    if item is None:
        raise IdentityError("Shopping item not found.", 404)
    scoped(ShoppingList, item.list_id, "shopping list")
    return item


def item_values(data, existing=None):
    item_id, product_id = data.get("item_id"), data.get("product_id")
    if (item_id is None) == (product_id is None):
        raise IdentityError("Choose exactly one grocery item or product.")
    if item_id is not None:
        require_id(item_id, "item")
    if product_id is not None:
        require_id(product_id, "product")
    if existing is not None and item_id == existing.item_id and product_id == existing.product_id:
        category_id = existing.category_id
    elif item_id is not None:
        target = active_object(GroceryItem, item_id, "item")
        category_id = target.category_id
    else:
        target = active_object(Product, product_id, "product")
        category_id = target.item.category_id
    unit = data.get("unit")
    return {
        "item_id": item_id, "product_id": product_id, "category_id": category_id,
        "quantity_micros": parse_quantity(data.get("quantity"), unit), "unit": unit,
        "note": clean_text(data.get("note"), "Note", 500, False),
    }


def purchase_values(data, existing=None):
    transaction = scoped(Transaction, data.get("transaction_id"), "transaction")
    if transaction.kind != "expense":
        raise IdentityError("Purchase items require an expense transaction.")
    product_id = data.get("product_id")
    if product_id is not None:
        require_id(product_id, "product")
        product = (db.session.get(Product, product_id)
                   if existing is not None and product_id == existing.product_id
                   else active_object(Product, product_id, "product"))
    else:
        product = None
    item_id = (existing.item_id if existing is not None and product_id == existing.product_id
               else product.item_id if product else None)
    unit = data.get("unit")
    quantity = parse_quantity(data.get("quantity"), unit)
    shopping_id = data.get("shopping_item_id")
    if shopping_id is not None:
        planned = scoped_item(shopping_id)
        if (planned.quantity_micros != quantity or planned.unit != unit or
                product is None or
                (planned.product_id is not None and planned.product_id != product.id) or
                (planned.item_id is not None and planned.item_id != item_id)):
            raise IdentityError("Linked purchases must fulfill the whole matching list item.")
    unit_price = data.get("unit_price")
    adjustment = data.get("adjustment")
    return {
        "transaction_id": transaction.id, "product_id": product.id if product else None,
        "item_id": item_id,
        "category_id": product.item.category_id if product else None,
        "shopping_item_id": shopping_id,
        "description": clean_text(data.get("description"), "Description", 255),
        "quantity_micros": quantity, "unit": unit,
        "unit_price_cents": parse_amount(unit_price) if unit_price not in ("", None) else None,
        "total_cents": parse_amount(data.get("total")),
        "adjustment_cents": parse_amount(adjustment, signed=True)
        if adjustment not in ("", None) else None,
    }


def check_version(row, data):
    if type(data.get("version")) is not int or data["version"] != row.version:
        raise IdentityError("Record changed; reload and try again.", 409)


@shopping.get("/lists")
@authenticated
def list_lists():
    query = db.select(ShoppingList).where(ShoppingList.household_id == g.user.household_id)
    if request.args.get("include_archived") != "1":
        query = query.where(ShoppingList.archived.is_(False))
    rows, page = paginate(query.order_by(ShoppingList.id))
    return jsonify(lists=[list_json(row) for row in rows], next_page=page)


@shopping.post("/lists")
@writable
def create_list():
    row = ShoppingList(household_id=g.user.household_id,
                       name=clean_text(body().get("name"), "Name", 100))
    db.session.add(row)
    db.session.commit()
    return jsonify(list=list_json(row)), 201


@shopping.patch("/lists/<int:list_id>")
@writable
def edit_list(list_id):
    row = scoped(ShoppingList, list_id, "shopping list")
    data = body()
    check_version(row, data)
    row.name = clean_text(data.get("name"), "Name", 100)
    archived = data.get("archived", row.archived)
    if type(archived) is not bool:
        raise IdentityError("Archived must be true or false.")
    row.archived = archived
    row.version += 1
    db.session.commit()
    return jsonify(list=list_json(row))


@shopping.get("/lists/<int:list_id>/items")
@authenticated
def list_items(list_id):
    row = scoped(ShoppingList, list_id, "shopping list")
    query = db.select(ShoppingItem).where(ShoppingItem.list_id == row.id)
    if request.args.get("include_archived") != "1":
        query = query.where(ShoppingItem.archived.is_(False))
    rows, page = paginate(query.join(Category).order_by(Category.name, ShoppingItem.id))
    return jsonify(items=[item_json(item) for item in rows], next_page=page)


@shopping.post("/lists/<int:list_id>/items")
@writable
def create_item(list_id):
    row = scoped(ShoppingList, list_id, "shopping list")
    if row.archived:
        raise IdentityError("Restore the shopping list before adding items.", 409)
    item = ShoppingItem(list_id=row.id, **item_values(body()))
    db.session.add(item)
    db.session.commit()
    return jsonify(item=item_json(item)), 201


@shopping.patch("/items/<int:item_id>")
@writable
def edit_item(item_id):
    row = scoped_item(item_id)
    data = body()
    check_version(row, data)
    values = item_values(data, row)
    completed = data.get("completed")
    if type(completed) is not bool:
        raise IdentityError("Completed must be true or false.")
    archived = data.get("archived", row.archived)
    if type(archived) is not bool:
        raise IdentityError("Archived must be true or false.")
    linked = db.session.execute(db.select(PurchaseItem.id).where(
        PurchaseItem.shopping_item_id == row.id)).first()
    if linked and any(getattr(row, field) != values[field] for field in
                      ("item_id", "product_id", "quantity_micros", "unit")):
        raise IdentityError("A linked purchase prevents changing the planned item or quantity.", 409)
    for key, value in values.items():
        setattr(row, key, value)
    if completed and row.completed_at is None:
        row.completed_at = now()
    elif not completed:
        row.completed_at = None
    row.archived = archived
    row.version += 1
    db.session.commit()
    db.session.expire(row)
    return jsonify(item=item_json(row))


@shopping.get("/purchases")
@authenticated
def list_purchases():
    statement = db.select(PurchaseItem).join(Transaction).where(
        Transaction.household_id == g.user.household_id)
    transaction_id = request.args.get("transaction_id")
    if transaction_id:
        try:
            transaction_id = int(transaction_id)
        except ValueError as exc:
            raise IdentityError("Invalid transaction.") from exc
        statement = statement.where(PurchaseItem.transaction_id ==
                                    scoped(Transaction, transaction_id, "transaction").id)
    rows, page = paginate(statement.order_by(Transaction.date.desc(), PurchaseItem.id.desc()))
    return jsonify(purchases=[purchase_json(row) for row in rows], next_page=page)


@shopping.post("/purchases")
@writable
def create_purchase():
    values = purchase_values(body())
    if values["shopping_item_id"] is not None and db.session.execute(
        db.select(PurchaseItem.id).where(
            PurchaseItem.shopping_item_id == values["shopping_item_id"])
    ).first():
        raise IdentityError("This shopping item already has a purchase.", 409)
    row = PurchaseItem(**values)
    db.session.add(row)
    db.session.commit()
    return jsonify(purchase=purchase_json(row)), 201


def scoped_purchase(purchase_id):
    row = db.session.get(PurchaseItem, require_id(purchase_id, "purchase"))
    if row is None or row.transaction.household_id != g.user.household_id:
        raise IdentityError("Purchase not found.", 404)
    return row


@shopping.patch("/purchases/<int:purchase_id>")
@writable
def edit_purchase(purchase_id):
    row = scoped_purchase(purchase_id)
    data = body()
    check_version(row, data)
    values = purchase_values(data, row)
    if values["product_id"] == row.product_id:
        values["item_id"], values["category_id"] = row.item_id, row.category_id
    if values["shopping_item_id"] is not None and db.session.execute(
        db.select(PurchaseItem.id).where(
            PurchaseItem.shopping_item_id == values["shopping_item_id"],
            PurchaseItem.id != row.id)
    ).first():
        raise IdentityError("This shopping item already has a purchase.", 409)
    db.session.add(PurchaseRevision(purchase_id=row.id, previous=purchase_json(row),
                                    changed_by_id=g.user.id, timezone=g.user.timezone))
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    db.session.commit()
    db.session.expire(row)
    return jsonify(purchase=purchase_json(row))


@shopping.get("/purchases/<int:purchase_id>/revisions")
@authenticated
def purchase_revisions(purchase_id):
    row = scoped_purchase(purchase_id)
    revisions, page = paginate(db.select(PurchaseRevision).where(
        PurchaseRevision.purchase_id == row.id).order_by(PurchaseRevision.id.desc()))
    return jsonify(revisions=[{"previous": item.previous,
                               "changed_at": item.changed_at.isoformat() + "Z",
                               "changed_by_id": item.changed_by_id,
                               "timezone": item.timezone} for item in revisions], next_page=page)


@shopping.get("/products/<int:product_id>/prices")
@authenticated
def product_prices(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        raise IdentityError("Product not found.", 404)
    base = db.select(PurchaseItem).join(Transaction).where(
        Transaction.household_id == g.user.household_id, PurchaseItem.product_id == product.id)
    rows, page = paginate(base.order_by(Transaction.date.desc(), Transaction.time.desc(),
                                        PurchaseItem.id.desc()))
    latest = db.session.execute(base.order_by(
        PurchaseItem.created_at.desc(), PurchaseItem.id.desc()).limit(1)).scalar_one_or_none()
    groups = db.session.execute(
        db.select(PurchaseItem.unit, db.func.count(PurchaseItem.id),
                  db.func.sum(PurchaseItem.total_cents), db.func.count(PurchaseItem.unit_price_cents),
                  db.func.sum(PurchaseItem.unit_price_cents), db.func.min(PurchaseItem.unit_price_cents),
                  db.func.max(PurchaseItem.unit_price_cents))
        .join(Transaction).where(Transaction.household_id == g.user.household_id,
                                 PurchaseItem.product_id == product.id)
        .group_by(PurchaseItem.unit).order_by(PurchaseItem.unit)
    ).all()
    summaries = []
    for unit, count, total, priced_count, price_sum, minimum, maximum in groups:
        average = int((Decimal(price_sum) / priced_count).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP)) if priced_count else None
        summaries.append({
            "unit": unit, "purchase_count": count, "total_spent": amount_json(total),
            "priced_count": priced_count,
            "minimum": amount_json(minimum) if minimum is not None else None,
            "maximum": amount_json(maximum) if maximum is not None else None,
            "average": amount_json(average) if average is not None else None,
        })
    total_spent = sum(group[2] for group in groups)
    return jsonify(purchases=[purchase_json(row) for row in rows], next_page=page,
                   summaries=summaries, total_spent=amount_json(total_spent),
                   latest_recorded=purchase_json(latest) if latest else None)


def purchase_rating(transaction, product_id, user_id):
    rating = db.session.execute(db.select(Rating).where(
        Rating.user_id == user_id, Rating.product_id == product_id)).scalar_one_or_none()
    if rating is None:
        return None
    zone = ZoneInfo(transaction.timezone)
    if transaction.time is not None:
        instant = datetime.combine(transaction.date, transaction.time, zone).astimezone(
            timezone.utc).replace(tzinfo=None)
        end = None
    else:
        start, local = resolve_local(transaction.date, time.min, transaction.timezone)
        if local.date() != transaction.date:
            return None
        end, _ = resolve_local(transaction.date + timedelta(days=1), time.min,
                               transaction.timezone)
        instant = start.replace(tzinfo=None)
        end = end.replace(tzinfo=None)
    before = db.session.execute(db.select(RatingObservation).where(
        RatingObservation.rating_id == rating.id, RatingObservation.recorded_at <= instant
    ).order_by(RatingObservation.recorded_at.desc(), RatingObservation.id.desc()).limit(1)
    ).scalar_one_or_none()
    if before is None:
        return None
    if end is not None and db.session.execute(db.select(RatingObservation.id).where(
        RatingObservation.rating_id == rating.id, RatingObservation.recorded_at > instant,
        RatingObservation.recorded_at < end, RatingObservation.value != before.value
    ).limit(1)).first():
        return None
    return before.value


@shopping.get("/price-rating")
@authenticated
def price_rating():
    try:
        user_id = int(request.args.get("user_id", str(g.user.id)))
        minimum = int(request.args.get("minimum_count", "1"))
        category_id = int(request.args["category_id"]) if request.args.get("category_id") else None
    except ValueError as exc:
        raise IdentityError("Invalid analysis filter.") from exc
    user = db.session.get(User, user_id)
    if user is None or user.household_id != g.user.household_id:
        raise IdentityError("User not found.", 404)
    if minimum < 1:
        raise IdentityError("Minimum count must be positive.")
    if category_id is not None and (category_id < 1 or db.session.get(Category, category_id) is None):
        raise IdentityError("Category not found.", 404)
    start = parse_date(request.args["start"]) if request.args.get("start") else None
    end = parse_date(request.args["end"]) if request.args.get("end") else None
    if start and end and start > end:
        raise IdentityError("Start must not follow end.")
    conditions = [Transaction.household_id == g.user.household_id,
                  PurchaseItem.product_id.is_not(None)]
    if start:
        conditions.append(Transaction.date >= start)
    if end:
        conditions.append(Transaction.date <= end)
    if category_id is not None:
        conditions.append(PurchaseItem.category_id == category_id)
    counts = (db.select(PurchaseItem.product_id).join(Transaction).where(*conditions)
              .group_by(PurchaseItem.product_id).having(db.func.count(PurchaseItem.id) >= minimum))
    from backend.catalog import page_number

    page = page_number()
    offset = (page - 1) * 50
    candidates = db.session.execute(db.select(PurchaseItem).join(Transaction).where(
        *conditions, PurchaseItem.product_id.in_(counts), PurchaseItem.unit_price_cents.is_not(None)
    ).order_by(Transaction.date.desc(), PurchaseItem.id.desc())
        .execution_options(yield_per=100)).scalars()
    observations = []
    for row in candidates:
        rating = purchase_rating(row.transaction, row.product_id, user.id)
        if rating is not None:
            observations.append({**purchase_json(row), "product": row.product.name,
                                 "rating": rating})
            if len(observations) > offset + 50:
                break
    return jsonify(observations=observations[offset:offset + 50],
                   next_page=page + 1 if len(observations) > offset + 50 else None,
                   filters={"user_id": user.id, "start": start.isoformat() if start else None,
                            "end": end.isoformat() if end else None,
                            "category_id": category_id, "minimum_count": minimum})
