import math

# Configurable prototype thresholds, in metres
PROXIMITY_RADIUS = 100
MAX_ACCURACY = 100


def valid_number(value):

    try:
        number = float(value)

        if math.isfinite(number):
            return number

    except (ValueError, TypeError):
        pass

    return None


def valid_coordinates(lat, lon):

    lat = valid_number(lat)
    lon = valid_number(lon)

    if lat is None or lon is None:
        return False

    return -90 <= lat <= 90 and -180 <= lon <= 180


def haversine(lat1, lon1, lat2, lon2):

    radius = 6371000

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)

    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * radius * math.asin(
        math.sqrt(min(1, a))
    )


def evaluate_location(payload, outlet, outlets):

    lat = valid_number(payload.get("latitude"))
    lon = valid_number(payload.get("longitude"))
    accuracy = valid_number(payload.get("accuracy"))

    result = {
        "latitude": None,
        "longitude": None,
        "accuracy": None,
        "distance": None,
        "status": "Location unavailable"
    }

    # Handle failed GPS capture
    if not valid_coordinates(lat, lon):
        return result

    result["latitude"] = lat
    result["longitude"] = lon

    outlet_lat = valid_number(outlet["Latitude"])
    outlet_lon = valid_number(outlet["Longitude"])

    # Never invent missing outlet coordinates
    if not valid_coordinates(outlet_lat, outlet_lon):

        if accuracy is not None and accuracy >= 0:
            result["accuracy"] = accuracy

        result["status"] = "Outlet not mapped"
        return result

    distance = haversine(
        lat, lon, outlet_lat, outlet_lon
    )

    result["distance"] = round(distance, 1)

    # Validate browser-reported accuracy
    if accuracy is None or accuracy < 0:

        result["status"] = "Accuracy unavailable"
        return result

    result["accuracy"] = accuracy

    if accuracy > MAX_ACCURACY:

        result["status"] = "Low GPS accuracy"
        return result

    # Check whether the position is outside expected proximity
    if distance - accuracy > PROXIMITY_RADIUS:

        result["status"] = "Outside expected proximity"
        return result

    # Consider nearby outlets, including shared coordinates
    for _, other in outlets.iterrows():

        if other["Outlet Code"] == outlet["Outlet Code"]:
            continue

        other_lat = valid_number(other["Latitude"])
        other_lon = valid_number(other["Longitude"])

        if not valid_coordinates(other_lat, other_lon):
            continue

        other_distance = haversine(
            lat, lon, other_lat, other_lon
        )

        if other_distance <= PROXIMITY_RADIUS + accuracy:

            result["status"] = "Nearby outlet ambiguity"
            return result

    # Consider uncertainty around the proximity boundary
    if distance + accuracy > PROXIMITY_RADIUS:

        result["status"] = "Location proximity uncertain"
        return result

    result["status"] = "Within expected proximity"

    return result
