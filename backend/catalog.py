from datetime import timedelta
from functools import wraps

from flask import Blueprint, g, jsonify, request
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, update
from sqlalchemy.exc import IntegrityError

from backend.app import db
from backend.identity import (
    IdentityError,
    User,
    authenticated,
    body,
    fail,
    handle_identity_error,
    now,
    writable,
)


catalog = Blueprint("catalog", __name__, url_prefix="/api/v1")
catalog.register_error_handler(IdentityError, handle_identity_error)


class Category(db.Model):
    __tablename__ = "grocery_categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    name_key = db.Column(db.String(300), nullable=False, unique=True)
    active = db.Column(db.Boolean, nullable=False, default=True)
    merged_into_id = db.Column(db.Integer, db.ForeignKey("grocery_categories.id"))


class GroceryItem(db.Model):
    __tablename__ = "grocery_items"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    name_key = db.Column(db.String(300), nullable=False, unique=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("grocery_categories.id"), nullable=False, index=True
    )
    active = db.Column(db.Boolean, nullable=False, default=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    category = db.relationship("Category")


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    item_id = db.Column(
        db.Integer, db.ForeignKey("grocery_items.id"), nullable=False, index=True
    )
    brand = db.Column(db.String(100))
    variant = db.Column(db.String(100))
    package_info = db.Column(db.String(100))
    active = db.Column(db.Boolean, nullable=False, default=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    item = db.relationship("GroceryItem")


class Proposal(db.Model):
    __tablename__ = "catalog_proposals"
    __table_args__ = (
        CheckConstraint("kind IN ('item', 'product')"),
        CheckConstraint("operation IN ('create', 'update')"),
        CheckConstraint("status IN ('pending', 'accepted', 'rejected')"),
        CheckConstraint(
            "(operation = 'create' AND item_target_id IS NULL "
            "AND product_target_id IS NULL AND target_version IS NULL) OR "
            "(operation = 'update' AND target_version IS NOT NULL AND "
            "((kind = 'item' AND item_target_id IS NOT NULL "
            "AND product_target_id IS NULL) OR "
            "(kind = 'product' AND product_target_id IS NOT NULL "
            "AND item_target_id IS NULL)))"
        ),
        CheckConstraint(
            "(resolved_item_id IS NULL OR kind = 'item') AND "
            "(resolved_product_id IS NULL OR kind = 'product')"
        ),
        Index("ix_proposals_owner_status", "proposer_id", "status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    proposer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    operation = db.Column(db.String(10), nullable=False)
    item_target_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    product_target_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    target_version = db.Column(db.Integer)
    payload = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="pending")
    resolved_item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    resolved_product_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    created_timezone = db.Column(db.String(64), nullable=False)
    reviewed_at = db.Column(db.DateTime)
    reviewed_timezone = db.Column(db.String(64))


class Rating(db.Model):
    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint(
            "(item_id IS NOT NULL AND product_id IS NULL) OR "
            "(item_id IS NULL AND product_id IS NOT NULL)"
        ),
        UniqueConstraint("user_id", "item_id"),
        UniqueConstraint("user_id", "product_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))


class RatingEntry(db.Model):
    __tablename__ = "rating_entries"
    __table_args__ = (
        CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
        Index("ix_rating_entries_rating_time", "rating_id", "created_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    rating_id = db.Column(db.Integer, db.ForeignKey("ratings.id"), nullable=False)
    value = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(2000))
    created_at = db.Column(db.DateTime, nullable=False)
    created_timezone = db.Column(db.String(64), nullable=False)
    modified_at = db.Column(db.DateTime, nullable=False)
    modified_timezone = db.Column(db.String(64), nullable=False)


class RatingObservation(db.Model):
    __tablename__ = "rating_observations"
    __table_args__ = (
        CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
        Index("ix_rating_observations_rating_time", "rating_id", "recorded_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    rating_id = db.Column(db.Integer, db.ForeignKey("ratings.id"), nullable=False)
    entry_id = db.Column(db.Integer, db.ForeignKey("rating_entries.id"), nullable=False)
    value = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(2000))
    recorded_at = db.Column(db.DateTime, nullable=False)
    timezone = db.Column(db.String(64), nullable=False)


def admin_required(function):
    @wraps(function)
    @authenticated
    def wrapper(*args, **kwargs):
        if not g.user.is_admin:
            return fail("Application admin permission required.", 403)
        return function(*args, **kwargs)

    return wrapper


def page_number():
    try:
        page = int(request.args.get("page", "1"))
    except ValueError as exc:
        raise IdentityError("Invalid page.") from exc
    if page < 1:
        raise IdentityError("Invalid page.")
    return page


def paginate(statement):
    page = page_number()
    rows = db.session.execute(statement.offset((page - 1) * 50).limit(51)).scalars().all()
    return rows[:50], page + 1 if len(rows) > 50 else None


def clean_text(value, label, maximum, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise IdentityError(f"{label} must be text.")
    value = value.strip()
    if (required and not value) or len(value) > maximum:
        raise IdentityError(f"{label} must contain {'1-' if required else 'at most '}{maximum} characters.")
    return value or None


def require_id(value, label):
    if type(value) is not int or value < 1:
        raise IdentityError(f"Invalid {label}.")
    return value


def active_object(model, object_id, label):
    obj = db.session.get(model, require_id(object_id, label))
    if obj is None or not obj.active:
        raise IdentityError(f"{label.capitalize()} not found or retired.", 404)
    return obj


def category_json(item):
    return {"id": item.id, "name": item.name, "active": item.active,
            "merged_into_id": item.merged_into_id}


def item_json(item):
    return {"id": item.id, "name": item.name, "active": item.active,
            "version": item.version, "category": category_json(item.category)}


def product_json(product):
    return {"id": product.id, "name": product.name, "active": product.active,
            "version": product.version, "item": item_json(product.item),
            "brand": product.brand, "variant": product.variant,
            "package_info": product.package_info}


def target_for(kind, target_id, active=True):
    if kind not in ("item", "product"):
        raise IdentityError("Kind must be item or product.")
    model = GroceryItem if kind == "item" else Product
    target = db.session.get(model, require_id(target_id, "target"))
    if target is None or (active and not target.active):
        raise IdentityError("Catalog entry not found or retired.", 404)
    return target


def clean_payload(kind, data):
    if not isinstance(data, dict):
        raise IdentityError("Proposal data must be an object.")
    if kind == "item":
        name = clean_text(data.get("name"), "Name", 100)
        category = active_object(Category, data.get("category_id"), "category")
        return {"name": name, "category_id": category.id}
    if kind == "product":
        name = clean_text(data.get("name"), "Name", 150)
        item = active_object(GroceryItem, data.get("item_id"), "item")
        return {"name": name, "item_id": item.id,
                "brand": clean_text(data.get("brand"), "Brand", 100, False),
                "variant": clean_text(data.get("variant"), "Variant", 100, False),
                "package_info": clean_text(data.get("package_info"), "Package", 100, False)}
    raise IdentityError("Kind must be item or product.")


@catalog.get("/catalog/categories")
@authenticated
def categories():
    statement = db.select(Category).order_by(Category.name)
    if request.args.get("include_retired") != "1":
        statement = statement.where(Category.active.is_(True))
    rows, next_page = paginate(statement)
    return jsonify(categories=[category_json(row) for row in rows], next_page=next_page)


@catalog.post("/catalog/categories")
@admin_required
def create_category():
    name = clean_text(body().get("name"), "Name", 100)
    category = Category(name=name, name_key=name.casefold())
    db.session.add(category)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return fail("A category with this name already exists.", 409)
    return jsonify(category=category_json(category)), 201


@catalog.patch("/catalog/categories/<int:category_id>")
@admin_required
def edit_category(category_id):
    category = active_object(Category, category_id, "category")
    name = clean_text(body().get("name"), "Name", 100)
    category.name, category.name_key = name, name.casefold()
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return fail("A category with this name already exists.", 409)
    return jsonify(category=category_json(category))


@catalog.post("/catalog/categories/<int:category_id>/retire")
@admin_required
def retire_category(category_id):
    category = active_object(Category, category_id, "category")
    category.active = False
    db.session.commit()
    return jsonify(category=category_json(category))


@catalog.post("/catalog/categories/<int:category_id>/merge")
@admin_required
def merge_category(category_id):
    category = db.session.get(Category, category_id)
    if category is None or category.merged_into_id is not None:
        return fail("Category not found or already merged.", 404)
    destination = active_object(Category, body().get("target_id"), "category")
    if category.id == destination.id:
        return fail("Choose a different destination category.")
    claimed = db.session.execute(
        update(Category)
        .where(Category.id == category.id, Category.merged_into_id.is_(None))
        .values(active=False, merged_into_id=destination.id)
    )
    if claimed.rowcount != 1:
        db.session.rollback()
        return fail("Category has already been merged.", 409)
    db.session.execute(
        update(GroceryItem).where(GroceryItem.category_id == category.id)
        .values(category_id=destination.id, version=GroceryItem.version + 1)
    )
    db.session.commit()
    return jsonify(category=category_json(category))


@catalog.get("/catalog/items")
@authenticated
def items():
    statement = db.select(GroceryItem).where(GroceryItem.active.is_(True))
    category_id = request.args.get("category_id")
    if category_id:
        try:
            category_id = int(category_id)
        except ValueError as exc:
            raise IdentityError("Invalid category.") from exc
        statement = statement.where(GroceryItem.category_id == category_id)
    search = request.args.get("q", "").strip()
    if len(search) > 100:
        return fail("Search text is too long.")
    if search:
        statement = statement.where(GroceryItem.name.ilike(f"%{search}%"))
    rows, next_page = paginate(statement.order_by(GroceryItem.name, GroceryItem.id))
    return jsonify(items=[item_json(row) for row in rows], next_page=next_page)


@catalog.get("/catalog/items/<int:item_id>")
@authenticated
def item_detail(item_id):
    return jsonify(item=item_json(target_for("item", item_id, active=False)))


@catalog.get("/catalog/products")
@authenticated
def products():
    statement = db.select(Product).where(Product.active.is_(True))
    item_id = request.args.get("item_id")
    if item_id:
        try:
            item_id = int(item_id)
        except ValueError as exc:
            raise IdentityError("Invalid item.") from exc
        statement = statement.where(Product.item_id == item_id)
    rows, next_page = paginate(statement.order_by(Product.name, Product.id))
    return jsonify(products=[product_json(row) for row in rows], next_page=next_page)


@catalog.get("/catalog/products/<int:product_id>")
@authenticated
def product_detail(product_id):
    return jsonify(product=product_json(target_for("product", product_id, active=False)))


def proposal_json(proposal):
    return {
        "id": proposal.id, "proposer_id": proposal.proposer_id,
        "kind": proposal.kind, "operation": proposal.operation,
        "target_id": proposal.item_target_id or proposal.product_target_id,
        "data": proposal.payload, "status": proposal.status,
        "resolved_id": proposal.resolved_item_id or proposal.resolved_product_id,
        "reviewed_by_id": proposal.reviewed_by_id,
        "created_at": proposal.created_at.isoformat() + "Z",
        "created_timezone": proposal.created_timezone,
        "reviewed_at": proposal.reviewed_at.isoformat() + "Z" if proposal.reviewed_at else None,
        "reviewed_timezone": proposal.reviewed_timezone,
    }


@catalog.post("/catalog/proposals")
@authenticated
def propose():
    data = body()
    kind, operation = data.get("kind"), data.get("operation")
    if operation not in ("create", "update"):
        return fail("Operation must be create or update.")
    payload = clean_payload(kind, data.get("data"))
    proposal = Proposal(
        proposer_id=g.user.id, kind=kind, operation=operation,
        payload=payload, status="pending", created_timezone=g.user.timezone,
    )
    if operation == "update":
        target = target_for(kind, data.get("target_id"))
        proposal.target_version = target.version
        if kind == "item":
            proposal.item_target_id = target.id
        else:
            proposal.product_target_id = target.id
    db.session.add(proposal)
    db.session.commit()
    return jsonify(proposal=proposal_json(proposal)), 201


@catalog.get("/catalog/proposals")
@authenticated
def proposals():
    statement = db.select(Proposal)
    if request.args.get("scope") == "all":
        if not g.user.is_admin:
            return fail("Application admin permission required.", 403)
    else:
        statement = statement.where(Proposal.proposer_id == g.user.id)
    status = request.args.get("status")
    if status:
        if status not in ("pending", "accepted", "rejected"):
            return fail("Invalid status.")
        statement = statement.where(Proposal.status == status)
    rows, next_page = paginate(statement.order_by(Proposal.id.desc()))
    return jsonify(proposals=[proposal_json(row) for row in rows], next_page=next_page)


def apply_proposal(proposal, reviewer, decision, resolved_id):
    if proposal.status != "pending":
        raise IdentityError("Proposal is no longer pending.", 409)
    if decision not in ("accept", "reject", "resolve"):
        raise IdentityError("Decision must be accept, reject, or resolve.")
    target = None
    if decision == "resolve":
        target = target_for(proposal.kind, resolved_id)
    elif decision == "accept":
        data = clean_payload(proposal.kind, proposal.payload)
        if proposal.operation == "update":
            target_id = proposal.item_target_id or proposal.product_target_id
            target = target_for(proposal.kind, target_id)
            if target.version != proposal.target_version:
                raise IdentityError("Catalog entry has changed; resolve or reject this proposal.", 409)
    claimed = db.session.execute(
        update(Proposal).where(Proposal.id == proposal.id, Proposal.status == "pending")
        .values(status="rejected" if decision == "reject" else "accepted",
                reviewed_by_id=reviewer.id, reviewed_at=now(),
                reviewed_timezone=reviewer.timezone)
    )
    if claimed.rowcount != 1:
        raise IdentityError("Proposal is no longer pending.", 409)
    if decision == "accept":
        if proposal.kind == "item":
            data["name_key"] = data["name"].casefold()
        if proposal.operation == "create":
            target = GroceryItem(**data) if proposal.kind == "item" else Product(**data)
            db.session.add(target)
        else:
            model = GroceryItem if proposal.kind == "item" else Product
            changed = db.session.execute(
                update(model).where(
                    model.id == target.id, model.version == proposal.target_version,
                    model.active.is_(True),
                ).values(**data, version=model.version + 1)
            )
            if changed.rowcount != 1:
                raise IdentityError("Catalog entry has changed; resolve or reject this proposal.", 409)
    if target is not None:
        db.session.flush()
        if proposal.kind == "item":
            proposal.resolved_item_id = target.id
        else:
            proposal.resolved_product_id = target.id
    from backend.receipts import resolve_proposal
    db.session.flush()
    db.session.refresh(proposal)
    resolve_proposal(proposal)
    db.session.commit()


@catalog.post("/catalog/proposals/<int:proposal_id>/review")
@admin_required
def review_proposal(proposal_id):
    proposal = db.session.execute(
        db.select(Proposal).where(Proposal.id == proposal_id).with_for_update()
    ).scalar_one_or_none()
    if proposal is None:
        return fail("Proposal not found.", 404)
    data = body()
    try:
        apply_proposal(proposal, g.user, data.get("decision"), data.get("resolved_id"))
    except IdentityError:
        db.session.rollback()
        raise
    except IntegrityError:
        db.session.rollback()
        return fail("This catalog entry conflicts with an existing entry; resolve it manually.", 409)
    return jsonify(proposal=proposal_json(proposal))


def entry_json(entry):
    return {"value": entry.value, "comment": entry.comment,
            "created_at": entry.created_at.isoformat() + "Z",
            "created_timezone": entry.created_timezone,
            "modified_at": entry.modified_at.isoformat() + "Z",
            "modified_timezone": entry.modified_timezone}


def find_rating(user_id, kind, target_id, lock=False):
    condition = Rating.item_id == target_id if kind == "item" else Rating.product_id == target_id
    statement = db.select(Rating).where(Rating.user_id == user_id, condition)
    if lock:
        statement = statement.with_for_update()
    return db.session.execute(statement).scalar_one_or_none()


def save_rating(user, kind, target_id, value, comment):
    rating = find_rating(user.id, kind, target_id, lock=True)
    if rating is None:
        rating = Rating(user_id=user.id)
        if kind == "item":
            rating.item_id = target_id
        else:
            rating.product_id = target_id
        db.session.add(rating)
        db.session.flush()
    else:
        db.session.execute(update(Rating).where(Rating.id == rating.id).values(id=Rating.id))
    timestamp = now()
    latest = db.session.execute(
        db.select(RatingEntry).where(RatingEntry.rating_id == rating.id)
        .order_by(RatingEntry.created_at.desc(), RatingEntry.id.desc()).limit(1)
    ).scalar_one_or_none()
    if latest and latest.value == value and latest.comment == comment:
        return latest
    if latest and timestamp - latest.modified_at < timedelta(hours=1):
        latest.value, latest.comment, latest.modified_at = value, comment, timestamp
        latest.modified_timezone = user.timezone
    else:
        latest = RatingEntry(
            rating_id=rating.id, value=value, comment=comment,
            created_at=timestamp, created_timezone=user.timezone,
            modified_at=timestamp, modified_timezone=user.timezone,
        )
        db.session.add(latest)
        db.session.flush()
    db.session.add(RatingObservation(
        rating_id=rating.id, entry_id=latest.id, value=value,
        comment=comment, recorded_at=timestamp, timezone=user.timezone,
    ))
    db.session.commit()
    return latest


@catalog.post("/ratings")
@writable
def rate():
    data = body()
    kind = data.get("kind")
    target = target_for(kind, data.get("target_id"))
    value = data.get("value")
    if type(value) is not int or not 0 <= value <= 10:
        return fail("Rating must be a whole number from 0 to 10.")
    comment = clean_text(data.get("comment"), "Comment", 2000, False)
    try:
        entry = save_rating(g.user, kind, target.id, value, comment)
    except IntegrityError:
        db.session.rollback()
        return fail("Rating changed concurrently; reload and try again.", 409)
    return jsonify(rating=entry_json(entry))


@catalog.get("/ratings")
@authenticated
def rating_history():
    kind = request.args.get("kind")
    try:
        target_id = int(request.args.get("target_id", ""))
        user_id = int(request.args.get("user_id", str(g.user.id)))
    except ValueError as exc:
        raise IdentityError("Invalid target or user.") from exc
    target_for(kind, target_id, active=False)
    owner = db.session.get(User, user_id)
    if owner is None or owner.household_id != g.user.household_id:
        return fail("User not found.", 404)
    rating = find_rating(owner.id, kind, target_id)
    if rating is None:
        return jsonify(user={"id": owner.id, "username": owner.username}, history=[], next_page=None)
    rows, next_page = paginate(
        db.select(RatingEntry).where(RatingEntry.rating_id == rating.id)
        .order_by(RatingEntry.created_at.desc(), RatingEntry.id.desc())
    )
    return jsonify(user={"id": owner.id, "username": owner.username},
                   history=[entry_json(row) for row in rows], next_page=next_page)
