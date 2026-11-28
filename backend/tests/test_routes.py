"""Route-shape guards.

Because every router module uses ``from __future__ import annotations``, a
dependency alias that is used but not imported does not raise at import time: the
annotation stays a string and FastAPI falls back to treating the parameter as a
query parameter. That produced a real 422 on ``/dashboard/student`` and was only
caught by calling the endpoint. These tests make the whole class of mistake
visible without needing to call every route.
"""

from __future__ import annotations

from fastapi.routing import APIRoute

from app.core.deps import CurrentPrincipal
from app.main import app
from tests.conftest import auth, create_class, create_student, create_teacher, generate_and_publish, register_school

INJECTED_PARAM_NAMES = {"principal", "db", "background", "request"}


def _api_routes() -> list[APIRoute]:
    return [route for route in app.routes if isinstance(route, APIRoute)]


def test_no_dependency_is_treated_as_a_query_parameter():
    offenders: list[str] = []
    for route in _api_routes():
        for query_param in route.dependant.query_params:
            if query_param.name in INJECTED_PARAM_NAMES:
                offenders.append(f"{sorted(route.methods)} {route.path} -> '{query_param.name}'")
    assert not offenders, "Injected dependency leaked into the query string: " + "; ".join(offenders)


def test_every_route_declares_a_unique_method_and_path():
    seen: set[tuple[str, str]] = set()
    duplicates: list[str] = []
    for route in _api_routes():
        for method in route.methods:
            key = (method, route.path)
            if key in seen:
                duplicates.append(f"{method} {route.path}")
            seen.add(key)
    assert not duplicates, f"Duplicate routes: {duplicates}"


def test_openapi_schema_builds():
    schema = app.openapi()
    paths = schema["paths"]
    assert len(paths) >= 60
    # A dependency that FastAPI could not resolve shows up as a required query
    # parameter in the schema - guard against it there too.
    offenders = []
    for path, operations in paths.items():
        for method, operation in operations.items():
            for parameter in operation.get("parameters", []):
                if parameter.get("in") == "query" and parameter.get("name") in INJECTED_PARAM_NAMES:
                    offenders.append(f"{method.upper()} {path}")
    assert not offenders, f"Unresolved dependencies exposed in the schema: {offenders}"


def test_student_dashboard_returns_real_data(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"class_id": klass["id"]},
        headers=auth(teacher["token"]),
    )

    response = client.get("/api/v1/dashboard/student", headers=auth(student["token"]))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["student"]["id"] == student["student_id"]
    assert any(item["lesson_id"] == lesson["lesson_id"] for item in body["lessons"])
    assert body["recommendations"], "a learner with no data still gets a starting recommendation"


def test_staff_cannot_open_the_learner_dashboard(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    response = client.get("/api/v1/dashboard/student", headers=auth(teacher["token"]))
    assert response.status_code == 403


def test_principal_type_is_a_dependency_not_a_payload():
    """``CurrentPrincipal`` must resolve through Depends, never as an argument."""
    import typing

    origin = typing.get_origin(CurrentPrincipal)
    assert origin is not None
    metadata = typing.get_args(CurrentPrincipal)[1:]
    assert any(getattr(meta, "dependency", None) is not None for meta in metadata)
