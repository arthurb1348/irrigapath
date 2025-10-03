import pytest
import requests
from weather import fetch_forecast, OPEN_METEO_URL

# Allows you to test weather.py without calling the Open-Meteo API.

def test_fetch_forecast_success(mocker):
    # Must return JSON if API return 200.
    fake_payload = {
        "hourly": {"time": ["2025-09-25T00:00"]},
        "daily": {"time": ["2025-09-25"],}
    }

    class FakeResponse:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return fake_payload
        
    get_spy = mocker.patch("weather.requests.get", return_value=FakeResponse())

    lat, lon = 48.8566, 2.3522
    out = fetch_forecast(lat, lon)

    assert out == fake_payload
    # Check requests.get call.
    get_spy.assert_called_once()
    args, kwargs = get_spy.call_args
    assert args[0] == OPEN_METEO_URL
    assert kwargs["timeout"] == 20
    params = kwargs["params"]
    assert params["latitude"] == lat
    assert params["longitude"] == lon
    assert "daily" in params and "hourly" in params

def test_fetch_forecast_invalid_coords():
    # Must raise ValueError if invalid location.
    with pytest.raises(ValueError):
        fetch_forecast(200, 0)
    with pytest.raises(ValueError):
        fetch_forecast(0, 400)

def test_fetch_forecast_http_error(mocker):
    # Must raise an HTTPError if the API returns 4xx/5xx.
    class FakeResponse:
        def raise_for_status(self):
            raise requests.HTTPError("500 Server Error")
        
    mocker.patch("weather.requests.get", return_value=FakeResponse())

    with pytest.raises(requests.HTTPError):
        fetch_forecast(48.0, 2.0)

def test_fetch_forecast_timeout(mocker):
    # Must raise timeout if the query exceeds the deadline.
    mocker.patch("weather.requests.get", side_effect=requests.Timeout("Took too long"))
    with pytest.raises(requests.Timeout):
        fetch_forecast(48.0, 2.0)