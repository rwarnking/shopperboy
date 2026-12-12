from decimal import Decimal
from uuid import UUID

from flask import Blueprint, g, jsonify
from sqlalchemy import CheckConstraint, Index, UniqueConstraint

from backend.app import db
from backend.catalog import GroceryItem, Product, active_object, clean_text, paginate
from backend.identity import IdentityError, authenticated, body, handle_identity_error, now, writable
from backend.money import lock_household_for_writes, parse_date, scoped
from backend.shopping import parse_quantity, scoped_item, scoped_purchase


inventory = Blueprint("inventory", __name__, url_prefix="/api/v1/inventory")
inventory.register_error_handler(IdentityError, handle_identity_error)
inventory.before_request(lock_household_for_writes)

FACTORS = {"count": 1, "package": 1, "g": 1, "kg": 1000, "ml": 1, "l": 1000}
DIMENSIONS = {"count": "count", "package": "package", "g": "weight", "kg": "weight",
              "ml": "volume", "l": "volume"}
LOCATIONS = ("pantry", "refrigerator", "freezer", "bathroom", "other")
MAX_QUANTITY = 999999999999999999


class InventoryEntry(db.Model):
    __tablename__ = "inventory_entries"
    __table_args__ = (
        CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                        "(item_id IS NULL AND product_id IS NOT NULL)"),
        CheckConstraint(f"quantity_base >= 0 AND quantity_base <= {MAX_QUANTITY}"),
        CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        CheckConstraint("unit NOT IN ('count', 'package') OR quantity_base % 1000000 = 0"),
        CheckConstraint("location IS NULL OR location IN "
                        "('pantry', 'refrigerator', 'freezer', 'bathroom', 'other')"),
        UniqueConstraint("purchase_id", name="uq_inventory_purchase"),
        UniqueConstraint("shopping_item_id", name="uq_inventory_shopping_item"),
        Index("ix_inventory_household", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchase_items.id"))
    shopping_item_id = db.Column(db.Integer, db.ForeignKey("shopping_items.id"))
    quantity_base = db.Column(db.BigInteger, nullable=False)
    unit = db.Column(db.String(10), nullable=False)
    acquisition_date = db.Column(db.Date, nullable=False)
    location = db.Column(db.String(20))
    version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    item = db.relationship("GroceryItem")
    product = db.relationship("Product")


class InventoryEvent(db.Model):
    __tablename__ = "inventory_events"
    __table_args__ = (
        UniqueConstraint("request_key", name="uq_inventory_event_request"),
        Index("ix_inventory_events_entry", "entry_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    entry_id = db.Column(db.Integer, db.ForeignKey("inventory_entries.id"), nullable=False)
    request_key = db.Column(db.String(36), nullable=False)
    payload = db.Column(db.JSON, nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    delta_base = db.Column(db.BigInteger, nullable=False)
    quantity = db.Column(db.String(30), nullable=False)
    unit = db.Column(db.String(10), nullable=False)
    note = db.Column(db.String(500))
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)
    entry = db.relationship("InventoryEntry")


def request_key(data):
    value = data.get("request_key")
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise IdentityError("A valid operation ID is required.") from exc
    if str(parsed) != value:
        raise IdentityError("A valid operation ID is required.")
    return value


def replay(key, payload):
    event = db.session.execute(
        db.select(InventoryEvent).where(InventoryEvent.request_key == key)
    ).scalar_one_or_none()
    if event:
        if event.entry.household_id != g.user.household_id or event.payload != payload:
            raise IdentityError("Operation ID already used for a different request.", 409)
        return event.entry
    return None


def entry_json(row):
    quantity = Decimal(row.quantity_base) / Decimal(1000000 * FACTORS[row.unit])
    return {
        "id": row.id, "item_id": row.item_id, "product_id": row.product_id,
        "name": row.product.name if row.product else row.item.name,
        "purchase_id": row.purchase_id, "shopping_item_id": row.shopping_item_id,
        "quantity": format(quantity, "f"),
        "unit": row.unit, "location": row.location,
        "acquisition_date": row.acquisition_date.isoformat(),
        "status": "in_stock" if row.quantity_base else "depleted", "version": row.version,
        "created_at": row.created_at.isoformat() + "Z",
    }


def location_value(value):
    if value in ("", None):
        return None
    if value not in LOCATIONS:
        raise IdentityError("Choose a supported location.")
    return value


def record(row, key, payload, kind, delta, quantity, unit, note):
    db.session.add(InventoryEvent(
        entry=row, request_key=key, payload=payload, kind=kind, delta_base=delta,
        quantity=quantity, unit=unit, note=note, actor_id=g.user.id, timezone=g.user.timezone,
    ))


@inventory.get("/entries")
@authenticated
def list_entries():
    rows, page = paginate(db.select(InventoryEntry).where(
        InventoryEntry.household_id == g.user.household_id
    ).order_by(InventoryEntry.id.desc()))
    return jsonify(entries=[entry_json(row) for row in rows], next_page=page)


@inventory.post("/entries")
@writable
def create_entry():
    data = body()
    key = request_key(data)
    payload = {"action": "create", "data": data}
    existing = replay(key, payload)
    if existing:
        return jsonify(entry=entry_json(existing))
    item_id, product_id = data.get("item_id"), data.get("product_id")
    if (item_id is None) == (product_id is None):
        raise IdentityError("Choose exactly one grocery item or product.")
    if item_id is not None:
        active_object(GroceryItem, item_id, "item")
    else:
        active_object(Product, product_id, "product")
    unit = data.get("unit")
    quantity = parse_quantity(data.get("quantity"), unit)
    shopping_id = data.get("shopping_item_id")
    if shopping_id is not None:
        planned = scoped_item(shopping_id)
        product = db.session.get(Product, product_id) if product_id is not None else None
        matching = ((planned.item_id is not None and
                     planned.item_id == (product.item_id if product else item_id)) or
                    (planned.product_id is not None and planned.product_id == product_id))
        if (not matching or DIMENSIONS[planned.unit] != DIMENSIONS[unit] or
                planned.quantity_micros * FACTORS[planned.unit] != quantity * FACTORS[unit]):
            raise IdentityError("Linked inventory must fulfill the whole matching list item.")
        if db.session.execute(db.select(InventoryEntry.id).where(
            InventoryEntry.shopping_item_id == planned.id
        )).first():
            raise IdentityError("This shopping item already has linked inventory.", 409)
    row = InventoryEntry(
        household_id=g.user.household_id, item_id=item_id, product_id=product_id,
        shopping_item_id=shopping_id, quantity_base=quantity * FACTORS[unit], unit=unit,
        acquisition_date=parse_date(data.get("acquisition_date")),
        location=location_value(data.get("location")),
    )
    db.session.add(row)
    record(row, key, payload, "addition", row.quantity_base, data["quantity"], unit,
           clean_text(data.get("note"), "Note", 500, False))
    db.session.commit()
    return jsonify(entry=entry_json(row)), 201


@inventory.post("/purchases/<int:purchase_id>")
@writable
def add_purchase(purchase_id):
    data = body()
    key = request_key(data)
    payload = {"action": "purchase", "purchase_id": purchase_id, "data": data}
    existing = replay(key, payload)
    if existing:
        return jsonify(entry=entry_json(existing))
    purchase = scoped_purchase(purchase_id)
    if purchase.product_id is None:
        raise IdentityError("Identify the purchase product before adding it to inventory.")
    if db.session.execute(db.select(InventoryEntry.id).where(
        InventoryEntry.purchase_id == purchase.id
    )).first():
        raise IdentityError("This purchase has already been added to inventory.", 409)
    row = InventoryEntry(
        household_id=g.user.household_id, product_id=purchase.product_id,
        purchase_id=purchase.id, quantity_base=purchase.quantity_micros * FACTORS[purchase.unit],
        unit=purchase.unit, acquisition_date=purchase.transaction.date,
        location=location_value(data.get("location")),
    )
    db.session.add(row)
    record(row, key, payload, "purchase", row.quantity_base,
           str(Decimal(purchase.quantity_micros) / 1000000), purchase.unit, None)
    db.session.commit()
    return jsonify(entry=entry_json(row)), 201


@inventory.post("/entries/<int:entry_id>/events")
@writable
def add_event(entry_id):
    data = body()
    key = request_key(data)
    payload = {"action": "event", "entry_id": entry_id, "data": data}
    existing = replay(key, payload)
    if existing:
        return jsonify(entry=entry_json(existing))
    row = scoped(InventoryEntry, entry_id, "inventory entry")
    if type(data.get("version")) is not int or data["version"] != row.version:
        raise IdentityError("Record changed; reload and try again.", 409)
    kind, unit = data.get("kind"), data.get("unit")
    if kind not in ("addition", "consumption", "removal", "adjustment_in", "adjustment_out"):
        raise IdentityError("Choose a supported inventory operation.")
    quantity = parse_quantity(data.get("quantity"), unit)
    if DIMENSIONS[unit] != DIMENSIONS[row.unit]:
        raise IdentityError("The units are incompatible; correct the quantity or unit.")
    delta = quantity * FACTORS[unit]
    if kind in ("consumption", "removal", "adjustment_out"):
        delta = -delta
    new_quantity = row.quantity_base + delta
    if not 0 <= new_quantity <= MAX_QUANTITY:
        raise IdentityError("The operation would produce insufficient or excessive stock.")
    row.quantity_base = new_quantity
    row.version += 1
    record(row, key, payload, kind, delta, data["quantity"], unit,
           clean_text(data.get("note"), "Note", 500, False))
    db.session.commit()
    return jsonify(entry=entry_json(row))


@inventory.get("/entries/<int:entry_id>/events")
@authenticated
def list_events(entry_id):
    row = scoped(InventoryEntry, entry_id, "inventory entry")
    events, page = paginate(db.select(InventoryEvent).where(
        InventoryEvent.entry_id == row.id
    ).order_by(InventoryEvent.id.desc()))
    return jsonify(events=[{
        "id": event.id, "kind": event.kind, "quantity": event.quantity, "unit": event.unit,
        "note": event.note, "actor_id": event.actor_id,
        "created_at": event.created_at.isoformat() + "Z", "timezone": event.timezone,
    } for event in events], next_page=page)
