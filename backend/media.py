import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, func

from backend.app import db
from backend.catalog import clean_text, entry_json, paginate
from backend.identity import (
    IdentityError, User, authenticated, body, handle_identity_error, now, writable,
)
from backend.inventory import request_key
from backend.money import lock_household_for_writes, scoped, validate_event_time


media = Blueprint("media", __name__, url_prefix="/api/v1/media")
media.register_error_handler(IdentityError, handle_identity_error)
media.before_request(lock_household_for_writes)

KINDS = ("movie", "series", "season", "episode", "book", "game")
ACTIVITIES = {"movie": "watch", "episode": "watch", "book": "read", "game": "play"}
MAX_MINUTES = 10000000


class MediaItem(db.Model):
    __tablename__ = "media_items"
    __table_args__ = (
        CheckConstraint("kind IN ('movie', 'series', 'season', 'episode', 'book', 'game')"),
        CheckConstraint("(kind IN ('season', 'episode') AND parent_id IS NOT NULL) OR "
                        "(kind NOT IN ('season', 'episode') AND parent_id IS NULL)"),
        CheckConstraint("number IS NULL OR (kind IN ('season', 'episode') AND number > 0)"),
        CheckConstraint("duration_minutes IS NULL OR duration_minutes > 0"),
        CheckConstraint("release_year IS NULL OR (release_year >= 1 AND release_year <= 9999)"),
        UniqueConstraint("parent_id", "number", name="uq_media_parent_number"),
        Index("ix_media_household_kind", "household_id", "kind"),
        Index("ix_media_parent", "parent_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey("households.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("media_items.id"))
    number = db.Column(db.Integer)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(2000))
    release_year = db.Column(db.Integer)
    duration_minutes = db.Column(db.Integer)
    completed = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class MediaActivity(db.Model):
    __tablename__ = "media_activities"
    __table_args__ = (
        CheckConstraint("activity_type IN ('watch', 'read', 'play')"),
        CheckConstraint("duration_minutes > 0"),
        CheckConstraint("progress_minutes IS NULL OR progress_minutes >= 0"),
        Index("ix_media_activity_item_time", "item_id", "started_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("media_items.id"), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    request_key = db.Column(db.String(36), nullable=False, unique=True)
    payload = db.Column(db.JSON, nullable=False)
    activity_type = db.Column(db.String(10), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    timezone = db.Column(db.String(64), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    progress_minutes = db.Column(db.Integer)
    note = db.Column(db.String(2000))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    item = db.relationship("MediaItem")


class MediaRating(db.Model):
    __tablename__ = "media_ratings"
    __table_args__ = (UniqueConstraint("user_id", "item_id"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("media_items.id"), nullable=False)


class MediaRatingEntry(db.Model):
    __tablename__ = "media_rating_entries"
    __table_args__ = (
        CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
        Index("ix_media_rating_entries_rating", "rating_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    rating_id = db.Column(db.Integer, db.ForeignKey("media_ratings.id"), nullable=False)
    value = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(2000))
    created_at = db.Column(db.DateTime, nullable=False)
    created_timezone = db.Column(db.String(64), nullable=False)
    modified_at = db.Column(db.DateTime, nullable=False)
    modified_timezone = db.Column(db.String(64), nullable=False)


def integer(value, label, minimum, maximum, optional=False):
    if value is None and optional:
        return None
    if type(value) is not int or not minimum <= value <= maximum:
        raise IdentityError(f"{label} must be a whole number from {minimum} to {maximum}.")
    return value


def item_json(item):
    return {"id": item.id, "kind": item.kind, "parent_id": item.parent_id,
            "number": item.number, "title": item.title, "description": item.description,
            "release_year": item.release_year, "duration_minutes": item.duration_minutes,
            "completed": item.completed, "version": item.version,
            "created_at": item.created_at.isoformat() + "Z"}


def activity_json(row):
    return {"id": row.id, "item_id": row.item_id, "item_title": row.item.title,
            "actor_id": row.actor_id,
            "activity_type": row.activity_type, "started_at": row.started_at.isoformat() + "Z",
            "timezone": row.timezone, "duration_minutes": row.duration_minutes,
            "progress_minutes": row.progress_minutes, "note": row.note}


def values(data, item=None):
    duration = integer(data.get("duration_minutes"), "Duration", 1, MAX_MINUTES, True)
    if item is not None and duration is not None:
        maximum = db.session.execute(db.select(func.max(MediaActivity.progress_minutes)).where(
            MediaActivity.item_id == item.id
        )).scalar_one()
        if maximum is not None and maximum > duration:
            raise IdentityError("Duration cannot be shorter than recorded progress.")
    return {"title": clean_text(data.get("title"), "Title", 200),
            "description": clean_text(data.get("description"), "Description", 2000, False),
            "release_year": integer(data.get("release_year"), "Release year", 1, 9999, True),
            "duration_minutes": duration}


def related_ids(item):
    if item.kind == "series":
        seasons = db.select(MediaItem.id).where(
            MediaItem.household_id == item.household_id, MediaItem.parent_id == item.id,
            MediaItem.kind == "season")
        return db.select(MediaItem.id).where(
            MediaItem.household_id == item.household_id, MediaItem.parent_id.in_(seasons),
            MediaItem.kind == "episode")
    if item.kind == "season":
        return db.select(MediaItem.id).where(
            MediaItem.household_id == item.household_id, MediaItem.parent_id == item.id,
            MediaItem.kind == "episode")
    return db.select(MediaItem.id).where(MediaItem.id == item.id)


@media.get("")
@authenticated
def list_media():
    statement = db.select(MediaItem).where(MediaItem.household_id == g.user.household_id)
    kind = request.args.get("kind")
    if kind:
        if kind not in KINDS:
            raise IdentityError("Invalid media type.")
        statement = statement.where(MediaItem.kind == kind)
    parent = request.args.get("parent_id")
    if parent:
        try:
            parent_id = int(parent)
        except ValueError as exc:
            raise IdentityError("Invalid parent.") from exc
        scoped(MediaItem, parent_id, "media item")
        statement = statement.where(MediaItem.parent_id == parent_id)
    elif request.args.get("roots") == "1":
        statement = statement.where(MediaItem.parent_id.is_(None))
    search = request.args.get("q", "").strip()
    if len(search) > 100:
        raise IdentityError("Search text is too long.")
    if search:
        statement = statement.where(MediaItem.title.ilike(f"%{search}%"))
    ordering = (MediaItem.number.is_(None), MediaItem.number, MediaItem.title, MediaItem.id) \
        if parent else (MediaItem.title, MediaItem.id)
    rows, page = paginate(statement.order_by(*ordering))
    return jsonify(items=[item_json(row) for row in rows], next_page=page)


@media.post("")
@writable
def create_media():
    data = body()
    kind = data.get("kind")
    if kind not in KINDS:
        raise IdentityError("Choose a media type.")
    parent_id = data.get("parent_id")
    if kind in ("season", "episode"):
        parent = scoped(MediaItem, parent_id, "media item")
        if parent.kind != ("series" if kind == "season" else "season"):
            raise IdentityError("Seasons require a series and episodes require a season.")
    elif parent_id is not None:
        raise IdentityError("Only seasons and episodes can have a parent.")
    number = integer(data.get("number"), "Number", 1, 1000000, True)
    if number is not None and kind not in ("season", "episode"):
        raise IdentityError("Only seasons and episodes can have a number.")
    if number is not None and db.session.execute(db.select(MediaItem.id).where(
        MediaItem.parent_id == parent_id, MediaItem.number == number
    )).first():
        raise IdentityError("That season or episode number already exists.", 409)
    row = MediaItem(household_id=g.user.household_id, kind=kind, parent_id=parent_id,
                    number=number, **values(data))
    db.session.add(row)
    db.session.commit()
    return jsonify(item=item_json(row)), 201


@media.get("/<int:item_id>")
@authenticated
def detail(item_id):
    item = scoped(MediaItem, item_id, "media item")
    total = db.session.execute(db.select(func.sum(MediaActivity.duration_minutes)).where(
        MediaActivity.item_id.in_(related_ids(item))
    )).scalar_one()
    progress = db.session.execute(db.select(MediaActivity.progress_minutes).where(
        MediaActivity.item_id == item.id, MediaActivity.progress_minutes.is_not(None)
    ).order_by(MediaActivity.started_at.desc(), MediaActivity.id.desc()).limit(1)).scalar_one_or_none()
    return jsonify(item=item_json(item), total_minutes=total or 0, progress_minutes=progress)


@media.patch("/<int:item_id>")
@writable
def update_media(item_id):
    item = scoped(MediaItem, item_id, "media item")
    data = body()
    if type(data.get("version")) is not int or data["version"] != item.version:
        raise IdentityError("Media item changed; reload and try again.", 409)
    completed = data.get("completed")
    if type(completed) is not bool:
        raise IdentityError("Completion must be true or false.")
    if "number" in data:
        number = integer(data["number"], "Number", 1, 1000000, True)
        if number is not None and item.kind not in ("season", "episode"):
            raise IdentityError("Only seasons and episodes can have a number.")
        if number is not None and db.session.execute(db.select(MediaItem.id).where(
            MediaItem.parent_id == item.parent_id, MediaItem.number == number,
            MediaItem.id != item.id,
        )).first():
            raise IdentityError("That season or episode number already exists.", 409)
        item.number = number
    for key, value in values(data, item).items():
        setattr(item, key, value)
    item.completed = completed
    item.version += 1
    db.session.commit()
    return jsonify(item=item_json(item))


@media.get("/<int:item_id>/activities")
@authenticated
def list_activities(item_id):
    item = scoped(MediaItem, item_id, "media item")
    rows, page = paginate(db.select(MediaActivity).where(
        MediaActivity.item_id.in_(related_ids(item))
    ).order_by(MediaActivity.started_at.desc(), MediaActivity.id.desc()))
    return jsonify(activities=[activity_json(row) for row in rows], next_page=page)


@media.post("/<int:item_id>/activities")
@writable
def add_activity(item_id):
    item = scoped(MediaItem, item_id, "media item")
    data = body()
    key = request_key(data)
    previous = db.session.execute(db.select(MediaActivity).where(
        MediaActivity.request_key == key
    )).scalar_one_or_none()
    if previous:
        if previous.item_id != item.id or previous.payload != data:
            raise IdentityError("Operation ID already used for a different request.", 409)
        return jsonify(activity=activity_json(previous))
    if item.kind not in ACTIVITIES:
        raise IdentityError("Record TV activity on an episode.")
    activity_type = data.get("activity_type")
    if activity_type != ACTIVITIES[item.kind]:
        raise IdentityError("Choose the activity type appropriate for this media.")
    raw_start = data.get("started_at")
    if not isinstance(raw_start, str) or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?", raw_start
    ):
        raise IdentityError("Start time must be a local date and time.")
    try:
        local = datetime.fromisoformat(raw_start)
    except ValueError as exc:
        raise IdentityError("Invalid start time.") from exc
    try:
        validate_event_time(local.date(), local.time(), g.user.timezone)
        start = local.replace(tzinfo=ZoneInfo(g.user.timezone)).astimezone(timezone.utc)
    except (OverflowError, ValueError) as exc:
        raise IdentityError("Start time is outside the supported timezone range.") from exc
    duration = integer(data.get("duration_minutes"), "Duration", 1, MAX_MINUTES)
    progress = integer(data.get("progress_minutes"), "Progress", 0, MAX_MINUTES, True)
    if progress is not None and item.duration_minutes is not None and progress > item.duration_minutes:
        raise IdentityError("Progress cannot exceed the media duration.")
    row = MediaActivity(item_id=item.id, actor_id=g.user.id, request_key=key, payload=data,
                        activity_type=activity_type, started_at=start.replace(tzinfo=None),
                        timezone=g.user.timezone, duration_minutes=duration, progress_minutes=progress,
                        note=clean_text(data.get("note"), "Note", 2000, False))
    db.session.add(row)
    db.session.commit()
    return jsonify(activity=activity_json(row)), 201


@media.get("/<int:item_id>/ratings")
@authenticated
def rating_history(item_id):
    item = scoped(MediaItem, item_id, "media item")
    try:
        user_id = int(request.args.get("user_id", str(g.user.id)))
    except ValueError as exc:
        raise IdentityError("Invalid user.") from exc
    owner = db.session.get(User, user_id)
    if owner is None or owner.household_id != g.user.household_id:
        raise IdentityError("User not found.", 404)
    rating = db.session.execute(db.select(MediaRating).where(
        MediaRating.user_id == owner.id, MediaRating.item_id == item.id
    )).scalar_one_or_none()
    if rating is None:
        return jsonify(user={"id": owner.id, "username": owner.username}, history=[], next_page=None)
    rows, page = paginate(db.select(MediaRatingEntry).where(
        MediaRatingEntry.rating_id == rating.id
    ).order_by(MediaRatingEntry.created_at.desc(), MediaRatingEntry.id.desc()))
    return jsonify(user={"id": owner.id, "username": owner.username},
                   history=[entry_json(row) for row in rows], next_page=page)


@media.post("/<int:item_id>/ratings")
@writable
def rate_media(item_id):
    item = scoped(MediaItem, item_id, "media item")
    data = body()
    value = integer(data.get("value"), "Rating", 0, 10)
    comment = clean_text(data.get("comment"), "Comment", 2000, False)
    rating = db.session.execute(db.select(MediaRating).where(
        MediaRating.user_id == g.user.id, MediaRating.item_id == item.id
    )).scalar_one_or_none()
    if rating is None:
        rating = MediaRating(user_id=g.user.id, item_id=item.id)
        db.session.add(rating)
        db.session.flush()
    latest = db.session.execute(db.select(MediaRatingEntry).where(
        MediaRatingEntry.rating_id == rating.id
    ).order_by(MediaRatingEntry.created_at.desc(), MediaRatingEntry.id.desc()).limit(1)
    ).scalar_one_or_none()
    timestamp = now()
    if latest and (latest.value, latest.comment) == (value, comment):
        return jsonify(rating=entry_json(latest))
    if latest and timestamp - latest.modified_at < timedelta(hours=1):
        latest.value, latest.comment = value, comment
        latest.modified_at, latest.modified_timezone = timestamp, g.user.timezone
    else:
        latest = MediaRatingEntry(rating_id=rating.id, value=value, comment=comment,
                                  created_at=timestamp, modified_at=timestamp,
                                  created_timezone=g.user.timezone, modified_timezone=g.user.timezone)
        db.session.add(latest)
    db.session.commit()
    return jsonify(rating=entry_json(latest))
