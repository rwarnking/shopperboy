import hashlib
import hmac
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import click
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from flask import Blueprint, g, jsonify, request, session
from flask.cli import with_appcontext
from sqlalchemy import CheckConstraint, Index, update
from sqlalchemy.exc import IntegrityError

from backend.app import db


identity = Blueprint("identity", __name__, url_prefix="/api/v1")
passwords = PasswordHasher()
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Household(db.Model):
    __tablename__ = "households"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    merged_into_id = db.Column(db.Integer, db.ForeignKey("households.id"))


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('read-only', 'read-and-write')", name="user_role_valid"
        ),
        Index("ix_users_household_id", "household_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    timezone = db.Column(db.String(64), nullable=False, default="UTC")
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="read-and-write")
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    household = db.relationship("Household")


class MainAdmin(db.Model):
    __tablename__ = "main_admin"
    __table_args__ = (CheckConstraint("id = 1", name="main_admin_singleton"),)
    id = db.Column(db.Integer, primary_key=True, default=1)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)


class LoginSession(db.Model):
    __tablename__ = "login_sessions"
    __table_args__ = (Index("ix_login_sessions_user_id", "user_id"),)
    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    user = db.relationship("User")


class Invitation(db.Model):
    __tablename__ = "household_invitations"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'accepted', 'cancelled')"),
        CheckConstraint("source_id != target_id"),
        Index("ix_invitations_source_status", "source_id", "status"),
        Index("ix_invitations_target_status", "target_id", "status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    target_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    source = db.relationship("Household", foreign_keys=[source_id])
    target = db.relationship("Household", foreign_keys=[target_id])
    created_by = db.relationship("User")


def fail(message, status=400):
    return jsonify(error={"message": message}), status


class IdentityError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@identity.errorhandler(IdentityError)
def handle_identity_error(error):
    return fail(str(error), error.status)


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def valid_timezone(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        return False
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def protect_requests():
    if not request.path.startswith("/api/v1/"):
        return
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        expected = session.get("csrf")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not isinstance(expected, str) or not hmac.compare_digest(
            expected.encode(), supplied.encode()
        ):
            return fail("Invalid or missing CSRF token.", 403)
    token = session.get("login_token")
    g.user = None
    if isinstance(token, str):
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        login = db.session.execute(
            db.select(LoginSession).where(
                LoginSession.token_hash == token_hash,
                LoginSession.expires_at > now(),
            )
        ).scalar_one_or_none()
        if login:
            g.user = login.user


def authenticated(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return fail("Authentication required.", 401)
        return function(*args, **kwargs)

    return wrapper


def writable(function):
    @wraps(function)
    @authenticated
    def wrapper(*args, **kwargs):
        if g.user.role != "read-and-write":
            return fail("Read-and-write permission required.", 403)
        return function(*args, **kwargs)

    return wrapper


def is_main_admin(user):
    main_admin = db.session.get(MainAdmin, 1)
    return main_admin is not None and main_admin.user_id == user.id


def user_json(user):
    return {
        "id": user.id,
        "username": user.username,
        "timezone": user.timezone,
        "role": user.role,
        "is_admin": user.is_admin,
        "is_main_admin": is_main_admin(user),
        "household": {"id": user.household_id, "name": user.household.name},
    }


def create_login(user):
    token = secrets.token_urlsafe(32)
    db.session.execute(db.delete(LoginSession).where(LoginSession.expires_at <= now()))
    session.clear()
    session.permanent = True
    session["login_token"] = token
    db.session.add(
        LoginSession(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            user_id=user.id,
            expires_at=now() + timedelta(days=30),
        )
    )
    db.session.commit()
    return jsonify(user=user_json(user), csrf_token=csrf_token())


@identity.get("/auth/csrf")
def csrf():
    return jsonify(csrf_token=csrf_token())


@identity.post("/auth/register")
def register():
    data = body()
    username = data.get("username")
    password = data.get("password")
    name = data.get("household_name")
    tz = data.get("timezone", "UTC")
    if not isinstance(username, str) or not USERNAME.fullmatch(username):
        return fail("Username must be 3-40 letters, numbers, dots, underscores or hyphens.")
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        return fail("Password must contain 12-1024 characters.")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        return fail("Household name must contain 1-100 characters.")
    if not valid_timezone(tz):
        return fail("Choose a valid IANA timezone.")
    household = Household(name=name.strip())
    user = User(
        username=username.lower(),
        password_hash=passwords.hash(password),
        timezone=tz,
        household=household,
        role="read-and-write",
        is_admin=False,
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return fail("Username is already in use.", 409)
    response = create_login(user)
    response.status_code = 201
    return response


@identity.post("/auth/login")
def login():
    data = body()
    username, password = data.get("username"), data.get("password")
    if (
        not isinstance(username, str)
        or not isinstance(password, str)
        or len(password) > 1024
    ):
        return fail("Invalid username or password.", 401)
    user = db.session.execute(
        db.select(User).where(User.username == username.lower())
    ).scalar_one_or_none()
    if user is None:
        return fail("Invalid username or password.", 401)
    try:
        passwords.verify(user.password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return fail("Invalid username or password.", 401)
    if passwords.check_needs_rehash(user.password_hash):
        user.password_hash = passwords.hash(password)
    return create_login(user)


@identity.post("/auth/logout")
@authenticated
def logout():
    token_hash = hashlib.sha256(session["login_token"].encode()).hexdigest()
    db.session.execute(db.delete(LoginSession).where(LoginSession.token_hash == token_hash))
    db.session.commit()
    session.clear()
    return jsonify(message="Logged out.")


@identity.get("/auth/me")
@authenticated
def me():
    return jsonify(user=user_json(g.user), csrf_token=csrf_token())


@identity.patch("/account")
@authenticated
def update_account():
    tz = body().get("timezone")
    if not valid_timezone(tz):
        return fail("Choose a valid IANA timezone.")
    household_id = g.user.household_id
    locked = db.session.execute(update(Household).where(
        Household.id == household_id, Household.merged_into_id.is_(None)
    ).values(id=Household.id))
    db.session.refresh(g.user)
    if locked.rowcount != 1 or g.user.household_id != household_id:
        db.session.rollback()
        return fail("Household changed; reload and try again.", 409)
    g.user.timezone = tz
    db.session.commit()
    return jsonify(user=user_json(g.user))


@identity.get("/household")
@authenticated
def household():
    members = db.session.execute(
        db.select(User).where(User.household_id == g.user.household_id).order_by(User.id)
    ).scalars()
    return jsonify(household={"id": g.user.household_id, "name": g.user.household.name},
                   members=[user_json(member) for member in members])


@identity.patch("/household/members/<int:user_id>")
@writable
def change_role(user_id):
    member = db.session.get(User, user_id)
    if member is None or member.household_id != g.user.household_id:
        return fail("Member not found.", 404)
    role = body().get("role")
    if role not in ("read-only", "read-and-write"):
        return fail("Invalid household role.")
    member.role = role
    db.session.commit()
    return jsonify(user=user_json(member))


def invitation_json(invitation):
    from backend.money import MoneySettings
    from backend.recipes import meal_conflicts

    source_settings = db.session.get(MoneySettings, invitation.source_id)
    target_settings = db.session.get(MoneySettings, invitation.target_id)
    return {
        "id": invitation.id,
        "source": {"id": invitation.source.id, "name": invitation.source.name},
        "target": {"id": invitation.target.id, "name": invitation.target.name},
        "created_by": invitation.created_by.username,
        "status": invitation.status,
        "created_at": invitation.created_at.isoformat() + "Z",
        "needs_default_choice": bool(
            source_settings and source_settings.default_account_id
            and target_settings and target_settings.default_account_id
        ),
        "meal_conflicts": (meal_conflicts(invitation.source_id, invitation.target_id)
                           if g.user.household_id == invitation.target_id else []),
    }


@identity.get("/household/invitations")
@authenticated
def list_invitations():
    invitations = db.session.execute(
        db.select(Invitation).where(
            Invitation.status == "pending",
            (Invitation.source_id == g.user.household_id)
            | (Invitation.target_id == g.user.household_id),
        ).order_by(Invitation.id)
    ).scalars()
    return jsonify(invitations=[invitation_json(item) for item in invitations])


@identity.post("/household/invitations")
@writable
def invite():
    username = body().get("username")
    if not isinstance(username, str):
        return fail("A username is required.")
    target = db.session.execute(
        db.select(User).where(User.username == username.lower())
    ).scalar_one_or_none()
    if target is None:
        return fail("User not found.", 404)
    if target.household_id == g.user.household_id:
        return fail("That user is already in your household.")
    existing = db.session.execute(
        db.select(Invitation).where(
            Invitation.status == "pending",
            Invitation.source_id == g.user.household_id,
            Invitation.target_id == target.household_id,
        ).limit(1)
    ).scalar_one_or_none()
    if existing:
        return fail("An invitation is already pending.", 409)
    invitation = Invitation(
        source_id=g.user.household_id,
        target_id=target.household_id,
        created_by_id=g.user.id,
    )
    db.session.add(invitation)
    db.session.commit()
    return jsonify(invitation=invitation_json(invitation)), 201


def merge_households(invitation_id, actor, chosen, default_from=None, meal_choices=None,
                     expected_meal_conflicts=None):
    from backend.money import MoneyAccount, MoneyCategory, MoneySettings, Transaction, Transfer
    from backend.inventory import InventoryEntry
    from backend.media import MediaItem
    from backend.recurring import RecurringRule
    from backend.recipes import Meal, Recipe, RecipeOperation, meal_conflicts
    from backend.receipts import ReceiptOperation
    from backend.shopping import ShoppingList

    invitation = db.session.get(Invitation, invitation_id)
    if invitation is None or invitation.target_id != actor.household_id:
        raise IdentityError("Invitation not found.", 404)
    if invitation.status != "pending":
        raise IdentityError("Invitation is no longer pending.", 409)
    if chosen not in ("source", "target"):
        raise IdentityError("Choose which household name to retain.")
    ids = sorted([invitation.source_id, invitation.target_id])
    households = db.session.execute(
        db.select(Household).where(Household.id.in_(ids)).order_by(Household.id)
        .with_for_update()
    ).scalars().all()
    for household_id in ids:
        locked = db.session.execute(
            update(Household).where(
                Household.id == household_id, Household.merged_into_id.is_(None)
            ).values(id=Household.id)
        )
        if locked.rowcount != 1:
            raise IdentityError("A household has already been merged.", 409)
    db.session.refresh(invitation, with_for_update=True)
    db.session.refresh(actor, with_for_update=True)
    if actor.role != "read-and-write":
        raise IdentityError("Read-and-write permission required.", 403)
    if invitation.target_id != actor.household_id:
        raise IdentityError("Invitation not found.", 404)
    if invitation.status != "pending" or sorted(
        [invitation.source_id, invitation.target_id]
    ) != ids:
        raise IdentityError("Invitation has changed; reload and try again.", 409)
    if len(households) != 2 or any(item.merged_into_id is not None for item in households):
        raise IdentityError("A household has already been merged.", 409)
    source_settings = db.session.get(MoneySettings, invitation.source_id)
    target_settings = db.session.get(MoneySettings, invitation.target_id)
    source_default = source_settings.default_account_id if source_settings else None
    target_default = target_settings.default_account_id if target_settings else None
    if source_default and target_default and default_from not in ("source", "target"):
        raise IdentityError("Choose which household's default payment method to retain.")
    conflicts = meal_conflicts(invitation.source_id, invitation.target_id)
    if conflicts and expected_meal_conflicts != conflicts:
        raise IdentityError("Conflicting meals changed; reload and review them.", 409)
    if not isinstance(meal_choices, dict):
        meal_choices = {}
    if any(meal_choices.get(conflict["date"]) not in ("source", "target") for conflict in conflicts):
        raise IdentityError("Choose which meal to keep for each conflicting date.")
    selected_default = (source_default if default_from == "source" else target_default) \
        if source_default and target_default else source_default or target_default
    claimed = db.session.execute(
        update(Invitation).where(
            Invitation.id == invitation_id, Invitation.status == "pending"
        ).values(status="accepted")
    )
    if claimed.rowcount != 1:
        db.session.rollback()
        raise IdentityError("Invitation is no longer pending.", 409)
    source = db.session.get(Household, invitation.source_id)
    target = db.session.get(Household, invitation.target_id)
    if chosen == "source":
        target.name = source.name
    for conflict in conflicts:
        day = conflict["date"]
        loser = target.id if meal_choices[day] == "source" else source.id
        db.session.execute(update(Meal).where(
            Meal.household_id == loser, Meal.active_date == date.fromisoformat(day)
        ).values(active_date=None, version=Meal.version + 1))
    db.session.execute(
        update(User).where(User.household_id == source.id).values(household_id=target.id)
    )
    for model in (MoneyAccount, MoneyCategory, Transaction, Transfer, RecurringRule, ShoppingList,
                  InventoryEntry, Recipe, Meal, RecipeOperation, ReceiptOperation, MediaItem):
        db.session.execute(
            update(model).where(model.household_id == source.id).values(household_id=target.id)
        )
    if source_settings is not None:
        db.session.delete(source_settings)
    if selected_default is not None:
        if target_settings is None:
            target_settings = MoneySettings(household_id=target.id)
            db.session.add(target_settings)
        target_settings.default_account_id = selected_default
    source.merged_into_id = target.id
    db.session.execute(
        update(Invitation).where(
            Invitation.id != invitation_id,
            Invitation.status == "pending",
            Invitation.source_id.in_(ids),
            Invitation.target_id.in_(ids),
        ).values(status="cancelled")
    )
    db.session.execute(
        update(Invitation).where(
            Invitation.status == "pending", Invitation.source_id == source.id,
        ).values(source_id=target.id)
    )
    db.session.execute(
        update(Invitation).where(
            Invitation.status == "pending", Invitation.target_id == source.id,
        ).values(target_id=target.id)
    )
    db.session.commit()
    db.session.expire_all()
    return db.session.get(User, actor.id)


@identity.post("/household/invitations/<int:invitation_id>/accept")
@writable
def accept_invitation(invitation_id):
    data = body()
    user = merge_households(invitation_id, g.user, data.get("household_name_from"),
                            data.get("default_payment_from"), data.get("meal_choices"),
                            data.get("expected_meal_conflicts"))
    return jsonify(user=user_json(user))


@identity.get("/admin/users")
@authenticated
def admin_users():
    if not is_main_admin(g.user):
        return fail("Main-admin permission required.", 403)
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        return fail("Invalid page.")
    if page < 1:
        return fail("Invalid page.")
    users = db.session.execute(
        db.select(User).order_by(User.id).offset((page - 1) * 50).limit(51)
    ).scalars().all()
    return jsonify(users=[{"id": u.id, "username": u.username, "is_admin": u.is_admin,
                           "is_main_admin": is_main_admin(u)} for u in users[:50]],
                   next_page=page + 1 if len(users) > 50 else None)


@identity.patch("/admin/users/<int:user_id>")
@authenticated
def change_admin(user_id):
    if not is_main_admin(g.user):
        return fail("Main-admin permission required.", 403)
    user = db.session.get(User, user_id)
    if user is None:
        return fail("User not found.", 404)
    enabled = body().get("is_admin")
    if not isinstance(enabled, bool):
        return fail("is_admin must be a boolean.")
    if is_main_admin(user) and not enabled:
        return fail("The main-admin cannot be revoked.")
    user.is_admin = enabled
    db.session.commit()
    return jsonify(id=user.id, is_admin=user.is_admin)


@click.command("bootstrap-main-admin")
@click.argument("username")
@with_appcontext
def bootstrap_main_admin(username):
    """Grant main-admin status to an existing account once."""
    user = db.session.execute(
        db.select(User).where(User.username == username.lower())
    ).scalar_one_or_none()
    if user is None:
        raise click.ClickException("User not found.")
    if db.session.get(MainAdmin, 1):
        raise click.ClickException("A main-admin already exists.")
    user.is_admin = True
    db.session.add(MainAdmin(id=1, user_id=user.id))
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise click.ClickException("A main-admin already exists.") from exc
    click.echo(f"Main-admin bootstrapped: {user.username}")
