"""School resource inventory, redistribution and sustainability reporting."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import select

from app.core.deps import AdminOnly, DbSession, TeacherOrAdmin
from app.core.errors import Forbidden, NotFound
from app.core.security import utcnow
from app.models.identity import School
from app.models.resource import Inventory, Resource, ResourceTransfer, SustainabilityEvent
from app.schemas.platform import InventoryUpdate, InventoryUpsert, ResourceCreate, TransferCreate, TransferDecision
from app.services import audit, resources as service
from app.services import serializers

router = APIRouter(tags=["resources"])


@router.get("/resources")
def list_resources(
    db: DbSession,
    principal: TeacherOrAdmin,
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=40)] = None,
) -> list[dict]:
    query = select(Resource)
    if search:
        query = query.where(Resource.name.ilike(f"%{search}%"))
    if category:
        query = query.where(Resource.category == category)
    rows = db.scalars(query.order_by(Resource.name).limit(200)).all()
    return [serializers.resource_out(r) for r in rows]


@router.post("/resources", status_code=status.HTTP_201_CREATED)
def create_resource(payload: ResourceCreate, principal: AdminOnly, db: DbSession) -> dict:
    resource = Resource(**payload.model_dump())
    db.add(resource)
    db.flush()
    return serializers.resource_out(resource)


# ------------------------------------------------------------------ inventory
@router.get("/inventory")
def list_inventory(principal: AdminOnly, db: DbSession) -> list[dict]:
    rows = db.execute(
        select(Inventory, Resource)
        .join(Resource, Resource.id == Inventory.resource_id)
        .where(Inventory.school_id == principal.school_id_required)
        .order_by(Resource.name)
    ).all()
    return [serializers.inventory_out(inv, res) for inv, res in rows]


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
def upsert_inventory(payload: InventoryUpsert, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    resource = db.get(Resource, payload.resource_id)
    if resource is None:
        raise NotFound("Resource not found")
    existing = db.scalar(
        select(Inventory).where(
            Inventory.school_id == principal.school_id_required,
            Inventory.resource_id == payload.resource_id,
            Inventory.condition == payload.condition,
        )
    )
    if existing:
        existing.quantity = payload.quantity
        existing.needed_quantity = payload.needed_quantity
        existing.location = payload.location
        existing.reorder_level = payload.reorder_level
        existing.priority = payload.priority
        existing.notes = payload.notes
        existing.last_counted_at = utcnow()
        item = existing
    else:
        item = Inventory(
            school_id=principal.school_id_required,
            resource_id=payload.resource_id,
            quantity=payload.quantity,
            needed_quantity=payload.needed_quantity,
            condition=payload.condition,
            location=payload.location,
            reorder_level=payload.reorder_level,
            priority=payload.priority,
            notes=payload.notes,
            last_counted_at=utcnow(),
        )
        db.add(item)
    db.flush()
    audit.record(
        db,
        action="inventory.upserted",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        entity_type="inventory",
        entity_id=str(item.id),
        metadata={"resource": resource.name, "quantity": item.quantity, "needed": item.needed_quantity},
        request=request,
    )
    return serializers.inventory_out(item, resource)


@router.patch("/inventory/{inventory_id}")
def update_inventory(inventory_id: uuid.UUID, payload: InventoryUpdate, principal: AdminOnly, db: DbSession) -> dict:
    item = db.get(Inventory, inventory_id)
    if item is None or item.school_id != principal.school_id_required:
        raise NotFound("Inventory line not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(item, field, value)
    item.last_counted_at = utcnow()
    db.flush()
    return serializers.inventory_out(item, db.get(Resource, item.resource_id))


@router.get("/inventory/shortages")
def shortages(principal: AdminOnly, db: DbSession) -> list[dict]:
    return service.shortage_lines(db, principal.school_id_required)


@router.get("/inventory/surplus")
def surplus(principal: AdminOnly, db: DbSession) -> list[dict]:
    return service.surplus_lines(db, principal.school_id_required)


# ------------------------------------------------------------------ transfers
@router.get("/transfers")
def list_transfers(
    principal: AdminOnly,
    db: DbSession,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[dict]:
    query = select(ResourceTransfer).where(
        (ResourceTransfer.school_id == principal.school_id_required)
        | (ResourceTransfer.to_school_id == principal.school_id_required)
    )
    if status_filter:
        query = query.where(ResourceTransfer.status == status_filter)
    transfers = db.scalars(query.order_by(ResourceTransfer.created_at.desc()).limit(100)).all()

    school_ids = {t.from_school_id for t in transfers} | {t.to_school_id for t in transfers}
    names = {
        str(s.id): s.name for s in db.scalars(select(School).where(School.id.in_(school_ids))).all()
    } if school_ids else {}
    resources = {
        r.id: r for r in db.scalars(select(Resource).where(Resource.id.in_([t.resource_id for t in transfers]))).all()
    } if transfers else {}

    return [
        serializers.transfer_out(t, resources.get(t.resource_id), names) for t in transfers
    ]


@router.get("/transfers/recommendations")
def recommendations(
    principal: AdminOnly,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict:
    rows = service.recommendations(db, requesting_school_id=principal.school_id_required, limit=limit)
    return {
        "requesting_school_id": str(principal.school_id_required),
        "distance_is_estimated": True,
        "recommendations": rows,
        "note": (
            "Matched on shortfall coverage, distance, condition and urgency. "
            "ATHENA never moves resources automatically: a school administrator approves every transfer."
        ),
    }


@router.post("/transfers", status_code=status.HTTP_201_CREATED)
def create_transfer(payload: TransferCreate, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    to_school = payload.to_school_id or principal.school_id_required
    from_school = payload.from_school_id
    if from_school is None:
        raise NotFound("from_school_id is required for a transfer request")
    transfer = service.create_transfer(
        db,
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        resource_id=payload.resource_id,
        from_school_id=from_school,
        to_school_id=to_school,
        quantity=payload.quantity,
        priority=payload.priority,
        distance_km=payload.distance_km,
        transport_mode=payload.transport_mode,
        rationale=payload.rationale,
    )
    audit.record(
        db,
        action="transfer.requested",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        entity_type="resource_transfer",
        entity_id=str(transfer.id),
        metadata={"quantity": payload.quantity, "from": str(from_school), "to": str(to_school)},
        request=request,
    )
    return serializers.transfer_out(transfer, db.get(Resource, transfer.resource_id))


@router.post("/transfers/{transfer_id}/approve")
def approve_transfer(transfer_id: uuid.UUID, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    transfer = db.get(ResourceTransfer, transfer_id)
    if transfer is None or transfer.from_school_id != principal.school_id_required:
        raise Forbidden("Only the supplying school can approve this transfer")
    service.approve(db, transfer=transfer, actor_id=principal.user_id)
    audit.record(
        db,
        action="transfer.approved",
        school_id=transfer.school_id,
        actor_id=principal.user_id,
        entity_type="resource_transfer",
        entity_id=str(transfer.id),
        request=request,
    )
    return serializers.transfer_out(transfer, db.get(Resource, transfer.resource_id))


@router.post("/transfers/{transfer_id}/reject")
def reject_transfer(
    transfer_id: uuid.UUID, payload: TransferDecision, request: Request, principal: AdminOnly, db: DbSession
) -> dict:
    transfer = db.get(ResourceTransfer, transfer_id)
    if transfer is None or transfer.from_school_id != principal.school_id_required:
        raise Forbidden("Only the supplying school can reject this transfer")
    service.reject(db, transfer=transfer, actor_id=principal.user_id, reason=payload.notes)
    audit.record(
        db,
        action="transfer.rejected",
        school_id=transfer.school_id,
        actor_id=principal.user_id,
        entity_type="resource_transfer",
        entity_id=str(transfer.id),
        metadata={"reason": payload.notes},
        request=request,
    )
    return serializers.transfer_out(transfer, db.get(Resource, transfer.resource_id))


@router.post("/transfers/{transfer_id}/verify")
def verify_transfer(transfer_id: uuid.UUID, principal: AdminOnly, db: DbSession) -> dict:
    transfer = db.get(ResourceTransfer, transfer_id)
    if transfer is None or principal.school_id_required not in {
        transfer.from_school_id,
        transfer.to_school_id,
    }:
        raise NotFound("Transfer not found")
    service.verify(db, transfer=transfer, actor_id=principal.user_id)
    return serializers.transfer_out(transfer, db.get(Resource, transfer.resource_id))


@router.post("/transfers/{transfer_id}/complete")
def complete_transfer(transfer_id: uuid.UUID, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    transfer = db.get(ResourceTransfer, transfer_id)
    if transfer is None or principal.school_id_required not in {
        transfer.from_school_id,
        transfer.to_school_id,
    }:
        raise NotFound("Transfer not found")
    service.complete(db, transfer=transfer, actor_id=principal.user_id)
    audit.record(
        db,
        action="transfer.completed",
        school_id=transfer.school_id,
        actor_id=principal.user_id,
        entity_type="resource_transfer",
        entity_id=str(transfer.id),
        metadata={"quantity": transfer.quantity},
        request=request,
    )
    return serializers.transfer_out(transfer, db.get(Resource, transfer.resource_id))


# -------------------------------------------------------------- sustainability
@router.get("/sustainability/summary")
def sustainability_summary(principal: AdminOnly, db: DbSession) -> dict:
    return service.sustainability_summary(db, principal.school_id_required)


@router.get("/sustainability/events")
def sustainability_events(
    principal: AdminOnly,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict]:
    rows = db.scalars(
        select(SustainabilityEvent)
        .where(SustainabilityEvent.school_id == principal.school_id_required)
        .order_by(SustainabilityEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [serializers.sustainability_out(e) for e in rows]
