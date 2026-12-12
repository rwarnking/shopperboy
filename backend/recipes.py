from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, g, jsonify, request
from sqlalchemy import CheckConstraint, Index, UniqueConstraint

from backend.app import db
from backend.catalog import GroceryItem, Product, active_object, clean_text, paginate, require_id
from backend.identity import IdentityError, User, authenticated, body, handle_identity_error, now, writable
from backend.inventory import DIMENSIONS, FACTORS, InventoryEntry, InventoryEvent, entry_json, request_key
from backend.money import lock_household_for_writes, parse_date, scoped
from backend.shopping import ShoppingItem, ShoppingList, parse_quantity


recipes = Blueprint("recipes", __name__, url_prefix="/api/v1/recipes")
recipes.register_error_handler(IdentityError, handle_identity_error)
recipes.before_request(lock_household_for_writes)


class Recipe(db.Model):
    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint("servings > 0"),
        CheckConstraint("preparation_minutes >= 0"),
        Index("ix_recipes_household", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.String(2000))
    instructions = db.Column(db.Text, nullable=False)
    servings = db.Column(db.Integer, nullable=False)
    preparation_minutes = db.Column(db.Integer, nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now)
    ingredients = db.relationship("RecipeIngredient", cascade="all, delete-orphan",
                                  order_by="RecipeIngredient.id")


class RecipeIngredient(db.Model):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                        "(item_id IS NULL AND product_id IS NOT NULL)"),
        CheckConstraint("quantity_micros > 0"),
        CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
        Index("ix_recipe_ingredients_recipe", "recipe_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("grocery_items.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))
    quantity_micros = db.Column(db.BigInteger, nullable=False)
    unit = db.Column(db.String(10), nullable=False)
    item = db.relationship("GroceryItem")
    product = db.relationship("Product")


class Meal(db.Model):
    __tablename__ = "recipe_meals"
    __table_args__ = (
        CheckConstraint("people > 0"),
        CheckConstraint("active_date IS NULL OR active_date = date"),
        UniqueConstraint("household_id", "active_date", name="uq_meal_household_date"),
        Index("ix_meal_household", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    active_date = db.Column(db.Date)
    people = db.Column(db.Integer, nullable=False)
    cooked_at = db.Column(db.DateTime)
    snapshot = db.Column(db.JSON)
    version = db.Column(db.Integer, nullable=False, default=1)
    recipe = db.relationship("Recipe")


class RecipeOperation(db.Model):
    __tablename__ = "recipe_operations"
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    request_key = db.Column(db.String(36), nullable=False, unique=True)
    payload = db.Column(db.JSON, nullable=False)
    result = db.Column(db.JSON, nullable=False)


class MealRevision(db.Model):
    __tablename__ = "recipe_meal_revisions"
    id = db.Column(db.Integer, primary_key=True)
    meal_id = db.Column(db.Integer, db.ForeignKey("recipe_meals.id"), nullable=False, index=True)
    previous = db.Column(db.JSON, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    timezone = db.Column(db.String(64), nullable=False)


class RecipeRating(db.Model):
    __tablename__ = "recipe_ratings"
    __table_args__ = (UniqueConstraint("user_id", "recipe_id"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id"), nullable=False)


class RecipeRatingEntry(db.Model):
    __tablename__ = "recipe_rating_entries"
    __table_args__ = (CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),)
    id = db.Column(db.Integer, primary_key=True)
    rating_id = db.Column(db.Integer, db.ForeignKey("recipe_ratings.id"), nullable=False)
    value = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(2000))
    created_at = db.Column(db.DateTime, nullable=False)
    modified_at = db.Column(db.DateTime, nullable=False)
    created_timezone = db.Column(db.String(64), nullable=False)
    modified_timezone = db.Column(db.String(64), nullable=False)


def meal_conflicts(source_id, target_id):
    source = {meal.active_date: meal for meal in db.session.execute(
        db.select(Meal).where(Meal.household_id == source_id, Meal.active_date.is_not(None))
    ).scalars()}
    target = db.session.execute(db.select(Meal).where(
        Meal.household_id == target_id, Meal.active_date.in_(source.keys())
    ).order_by(Meal.active_date)).scalars()
    return [{
        "date": meal.active_date.isoformat(), "source_recipe": source[meal.active_date].recipe.name,
        "target_recipe": meal.recipe.name, "source_cooked": source[meal.active_date].cooked_at is not None,
        "target_cooked": meal.cooked_at is not None,
        "source_meal_id": source[meal.active_date].id,
        "source_version": source[meal.active_date].version,
        "source_people": source[meal.active_date].people,
        "target_meal_id": meal.id, "target_version": meal.version, "target_people": meal.people,
    } for meal in target]


def positive_integer(value, label, maximum=1000000):
    if type(value) is not int or not 1 <= value <= maximum:
        raise IdentityError(f"{label} must be a positive whole number at most {maximum}.")
    return value


def ingredient_json(item):
    return {"id": item.id, "item_id": item.item_id, "product_id": item.product_id,
            "name": item.product.name if item.product else item.item.name,
            "quantity": format(Decimal(item.quantity_micros) / 1000000, "f"),
            "unit": item.unit}


def recipe_json(row):
    return {"id": row.id, "name": row.name, "description": row.description,
            "instructions": row.instructions, "servings": row.servings,
            "preparation_minutes": row.preparation_minutes, "version": row.version,
            "created_at": row.created_at.isoformat() + "Z",
            "updated_at": row.updated_at.isoformat() + "Z",
            "ingredients": [ingredient_json(item) for item in row.ingredients]}


def meal_json(row):
    return {"id": row.id, "recipe_id": row.recipe_id, "recipe": row.recipe.name,
            "date": row.date.isoformat(), "people": row.people, "version": row.version,
            "cooked_at": row.cooked_at.isoformat() + "Z" if row.cooked_at else None,
            "archived": row.active_date is None, "snapshot": row.snapshot}


def check_version(row, data):
    if type(data.get("version")) is not int or data["version"] != row.version:
        raise IdentityError("Record changed; reload and try again.", 409)


def recipe_values(data):
    ingredients = data.get("ingredients")
    if not isinstance(ingredients, list) or not 1 <= len(ingredients) <= 100:
        raise IdentityError("Add between 1 and 100 ingredients.")
    parsed = []
    for item in ingredients:
        if not isinstance(item, dict):
            raise IdentityError("Invalid ingredient.")
        item_id, product_id = item.get("item_id"), item.get("product_id")
        if (item_id is None) == (product_id is None):
            raise IdentityError("Choose exactly one grocery item or product for each ingredient.")
        active_object(GroceryItem if item_id is not None else Product,
                      item_id if item_id is not None else product_id, "ingredient")
        unit = item.get("unit")
        parsed.append(RecipeIngredient(item_id=item_id, product_id=product_id, unit=unit,
                                       quantity_micros=parse_quantity(item.get("quantity"), unit)))
    preparation = data.get("preparation_minutes")
    if type(preparation) is not int or not 0 <= preparation <= 1000000:
        raise IdentityError("Preparation time must be a nonnegative whole number of minutes.")
    return {"name": clean_text(data.get("name"), "Name", 150),
            "description": clean_text(data.get("description"), "Description", 2000, False),
            "instructions": clean_text(data.get("instructions"), "Instructions", 20000),
            "servings": positive_integer(data.get("servings"), "Servings"),
            "preparation_minutes": preparation, "ingredients": parsed}


def operation_replay(data, action):
    key = request_key(data)
    payload = {"action": action, "data": data}
    row = db.session.execute(db.select(RecipeOperation).where(
        RecipeOperation.request_key == key)).scalar_one_or_none()
    if row and (row.household_id != g.user.household_id or row.payload != payload):
        raise IdentityError("Operation ID already used for a different request.", 409)
    return key, payload, row.result if row else None


def scaled(ingredient, people, servings):
    numerator = ingredient.quantity_micros * FACTORS[ingredient.unit] * people
    amount, remainder = divmod(numerator, servings)
    if remainder or amount == 0:
        raise IdentityError("Scaled quantity is too precise; adjust the servings or ingredient.")
    if ingredient.unit in ("count", "package") and amount % 1000000:
        raise IdentityError("Scaled count and package quantities must be whole; adjust servings.")
    return amount


def matches(ingredient, stock):
    if DIMENSIONS[ingredient.unit] != DIMENSIONS[stock.unit]:
        return False
    if ingredient.product_id is not None:
        return stock.product_id == ingredient.product_id
    return stock.item_id == ingredient.item_id or (
        stock.product is not None and stock.product.item_id == ingredient.item_id)


def base_unit(unit):
    return {"kg": "g", "l": "ml"}.get(unit, unit)


def base_quantity(amount):
    return format(Decimal(amount) / 1000000, "f")


def stock_rows():
    return db.session.execute(db.select(InventoryEntry).where(
        InventoryEntry.household_id == g.user.household_id
    ).order_by(InventoryEntry.acquisition_date, InventoryEntry.id)).scalars().all()


def allocation(ingredient, amount, stocks, remaining):
    candidates = [row for row in stocks if matches(ingredient, row) and remaining[row.id] > 0]
    chosen = max(candidates, key=lambda row: remaining[row.id], default=None)
    available = min(amount, remaining[chosen.id]) if chosen else 0
    if chosen:
        remaining[chosen.id] -= available
    return chosen, available, candidates


def preview_meals(meals, stocks):
    remaining = {row.id: row.quantity_base for row in stocks}
    result = []
    for meal in meals:
        for ingredient in meal.recipe.ingredients:
            amount = scaled(ingredient, meal.people, meal.recipe.servings)
            chosen, available, candidates = allocation(ingredient, amount, stocks, remaining)
            result.append({
                "meal_id": meal.id, "date": meal.date.isoformat(),
                "recipe": meal.recipe.name, "ingredient_id": ingredient.id,
                "item_id": ingredient.item_id, "product_id": ingredient.product_id,
                "name": ingredient.product.name if ingredient.product else ingredient.item.name,
                "quantity": base_quantity(amount), "available": base_quantity(available),
                "missing": base_quantity(amount - available), "unit": base_unit(ingredient.unit),
                "planned_entry_id": chosen.id if chosen else None,
                "candidates": [entry_json(row) for row in candidates],
            })
    return result


@recipes.get("")
@authenticated
def list_recipes():
    query = db.select(Recipe).where(Recipe.household_id == g.user.household_id)
    product_id = request.args.get("product_id")
    if product_id is not None:
        try:
            product_id = int(product_id)
        except ValueError as exc:
            raise IdentityError("Invalid product.") from exc
        product = db.session.get(Product, require_id(product_id, "product"))
        if product is None:
            raise IdentityError("Product not found.", 404)
        query = query.where(Recipe.ingredients.any(
            (RecipeIngredient.product_id == product.id) |
            (RecipeIngredient.item_id == product.item_id)))
    rows, page = paginate(query.order_by(Recipe.name, Recipe.id))
    return jsonify(recipes=[recipe_json(row) for row in rows], next_page=page)


@recipes.post("")
@writable
def create_recipe():
    row = Recipe(household_id=g.user.household_id, **recipe_values(body()))
    db.session.add(row)
    db.session.commit()
    return jsonify(recipe=recipe_json(row)), 201


@recipes.get("/<int:recipe_id>")
@authenticated
def get_recipe(recipe_id):
    return jsonify(recipe=recipe_json(scoped(Recipe, recipe_id, "recipe")))


@recipes.patch("/<int:recipe_id>")
@writable
def update_recipe(recipe_id):
    row = scoped(Recipe, recipe_id, "recipe")
    data = body()
    check_version(row, data)
    for key, value in recipe_values(data).items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = now()
    db.session.commit()
    return jsonify(recipe=recipe_json(row))


@recipes.get("/meals")
@authenticated
def list_meals():
    query = db.select(Meal).where(Meal.household_id == g.user.household_id)
    if request.args.get("include_archived") != "1":
        query = query.where(Meal.active_date.is_not(None))
    rows, page = paginate(query.order_by(Meal.date, Meal.id))
    return jsonify(meals=[meal_json(row) for row in rows], next_page=page)


@recipes.post("/meals")
@writable
def create_meal():
    data = body()
    recipe = scoped(Recipe, data.get("recipe_id"), "recipe")
    date = parse_date(data.get("date"))
    if db.session.execute(db.select(Meal.id).where(
        Meal.household_id == g.user.household_id, Meal.active_date == date
    )).first():
        raise IdentityError("This date already has a meal.", 409)
    row = Meal(household_id=g.user.household_id, recipe_id=recipe.id,
               date=date, active_date=date, people=positive_integer(data.get("people"), "People"))
    for ingredient in recipe.ingredients:
        scaled(ingredient, row.people, recipe.servings)
    db.session.add(row)
    db.session.commit()
    return jsonify(meal=meal_json(row)), 201


@recipes.patch("/meals/<int:meal_id>")
@writable
def update_meal(meal_id):
    row = scoped(Meal, meal_id, "meal")
    data = body()
    check_version(row, data)
    if row.active_date is None:
        raise IdentityError("Archived meals cannot be edited.")
    date = parse_date(data.get("date"))
    people = positive_integer(data.get("people"), "People")
    if db.session.execute(db.select(Meal.id).where(
        Meal.household_id == g.user.household_id, Meal.active_date == date, Meal.id != row.id
    )).first():
        raise IdentityError("This date already has a meal.", 409)
    recipe = scoped(Recipe, data.get("recipe_id"), "recipe")
    if row.cooked_at is None:
        for ingredient in recipe.ingredients:
            scaled(ingredient, people, recipe.servings)
    else:
        db.session.add(MealRevision(meal_id=row.id, previous=meal_json(row),
                                    user_id=g.user.id, timezone=g.user.timezone))
    row.recipe = recipe
    row.date, row.active_date, row.people = date, date, people
    row.version += 1
    db.session.commit()
    return jsonify(meal=meal_json(row))


@recipes.get("/meals/<int:meal_id>/revisions")
@authenticated
def meal_revisions(meal_id):
    meal = scoped(Meal, meal_id, "meal")
    rows, page = paginate(db.select(MealRevision).where(
        MealRevision.meal_id == meal.id).order_by(MealRevision.id.desc()))
    return jsonify(revisions=[{"previous": row.previous, "user_id": row.user_id,
                                "changed_at": row.changed_at.isoformat() + "Z",
                                "timezone": row.timezone} for row in rows], next_page=page)


@recipes.delete("/meals/<int:meal_id>")
@writable
def remove_meal(meal_id):
    row = scoped(Meal, meal_id, "meal")
    check_version(row, body())
    if row.cooked_at is not None:
        raise IdentityError("Cooked meals cannot be removed; correct them instead.")
    row.active_date = None
    row.version += 1
    db.session.commit()
    return jsonify(meal=meal_json(row))


@recipes.get("/planning")
@authenticated
def planning():
    meals = db.session.execute(db.select(Meal).where(
        Meal.household_id == g.user.household_id, Meal.active_date.is_not(None),
        Meal.cooked_at.is_(None)
    ).order_by(Meal.date, Meal.id)).scalars().all()
    return jsonify(requirements=preview_meals(meals, stock_rows()))


@recipes.get("/meals/<int:meal_id>/preview")
@authenticated
def preview_cooking(meal_id):
    row = scoped(Meal, meal_id, "meal")
    if row.active_date is None or row.cooked_at is not None:
        raise IdentityError("Only an active planned meal can be cooked.")
    stocks = stock_rows()
    result = preview_meals([row], stocks)
    for requirement, ingredient in zip(result, row.recipe.ingredients, strict=True):
        requirement["candidates"] = [entry_json(stock) for stock in stocks
                                     if matches(ingredient, stock) and stock.quantity_base > 0]
    return jsonify(requirements=result)


@recipes.post("/meals/<int:meal_id>/cook")
@writable
def cook(meal_id):
    data = body()
    key, payload, result = operation_replay(data, f"cook:{meal_id}")
    if result is not None:
        return jsonify(**result)
    meal = scoped(Meal, meal_id, "meal")
    check_version(meal, data)
    if meal.cooked_at is not None or meal.active_date is None:
        raise IdentityError("Only an active planned meal can be cooked.", 409)
    selections = data.get("selections")
    if not isinstance(selections, dict):
        raise IdentityError("Choose stock for each ingredient.")
    stocks = stock_rows()
    remaining = {row.id: row.quantity_base for row in stocks}
    changes = []
    for ingredient in meal.recipe.ingredients:
        amount = scaled(ingredient, meal.people, meal.recipe.servings)
        candidates = [row for row in stocks if matches(ingredient, row) and remaining[row.id] > 0]
        selected = selections.get(str(ingredient.id))
        if type(selected) is not int:
            raise IdentityError("Select one matching inventory entry for each ingredient.")
        entry = next((row for row in candidates if row.id == selected), None)
        if entry is None or remaining[entry.id] < amount:
            raise IdentityError("Selected stock is insufficient or incompatible; review the meal.")
        remaining[entry.id] -= amount
        changes.append((ingredient, entry, amount))
    snapshot = {"recipe": recipe_json(meal.recipe), "people": meal.people,
                "date": meal.date.isoformat(), "consumption": []}
    for ingredient, entry, amount in changes:
        entry.quantity_base -= amount
        entry.version += 1
        unit = base_unit(ingredient.unit)
        quantity = base_quantity(amount)
        event_key = str(uuid4())
        db.session.add(InventoryEvent(entry=entry, request_key=event_key,
                                      payload={"action": "cooking", "meal_id": meal.id},
                                      kind="consumption", delta_base=-amount, quantity=quantity,
                                      unit=unit, note=f"Cooked {meal.recipe.name}",
                                      actor_id=g.user.id, timezone=g.user.timezone))
        snapshot["consumption"].append({"ingredient": ingredient_json(ingredient),
                                         "entry_id": entry.id, "quantity": quantity, "unit": unit})
    meal.snapshot = snapshot
    meal.cooked_at = now()
    meal.version += 1
    result = {"meal": meal_json(meal)}
    db.session.add(RecipeOperation(household_id=g.user.household_id, request_key=key,
                                   payload=payload, result=result))
    db.session.commit()
    return jsonify(**result)


def suggestion_rows(data):
    scope = data.get("scope")
    if scope == "planned":
        meals = db.session.execute(db.select(Meal).where(
            Meal.household_id == g.user.household_id, Meal.active_date.is_not(None),
            Meal.cooked_at.is_(None)
        ).order_by(Meal.date, Meal.id)).scalars().all()
    elif scope == "recipe":
        recipe = scoped(Recipe, data.get("recipe_id"), "recipe")
        meals = db.session.execute(db.select(Meal).where(
            Meal.household_id == g.user.household_id, Meal.active_date.is_not(None),
            Meal.cooked_at.is_(None)
        ).order_by(Meal.date, Meal.id)).scalars().all()
        meals.append(Meal(recipe=recipe, people=positive_integer(data.get("people"), "People"),
                          date=date.today()))
    else:
        raise IdentityError("Choose a recipe or planned meals.")
    return [{
        "key": f"{row['meal_id']}:{row['ingredient_id']}",
        "recipe": row["recipe"], "name": row["name"], "item_id": row["item_id"],
        "product_id": row["product_id"], "quantity": row["missing"], "unit": row["unit"],
    } for row in preview_meals(meals, stock_rows())
        if Decimal(row["missing"]) > 0 and (scope == "planned" or row["meal_id"] is None)]


@recipes.post("/suggestions/preview")
@authenticated
def preview_suggestions():
    return jsonify(suggestions=suggestion_rows(body()))


@recipes.post("/suggestions/commit")
@writable
def commit_suggestions():
    data = body()
    key, payload, result = operation_replay(data, "suggestions")
    if result is not None:
        return jsonify(**result)
    shopping_list = scoped(ShoppingList, data.get("list_id"), "shopping list")
    if shopping_list.archived:
        raise IdentityError("Restore the shopping list before adding items.")
    expected = data.get("expected")
    actual = suggestion_rows(data)
    if expected != actual:
        raise IdentityError("Suggestions changed; review the updated quantities.", 409)
    selected = data.get("selected")
    if (not isinstance(selected, list) or not selected or
            any(not isinstance(value, str) for value in selected) or
            len(selected) != len(set(selected))):
        raise IdentityError("Select distinct suggestions.")
    rows = {row["key"]: row for row in actual}
    if any(value not in rows for value in selected):
        raise IdentityError("Invalid suggestion selection.")
    created = []
    for selected_key in selected:
        item = rows[selected_key]
        target = active_object(GroceryItem if item["item_id"] else Product,
                               item["item_id"] or item["product_id"], "ingredient")
        category_id = target.category_id if item["item_id"] else target.item.category_id
        row = ShoppingItem(list_id=shopping_list.id, item_id=item["item_id"],
                           product_id=item["product_id"], category_id=category_id,
                           quantity_micros=parse_quantity(item["quantity"], item["unit"]),
                           unit=item["unit"])
        db.session.add(row)
        db.session.flush()
        created.append(row.id)
    result = {"item_ids": created}
    db.session.add(RecipeOperation(household_id=g.user.household_id, request_key=key,
                                   payload=payload, result=result))
    db.session.commit()
    return jsonify(**result), 201


@recipes.get("/<int:recipe_id>/ratings")
@authenticated
def rating_history(recipe_id):
    recipe = scoped(Recipe, recipe_id, "recipe")
    try:
        user_id = int(request.args.get("user_id", str(g.user.id)))
    except ValueError as exc:
        raise IdentityError("Invalid user.") from exc
    owner = db.session.get(User, user_id)
    if owner is None or owner.household_id != g.user.household_id:
        raise IdentityError("User not found.", 404)
    rating = db.session.execute(db.select(RecipeRating).where(
        RecipeRating.user_id == owner.id, RecipeRating.recipe_id == recipe.id
    )).scalar_one_or_none()
    if rating is None:
        return jsonify(history=[], next_page=None)
    rows, page = paginate(db.select(RecipeRatingEntry).where(
        RecipeRatingEntry.rating_id == rating.id
    ).order_by(RecipeRatingEntry.created_at.desc(), RecipeRatingEntry.id.desc()))
    return jsonify(history=[{
        "value": row.value, "comment": row.comment,
        "created_at": row.created_at.isoformat() + "Z",
        "modified_at": row.modified_at.isoformat() + "Z",
        "created_timezone": row.created_timezone, "modified_timezone": row.modified_timezone,
    } for row in rows], next_page=page)


@recipes.post("/<int:recipe_id>/ratings")
@writable
def rate_recipe(recipe_id):
    recipe = scoped(Recipe, recipe_id, "recipe")
    data = body()
    value = data.get("value")
    if type(value) is not int or not 0 <= value <= 10:
        raise IdentityError("Rating must be a whole number from 0 to 10.")
    comment = clean_text(data.get("comment"), "Comment", 2000, False)
    rating = db.session.execute(db.select(RecipeRating).where(
        RecipeRating.user_id == g.user.id, RecipeRating.recipe_id == recipe.id
    )).scalar_one_or_none()
    if rating is None:
        rating = RecipeRating(user_id=g.user.id, recipe_id=recipe.id)
        db.session.add(rating)
        db.session.flush()
    latest = db.session.execute(db.select(RecipeRatingEntry).where(
        RecipeRatingEntry.rating_id == rating.id
    ).order_by(RecipeRatingEntry.created_at.desc(), RecipeRatingEntry.id.desc()).limit(1)
    ).scalar_one_or_none()
    timestamp = now()
    if latest and (latest.value, latest.comment) == (value, comment):
        return jsonify(value=latest.value)
    if latest and timestamp - latest.modified_at < timedelta(hours=1):
        latest.value, latest.comment = value, comment
        latest.modified_at, latest.modified_timezone = timestamp, g.user.timezone
    else:
        db.session.add(RecipeRatingEntry(
            rating_id=rating.id, value=value, comment=comment, created_at=timestamp,
            modified_at=timestamp, created_timezone=g.user.timezone,
            modified_timezone=g.user.timezone,
        ))
    db.session.commit()
    return jsonify(value=value)
