def format_azimuth(value: float) -> str:
    degrees = round(value) % 360
    directions = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")
    direction = directions[int((degrees + 22.5) // 45) % len(directions)]
    return f"{degrees}° {direction}"
