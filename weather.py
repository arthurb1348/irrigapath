import requests

# weather.py uses HTTP requests library to call open meteo API.

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# Get 7 days of weather forecasts, taking the plot location as input, and return a JSON containing relevant daily and hourly data.
def fetch_forecast(lat : float, lon : float) -> dict:
    
    # Check for valid location.
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation,relative_humidity_2m,et0_fao_evapotranspiration",
        "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min",
        "forecast_days": 7,
        "timezone": "auto",
    }
      
    r = requests.get(OPEN_METEO_URL, params=params, timeout=20)
    r.raise_for_status()
    return r.json()
