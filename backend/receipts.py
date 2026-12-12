from uuid import uuid4

from flask import Blueprint, g, jsonify, request
from sqlalchemy import Index

from backend.app import db
from backend.catalog import Category, Product, Proposal, active_object, clean_text, paginate
from backend.identity import (
    IdentityError, User, authenticated, body, handle_identity_error, writable,
)
from backend.inventory import FACTORS, MAX_QUANTITY, InventoryEntry, location_value, record, request_key
from backend.money import (
    Transaction, amount_json, lock_household_for_writes, parse_amount, scoped,
    transaction_values, validate_event_time,
)
from backend.receipt_ocr import extract_text, parse_receipt
from backend.shopping import PurchaseItem, parse_quantity, purchase_json, quantity_json, scoped_purchase


receipts = Blueprint("receipts", __name__, url_prefix="/api/v1/receipts")
receipts.register_error_handler(IdentityError, handle_identity_error)


@receipts.before_request
def lock_for_confirmation():
    if request.endpoint != "receipts.extract":
        lock_household_for_writes()


class ReceiptOperation(db.Model):
    __tablename__ = "receipt_operations"
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    request_key = db.Column(db.String(36), nullable=False, unique=True)
    payload = db.Column(db.JSON, nullable=False)
    transaction_id = db.Column(db.Integer, db.ForeignKey("money_transactions.id"), nullable=False)


class ReceiptProposal(db.Model):
    __tablename__ = "receipt_proposals"
    __table_args__ = (Index("ix_receipt_proposals_proposal", "proposal_id"),)
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchase_items.id"), nullable=False,
                            unique=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey("catalog_proposals.id"), nullable=False)


def selected_proposal(proposal_id):
    if type(proposal_id) is not int:
        raise IdentityError("Choose a valid product proposal.")
    proposal = db.session.execute(
        db.select(Proposal).join(User, User.id == Proposal.proposer_id).where(
            Proposal.id == proposal_id, User.household_id == g.user.household_id,
            Proposal.kind == "product", Proposal.operation == "create",
        ).with_for_update()
    ).scalar_one_or_none()
    if proposal is None:
        raise IdentityError("Product proposal not found.", 404)
    return proposal


def link_product(purchase, proposal):
    if proposal.status == "accepted" and proposal.resolved_product_id and purchase.product_id is None:
        product = db.session.get(Product, proposal.resolved_product_id)
        purchase.product_id = product.id
        purchase.item_id = product.item_id
        if purchase.category_id is None:
            purchase.category_id = product.item.category_id
        purchase.version += 1


def resolve_proposal(proposal):
    if proposal.kind != "product" or proposal.status != "accepted":
        return
    purchases = db.session.execute(
        db.select(PurchaseItem).join(ReceiptProposal).where(
            ReceiptProposal.proposal_id == proposal.id
        )
    ).scalars()
    for purchase in purchases:
        link_product(purchase, proposal)


@receipts.post("/extract")
@writable
def extract():
    if request.mimetype not in ("image/jpeg", "image/png", "image/webp", "application/octet-stream"):
        raise IdentityError("Upload a JPEG, PNG, or WebP receipt image.")
    data = request.get_data(cache=False)
    if not data:
        raise IdentityError("Choose a receipt image.")
    text = extract_text(data)
    return jsonify(text=text, proposal=parse_receipt(text))


@receipts.post("/confirm")
@writable
def confirm():
    data = body()
    key = request_key(data)
    prior = db.session.execute(
        db.select(ReceiptOperation).where(ReceiptOperation.request_key == key)
    ).scalar_one_or_none()
    if prior:
        if prior.household_id != g.user.household_id or prior.payload != data:
            raise IdentityError("Operation ID already used for a different request.", 409)
        return jsonify(transaction_id=prior.transaction_id)
    values = transaction_values({
        "kind": "expense", "account_id": data.get("account_id"),
        "category_id": data.get("category_id"), "amount": data.get("total"),
        "date": data.get("date"), "time": None, "description": data.get("store"),
        "source": "Receipt",
    })
    validate_event_time(values["date"], values["time"], values["timezone"])
    lines = data.get("lines")
    if not isinstance(lines, list) or len(lines) > 200:
        raise IdentityError("Receipt lines must be a list of at most 200 items.")
    prepared = []
    total = 0
    for line in lines:
        if not isinstance(line, dict):
            raise IdentityError("Invalid receipt line.")
        product = (active_object(Product, line["product_id"], "product")
                   if line.get("product_id") is not None else None)
        proposal = (selected_proposal(line["proposal_id"])
                    if line.get("proposal_id") is not None else None)
        if product and proposal:
            raise IdentityError("Choose a product or a proposal, not both.")
        if proposal and proposal.status == "accepted" and proposal.resolved_product_id:
            product = active_object(Product, proposal.resolved_product_id, "product")
        category_id = line.get("category_id")
        if category_id is not None:
            active_object(Category, category_id, "category")
        unit = line.get("unit")
        quantity = parse_quantity(line.get("quantity"), unit)
        line_total = parse_amount(line.get("total"))
        unit_price = line.get("unit_price")
        stock = line.get("inventory", False)
        if type(stock) is not bool:
            raise IdentityError("Inventory selection must be true or false.")
        if stock and not product:
            raise IdentityError("Identify the product before adding it to inventory.")
        if stock and quantity * FACTORS[unit] > MAX_QUANTITY:
            raise IdentityError("Inventory quantity is too large.")
        location = location_value(line.get("location")) if stock else None
        prepared.append(({
            "description": clean_text(line.get("description"), "Description", 255),
            "product_id": product.id if product else None,
            "item_id": product.item_id if product else None,
            "category_id": category_id if category_id is not None else (
                product.item.category_id if product else None),
            "unit": unit, "quantity_micros": quantity, "total_cents": line_total,
            "unit_price_cents": parse_amount(unit_price) if unit_price not in ("", None) else None,
        }, proposal, stock, location))
        total += line_total
    if total > values["amount_cents"]:
        raise IdentityError("Itemized prices cannot exceed the receipt total.")
    transaction = Transaction(household_id=g.user.household_id, created_by_id=g.user.id, **values)
    db.session.add(transaction)
    db.session.flush()
    for purchase_values, proposal, stock, location in prepared:
        purchase = PurchaseItem(transaction_id=transaction.id, **purchase_values)
        db.session.add(purchase)
        db.session.flush()
        if proposal:
            db.session.add(ReceiptProposal(purchase_id=purchase.id, proposal_id=proposal.id))
        if stock:
            entry = InventoryEntry(
                household_id=g.user.household_id, product_id=purchase.product_id,
                purchase_id=purchase.id, quantity_base=purchase.quantity_micros * FACTORS[purchase.unit],
                unit=purchase.unit, acquisition_date=transaction.date, location=location,
            )
            db.session.add(entry)
            record(entry, str(uuid4()), {"action": "receipt", "purchase_id": purchase.id},
                   "purchase", entry.quantity_base, quantity_json(purchase.quantity_micros),
                   purchase.unit, None)
    db.session.add(ReceiptOperation(household_id=g.user.household_id, request_key=key,
                                    payload=data, transaction_id=transaction.id))
    db.session.commit()
    return jsonify(transaction_id=transaction.id, itemized=amount_json(total),
                   unitemized=amount_json(values["amount_cents"] - total)), 201


@receipts.get("")
@authenticated
def history():
    rows, page = paginate(db.select(ReceiptOperation).where(
        ReceiptOperation.household_id == g.user.household_id
    ).order_by(ReceiptOperation.id.desc()))
    result = []
    for row in rows:
        transaction = scoped(Transaction, row.transaction_id, "transaction")
        purchases = db.session.execute(
            db.select(PurchaseItem).where(PurchaseItem.transaction_id == transaction.id)
            .order_by(PurchaseItem.id)
        ).scalars()
        lines = []
        for purchase in purchases:
            line = purchase_json(purchase)
            link = db.session.execute(db.select(ReceiptProposal).where(
                ReceiptProposal.purchase_id == purchase.id
            )).scalar_one_or_none()
            proposal = db.session.get(Proposal, link.proposal_id) if link else None
            line["proposal_id"] = proposal.id if proposal else None
            line["proposal_status"] = proposal.status if proposal else None
            lines.append(line)
        result.append({"transaction_id": transaction.id, "store": transaction.description,
                       "date": transaction.date.isoformat(), "total": amount_json(transaction.amount_cents),
                       "lines": lines})
    return jsonify(receipts=result, next_page=page)


@receipts.post("/purchases/<int:purchase_id>/proposal")
@writable
def attach_proposal(purchase_id):
    purchase = scoped_purchase(purchase_id)
    if purchase.product_id is not None:
        raise IdentityError("This purchase already has a product.")
    operation = db.session.execute(db.select(ReceiptOperation).where(
        ReceiptOperation.transaction_id == purchase.transaction_id,
        ReceiptOperation.household_id == g.user.household_id,
    )).scalar_one_or_none()
    if operation is None:
        raise IdentityError("Receipt purchase not found.", 404)
    proposal = selected_proposal(body().get("proposal_id"))
    link = db.session.execute(db.select(ReceiptProposal).where(
        ReceiptProposal.purchase_id == purchase.id
    )).scalar_one_or_none()
    if link is None:
        db.session.add(ReceiptProposal(purchase_id=purchase.id, proposal_id=proposal.id))
    else:
        link.proposal_id = proposal.id
    link_product(purchase, proposal)
    db.session.commit()
    return jsonify(purchase=purchase_json(purchase))
