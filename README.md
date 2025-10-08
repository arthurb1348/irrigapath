# IrrigaPath

#### Video Demo: (https://youtu.be/LkzUzfZtgX0)

---

## Description

**IrrigaPath** is a Flask-based web application designed to help farmers and growers plan, track, and optimize their fields and irrigation schedules.  
I wanted this project to serve as a bridge between my past experience as an agricultural worker and my future career in computer science.  
It combines parcel management, crop planning, planting tracking, irrigation logging, and local weather forecasting into a single simple interface.

### Main Features  
- **User authentication:** Each user has their own secure account; data isolation is enforced per user.  
- **Parcel management:** Add, edit, and delete fields with name, latitude, longitude, and area.  
- **Crop catalog:** Create and customize crops with default growth duration (in days).  
- **Plantings:** Record sowing events that link a crop to a parcel and automatically calculate an expected harvest date.  
- **Irrigation events:** Log irrigation volumes, dates, and notes for each parcel.  
- **Weather dashboard:** Retrieve and display short-term forecasts per parcel using geographic coordinates.  
- **Interactive map:** Use Leaflet to pick or adjust a parcel’s location directly on a map modal.  
- **Clean and minimal design:** Built with Bootstrap and Jinja templates for readability and clarity.

---

## Design and Technical Choices


### User data isolation  
Every query filters by `user_id = current_user.id`, or joins via the `Parcel` table for related entities (like `Planting` or `IrrigationEvent`).  
This ensures users cannot access or modify others’ data.

### Validation and error handling  
Inputs are sanitized using small utility functions like `to_float()` and `to_pos_int()`.  
Conversions (dates, floats, ints) are wrapped in `try/except`, and all database commits are secured with rollback logic on failure.  
`flash()` messages inform the user of validation errors or successful operations.  

### Weather caching  
Weather data is fetched per parcel and stored as JSON in the `WeatherCache` table.  
A single `db.session.commit()` is performed after all fetches to optimize database writes.

### Map integration  
The app integrates **Leaflet** within modals on the parcel pages, allowing users to drop or move markers interactively.  
Coordinates are auto-filled into the input fields, ensuring usability and visual context.

### Expected harvest calculation
When adding a planting, if the selected crop defines a default growth duration, the system automatically computes the expected harvest date (`sowing_date + duration_days`).

### Security  
The app uses **Flask-Login** for session management and password hashing via Werkzeug.  
All forms are CSRF-protected by Flask’s session key, and unauthorized users are redirected to the login page.

### Database cascade relationship  
When deleting a parcel also cascades to its plantings and irrigation events.  
Deleting a crop also cascades to its plantings.  

---

## Project Structure  
.  
├── .gitignore **Git ignore rules (venv, cache, instance files)**  
├── app.py **Main Flask application (routes, configuration, and app factory)**  
├── instance **Contains the SQLite database and other runtime files**  
│   └── irrigapath.db  
├── models.py **SQLAlchemy models: User, Parcel, Crop, Planting, IrrigationEvent, WeatherCache**  
├── pytest.ini **Pytest configuration (test discovery and options)**  
├── README.md **Project documentation and description**  
├── requirements-dev.in **Input list of development dependencies (before freeze)**  
├── requirements-dev.txt **Pinned development dependencies (pytest, coverage, etc.)**  
├── requirements.in **Input list of main dependencies (for pip-compile)**  
├── requirements.txt **Final locked main dependencies (Flask, SQLAlchemy, Flask-Login, etc.)**  
├── static **Static assets (CSS, JS, images)**  
│   ├── css **Custom stylesheets**  
│   └── img **Images or icons**  
├── templates **Jinja2 HTML templates**  
│   ├── auth_login.html  
│   ├── auth_register.html  
│   ├── base.html  
│   ├── crop_edit.html  
│   ├── crops_list.html  
│   ├── dashboard.html  
│   ├── index.html  
│   ├── irrigation_edit.html  
│   ├── irrigation_list.html  
│   ├── parcel_edit.html  
│   ├── parcels_list.html  
│   ├── planting_edit.html  
│   └── plantings_list.html  
├── tests **Unit and integration tests**  
│   ├── conftest.py **Shared fixtures (test app and test database setup)**  
│   └── test_weather.py **Weather API test**  
└── weather.py **Weather API client (fetch_forecast and helper functions)**

---

## How to Run the Application Locally  

### 1. Activate the virtual environment

source .venv/bin/activate

### 2. Install dependencies

pip install -r requirements.txt

### 3. Set environment variables

export FLASK_APP=app.py  
export FLASK_ENV=development

### 4. Run the app

flask run

---

## Possible Future Improvements

- Add pagination for large datasets.

- Display a map showing all parcels at once.

- Visualize irrigation vs rainfall data.

- Refine weather caching (store only recent results).

- Refactor with Blueprints and WTForms.

- Add automated tests with pytest.

---

## Acknowledgments

This project was created as the final project for CS50x.  
It represents the knowledge gained in Python, Flask, SQL, and web development — applied to a concrete, meaningful idea that connects agriculture and technology.

Special thanks to Harvard’s CS50 staff for creating such an inspiring learning experience.  
I also acknowledge the use of ChatGPT as a coding assistant for generating explanations, structure ideas, and small code snippets.  
All architecture, integration, debugging, and final implementation were done manually to ensure full understanding of every line of code.

---

(c) 2025 – IrrigaPath by Arthur – built for CS50x final project.