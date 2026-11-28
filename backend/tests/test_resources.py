"""Resource intelligence, redistribution and verified sustainability metrics."""

from __future__ import annotations

from tests.conftest import auth, register_school


def _resource(client, token, name: str = "Basic Science JSS 2") -> dict:
    response = client.post(
        "/api/v1/resources",
        json={
            "name": name,
            "category": "textbook",
            "subject": "Science",
            "grade_level": "JSS 2",
            "unit_weight_kg": 0.6,
            "unit_value_usd": 8.0,
            "co2e_per_unit_kg": 1.2,
        },
        headers=auth(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _inventory(client, token, resource_id: str, quantity: int, needed: int) -> dict:
    response = client.post(
        "/api/v1/inventory",
        json={
            "resource_id": resource_id,
            "quantity": quantity,
            "needed_quantity": needed,
            "condition": "good",
            "location": "Main store",
            "priority": 1 if needed > quantity else 2,
        },
        headers=auth(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_shortages_and_surplus_are_derived_from_inventory(client):
    school = register_school(client)
    resource_a = _resource(client, school["token"], "Science Book A")
    resource_b = _resource(client, school["token"], "Science Book B")
    _inventory(client, school["token"], resource_a["id"], quantity=5, needed=40)
    _inventory(client, school["token"], resource_b["id"], quantity=60, needed=10)

    shortages = client.get("/api/v1/inventory/shortages", headers=auth(school["token"])).json()
    assert len(shortages) == 1
    assert shortages[0]["shortfall"] == 35

    surplus = client.get("/api/v1/inventory/surplus", headers=auth(school["token"])).json()
    assert len(surplus) == 1
    assert surplus[0]["surplus"] == 50


def test_recommendation_comes_from_real_inventory(client):
    needy = register_school(client, "Needy School")
    surplus = register_school(client, "Surplus School")
    resource = _resource(client, surplus["token"], "Shared Science Book")
    _inventory(client, surplus["token"], resource["id"], quantity=100, needed=10)
    _inventory(client, needy["token"], resource["id"], quantity=4, needed=50)

    response = client.get(
        "/api/v1/transfers/recommendations", headers=auth(needy["token"])
    )
    assert response.status_code == 200
    body = response.json()
    assert body["recommendations"], body
    best = body["recommendations"][0]
    assert best["from_school_name"] == "Surplus School"
    assert best["suggested_quantity"] == 46
    assert best["match_score"] > 0
    assert body["distance_is_estimated"] is True


def test_full_transfer_lifecycle_updates_sustainability_with_verified_data(client):
    needy = register_school(client, "Needy School")
    supplier = register_school(client, "Supplier School")
    resource = _resource(client, supplier["token"], "Lifecycle Book")
    _inventory(client, supplier["token"], resource["id"], quantity=100, needed=10)
    _inventory(client, needy["token"], resource["id"], quantity=4, needed=50)

    before = client.get("/api/v1/sustainability/summary", headers=auth(needy["token"])).json()
    assert before["verified"]["units_reused"] == 0
    assert before["verified"]["events"] == 0

    created = client.post(
        "/api/v1/transfers",
        json={
            "resource_id": resource["id"],
            "from_school_id": supplier["school_id"],
            "to_school_id": needy["school_id"],
            "quantity": 30,
            "priority": 1,
            "distance_km": 12,
        },
        headers=auth(needy["token"]),
    )
    assert created.status_code == 201, created.text
    transfer_id = created.json()["id"]
    assert created.json()["status"] == "requested"

    # Completing before approval must be refused.
    premature = client.post(f"/api/v1/transfers/{transfer_id}/complete", headers=auth(needy["token"]))
    assert premature.status_code == 409

    # Only the supplying school may approve.
    wrong = client.post(f"/api/v1/transfers/{transfer_id}/approve", headers=auth(needy["token"]))
    assert wrong.status_code == 403

    approved = client.post(f"/api/v1/transfers/{transfer_id}/approve", headers=auth(supplier["token"]))
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    # Completing without a physical verification is refused.
    unverified = client.post(f"/api/v1/transfers/{transfer_id}/complete", headers=auth(supplier["token"]))
    assert unverified.status_code == 409

    verified = client.post(f"/api/v1/transfers/{transfer_id}/verify", headers=auth(supplier["token"]))
    assert verified.status_code == 200
    assert verified.json()["status"] == "in_transit"

    completed = client.post(f"/api/v1/transfers/{transfer_id}/complete", headers=auth(supplier["token"]))
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    assert completed.json()["verified"] is True

    after = client.get("/api/v1/sustainability/summary", headers=auth(needy["token"])).json()
    assert after["verified"]["units_reused"] == 30
    assert after["verified"]["events"] == 1
    assert after["verified"]["weight_kg"] == 18.0
    assert after["verified"]["co2e_kg_avoided"] == 36.0
    assert after["verified"]["transfers_completed"] == 1

    # Stock really moved.
    supplier_stock = client.get("/api/v1/inventory", headers=auth(supplier["token"])).json()
    assert supplier_stock[0]["quantity"] == 70
    needy_stock = client.get("/api/v1/inventory", headers=auth(needy["token"])).json()
    assert needy_stock[0]["quantity"] == 34


def test_rejection_releases_reservation(client):
    needy = register_school(client, "Needy School")
    supplier = register_school(client, "Supplier School")
    resource = _resource(client, supplier["token"], "Rejected Book")
    _inventory(client, supplier["token"], resource["id"], quantity=50, needed=5)
    _inventory(client, needy["token"], resource["id"], quantity=0, needed=20)

    created = client.post(
        "/api/v1/transfers",
        json={
            "resource_id": resource["id"],
            "from_school_id": supplier["school_id"],
            "to_school_id": needy["school_id"],
            "quantity": 20,
        },
        headers=auth(needy["token"]),
    ).json()

    # Stock is only committed when the supplying school approves.
    stock = client.get("/api/v1/inventory", headers=auth(supplier["token"])).json()[0]
    assert stock["reserved_quantity"] == 0

    approved = client.post(
        f"/api/v1/transfers/{created['id']}/approve", headers=auth(supplier["token"])
    )
    assert approved.status_code == 200

    stock = client.get("/api/v1/inventory", headers=auth(supplier["token"])).json()[0]
    assert stock["reserved_quantity"] == 20

    rejected = client.post(
        f"/api/v1/transfers/{created['id']}/reject",
        json={"notes": "Stock already promised to another district"},
        headers=auth(supplier["token"]),
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    stock = client.get("/api/v1/inventory", headers=auth(supplier["token"])).json()[0]
    assert stock["reserved_quantity"] == 0


def test_cannot_transfer_more_than_available(client):
    needy = register_school(client, "Needy School")
    supplier = register_school(client, "Supplier School")
    resource = _resource(client, supplier["token"], "Scarce Book")
    _inventory(client, supplier["token"], resource["id"], quantity=5, needed=5)
    _inventory(client, needy["token"], resource["id"], quantity=0, needed=20)

    response = client.post(
        "/api/v1/transfers",
        json={
            "resource_id": resource["id"],
            "from_school_id": supplier["school_id"],
            "to_school_id": needy["school_id"],
            "quantity": 50,
        },
        headers=auth(needy["token"]),
    )
    assert response.status_code == 409


def test_teacher_cannot_touch_inventory(client):
    from tests.conftest import create_teacher

    school = register_school(client)
    teacher = create_teacher(client, school)
    resource = _resource(client, school["token"], "Teacher Invisible")
    response = client.post(
        "/api/v1/inventory",
        json={"resource_id": resource["id"], "quantity": 1, "needed_quantity": 0},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 403


def test_school_overview_reports_real_counts(client):
    from tests.conftest import create_teacher, generate_and_publish

    school = register_school(client)
    teacher = create_teacher(client, school)
    generate_and_publish(client, teacher)

    overview = client.get("/api/v1/schools/overview", headers=auth(school["token"]))
    assert overview.status_code == 200
    body = overview.json()
    assert body["counts"]["teachers"] == 1
    assert body["counts"]["published_lessons"] == 1
    assert body["counts"]["students"] == 0
