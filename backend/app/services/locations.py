"""Location master data used to complete City / State / Country on the profile.

Mirrors frontend/src/app/core/data/location-master-data.ts (the Personal
Information dropdowns), so a value set here is one the State and City
dropdowns can show. Keep the two files in sync when adding states or cities.

Main use: a resume that only says "Pune" still fills State = Maharashtra and
Country = India.
"""
import re
from typing import Any

INDIA = "India"

INDIA_CITIES_BY_STATE: dict[str, list[str]] = {
    "Andhra Pradesh": ["Visakhapatnam", "Vijayawada", "Guntur", "Nellore", "Kurnool", "Tirupati", "Rajahmundry", "Kakinada", "Kadapa", "Anantapur"],
    "Arunachal Pradesh": ["Itanagar", "Naharlagun", "Pasighat", "Tawang", "Ziro"],
    "Assam": ["Guwahati", "Silchar", "Dibrugarh", "Jorhat", "Nagaon", "Tinsukia", "Tezpur"],
    "Bihar": ["Patna", "Gaya", "Bhagalpur", "Muzaffarpur", "Darbhanga", "Purnia", "Arrah", "Begusarai"],
    "Chhattisgarh": ["Raipur", "Bhilai", "Bilaspur", "Korba", "Durg", "Rajnandgaon"],
    "Goa": ["Panaji", "Margao", "Vasco da Gama", "Mapusa", "Ponda"],
    "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot", "Bhavnagar", "Jamnagar", "Gandhinagar", "Junagadh", "Anand"],
    "Haryana": ["Faridabad", "Gurugram", "Panipat", "Ambala", "Hisar", "Rohtak", "Karnal", "Sonipat", "Yamunanagar"],
    "Himachal Pradesh": ["Shimla", "Dharamshala", "Solan", "Mandi", "Kullu", "Manali"],
    "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro", "Hazaribagh", "Deoghar"],
    "Karnataka": ["Bengaluru", "Mysuru", "Hubballi", "Mangaluru", "Belagavi", "Davanagere", "Ballari", "Shivamogga", "Tumakuru"],
    "Kerala": ["Thiruvananthapuram", "Kochi", "Kozhikode", "Thrissur", "Kollam", "Kannur", "Alappuzha", "Palakkad", "Kottayam"],
    "Madhya Pradesh": ["Bhopal", "Indore", "Jabalpur", "Gwalior", "Ujjain", "Sagar", "Dewas", "Satna", "Ratlam"],
    "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Nashik", "Thane", "Chhatrapati Sambhajinagar (Aurangabad)", "Solapur", "Kolhapur", "Amravati", "Navi Mumbai"],
    "Manipur": ["Imphal", "Thoubal", "Bishnupur", "Churachandpur"],
    "Meghalaya": ["Shillong", "Tura", "Jowai", "Nongstoin"],
    "Mizoram": ["Aizawl", "Lunglei", "Champhai", "Serchhip"],
    "Nagaland": ["Kohima", "Dimapur", "Mokokchung", "Tuensang"],
    "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Berhampur", "Sambalpur", "Puri", "Balasore"],
    "Punjab": ["Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Bathinda", "Mohali", "Pathankot"],
    "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur", "Kota", "Ajmer", "Bikaner", "Alwar", "Bhilwara", "Sikar"],
    "Sikkim": ["Gangtok", "Namchi", "Gyalshing", "Mangan"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Tirunelveli", "Erode", "Vellore", "Thoothukudi"],
    "Telangana": ["Hyderabad", "Warangal", "Nizamabad", "Karimnagar", "Khammam", "Ramagundam"],
    "Tripura": ["Agartala", "Udaipur", "Dharmanagar", "Kailashahar"],
    "Uttar Pradesh": ["Lucknow", "Kanpur", "Ghaziabad", "Agra", "Varanasi", "Meerut", "Prayagraj", "Noida", "Bareilly", "Aligarh"],
    "Uttarakhand": ["Dehradun", "Haridwar", "Roorkee", "Haldwani", "Rudrapur", "Nainital"],
    "West Bengal": ["Kolkata", "Howrah", "Durgapur", "Asansol", "Siliguri", "Kharagpur", "Malda"],
    "Andaman and Nicobar Islands": ["Port Blair"],
    "Chandigarh": ["Chandigarh"],
    "Dadra and Nagar Haveli and Daman and Diu": ["Daman", "Silvassa"],
    "Delhi": ["New Delhi", "Dwarka", "Rohini", "Saket", "Karol Bagh"],
    "Jammu and Kashmir": ["Srinagar", "Jammu", "Anantnag", "Baramulla"],
    "Ladakh": ["Leh", "Kargil"],
    "Lakshadweep": ["Kavaratti"],
    "Puducherry": ["Puducherry", "Karaikal", "Yanam", "Mahe"],
}

# Old / alternate spellings a resume commonly uses -> the name in the dropdown.
CITY_ALIASES: dict[str, str] = {
    "bangalore": "Bengaluru", "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "gurgaon": "Gurugram",
    "delhi": "New Delhi", "new delhi": "New Delhi", "delhi ncr": "New Delhi",
    "calcutta": "Kolkata",
    "madras": "Chennai",
    "mysore": "Mysuru",
    "mangalore": "Mangaluru",
    "hubli": "Hubballi",
    "belgaum": "Belagavi",
    "trivandrum": "Thiruvananthapuram",
    "cochin": "Kochi", "ernakulam": "Kochi",
    "calicut": "Kozhikode",
    "baroda": "Vadodara",
    "allahabad": "Prayagraj",
    "benares": "Varanasi", "banaras": "Varanasi",
    "trichy": "Tiruchirappalli",
    "vizag": "Visakhapatnam",
    "pondicherry": "Puducherry",
    "aurangabad": "Chhatrapati Sambhajinagar (Aurangabad)",
    "chhatrapati sambhajinagar": "Chhatrapati Sambhajinagar (Aurangabad)",
    "greater noida": "Noida",
    "secunderabad": "Hyderabad",
    "mohali": "Mohali", "sas nagar": "Mohali",
    "panjim": "Panaji",
    "gauhati": "Guwahati",
}

STATE_ALIASES: dict[str, str] = {
    "orissa": "Odisha",
    "pondicherry": "Puducherry",
    "nct of delhi": "Delhi", "new delhi": "Delhi", "delhi ncr": "Delhi",
    "j&k": "Jammu and Kashmir", "jammu & kashmir": "Jammu and Kashmir",
    "up": "Uttar Pradesh", "mp": "Madhya Pradesh", "mh": "Maharashtra", "tn": "Tamil Nadu",
    "ap": "Andhra Pradesh", "uk": "Uttarakhand", "wb": "West Bengal", "hp": "Himachal Pradesh",
    "uttaranchal": "Uttarakhand",
}

COUNTRY_ALIASES: dict[str, str] = {
    "india": INDIA, "bharat": INDIA, "in": INDIA, "ind": INDIA,
    "usa": "United States", "us": "United States", "u.s.a.": "United States", "u.s.": "United States",
    "united states of america": "United States", "america": "United States",
    "uk": "United Kingdom", "u.k.": "United Kingdom", "england": "United Kingdom", "great britain": "United Kingdom",
    "uae": "United Arab Emirates", "u.a.e.": "United Arab Emirates", "dubai": "United Arab Emirates",
}


def _key(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().strip(".,").lower())


_STATE_BY_KEY = {s.lower(): s for s in INDIA_CITIES_BY_STATE}

# city key -> (dropdown city name, state). Where a city name exists in two
# states (Udaipur), the first one listed wins.
_CITY_INDEX: dict[str, tuple[str, str]] = {}
for _state, _cities in INDIA_CITIES_BY_STATE.items():
    for _city in _cities:
        _CITY_INDEX.setdefault(_city.lower(), (_city, _state))
for _alias, _city in CITY_ALIASES.items():
    _hit = _CITY_INDEX.get(_city.lower())
    if _hit:
        _CITY_INDEX.setdefault(_alias, _hit)


def india_state(value: Any) -> str | None:
    key = _key(value)
    return _STATE_BY_KEY.get(key) or STATE_ALIASES.get(key)


def india_city(value: Any) -> tuple[str, str] | None:
    """(dropdown city name, state) for a known Indian city, else None.
    Also understands "Pune, Maharashtra" style text by trying the first part."""
    key = _key(value)
    if not key:
        return None
    hit = _CITY_INDEX.get(key)
    if hit:
        return hit
    first = _key(key.split(",")[0])
    return _CITY_INDEX.get(first)


def complete_location(personal: dict) -> dict:
    """Fills a missing state / country from the city (and country from the
    state), and normalises known spellings to the dropdown names. Never
    overrides a state or country the resume actually gave for a different
    place. Edits and returns `personal`."""
    if not isinstance(personal, dict):
        return personal

    country = COUNTRY_ALIASES.get(_key(personal.get("country")), personal.get("country") or None)
    state = personal.get("state") or None
    city = personal.get("city") or None

    known_state = india_state(state)
    if known_state and (not country or country == INDIA):
        state, country = known_state, INDIA

    hit = india_city(city)
    if hit and (not country or country == INDIA):
        city_name, city_state = hit
        if not state or state == city_state:
            city, state, country = city_name, city_state, INDIA

    personal["country"], personal["state"], personal["city"] = country, state, city
    return personal
