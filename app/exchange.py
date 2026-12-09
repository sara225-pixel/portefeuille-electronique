import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv


load_dotenv()
FALLBACK_PATH = Path(os.getenv("EXCHANGE_FALLBACK_PATH", "data/exchange_rates.json"))
API_URL = "https://open.er-api.com/v6/latest/EUR"


def get_exchange_rate(source: str, destination: str) -> float:
    source = source.upper()
    destination = destination.upper()
    if source == destination:
        return 1.0

    try:
        response = requests.get(API_URL, timeout=4)
        response.raise_for_status()
        payload = response.json()
        eur_rates = payload["rates"]
        rate = float(eur_rates[destination]) / float(eur_rates[source])
        if rate <= 0:
            raise ValueError("Taux invalide")
        return rate
    except (requests.RequestException, KeyError, TypeError, ValueError, json.JSONDecodeError):
        if not FALLBACK_PATH.exists():
            raise RuntimeError("API indisponible et fichier de secours absent.")
        with FALLBACK_PATH.open("r", encoding="utf-8") as file:
            rates = json.load(file)["rates"]
        try:
            return float(rates[destination]) / float(rates[source])
        except (KeyError, TypeError, ZeroDivisionError) as error:
            raise RuntimeError("Taux de change indisponible.") from error
