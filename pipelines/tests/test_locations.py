from pipelines.extract import load_locations


def test_locations_seed_is_valid():
    locations = load_locations()
    assert len(locations) == 34
    ids = [loc.location_id for loc in locations]
    assert len(set(ids)) == len(ids), "location_id bị trùng"
    for loc in locations:
        assert loc.region in {"Bac", "Trung", "Nam"}
        # Khung bao lãnh thổ đất liền Việt Nam
        assert 8.0 <= loc.latitude <= 23.5, loc
        assert 102.0 <= loc.longitude <= 110.0, loc
