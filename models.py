from __future__ import annotations
from datetime import datetime, date, timezone 
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# models.py declares all database tables using SQLAlchemy.

db = SQLAlchemy()

# Declare users table.
class User(db.Model, UserMixin):

    # Force __tablename__.
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Cascade delete-orphan.
    parcels = db.relationship(
        "Parcel",
        backref=db.backref("owner", lazy=True),
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    crops = db.relationship(
        "Crop",
        backref=db.backref("owner", lazy=True),
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # Hash and store the password.
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    # Verify a plaintext password against the stored hash.
    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)
    
    # Show user id and email when the object is printed in console/logs.
    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"
    

class Crop(db.Model):

    __tablename__ = "crops"
    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_crop_user_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    default_duration_days = db.Column(db.Integer, nullable=True)

    plantings = db.relationship(
        "Planting",
        backref=db.backref("crop", lazy=True),
        lazy=True,
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Crop id={self.id} name={self.name}>"
    

class Parcel(db.Model):
    
    __tablename__ = "parcels"

    # Prevents the user from having 2 parcels with the same name.
    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_parcel_user_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    area_ha = db.Column(db.Float, nullable=True)

    plantings = db.relationship(
        "Planting",
        backref=db.backref("parcel", lazy=True),
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    irrigation_events = db.relationship(
        "IrrigationEvent",
        backref=db.backref("parcel", lazy=True),
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Parcel id={self.id} name={self.name}>"

    

class Planting(db.Model):

    __tablename__ = "plantings"
    __table_args__ = (
        db.UniqueConstraint("parcel_id", "crop_id", "sowing_date",
        name="uq_planting_parcel_crop_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    parcel_id = db.Column(db.Integer, db.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False)
    crop_id = db.Column(db.Integer, db.ForeignKey("crops.id", ondelete="CASCADE"), nullable=False)
    sowing_date = db.Column(db.Date, nullable=False)
    expected_harvest_date = db.Column(db.Date, nullable=True)

    def __repr__(self) -> str:
        return f"<Planting id={self.id} parcel_id={self.parcel_id} crop_id={self.crop_id}>"
    

class IrrigationEvent(db.Model):

    __tablename__ = "irrigation_events"

    id = db.Column(db.Integer, primary_key=True)
    parcel_id = db.Column(db.Integer, db.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    volume_m3 = db.Column(db.Float, nullable=False)
    notes = db.Column(db.String(255), nullable=True)

    def __repr__(self) -> str:
        return f"<IrrigationEvent id={self.id} parcel_id={self.parcel_id} volume={self.volume_m3}>"
    

class WeatherCache(db.Model):

    __tablename__ = "weather_cache"

    id = db.Column(db.Integer, primary_key=True)
    parcel_id = db.Column(db.Integer, db.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False)
    fetched_at = db.Column(db.DateTime, default= lambda : datetime.now(timezone.utc))
    payload_json = db.Column(db.Text, nullable=False)

    def __repr__(self) -> str:
        return f"<WeatherCache id={self.id} parcel_id={self.parcel_id} at={self.fetched_at:%Y-%m-%d}>"

