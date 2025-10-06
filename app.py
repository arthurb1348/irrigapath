from __future__ import annotations
from datetime import date, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from models import db, User, Parcel, Crop, Planting, IrrigationEvent, WeatherCache
from sqlite3 import IntegrityError
from weather import fetch_forecast
from werkzeug.security import generate_password_hash, check_password_hash
import json
import os

# app.py configures the app and SQLAlchemy, declares the routes, integrates the weather client.

login_manager = LoginManager()
login_manager.login_view = "login"

def create_app():
# Build and return a configured Flask app.

    app = Flask (__name__, instance_relative_config=True)

    # Main configuration.
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY","dev")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(app.instance_path, 'irrigapath.db')}",)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Ensure the instance folder exists.
    os.makedirs(app.instance_path, exist_ok=True)

    # Extensions init.
    db.init_app(app)
    login_manager.init_app(app)

    # Reload a user object from the session-stored id.
    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))
    
    # Create the tables.
    with app.app_context():
        db.create_all()

    # Return a summary of 3-day weather forecasts.
    def summarize_forecast(data):
        out = []
        daily = (data or {}).get("daily") or {}
        times = daily.get("time") or []
        tmin = daily.get("temperature_2m_min") or[]
        tmax = daily.get("temperature_2m_max") or[]
        rain = daily.get("precipitation_sum") or[]

        for i in range(min(3, len(times))):
            out.append({
                "date": times[i],
                "tmin": (tmin[i] if i < len(tmin) else None),
                "tmax": (tmax[i] if i < len(tmax) else None),
                "rain": (rain[i] if i < len(rain) else None),
            })
        return out
    
    # Insert 3 default cultures.
    def seed_default_crops_for_user(user_id: int):
        defaults = [
            {"name": "Wheat", "default_duration_days": 120},
            {"name": "Corn", "default_duration_days": 110},
            {"name": "Sunflower", "default_duration_days": 100},
        ]
        for d in defaults:
            exists = Crop.query.filter_by(user_id=user_id, name=d["name"]).first()
            if not exists:
                db.session.add(Crop(user_id=user_id, **d))
        db.session.commit()

    # If already logged in, go to dashboard.
    @app.route("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return render_template("index.html")
    
    # Registration.
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            password2 = request.form.get("password2", "")

            if not email or not password:
                flash("Provide Email and Password.", "warning")
                return redirect(url_for("register"))
            
            if password != password2:
                flash("Password and Confirmation must be the same.", "warning")
                return redirect(url_for("register"))
            
            if User.query.filter_by(email=email).first():
                flash("The user already exists.", "warning")
                return redirect(url_for("register"))
            
            user = User(email=email)

            if hasattr(user, "set_password"):
                user.set_password(password)
            else:
                user.password_hash = generate_password_hash(password)
    
            db.session.add(user)
            db.session.commit()

            seed_default_crops_for_user(user.id)
            login_user(user)
            flash("Welcome, your account was created.", "success")
            return redirect(url_for("login"))
        
        return render_template("auth_register.html")
    
    # Login.
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            user = User.query.filter_by(email=email).first()
            if not user:
                flash("User doesn't exist.", "warning")
                return redirect(url_for("login"))

            ok = user.check_password(password) if hasattr(user, "check_password") \
                else check_password_hash(user.password_hash, password)

            if not ok:
                flash("Incorrect password.", "warning")
                return redirect(url_for("login"))

            login_user(user, remember=True)
            flash("Connected.", "success")
            next_url = request.args.get("next")
            return redirect(next_url or url_for("dashboard"))

        return render_template("auth_login.html")
    
    # Logout.
    @app.route("/logout")
    def logout():
        logout_user()
        return redirect(url_for("index"))
    
    # List user's Parcels.
    @app.route("/parcels")
    @login_required
    def parcels_list():
        parcels = Parcel.query.filter_by(user_id=current_user.id).order_by(Parcel.name).all()
        return render_template("parcels_list.html", parcels=parcels)
    
    def to_float(v):
        try:
            return float(v) if v not in (None, "") else None
        except ValueError:
            return None
    
    # Create a new parcel for the current user.
    @app.route("/parcels/new", methods=["POST"])
    @login_required
    def parcels_new():
        name = (request.form.get("name") or "").strip()
        lat = request.form.get("latitude")
        lon = request.form.get("longitude")
        area = request.form.get("area_ha")
        p = Parcel(
            user_id=current_user.id,
            name=name,
            latitude=to_float(lat),
            longitude=to_float(lon),
            area_ha=to_float(area),
        )

        if not name:
            flash("Name is required.", "warning")
            return redirect(url_for("parcels_list"))
        
        existing = Parcel.query.filter_by(user_id=current_user.id, name=name).first()
        if existing:
            flash("Parcel already exist.", "warning")
            return redirect(url_for("parcels_list"))
        
        db.session.add(p)
        try:
            db.session.commit()
            flash("Parcel added.", "success")
        except Exception:
            db.session.rollback()
            flash("Database error. Please try again.", "warning")
        return redirect(url_for("parcels_list"))
    
    # Delete a parcel for the current user.
    @app.route("/parcels/<int:pid>/delete", methods=["POST"])
    @login_required
    def parcels_delete(pid: int):
        p = Parcel.query.filter_by(id=pid, user_id=current_user.id).first_or_404()
        db.session.delete(p)
        db.session.commit()
        flash("Parcel deleted.", "success")
        return redirect(url_for("parcels_list"))
    
    # Edit an existing parcel.
    @app.route("/parcels/<int:pid>/edit", methods=["GET", "POST"])
    @login_required
    def parcels_edit(pid: int):

        parcel = Parcel.query.filter_by(id=pid, user_id=current_user.id).first_or_404()

        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            lat = request.form.get("latitude")
            lon = request.form.get("longitude")
            area = request.form.get("area_ha")

            if not name:
                flash("Name is required.", "warning")
                return redirect(url_for("parcels_edit", pid=parcel.id))

            existing = (
                Parcel.query
                .filter_by(user_id=current_user.id, name=name)
                .filter(Parcel.id != parcel.id)
                .first()
            )
            if existing:
                flash("A parcel with this name already exists.", "warning")
                return redirect(url_for("parcels_edit", pid=parcel.id))

            parcel.name = name
            parcel.latitude = to_float(lat)
            parcel.longitude = to_float(lon)
            parcel.area_ha = to_float(area)

            try:
                db.session.commit()
                flash("Parcel updated.", "success")
                return redirect(url_for("parcels_list"))
            except Exception:
                db.session.rollback()
                flash("Database error. Please try again.", "warning")
                return redirect(url_for("parcels_edit", pid=parcel.id))

        return render_template("parcel_edit.html", parcel=parcel)
    
    # List user's crops.
    @app.route("/crops")
    @login_required
    def crops_list():

        crops = Crop.query.filter_by(user_id=current_user.id).order_by(Crop.name).all()
        return render_template("crops_list.html", crops=crops)
    
    def to_pos_int(v):
        try:
            n = int(v)
            return n if n >= 0 else None
        except (TypeError, ValueError):
            return None
    
    # Create a new crop for the current user.
    @app.route("/crops/new", methods=["POST"])
    @login_required
    def crops_new():
        name = (request.form.get("name") or "").strip()
        duration = (request.form.get("duration") or "").strip()

        c = Crop(
            user_id=current_user.id,
            name=name,
            default_duration_days=to_pos_int(duration),
        )

        if not name:
            flash("Name is required.", "warning")
            return redirect(url_for("crops_list"))
    
        existing = Crop.query.filter_by(user_id=current_user.id, name=name).first()
        if existing:
            flash("Crop already exist.", "warning")
            return redirect(url_for("crops_list"))
        
        db.session.add(c)
        try:
            db.session.commit()
            flash("Crop added.", "success")
        except Exception:
            db.session.rollback()
            flash("Database error. Please try again.", "warning")
        return redirect(url_for("crops_list"))
    
    # Delete a crop for the current user.
    @app.route("/crops/<int:cid>/delete", methods=["POST"])
    @login_required
    def crops_delete(cid: int):
        c = Crop.query.filter_by(id=cid, user_id=current_user.id).first_or_404()
        db.session.delete(c)
        db.session.commit()
        flash("Crop deleted.", "success")
        return redirect(url_for("crops_list"))
    
    # Edit an existing crop.
    @app.route("/crops/<int:cid>/edit", methods=["GET", "POST"])
    @login_required
    def crops_edit(cid: int):
        crop = Crop.query.filter_by(id=cid, user_id=current_user.id).first_or_404()

        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            duration_raw = (request.form.get("duration") or "").strip()

            if not name:
                flash("Name is required.", "warning")
                return redirect(url_for("crops_edit", cid=crop.id))

            existing = (
                Crop.query.filter_by(user_id=current_user.id, name=name)
                .filter(Crop.id != crop.id)
                .first()
            )
            if existing:
                flash("A crop with this name already exists.", "warning")
                return redirect(url_for("crops_edit", cid=crop.id))

            crop.name = name
            crop.default_duration_days = to_pos_int(duration_raw)

            try:
                db.session.commit()
                flash("Crop updated.", "success")
                return redirect(url_for("crops_list"))
            except Exception:
                db.session.rollback()
                flash("Database error. Please try again.", "warning")
                return redirect(url_for("crops_edit", cid=crop.id))

        return render_template("crop_edit.html", crop=crop)
    
    # List user's plantings with their parcel and crop.
    @app.route("/plantings")
    @login_required
    def plantings_list():
        plantings = (
            db.session.query(Planting, Parcel, Crop)
            .join(Parcel, Planting.parcel_id == Parcel.id)
            .join(Crop, Planting.crop_id == Crop.id)
            .filter(Parcel.user_id == current_user.id)
            .order_by(Planting.id.desc())
            .all()
        )
        parcels = Parcel.query.filter_by(user_id=current_user.id).order_by(Parcel.name.asc()).all()
        crops = Crop.query.filter_by(user_id=current_user.id).order_by(Crop.name.asc()).all()
        return render_template("plantings_list.html", plantings=plantings, parcels=parcels, crops=crops)
    
    # Add a new planting, with expected harvest date.
    @app.route("/plantings/new", methods=["POST"])
    @login_required
    def plantings_new():
        parcel_id = request.form.get("parcel_id", type=int)
        crop_id = request.form.get("crop_id", type=int)
        sowing_date_str = (request.form.get("sowing_date") or "").strip()

        parcel = (
            Parcel.query
            .filter(Parcel.id == parcel_id, Parcel.user_id == current_user.id)
            .first_or_404()
        )
        crop = (
            Crop.query
            .filter(Crop.id == crop_id, Crop.user_id == current_user.id)
            .first_or_404()
        )

        try:
            sowing_date = date.fromisoformat(sowing_date_str)
        except Exception:
            flash("Invalid sowing date.", "warning")
            return redirect(url_for("plantings_list"))

        expected = None
        if crop.default_duration_days:
            expected = sowing_date + timedelta(days=crop.default_duration_days)

        pl = Planting(
            parcel_id=parcel.id,
            crop_id=crop.id,
            sowing_date=sowing_date,
            expected_harvest_date=expected,
        )

        db.session.add(pl)
        try:
            db.session.commit()
            flash("Planting added", "success")
        except IntegrityError:
            db.session.rollback()
            flash("Unable to add planting.", "warning")

        return redirect(url_for("plantings_list"))
    
    # Delete a planting for the current user.
    @app.route("/plantings/<int:plid>/delete", methods=["POST"])
    @login_required
    def plantings_delete(plid: int):
        pl = (
            Planting.query
            .join(Parcel, Planting.parcel_id == Parcel.id)
            .filter(Planting.id == plid, Parcel.user_id == current_user.id)
            .first_or_404()
        )
        db.session.delete(pl)
        db.session.commit()
        flash("Planting deleted.", "success")
        return redirect(url_for("plantings_list"))
    
    # Edit an existing planting.
    @app.route("/plantings/<int:plid>/edit", methods=["GET", "POST"])
    @login_required
    def plantings_edit(plid: int):

        planting = (
            Planting.query
            .join(Parcel, Planting.parcel_id == Parcel.id)
            .filter(Planting.id == plid, Parcel.user_id == current_user.id)
            .first_or_404()
        )

        parcels = Parcel.query.filter_by(user_id=current_user.id).order_by(Parcel.name).all()
        crops = Crop.query.filter_by(user_id=current_user.id).order_by(Crop.name).all()

        if request.method == "POST":
            parcel_id = request.form.get("parcel_id", type=int)
            crop_id = request.form.get("crop_id", type=int)
            sowing_str = (request.form.get("sowing_date") or "").strip()
            harvest_str = (request.form.get("expected_harvest_date") or "").strip()

            parcel = Parcel.query.filter_by(id=parcel_id, user_id=current_user.id).first()
            crop = Crop.query.filter_by(id=crop_id, user_id=current_user.id).first()
            if not parcel or not crop:
                flash("Invalid parcel or crop.", "warning")
                return redirect(url_for("plantings_edit", plid=planting.id))

            try:
                sowing_date = date.fromisoformat(sowing_str) if sowing_str else None
            except Exception:
                flash("Invalid sowing date.", "warning")
                return redirect(url_for("plantings_edit", plid=planting.id))

            try:
                expected_date = date.fromisoformat(harvest_str) if harvest_str else None
            except Exception:
                expected_date = None

            planting.parcel_id = parcel.id
            planting.crop_id = crop.id
            planting.sowing_date = sowing_date
            planting.expected_harvest_date = expected_date

            try:
                db.session.commit()
                flash("Planting updated.", "success")
                return redirect(url_for("plantings_list"))
            except Exception:
                db.session.rollback()
                flash("Database error. Please try again.", "warning")
                return redirect(url_for("plantings_edit", plid=planting.id))

        return render_template(
            "planting_edit.html",
            planting=planting,
            parcels=parcels,
            crops=crops,
        )
    
    # Show recent irrigation events per parcel.
    @app.route("/irrigation")
    @login_required
    def irrigation_list():
        events = (
            db.session.query(IrrigationEvent, Parcel)
            .join(Parcel, IrrigationEvent.parcel_id == Parcel.id)
            .filter(Parcel.user_id == current_user.id)
            .order_by(IrrigationEvent.date.desc())
            .all()
        )
        parcels = Parcel.query.filter_by(user_id=current_user.id).order_by(Parcel.name.asc()).all()
        return render_template("irrigation_list.html", events=events, parcels=parcels)
    
    # Add a new irrigation event.
    @app.route("/irrigation/new", methods=["POST"])
    @login_required
    def irrigation_new():
        parcel_id = request.form.get("parcel_id", type=int)
        volume_raw = request.form.get("volume_m3")
        date_str = (request.form.get("date") or "").strip() or str(date.today())
        notes = (request.form.get("notes") or "").strip()

        parcel = Parcel.query.filter_by(id=parcel_id, user_id=current_user.id).first_or_404()

        try:
            volume = float(volume_raw) if volume_raw else 0.0
            event_date = date.fromisoformat(date_str)
        except Exception:
            flash("Invalid data.", "warning")
            return redirect(url_for("irrigation_list"))

        ev = IrrigationEvent(
            parcel_id=parcel.id,
            volume_m3=volume,
            date=event_date,
            notes=notes,
        )

        db.session.add(ev)
        try:
            db.session.commit()
            flash("Irrigation event added.", "success")
        except Exception:
            db.session.rollback()
            flash("Database error. Please try again.", "warning")

        return redirect(url_for("irrigation_list"))
    
    # Delete a irrigation event for the current user.
    @app.route("/irrigation/<int:evid>/delete", methods=["POST"])
    @login_required
    def irrigation_delete(evid: int):
        ev = (
            IrrigationEvent.query
            .join(Parcel, IrrigationEvent.parcel_id == Parcel.id)
            .filter(IrrigationEvent.id == evid, Parcel.user_id == current_user.id)
            .first_or_404()
        )
        db.session.delete(ev)
        try:
            db.session.commit()
            flash("Irrigation event deleted.", "success")
        except Exception:
            db.session.rollback()
            flash("Database error. Please try again.", "warning")

        return redirect(url_for("irrigation_list"))
    
    @app.route("/irrigation/<int:evid>/edit", methods=["GET", "POST"])
    @login_required
    def irrigation_edit(evid: int):

        ev = (
            IrrigationEvent.query
            .join(Parcel, IrrigationEvent.parcel_id == Parcel.id)
            .filter(IrrigationEvent.id == evid, Parcel.user_id == current_user.id)
            .first_or_404()
        )

        parcels = Parcel.query.filter_by(user_id=current_user.id).order_by(Parcel.name.asc()).all()

        if request.method == "POST":
            parcel_id = request.form.get("parcel_id", type=int)
            volume_raw = request.form.get("volume_m3")
            date_str = (request.form.get("date") or "").strip()
            notes = (request.form.get("notes") or "").strip()

            parcel = Parcel.query.filter_by(id=parcel_id, user_id=current_user.id).first()
            if not parcel:
                flash("Invalid parcel.", "warning")
                return redirect(url_for("irrigation_edit", evid=ev.id))

            try:
                volume = float(volume_raw) if volume_raw else 0.0
                event_date = date.fromisoformat(date_str)
            except Exception:
                flash("Invalid data.", "warning")
                return redirect(url_for("irrigation_edit", evid=ev.id))

            ev.parcel_id = parcel.id
            ev.volume_m3 = volume
            ev.date = event_date
            ev.notes = notes

            try:
                db.session.commit()
                flash("Irrigation event updated.", "success")
                return redirect(url_for("irrigation_list"))
            except Exception:
                db.session.rollback()
                flash("Database error. Please try again.", "warning")
                return redirect(url_for("irrigation_edit", evid=ev.id))

        return render_template("irrigation_edit.html", event=ev, parcels=parcels)
    
    # Overview with upcoming harvests.
    @app.route("/dashboard")
    @login_required
    def dashboard():
        upcoming = (
            db.session.query(Planting, Parcel, Crop)
            .join(Parcel, Planting.parcel_id == Parcel.id)
            .join(Crop, Planting.crop_id == Crop.id)
            .filter(Parcel.user_id == current_user.id)
            .order_by(Planting.expected_harvest_date.asc())
            .limit(10)
            .all()
        )
        parcels = Parcel.query.filter_by(user_id=current_user.id).all()

        # Retrieve and synthesize weather predictions for each parcel with location.
        wx_by_parcel = {}
        to_persist = []
        for p in parcels:
            if p.latitude is None or p.longitude is None:
                continue
            try:
                data = fetch_forecast(p.latitude, p.longitude)
                wx_by_parcel[p.id] = summarize_forecast(data)
                to_persist.append(WeatherCache(parcel_id=p.id, payload_json=json.dumps(data)))
            except Exception as e:
                wx_by_parcel[p.id]= []

        if to_persist:
            try:
                db.session.add_all(to_persist)
                db.session.commit()
            except Exception:
                db.session.rollback()
            
        return render_template("dashboard.html", upcoming=upcoming, parcels=parcels, wx_by_parcel=wx_by_parcel)
    
    # Fetch and cache the weather forecast for a given parcel.
    @app.route("/parcels/<int:pid>/weather")
    @login_required
    def parcel_weather(pid: int):
        p = Parcel.query.filter_by(id=pid, user_id=current_user.id).first_or_404()
        if p.latitude is None or p.longitude is None:
            flash("Enter latitude/longitude for this parcel.", "warning")
            return redirect(url_for("parcels_list"))
        data = fetch_forecast(p.latitude, p.longitude)
        wc = WeatherCache(parcel_id=p.id, payload_json=json.dumps(data))
        db.session.add(wc)
        db.session.commit()
        flash("The weather forecast has been updated.", "success")
        return redirect(url_for("dashboard"))
    
    return app
    

# Entry point for local development.
if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        db.create_all()
    app.run(debug=True)
