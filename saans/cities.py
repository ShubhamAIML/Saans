"""Static geography only (names + coordinates). No air-quality values live here."""
from __future__ import annotations

import math
from typing import Any

from .cache import TTLCache

_REV_GEO_CACHE = TTLCache(ttl_seconds=3600, max_items=512)

_ALIASES = {
    "new delhi": "delhi",
    "gurgaon": "gurugram",
    "bangalore": "bengaluru",
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "poona": "pune",
    "allahabad": "prayagraj",
    "prayagraj": "prayagraj",
    "madras": "chennai",
    "trivandrum": "thiruvananthapuram",
    "cochin": "kochi",
    "baroda": "vadodara",
    "banaras": "varanasi",
    "benaras": "varanasi",
    "aurangabad": "aurangabad",
    "chhatrapati sambhajinagar": "aurangabad",
    "sas nagar": "mohali",
}

# id, display name, state, latitude, longitude, CPCB/data.gov.in city name
_RAW = [
    # --- Delhi NCR & North ---
    ("delhi", "Delhi", "Delhi", 28.6139, 77.2090, "Delhi"),
    ("noida", "Noida", "Uttar Pradesh", 28.5355, 77.3910, "Noida"),
    ("greater_noida", "Greater Noida", "Uttar Pradesh", 28.4744, 77.5040, "Greater Noida"),
    ("gurugram", "Gurugram", "Haryana", 28.4595, 77.0266, "Gurugram"),
    ("ghaziabad", "Ghaziabad", "Uttar Pradesh", 28.6692, 77.4538, "Ghaziabad"),
    ("faridabad", "Faridabad", "Haryana", 28.4089, 77.3178, "Faridabad"),
    ("meerut", "Meerut", "Uttar Pradesh", 28.9845, 77.7064, "Meerut"),
    ("sonipat", "Sonipat", "Haryana", 28.9931, 77.0151, "Sonipat"),
    ("panipat", "Panipat", "Haryana", 29.3909, 76.9635, "Panipat"),
    ("karnal", "Karnal", "Haryana", 29.6857, 76.9905, "Karnal"),
    ("rohtak", "Rohtak", "Haryana", 28.8955, 76.6066, "Rohtak"),
    ("hisar", "Hisar", "Haryana", 29.1492, 75.7217, "Hisar"),
    ("ambala", "Ambala", "Haryana", 30.3782, 76.7767, "Ambala"),
    ("chandigarh", "Chandigarh", "Chandigarh", 30.7333, 76.7794, "Chandigarh"),
    ("panchkula", "Panchkula", "Haryana", 30.6942, 76.8606, "Panchkula"),
    ("mohali", "Mohali", "Punjab", 30.7046, 76.7179, "SAS Nagar"),

    # --- Punjab ---
    ("ludhiana", "Ludhiana", "Punjab", 30.9010, 75.8573, "Ludhiana"),
    ("amritsar", "Amritsar", "Punjab", 31.6340, 74.8723, "Amritsar"),
    ("jalandhar", "Jalandhar", "Punjab", 31.3260, 75.5762, "Jalandhar"),
    ("patiala", "Patiala", "Punjab", 30.3398, 76.3869, "Patiala"),
    ("bathinda", "Bathinda", "Punjab", 30.2110, 74.9455, "Bathinda"),

    # --- Uttar Pradesh ---
    ("lucknow", "Lucknow", "Uttar Pradesh", 26.8467, 80.9462, "Lucknow"),
    ("kanpur", "Kanpur", "Uttar Pradesh", 26.4499, 80.3319, "Kanpur"),
    ("varanasi", "Varanasi", "Uttar Pradesh", 25.3176, 82.9739, "Varanasi"),
    ("prayagraj", "Prayagraj (Allahabad)", "Uttar Pradesh", 25.4358, 81.8463, "Prayagraj"),
    ("agra", "Agra", "Uttar Pradesh", 27.1767, 78.0081, "Agra"),
    ("bareilly", "Bareilly", "Uttar Pradesh", 28.3670, 79.4304, "Bareilly"),
    ("aligarh", "Aligarh", "Uttar Pradesh", 27.8974, 78.0880, "Aligarh"),
    ("moradabad", "Moradabad", "Uttar Pradesh", 28.8353, 78.7768, "Moradabad"),
    ("gorakhpur", "Gorakhpur", "Uttar Pradesh", 26.7606, 83.3732, "Gorakhpur"),
    ("saharanpur", "Saharanpur", "Uttar Pradesh", 29.9671, 77.5510, "Saharanpur"),
    ("jhansi", "Jhansi", "Uttar Pradesh", 25.4484, 78.5685, "Jhansi"),
    ("mathura", "Mathura", "Uttar Pradesh", 27.4924, 77.6737, "Mathura"),
    ("firozabad", "Firozabad", "Uttar Pradesh", 27.1593, 78.3957, "Firozabad"),
    ("ayodhya", "Ayodhya", "Uttar Pradesh", 26.7922, 82.1998, "Ayodhya"),

    # --- Rajasthan ---
    ("jaipur", "Jaipur", "Rajasthan", 26.9124, 75.7873, "Jaipur"),
    ("jodhpur", "Jodhpur", "Rajasthan", 26.2389, 73.0243, "Jodhpur"),
    ("kota", "Kota", "Rajasthan", 25.2138, 75.8648, "Kota"),
    ("bikaner", "Bikaner", "Rajasthan", 28.0229, 73.3119, "Bikaner"),
    ("ajmer", "Ajmer", "Rajasthan", 26.4499, 74.6399, "Ajmer"),
    ("udaipur", "Udaipur", "Rajasthan", 24.5854, 73.7125, "Udaipur"),
    ("bhilwara", "Bhilwara", "Rajasthan", 25.3407, 74.6313, "Bhilwara"),
    ("alwar", "Alwar", "Rajasthan", 27.5530, 76.6346, "Alwar"),
    ("sikar", "Sikar", "Rajasthan", 27.6094, 75.1398, "Sikar"),

    # --- Maharashtra & Goa ---
    ("mumbai", "Mumbai", "Maharashtra", 19.0760, 72.8777, "Mumbai"),
    ("pune", "Pune", "Maharashtra", 18.5204, 73.8567, "Pune"),
    ("nagpur", "Nagpur", "Maharashtra", 21.1458, 79.0882, "Nagpur"),
    ("thane", "Thane", "Maharashtra", 19.2183, 72.9781, "Thane"),
    ("navi_mumbai", "Navi Mumbai", "Maharashtra", 19.0330, 73.0297, "Navi Mumbai"),
    ("nashik", "Nashik", "Maharashtra", 19.9975, 73.7898, "Nashik"),
    ("aurangabad", "Chhatrapati Sambhajinagar (Aurangabad)", "Maharashtra", 19.8762, 75.3433, "Aurangabad"),
    ("solapur", "Solapur", "Maharashtra", 17.6599, 75.9064, "Solapur"),
    ("kolhapur", "Kolhapur", "Maharashtra", 16.7050, 74.2433, "Kolhapur"),
    ("amravati", "Amravati", "Maharashtra", 20.9374, 77.7796, "Amravati"),
    ("nanded", "Nanded", "Maharashtra", 19.1383, 77.3210, "Nanded"),
    ("jalgaon", "Jalgaon", "Maharashtra", 21.0077, 75.5626, "Jalgaon"),
    ("panaji", "Panaji", "Goa", 15.4909, 73.8278, "Panaji"),
    ("margao", "Margao", "Goa", 15.2832, 73.9862, "Margao"),

    # --- Gujarat ---
    ("ahmedabad", "Ahmedabad", "Gujarat", 23.0225, 72.5714, "Ahmedabad"),
    ("surat", "Surat", "Gujarat", 21.1702, 72.8311, "Surat"),
    ("vadodara", "Vadodara", "Gujarat", 22.3072, 73.1812, "Vadodara"),
    ("rajkot", "Rajkot", "Gujarat", 22.3039, 70.8022, "Rajkot"),
    ("bhavnagar", "Bhavnagar", "Gujarat", 21.7645, 72.1519, "Bhavnagar"),
    ("jamnagar", "Jamnagar", "Gujarat", 22.4707, 70.0577, "Jamnagar"),
    ("gandhinagar", "Gandhinagar", "Gujarat", 23.2156, 72.6369, "Gandhinagar"),
    ("junagadh", "Junagadh", "Gujarat", 21.5222, 70.4579, "Junagadh"),
    ("anand", "Anand", "Gujarat", 22.5645, 72.9289, "Anand"),
    ("bharuch", "Bharuch", "Gujarat", 21.7051, 72.9959, "Bharuch"),
    ("vapi", "Vapi", "Gujarat", 20.3893, 72.9106, "Vapi"),

    # --- Madhya Pradesh & Chhattisgarh ---
    ("bhopal", "Bhopal", "Madhya Pradesh", 23.2599, 77.4126, "Bhopal"),
    ("indore", "Indore", "Madhya Pradesh", 22.7196, 75.8577, "Indore"),
    ("jabalpur", "Jabalpur", "Madhya Pradesh", 23.1815, 79.9864, "Jabalpur"),
    ("gwalior", "Gwalior", "Madhya Pradesh", 26.2183, 78.1828, "Gwalior"),
    ("ujjain", "Ujjain", "Madhya Pradesh", 23.1765, 75.7885, "Ujjain"),
    ("sagar", "Sagar", "Madhya Pradesh", 23.8388, 78.7378, "Sagar"),
    ("raipur", "Raipur", "Chhattisgarh", 21.2514, 81.6296, "Raipur"),
    ("bilaspur", "Bilaspur", "Chhattisgarh", 22.0797, 82.1409, "Bilaspur"),
    ("durg_bhilai", "Bhilai-Durg", "Chhattisgarh", 21.1904, 81.2849, "Bhilai"),

    # --- Bihar & Jharkhand ---
    ("patna", "Patna", "Bihar", 25.5941, 85.1376, "Patna"),
    ("gaya", "Gaya", "Bihar", 24.7914, 85.0002, "Gaya"),
    ("bhagalpur", "Bhagalpur", "Bihar", 25.2425, 86.9842, "Bhagalpur"),
    ("muzaffarpur", "Muzaffarpur", "Bihar", 26.1209, 85.3647, "Muzaffarpur"),
    ("purnia", "Purnia", "Bihar", 25.7771, 87.4753, "Purnia"),
    ("darbhanga", "Darbhanga", "Bihar", 26.1542, 85.8918, "Darbhanga"),
    ("ranchi", "Ranchi", "Jharkhand", 23.3441, 85.3096, "Ranchi"),
    ("jamshedpur", "Jamshedpur", "Jharkhand", 22.8046, 86.2029, "Jamshedpur"),
    ("dhanbad", "Dhanbad", "Jharkhand", 23.7957, 86.4304, "Dhanbad"),
    ("bokaro", "Bokaro Steel City", "Jharkhand", 23.6693, 86.1511, "Bokaro"),

    # --- West Bengal & Odisha ---
    ("kolkata", "Kolkata", "West Bengal", 22.5726, 88.3639, "Kolkata"),
    ("howrah", "Howrah", "West Bengal", 22.5958, 88.2636, "Howrah"),
    ("asansol", "Asansol", "West Bengal", 23.6739, 86.9524, "Asansol"),
    ("siliguri", "Siliguri", "West Bengal", 26.7271, 88.3953, "Siliguri"),
    ("durgapur", "Durgapur", "West Bengal", 23.5204, 87.3119, "Durgapur"),
    ("bhubaneswar", "Bhubaneswar", "Odisha", 20.2961, 85.8245, "Bhubaneswar"),
    ("cuttack", "Cuttack", "Odisha", 20.4625, 85.8828, "Cuttack"),
    ("rourkela", "Rourkela", "Odisha", 22.2604, 84.8536, "Rourkela"),
    ("puri", "Puri", "Odisha", 19.8135, 85.8312, "Puri"),

    # --- Karnataka ---
    ("bengaluru", "Bengaluru", "Karnataka", 12.9716, 77.5946, "Bengaluru"),
    ("mysuru", "Mysuru", "Karnataka", 12.2958, 76.6394, "Mysuru"),
    ("hubballi", "Hubballi-Dharwad", "Karnataka", 15.3647, 75.1240, "Hubballi"),
    ("mangaluru", "Mangaluru", "Karnataka", 12.9141, 74.8560, "Mangaluru"),
    ("belagavi", "Belagavi", "Karnataka", 15.8497, 74.4977, "Belagavi"),
    ("davanagere", "Davanagere", "Karnataka", 14.4644, 75.9218, "Davanagere"),
    ("kalaburagi", "Kalaburagi (Gulbarga)", "Karnataka", 17.3297, 76.8343, "Kalaburagi"),
    ("shimoga", "Shivamogga (Shimoga)", "Karnataka", 13.9299, 75.5681, "Shivamogga"),

    # --- Tamil Nadu ---
    ("chennai", "Chennai", "Tamil Nadu", 13.0827, 80.2707, "Chennai"),
    ("coimbatore", "Coimbatore", "Tamil Nadu", 11.0168, 76.9558, "Coimbatore"),
    ("madurai", "Madurai", "Tamil Nadu", 9.9252, 78.1198, "Madurai"),
    ("tiruchirappalli", "Tiruchirappalli (Trichy)", "Tamil Nadu", 10.7905, 78.7047, "Tiruchirappalli"),
    ("salem", "Salem", "Tamil Nadu", 11.6643, 78.1460, "Salem"),
    ("tiruppur", "Tiruppur", "Tamil Nadu", 11.1085, 77.3411, "Tiruppur"),
    ("erode", "Erode", "Tamil Nadu", 11.3410, 77.7172, "Erode"),
    ("vellore", "Vellore", "Tamil Nadu", 12.9165, 79.1325, "Vellore"),
    ("tirunelveli", "Tirunelveli", "Tamil Nadu", 8.7139, 77.7567, "Tirunelveli"),
    ("thoothukudi", "Thoothukudi", "Tamil Nadu", 8.7642, 78.1348, "Thoothukudi"),

    # --- Telangana & Andhra Pradesh ---
    ("hyderabad", "Hyderabad", "Telangana", 17.3850, 78.4867, "Hyderabad"),
    ("warangal", "Warangal", "Telangana", 17.9689, 79.5941, "Warangal"),
    ("nizamabad", "Nizamabad", "Telangana", 18.6725, 78.0941, "Nizamabad"),
    ("karimnagar", "Karimnagar", "Telangana", 18.4386, 79.1288, "Karimnagar"),
    ("visakhapatnam", "Visakhapatnam", "Andhra Pradesh", 17.6868, 83.2185, "Visakhapatnam"),
    ("vijayawada", "Vijayawada", "Andhra Pradesh", 16.5062, 80.6480, "Vijayawada"),
    ("guntur", "Guntur", "Andhra Pradesh", 16.3067, 80.4365, "Guntur"),
    ("nellore", "Nellore", "Andhra Pradesh", 14.4426, 79.9865, "Nellore"),
    ("kurnool", "Kurnool", "Andhra Pradesh", 15.8281, 78.0373, "Kurnool"),
    ("tirupati", "Tirupati", "Andhra Pradesh", 13.6288, 79.4192, "Tirupati"),
    ("kakinada", "Kakinada", "Andhra Pradesh", 16.9891, 82.2475, "Kakinada"),

    # --- Kerala ---
    ("thiruvananthapuram", "Thiruvananthapuram", "Kerala", 8.5241, 76.9366, "Thiruvananthapuram"),
    ("kochi", "Kochi", "Kerala", 9.9312, 76.2673, "Kochi"),
    ("kozhikode", "Kozhikode", "Kerala", 11.2588, 75.7804, "Kozhikode"),
    ("thrissur", "Thrissur", "Kerala", 10.5276, 76.2144, "Thrissur"),
    ("kannur", "Kannur", "Kerala", 11.8745, 75.3704, "Kannur"),
    ("kollam", "Kollam", "Kerala", 8.8932, 76.6141, "Kollam"),

    # --- Uttarakhand & Himachal Pradesh ---
    ("dehradun", "Dehradun", "Uttarakhand", 30.3165, 78.0322, "Dehradun"),
    ("haridwar", "Haridwar", "Uttarakhand", 29.9457, 78.1642, "Haridwar"),
    ("rishikesh", "Rishikesh", "Uttarakhand", 30.0869, 78.2676, "Rishikesh"),
    ("haldwani", "Haldwani", "Uttarakhand", 29.2183, 79.5130, "Haldwani"),
    ("shimla", "Shimla", "Himachal Pradesh", 31.1048, 77.1734, "Shimla"),
    ("dharamshala", "Dharamshala", "Himachal Pradesh", 32.2190, 76.3234, "Dharamshala"),
    ("kullu_manali", "Kullu-Manali", "Himachal Pradesh", 31.9579, 77.1095, "Kullu"),

    # --- Jammu & Kashmir & Ladakh ---
    ("srinagar", "Srinagar", "Jammu and Kashmir", 34.0837, 74.7973, "Srinagar"),
    ("jammu", "Jammu", "Jammu and Kashmir", 32.7266, 74.8570, "Jammu"),
    ("leh", "Leh", "Ladakh", 34.1526, 77.5771, "Leh"),

    # --- North East ---
    ("guwahati", "Guwahati", "Assam", 26.1445, 91.7362, "Guwahati"),
    ("silchar", "Silchar", "Assam", 24.8333, 92.7789, "Silchar"),
    ("dibrugarh", "Dibrugarh", "Assam", 27.4728, 94.9120, "Dibrugarh"),
    ("shillong", "Shillong", "Meghalaya", 25.5788, 91.8933, "Shillong"),
    ("imphal", "Imphal", "Manipur", 24.8170, 93.9368, "Imphal"),
    ("agartala", "Agartala", "Tripura", 23.8315, 91.2868, "Agartala"),
    ("aizawl", "Aizawl", "Mizoram", 23.7271, 92.7176, "Aizawl"),
    ("kohima", "Kohima", "Nagaland", 25.6751, 94.1086, "Kohima"),
    ("itanagar", "Itanagar", "Arunachal Pradesh", 27.0844, 93.6053, "Itanagar"),
    ("gangtok", "Gangtok", "Sikkim", 27.3389, 88.6065, "Gangtok"),

    # --- Union Territories ---
    ("puducherry", "Puducherry", "Puducherry", 11.9416, 79.8083, "Puducherry"),
    ("port_blair", "Port Blair", "Andaman and Nicobar Islands", 11.6234, 92.7265, "Port Blair"),
]

CITIES: list[dict[str, Any]] = [
    {"id": i, "name": n, "state": s, "lat": la, "lon": lo, "cpcb_city": c}
    for i, n, s, la, lo, c in _RAW
]
_BY_ID: dict[str, dict[str, Any]] = {c["id"]: c for c in CITIES}

# Saans covers India only (programme rule + the monitoring networks we use).
INDIA_BBOX = (6.0, 38.0, 68.0, 98.0)  # lat_min, lat_max, lon_min, lon_max


def get_city(city_id: str) -> dict[str, Any] | None:
    """Return indexed city metadata dictionary by canonical city ID, or None."""
    return _BY_ID.get(city_id)


def match_city_name(name: str) -> dict[str, Any] | None:
    """Match a place display name (e.g. 'Pune, Maharashtra' or 'Delhi') to a known city."""
    base = (name or "").split(",")[0].strip().lower()
    if not base:
        return None
    alias_id = _ALIASES.get(base)
    if alias_id and alias_id in _BY_ID:
        return _BY_ID[alias_id]
    for c in CITIES:
        if str(c["name"]).lower() == base or str(c["cpcb_city"]).lower() == base or c["id"] == base:
            return c
    return None


def in_india(lat: float, lon: float) -> bool:
    """Return True if coordinates fall within India's geographic bounding box."""
    la0, la1, lo0, lo1 = INDIA_BBOX
    return la0 <= lat <= la1 and lo0 <= lon <= lo1


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_city(lat: float, lon: float, max_km: float = 400.0) -> dict[str, Any] | None:
    """Find nearest indexed Indian city within max_km for fallback station lookup."""
    best = min(CITIES, key=lambda c: haversine_km(lat, lon, float(c["lat"]), float(c["lon"])))
    return best if haversine_km(lat, lon, float(best["lat"]), float(best["lon"])) <= max_km else None


def reverse_geocode_name(lat: float, lon: float) -> str | None:
    """Resolves coordinates to real town/city name using BigDataCloud reverse lookup (cached)."""
    cache_key = (round(lat, 2), round(lon, 2))
    cached = _REV_GEO_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        from . import net
        url = "https://api.bigdatacloud.net/data/reverse-geocode-client"
        data = net.get_json(url, params={"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "localityLanguage": "en"}, timeout=3)
        if isinstance(data, dict):
            loc = data.get("locality") or data.get("city")
            sub = data.get("principalSubdivision")
            resolved = None
            if loc and sub and loc != sub:
                resolved = f"{loc}, {sub}"
            elif loc:
                resolved = loc
            elif sub:
                resolved = sub
            if resolved:
                _REV_GEO_CACHE.set(cache_key, resolved)
                return resolved
    except Exception:
        pass
    return None
