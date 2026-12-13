from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy import case, func, select

from backend.app import db
from backend.catalog import Category, Product, Rating, RatingEntry, page_number
from backend.identity import IdentityError, User, authenticated, handle_identity_error
from backend.inventory import FACTORS, InventoryEntry, InventoryEvent
from backend.media import MediaActivity, MediaItem, MediaRating, MediaRatingEntry
from backend.money import MoneyCategory, Transaction, amount_json, parse_date
from backend.recurring import resolve_local
from backend.recipes import Meal, Recipe, RecipeRating, RecipeRatingEntry, base_unit
from backend.shopping import (
    PurchaseItem, PurchaseRevision, ShoppingItem, ShoppingList, quantity_json,
)


analysis = Blueprint("analysis", __name__, url_prefix="/api/v1/analysis")
analysis.register_error_handler(IdentityError, handle_identity_error)


def filters():
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(g.user.timezone)).date()
    start = parse_date(request.args["start"]) if request.args.get("start") else today.replace(month=1, day=1)
    end = parse_date(request.args["end"]) if request.args.get("end") else today
    if start > end:
        raise IdentityError("Start must not follow end.")
    try:
        user_id = int(request.args.get("user_id", str(g.user.id)))
        category_id = int(request.args["category_id"]) if request.args.get("category_id") else None
        minimum = int(request.args.get("minimum_count", "1"))
        after = end + timedelta(days=1)
        first, _ = resolve_local(start, time.min, g.user.timezone)
        last, _ = resolve_local(after, time.min, g.user.timezone)
    except (ValueError, OverflowError) as exc:
        raise IdentityError("Invalid analysis filter or date range.") from exc
    user = db.session.get(User, user_id)
    if user is None or user.household_id != g.user.household_id:
        raise IdentityError("User not found.", 404)
    if minimum < 1:
        raise IdentityError("Minimum count must be positive.")
    if category_id is not None and (category_id < 1 or db.session.get(Category, category_id) is None):
        raise IdentityError("Category not found.", 404)
    return {
        "start": start, "end": end, "user_id": user_id, "category_id": category_id,
        "minimum_count": minimum, "utc_start": first.replace(tzinfo=None),
        "utc_end": last.replace(tzinfo=None),
    }


def filter_json(f):
    return {"start": f["start"].isoformat(), "end": f["end"].isoformat(),
            "user_id": f["user_id"], "category_id": f["category_id"],
            "minimum_count": f["minimum_count"], "timezone": g.user.timezone}


def latest_value(rating_model, entry_model, target_column, target_id, user_id):
    return (select(entry_model.value).join(rating_model, entry_model.rating_id == rating_model.id)
            .where(rating_model.user_id == user_id, target_column == target_id)
            .order_by(entry_model.created_at.desc(), entry_model.id.desc()).limit(1)
            .correlate_except(rating_model, entry_model).scalar_subquery())


@analysis.get("/overview")
@authenticated
def overview():
    f = filters()
    hh = g.user.household_id
    finance = db.session.execute(
        db.select(MoneyCategory.name, Transaction.kind, func.sum(Transaction.amount_cents),
                  func.count(Transaction.id))
        .join(Transaction, Transaction.category_id == MoneyCategory.id)
        .where(Transaction.household_id == hh, Transaction.date >= f["start"],
               Transaction.date <= f["end"])
        .group_by(MoneyCategory.id, MoneyCategory.name, Transaction.kind)
        .order_by(MoneyCategory.name, Transaction.kind)
    ).all()
    purchase_conditions = [Transaction.household_id == hh, Transaction.date >= f["start"],
                           Transaction.date <= f["end"]]
    if f["category_id"] is not None:
        purchase_conditions.append(PurchaseItem.category_id == f["category_id"])
    days = db.session.execute(
        db.select(Transaction.date, func.sum(PurchaseItem.total_cents), func.count(PurchaseItem.id))
        .select_from(PurchaseItem).join(Transaction).where(*purchase_conditions)
        .group_by(Transaction.date).order_by(Transaction.date)
    ).all()
    months = defaultdict(lambda: {"cents": 0, "count": 0})
    for day, cents, count in days:
        month = day.isoformat()[:7]
        months[month]["cents"] += cents
        months[month]["count"] += count
    grocery_categories = db.session.execute(
        db.select(Category.name, PurchaseItem.category_id,
                  func.sum(PurchaseItem.total_cents), func.count(PurchaseItem.id))
        .select_from(PurchaseItem).join(Transaction)
        .outerjoin(Category, PurchaseItem.category_id == Category.id)
        .where(*purchase_conditions).group_by(Category.name, PurchaseItem.category_id)
        .order_by(Category.name, PurchaseItem.category_id)
    ).all()
    unit = case((InventoryEntry.unit == "kg", "g"), (InventoryEntry.unit == "l", "ml"),
                else_=InventoryEntry.unit)
    consumption = db.session.execute(
        db.select(unit, func.sum(-InventoryEvent.delta_base))
        .select_from(InventoryEvent).join(InventoryEntry)
        .where(InventoryEntry.household_id == hh, InventoryEvent.kind == "consumption",
               InventoryEvent.created_at >= f["utc_start"], InventoryEvent.created_at < f["utc_end"])
        .group_by(unit).order_by(unit)
    ).all()
    media_rows = db.session.execute(
        db.select(MediaItem.kind, func.count(MediaActivity.id), func.sum(MediaActivity.duration_minutes))
        .select_from(MediaActivity).join(MediaItem)
        .where(MediaItem.household_id == hh, MediaActivity.started_at >= f["utc_start"],
               MediaActivity.started_at < f["utc_end"])
        .group_by(MediaItem.kind).order_by(MediaItem.kind)
    ).all()
    rating_value = latest_value(MediaRating, MediaRatingEntry, MediaRating.item_id,
                                MediaItem.id, f["user_id"])
    rated = db.select(rating_value.label("value")).where(
        MediaItem.household_id == hh
    ).subquery()
    distribution = db.session.execute(db.select(rated.c.value, func.count()).where(
        rated.c.value.is_not(None)
    ).group_by(rated.c.value).order_by(rated.c.value)).all()
    return jsonify(
        filters=filter_json(f),
        finance_categories=[{"category": name, "kind": kind, "amount": amount_json(total),
                             "count": count} for name, kind, total, count in finance],
        grocery_months=[{"month": month, "amount": amount_json(row["cents"]),
                         "count": row["count"]} for month, row in sorted(months.items())],
        grocery_categories=[{"category_id": category_id, "category": name or "Unidentified",
                             "amount": amount_json(total), "count": count}
                            for name, category_id, total, count in grocery_categories],
        consumption=[{"unit": label, "quantity": quantity_json(amount)}
                     for label, amount in consumption],
        media_activity=[{"kind": kind, "sessions": count, "minutes": minutes}
                        for kind, count, minutes in media_rows],
        media_ratings=[{"rating": rating, "count": count} for rating, count in distribution],
    )


@analysis.get("/products")
@authenticated
def products():
    f = filters()
    conditions = [Transaction.household_id == g.user.household_id,
                  Transaction.date >= f["start"], Transaction.date <= f["end"],
                  PurchaseItem.product_id.is_not(None)]
    if f["category_id"] is not None:
        conditions.append(PurchaseItem.category_id == f["category_id"])
    latest = latest_value(Rating, RatingEntry, Rating.product_id, Product.id, f["user_id"])
    query = (db.select(Product.id, Product.name, func.count(PurchaseItem.id).label("count"),
                       func.sum(PurchaseItem.total_cents).label("total"), latest.label("rating"))
             .select_from(PurchaseItem).join(Transaction).join(Product)
             .where(*conditions).group_by(Product.id, Product.name)
             .having(func.count(PurchaseItem.id) >= f["minimum_count"])
             .order_by(func.sum(PurchaseItem.total_cents).desc(), Product.id))
    page = page_number()
    rows = db.session.execute(query.offset((page - 1) * 50).limit(51)).all()
    return jsonify(filters=filter_json(f), products=[
        {"id": item_id, "name": name, "purchase_count": count,
         "total_spent": amount_json(total), "current_rating": rating}
        for item_id, name, count, total, rating in rows[:50]
    ], next_page=page + 1 if len(rows) > 50 else None)


def cooking_cost(meal):
    snapshot = meal.snapshot
    if not snapshot or not snapshot.get("consumption"):
        return None
    quantities = defaultdict(Decimal)
    units = {}
    for part in snapshot["consumption"]:
        entry_id = part["entry_id"]
        quantities[entry_id] += Decimal(part["quantity"])
        units[entry_id] = part["unit"]
    total = Decimal(0)
    for entry_id, amount in quantities.items():
        entry = db.session.get(InventoryEntry, entry_id)
        if entry is None or entry.household_id != meal.household_id or entry.purchase_id is None:
            return None
        purchase = db.session.get(PurchaseItem, entry.purchase_id)
        if (purchase is None or purchase.transaction.household_id != meal.household_id
                or base_unit(purchase.unit) != units[entry_id]):
            return None
        if db.session.execute(db.select(PurchaseRevision.id).where(
            PurchaseRevision.purchase_id == purchase.id).limit(1)).first():
            return None
        if db.session.execute(db.select(InventoryEvent.id).where(
            InventoryEvent.entry_id == entry.id, InventoryEvent.created_at <= meal.cooked_at,
            InventoryEvent.kind.in_(("addition", "adjustment_in"))).limit(1)).first():
            return None
        bought = Decimal(purchase.quantity_micros * FACTORS[purchase.unit]) / 1000000
        if amount > bought:
            return None
        total += Decimal(purchase.total_cents) * amount / bought
    return int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@analysis.get("/recipes")
@authenticated
def recipe_analysis():
    f = filters()
    rows = db.session.execute(db.select(Meal).where(
        Meal.household_id == g.user.household_id, Meal.cooked_at >= f["utc_start"],
        Meal.cooked_at < f["utc_end"]
    ).order_by(Meal.id).execution_options(yield_per=100)).scalars()
    groups = {}
    for meal in rows:
        if not meal.snapshot:
            continue
        original = meal.snapshot["recipe"]
        recipe_id = original["id"]
        group = groups.setdefault(recipe_id, {"id": recipe_id, "name": original["name"],
                                               "cooked_count": 0, "known_cost_count": 0,
                                               "cost_cents": 0})
        group["cooked_count"] += 1
        cost = cooking_cost(meal)
        if cost is not None:
            group["known_cost_count"] += 1
            group["cost_cents"] += cost
    latest = latest_value(RecipeRating, RecipeRatingEntry, RecipeRating.recipe_id,
                          Recipe.id, f["user_id"])
    ratings = db.session.execute(db.select(Recipe.id, Recipe.name, latest).join(
        RecipeRating, RecipeRating.recipe_id == Recipe.id
    ).where(Recipe.household_id == g.user.household_id,
            RecipeRating.user_id == f["user_id"])).all()
    for recipe_id, name, rating in ratings:
        if rating is not None:
            group = groups.setdefault(recipe_id, {"id": recipe_id, "name": name,
                                                   "cooked_count": 0, "known_cost_count": 0,
                                                   "cost_cents": 0})
            group["current_rating"] = rating
    for group in groups.values():
        group.setdefault("current_rating", None)
        cents = group.pop("cost_cents")
        group["known_cost"] = amount_json(cents) if group["known_cost_count"] else None
    ordered = sorted(groups.values(), key=lambda item: (-item["cooked_count"], item["id"]))
    page = page_number()
    start = (page - 1) * 50
    return jsonify(filters=filter_json(f), recipes=ordered[start:start + 50],
                   next_page=page + 1 if len(ordered) > start + 50 else None)


@analysis.get("/dashboard")
@authenticated
def dashboard():
    hh = g.user.household_id
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(g.user.timezone)).date()
    start = today.replace(day=1)
    first, _ = resolve_local(start, time.min, g.user.timezone)
    last, _ = resolve_local(today + timedelta(days=1), time.min, g.user.timezone)
    expenses = db.session.execute(db.select(Transaction).where(
        Transaction.household_id == hh, Transaction.kind == "expense"
    ).order_by(Transaction.date.desc(), Transaction.id.desc()).limit(5)).scalars()
    open_items = db.session.execute(db.select(func.count(ShoppingItem.id)).join(ShoppingList).where(
        ShoppingList.household_id == hh, ShoppingList.archived.is_(False),
        ShoppingItem.archived.is_(False), ShoppingItem.completed_at.is_(None)
    )).scalar_one()
    in_stock = db.session.execute(db.select(func.count(InventoryEntry.id)).where(
        InventoryEntry.household_id == hh, InventoryEntry.quantity_base > 0)).scalar_one()
    grocery_total = db.session.execute(db.select(func.sum(PurchaseItem.total_cents)).join(
        Transaction).where(Transaction.household_id == hh, Transaction.date >= start,
                           Transaction.date <= today)).scalar_one()
    activity = db.session.execute(db.select(MediaActivity, MediaItem.title).join(MediaItem).where(
        MediaItem.household_id == hh, MediaActivity.started_at >= first.replace(tzinfo=None),
        MediaActivity.started_at < last.replace(tzinfo=None)
    ).order_by(MediaActivity.started_at.desc(), MediaActivity.id.desc()).limit(5)).all()
    media_total = db.session.execute(db.select(func.sum(MediaActivity.duration_minutes)).join(
        MediaItem).where(MediaItem.household_id == hh,
                         MediaActivity.started_at >= first.replace(tzinfo=None),
                         MediaActivity.started_at < last.replace(tzinfo=None))).scalar_one()
    return jsonify(
        month_start=start.isoformat(), through=today.isoformat(), timezone=g.user.timezone,
        open_shopping_items=open_items, inventory_entries=in_stock,
        grocery_spending=amount_json(grocery_total) if grocery_total is not None else None,
        media_minutes=media_total,
        recent_expenses=[{"description": row.description, "amount": amount_json(row.amount_cents),
                          "date": row.date.isoformat()} for row in expenses],
        recent_media=[{"title": title, "kind": row.activity_type, "minutes": row.duration_minutes,
                       "started_at": row.started_at.isoformat() + "Z", "timezone": row.timezone}
                      for row, title in activity],
    )
