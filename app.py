from __future__ import annotations
from datetime import date, timedelta, timezone
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from models import db, User, Parcel, Crop, Planting, IrrigationEvent, WeatherCache
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from weather import fetch_forecast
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
    
    # Create the tables and insert 3 default cultures.
    with app.app_context():
        db.create_all()
        if not Crop.query.first():
            db.session.add_all([
                Crop(name="Wheat", default_duration_days=120),
                Crop(name="Corn", default_duration_days=110),
                Crop(name="Sunflower", default_duration_days=100),
            ])
            db.session.commit()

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
                flash("Provide Email and Password.")
                return redirect(url_for("register"))
            
            if password != password2:
                flash("Password and Confirmation must be the same.")
                return redirect(url_for("register"))
            
            if User.query.filter_by(email=email).first():
                flash("The user already exists.")
                return redirect(url_for("register"))
            
            user = User(email=email)

            if hasattr(user, "set_password"):
                user.set_password(password)
            else:
                user.password_hash = generate_password_hash(password)
    
            db.session.add(user)
            db.session.commit()

            login_user(user)
            flash("Welcome, your account was created.")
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
                flash("User doesn't exist.")
                return redirect(url_for("login"))

            ok = user.check_password(password) if hasattr(user, "check_password") \
                else check_password_hash(user.password_hash, password)

            if not ok:
                flash("Incorrect password.")
                return redirect(url_for("login"))

            login_user(user, remember=True)
            flash("Connected.")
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
        parcels = Parcel.query.filter_by(user_id=current_user.id).all()
        return render_template("parcels_list.html", parcels=parcels)
    
    # Create a new parcel for the current user.
    @app.route("/parcels/new", methods=["POST"])
    @login_required
    def parcels_new():
        name = request.form.get("name")
        lat = request.form.get("latitude")
        lon = request.form.get("longitude")
        area = request.form.get("area_ha")
        p = Parcel(
            user_id=current_user.id,
            name=name,
            latitude=float(lat) if lat else None,
            longitude=float(lon) if lon else None,
            area_ha=float(area) if area else None,
        )
        db.session.add(p)
        db.session.commit()
        flash("Parcel added.")
        return redirect(url_for("parcels_list"))
    
    # Delete a parcel for the current user.
    @app.route("/parcels/<int:pid>/delete", methods=["POST"])
    @login_required
    def parcels_delete(pid: int):
        p = Parcel.query.filter_by(id=pid, user_id=current_user.id).first_or_404()
        db.session.delete(p)
        db.session.commit()
        flash("Parcel deleted.")
        return redirect(url_for("parcels_list"))
    
    # List user's crops.
    @app.route("/crops")
    @login_required
    def crops_list():
        crops = Crop.query.order_by(Crop.name).all()
        return render_template("crops_list.html", crops=crops)
    
    # Create a new crop for the current user.
    @app.route("/crops/new", methods=["POST"])
    @login_required
    def crops_new():
        name = request.form.get("name")
        duration = request.form.get("duration")
        c = Crop(name=name, default_duration_days=int(duration) if duration else None)
        db.session.add(c)
        db.session.commit()
        flash("Crop added.")
        return redirect(url_for("crops_list"))
    
    # List user's plantings with their parcel and crop.
    @app.route("/plantings")
    @login_required
    def plantings_list():
        plantings = (
            db.session.query(Planting, Parcel, Crop)
            .join(Parcel, Planting.parcel_id == Parcel.id)
            .join(Crop, Planting.crop_id == Crop.id)
            .filter(Parcel.user_id == current_user.id)
            .all()
        )
        parcels = Parcel.query.filter_by(user_id=current_user.id).all()
        crops = Crop.query.order_by(Crop.name).all()
        return render_template("plantings_list.html", plantings=plantings, parcels=parcels, crops=crops)
    
    # Add a new planting, with expected harvest date.
    @app.route("/plantings/new", methods=["POST"])
    @login_required
    def plantings_new():
        parcel_id = int(request.form.get("parcel_id"))
        crop_id = int(request.form.get("crop_id"))
        sowing_date = request.form.get("sowing_date")
        crop = db.session.get(Crop, crop_id)
        expected = None
        if crop and crop.default_duration_days:
            expected = date.fromisoformat(sowing_date) + timedelta(days=crop.default_duration_days)
        pl = Planting(
            parcel_id=parcel_id,
            crop_id=crop_id,
            sowing_date=date.fromisoformat(sowing_date),
            expected_harvest_date=expected,
        )
        db.session.add(pl)
        db.session.commit()
        flash("Planting added.")
        return redirect(url_for("plantings_list"))
    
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
        parcels = Parcel.query.filter_by(user_id=current_user.id).all()
        return render_template("irrigation_list.html", events=events, parcels=parcels)
    
    # Add a new irrigation event.
    @app.route("/irrigation/new", methods=["POST"])
    @login_required
    def irrigation_new():
        parcel_id = int(request.form.get("parcel_id"))
        volume = float(request.form.get("volume_m3"))
        date_str = request.form.get("date") or str(date.today())
        ev = IrrigationEvent(
            parcel_id=parcel_id,
            volume_m3=volume,
            date=date.fromisoformat(date_str),
            notes=request.form.get("notes"),
        )
        db.session.add(ev)
        db.session.commit()
        flash("Irrigation added")
        return redirect(url_for("irrigation_list"))
    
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
        for p in parcels:
            if p.latitude is None or p.longitude is None:
                continue
            try:
                data = fetch_forecast(p.latitude, p.longitude)
                wx_by_parcel[p.id] = summarize_forecast(data)
                db. session.add(WeatherCache(parcel_id=p.id, payload_json=json.dumps(data)))
                db.session.commit()
            except Exception as e:
                wx_by_parcel[p.id]= []
            
        return render_template("dashboard.html", upcoming=upcoming, parcels=parcels, wx_by_parcel=wx_by_parcel)
    
    # Fetch and cache the weather forecast for a given parcel.
    @app.route("/parcels/<int:pid>/weather")
    @login_required
    def parcel_weather(pid: int):
        p = Parcel.query.filter_by(id=pid, user_id=current_user.id).first_or_404()
        if p.latitude is None or p.longitude is None:
            flash("Enter latitude/longitude for this parcel.")
            return redirect(url_for("parcels_list"))
        data = fetch_forecast(p.latitude, p.longitude)
        wc = WeatherCache(parcel_id=p.id, payload_json=json.dumps(data))
        db.session.add(wc)
        db.session.commit()
        flash("The weather forecast has been updated.")
        return redirect(url_for("dashboard"))
    
    return app
    

# Entry point for local development.
if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        db.create_all()
    app.run(debug=True)
