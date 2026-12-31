"""Automated tests for parsing, DE/EN mapping, normalization, and validation."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

SCHEMA_FIELDS = [
    {"field_name": "company_name", "data_type": "string", "is_required": True},
    {"field_name": "contact_person", "data_type": "string", "is_required": True},
    {"field_name": "email", "data_type": "email", "is_required": True, "is_unique": True},
    {"field_name": "employee_count", "data_type": "integer", "is_required": False},
    {"field_name": "certification_expiry", "data_type": "date", "is_required": False},
]


def test_health() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_parse_csv_and_map_german_headers() -> None:
    csv_data = (
        b"Firmenname,Ansprechpartner,E-Mail,Mitarbeiteranzahl\n"
        b"Bauer Tiefbau GmbH,Jonas Weber,J.WEBER@BAUER.DE,42\n"
    )
    parse_res = client.post("/parse", files={"file": ("subcontractors.csv", csv_data, "text/csv")})
    assert parse_res.status_code == 200
    body = parse_res.json()
    assert body["total_rows"] == 1
    assert body["headers"] == ["Firmenname", "Ansprechpartner", "E-Mail", "Mitarbeiteranzahl"]

    map_res = client.post(
        "/map",
        json={"source_columns": body["headers"], "target_fields": SCHEMA_FIELDS},
    )
    assert map_res.status_code == 200
    suggestions = {s["source_column"]: s["target_field"] for s in map_res.json()["suggestions"]}
    assert suggestions == {
        "Firmenname": "company_name",
        "Ansprechpartner": "contact_person",
        "E-Mail": "email",
        "Mitarbeiteranzahl": "employee_count",
    }


def test_validate_normalization_errors_and_duplicates() -> None:
    rows = [
        {
            "Firmenname": "  Bauer GmbH ",
            "Ansprechpartner": "Jonas",
            "E-Mail": "J.WEBER@BAUER.DE",
            "Mitarbeiteranzahl": "42",
            "Ablauf": "30.06.2027",
        },
        {
            "Firmenname": "Bauer Clone",
            "Ansprechpartner": "Anna",
            "E-Mail": "j.weber@bauer.de",
            "Mitarbeiteranzahl": "abc",
            "Ablauf": "not-a-date",
        },
    ]
    mappings = {
        "Firmenname": "company_name",
        "Ansprechpartner": "contact_person",
        "E-Mail": "email",
        "Mitarbeiteranzahl": "employee_count",
        "Ablauf": "certification_expiry",
    }
    res = client.post(
        "/validate",
        json={"rows": rows, "mappings": mappings, "schema_fields": SCHEMA_FIELDS},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["valid_rows"] == 1
    assert data["failed_rows"] == 1
    assert data["records"][0]["transformed_data"]["email"] == "j.weber@bauer.de"
    assert data["records"][0]["transformed_data"]["certification_expiry"] == "2027-06-30"
    error_codes = {e["error_code"] for e in data["errors"]}
    assert error_codes == {"DUPLICATE_VALUE", "INVALID_NUMBER", "INVALID_DATE"}


def test_reject_malformed_json() -> None:
    res = client.post("/parse", files={"file": ("bad.json", b"{not valid", "application/json")})
    assert res.status_code == 400
    assert "Invalid JSON" in res.json()["detail"]
