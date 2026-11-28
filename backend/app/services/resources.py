"""Resource matching, transfers and sustainability accounting."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.db import session_scope
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.models.base import TransferStatus
from app.models.identity import School
from app.models.resource import Inventory, Resource, ResourceTransfer, SustainabilityEvent

CONDITION_SCORE = {"new": 1.0, "good": 0.85, "fair": 0.6, "poor": 0.3}
SURPLUS_THRESHOLD = 10


def shortage_lines(db: Session, school_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(Inventory, Resource)
        .join(Resource, Resource.id == Inventory.resource_id)
        .where(Inventory.school_id == school_id, Inventory.needed_quantity > Inventory.quantity)
        .order_by(Inventory.priority)
    ).all()
    return [
        {
            "inventory_id": str(inv.id),
            "resource_id": str(res.id),
            "resource_name": res.name,
            "category": res.category,
            "quantity": inv.quantity,
            "needed_quantity": inv.needed_quantity,
            "shortfall": inv.needed_quantity - inv.quantity,
            "priority": inv.priority,
            "condition": inv.condition,
        }
        for inv, res in rows
    ]


def surplus_lines(db: Session, school_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(Inventory, Resource)
        .join(Resource, Resource.id == Inventory.resource_id)
        .where(Inventory.school_id == school_id)
    ).all()
    out: list[dict] = []
    for inv, res in rows:
        available = inv.quantity - inv.reserved_quantity - inv.needed_quantity
        if available >= SURPLUS_THRESHOLD:
            out.append(
                {
                    "inventory_id": str(inv.id),
                    "resource_id": str(res.id),
                    "resource_name": res.name,
                    "category": res.category,
                    "quantity": inv.quantity,
                    "needed_quantity": inv.needed_quantity,
                    "surplus": available,
                    "condition": inv.condition,
                    "location": inv.location,
                }
            )
    return sorted(out, key=lambda r: r["surplus"], reverse=True)


def _score(
    *,
    shortfall: int,
    available: int,
    condition: str,
    priority: int,
    distance_km: float,
) -> tuple[float, dict]:
    coverage = min(1.0, available / max(1, shortfall))
    proximity = max(0.0, 1.0 - min(1.0, distance_km / 200.0))
    quality = CONDITION_SCORE.get(condition, 0.5)
    urgency = (4 - priority) / 3
    score = 0.40 * coverage + 0.25 * proximity + 0.20 * quality + 0.15 * urgency
    return round(score, 4), {
        "coverage": round(coverage, 3),
        "proximity": round(proximity, 3),
        "condition": round(quality, 3),
        "urgency": round(urgency, 3),
    }


def recommendations(db: Session, *, requesting_school_id: uuid.UUID, limit: int = 10) -> list[dict]:
    """Match this school's shortages against other schools' surplus.

    Cross-tenant inventory is read in a dedicated, explicitly platform-scoped
    session. Only aggregate stock data crosses the tenant boundary - never
    learner data.
    """
    with session_scope(is_platform_admin=True) as admin_db:
        shortages = shortage_lines(admin_db, requesting_school_id)
        if not shortages:
            return []
        surplus_rows = []
        for line in shortages:
            rows = admin_db.execute(
                select(Inventory, Resource, School)
                .join(Resource, Resource.id == Inventory.resource_id)
                .join(School, School.id == Inventory.school_id)
                .where(
                    Inventory.resource_id == uuid.UUID(line["resource_id"]),
                    Inventory.school_id != requesting_school_id,
                )
            ).all()
            for inv, res, school in rows:
                available = inv.quantity - inv.reserved_quantity - inv.needed_quantity
                if available < 1:
                    continue
                distance = _estimate_distance(admin_db, requesting_school_id, school.id)
                score, factors = _score(
                    shortfall=line["shortfall"],
                    available=available,
                    condition=inv.condition,
                    priority=line["priority"],
                    distance_km=distance,
                )
                surplus_rows.append(
                    {
                        "resource_id": line["resource_id"],
                        "resource_name": line["resource_name"],
                        "requesting_school_id": str(requesting_school_id),
                        "from_school_id": str(school.id),
                        "from_school_name": school.name,
                        "available": available,
                        "suggested_quantity": min(available, line["shortfall"]),
                        "shortfall": line["shortfall"],
                        "condition": inv.condition,
                        "priority": line["priority"],
                        "distance_km": distance,
                        "match_score": score,
                        "match_factors": factors,
                    }
                )
    deduped: dict[tuple[str, str], dict] = {}
    for row in surplus_rows:
        key = (row["resource_id"], row["from_school_id"])
        if key not in deduped or row["match_score"] > deduped[key]["match_score"]:
            deduped[key] = row
    return sorted(deduped.values(), key=lambda r: r["match_score"], reverse=True)[:limit]


def _estimate_distance(db: Session, a: uuid.UUID, b: uuid.UUID) -> float:
    """No geocoding is configured, so distance is estimated from region equality.

    The value is labelled ``estimated`` in the API; a deployment can plug a real
    routing lookup into this single function.
    """
    sa = db.get(School, a)
    sb = db.get(School, b)
    if sa and sb:
        if sa.region and sa.region == sb.region:
            return 15.0
        if sa.country == sb.country:
            return 120.0
    return 400.0


def _source_availability(resource_id: uuid.UUID, from_school_id: uuid.UUID) -> int:
    """Read the supplying school's available stock.

    Aggregate stock is the only thing that crosses the tenant boundary, and it is
    read in an explicitly platform-scoped session. Learner data never does.
    """
    with session_scope(is_platform_admin=True) as admin_db:
        source = admin_db.scalar(
            select(Inventory).where(
                Inventory.school_id == from_school_id, Inventory.resource_id == resource_id
            )
        )
        if source is None:
            return -1
        return source.quantity - source.reserved_quantity


def create_transfer(
    db: Session,
    *,
    school_id: uuid.UUID,
    actor_id: uuid.UUID,
    resource_id: uuid.UUID,
    from_school_id: uuid.UUID,
    to_school_id: uuid.UUID,
    quantity: int,
    priority: int = 2,
    distance_km: float | None = None,
    transport_mode: str = "road",
    rationale: str | None = None,
    match_factors: dict | None = None,
) -> ResourceTransfer:
    if from_school_id == to_school_id:
        raise ValidationFailed("A transfer needs two different schools")
    if school_id not in {from_school_id, to_school_id}:
        raise Forbidden("You can only create transfers for your own school")

    available = _source_availability(resource_id, from_school_id)
    if available < 0:
        raise NotFound("Source inventory line not found")
    if quantity > available:
        raise Conflict(f"Only {available} units are available at the source school")

    transfer = ResourceTransfer(
        school_id=from_school_id,
        resource_id=resource_id,
        from_school_id=from_school_id,
        to_school_id=to_school_id,
        quantity=quantity,
        status=TransferStatus.REQUESTED.value,
        priority=priority,
        distance_km=distance_km,
        transport_mode=transport_mode,
        rationale=rationale,
        match_factors=match_factors or {},
        match_score=(match_factors or {}).get("score", 0.0),
        recommended_by="engine" if match_factors else "manual",
        requested_by=actor_id,
    )
    db.add(transfer)
    db.flush()
    return transfer


def approve(db: Session, *, transfer: ResourceTransfer, actor_id: uuid.UUID) -> ResourceTransfer:
    if transfer.status not in {TransferStatus.RECOMMENDED.value, TransferStatus.REQUESTED.value}:
        raise Conflict(f"Cannot approve a transfer in status '{transfer.status}'")

    source = db.scalar(
        select(Inventory).where(
            Inventory.school_id == transfer.from_school_id,
            Inventory.resource_id == transfer.resource_id,
        )
    )
    if source is None:
        raise NotFound("Source inventory line not found")
    available = source.quantity - source.reserved_quantity
    if transfer.quantity > available:
        raise Conflict(f"Only {available} units are now available at the source school")

    source.reserved_quantity += transfer.quantity
    transfer.status = TransferStatus.APPROVED.value
    transfer.approved_by = actor_id
    transfer.approved_at = datetime.now(UTC)
    db.flush()
    return transfer


def reject(db: Session, *, transfer: ResourceTransfer, actor_id: uuid.UUID, reason: str | None) -> ResourceTransfer:
    if transfer.status in {TransferStatus.COMPLETED.value, TransferStatus.CANCELLED.value}:
        raise Conflict("This transfer is already closed")
    transfer.status = TransferStatus.REJECTED.value
    transfer.rejection_reason = reason
    transfer.approved_by = actor_id
    _release_reservation(db, transfer)
    db.flush()
    return transfer


def complete(db: Session, *, transfer: ResourceTransfer, actor_id: uuid.UUID) -> ResourceTransfer:
    """Move stock between two schools atomically.

    A redistribution is inherently a two-tenant operation, so it runs in one
    explicitly platform-scoped transaction, writes an immutable sustainability
    event, and is audited by the caller. Both schools can then read the result.
    """
    if transfer.status not in {TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value}:
        raise Conflict("Only an approved or in-transit transfer can be completed")
    if not transfer.verified:
        raise Conflict(
            "Mark the transfer as verified after the physical hand-over before completing it"
        )

    transfer_id = transfer.id
    with session_scope(is_platform_admin=True) as admin_db:
        row = admin_db.get(ResourceTransfer, transfer_id)
        if row is None:
            raise NotFound("Transfer not found")
        resource = admin_db.get(Resource, row.resource_id)
        source = admin_db.scalar(
            select(Inventory).where(
                Inventory.school_id == row.from_school_id,
                Inventory.resource_id == row.resource_id,
            )
        )
        target = admin_db.scalar(
            select(Inventory).where(
                Inventory.school_id == row.to_school_id,
                Inventory.resource_id == row.resource_id,
            )
        )
        if source is None:
            raise NotFound("Source inventory line disappeared")
        if source.quantity < row.quantity:
            raise Conflict("The source school no longer has enough stock to complete this transfer")

        source.quantity -= row.quantity
        source.reserved_quantity = max(0, source.reserved_quantity - row.quantity)
        if target is None:
            target = Inventory(
                school_id=row.to_school_id,
                resource_id=row.resource_id,
                quantity=0,
                condition=source.condition,
            )
            admin_db.add(target)
            admin_db.flush()
        target.quantity += row.quantity
        target.needed_quantity = max(0, target.needed_quantity - row.quantity)

        row.status = TransferStatus.COMPLETED.value
        row.completed_at = datetime.now(UTC)

        weight = (resource.unit_weight_kg if resource else 0.5) * row.quantity
        co2e = (resource.co2e_per_unit_kg if resource else 0.0) * row.quantity
        value = (resource.unit_value_usd if resource else 0.0) * row.quantity

        admin_db.add(
            SustainabilityEvent(
                # The event belongs to the receiving school: that is the school
                # that avoided buying new stock. The supplying school's
                # "surplus redistributed" figure is derived from completed
                # transfers, so nothing is double counted.
                school_id=row.to_school_id,
                event_type="transfer_completed",
                transfer_id=row.id,
                resource_id=row.resource_id,
                quantity=row.quantity,
                weight_kg=round(weight, 2),
                co2e_kg=round(co2e, 2),
                value_usd=round(value, 2),
                verified=True,
                recorded_by=actor_id,
                notes=f"Verified redistribution to school {row.to_school_id}",
                metadata={"distance_km": row.distance_km, "transport_mode": row.transport_mode},
            )
        )

    # Refresh the caller's view of the row.
    db.refresh(transfer)
    return transfer


def verify(db: Session, *, transfer: ResourceTransfer, actor_id: uuid.UUID) -> ResourceTransfer:
    if transfer.status not in {TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value}:
        raise Conflict("Only an approved or in-transit transfer can be verified")
    transfer.verified = True
    if transfer.status == TransferStatus.APPROVED.value:
        transfer.status = TransferStatus.IN_TRANSIT.value
    db.flush()
    return transfer


def _release_reservation(db: Session, transfer: ResourceTransfer) -> None:
    source = db.scalar(
        select(Inventory).where(
            Inventory.school_id == transfer.from_school_id,
            Inventory.resource_id == transfer.resource_id,
        )
    )
    if source is not None:
        source.reserved_quantity = max(0, source.reserved_quantity - transfer.quantity)


def sustainability_summary(db: Session, school_id: uuid.UUID) -> dict:
    verified = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(SustainabilityEvent.quantity), 0),
            func.coalesce(func.sum(SustainabilityEvent.weight_kg), 0.0),
            func.coalesce(func.sum(SustainabilityEvent.co2e_kg), 0.0),
            func.coalesce(func.sum(SustainabilityEvent.value_usd), 0.0),
        )
        .where(SustainabilityEvent.school_id == school_id, SustainabilityEvent.verified.is_(True))
    ).one()

    pending_transfers = db.scalar(
        select(func.count())
        .select_from(ResourceTransfer)
        .where(
            ResourceTransfer.school_id == school_id,
            ResourceTransfer.status.in_(["recommended", "requested", "approved", "in_transit"]),
        )
    )
    completed_transfers = db.scalar(
        select(func.count())
        .select_from(ResourceTransfer)
        .where(ResourceTransfer.to_school_id == school_id, ResourceTransfer.status == "completed")
    )
    shortages = db.scalar(
        select(func.count())
        .select_from(Inventory)
        .where(Inventory.school_id == school_id, Inventory.needed_quantity > Inventory.quantity)
    )
    total_stock = db.scalar(
        select(func.coalesce(func.sum(Inventory.quantity), 0)).where(Inventory.school_id == school_id)
    )
    total_needed = db.scalar(
        select(func.coalesce(func.sum(Inventory.needed_quantity), 0)).where(
            Inventory.school_id == school_id
        )
    )
    utilisation = (float(total_stock or 0) / float(total_needed or 0)) if total_needed else None

    redistributed = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(ResourceTransfer.quantity), 0),
        ).where(
            ResourceTransfer.from_school_id == school_id,
            ResourceTransfer.status == "completed",
        )
    ).one()

    # Estimated (not yet realised) impact of in-flight transfers, clearly separated.
    pending_rows = db.execute(
        select(ResourceTransfer.quantity, Resource)
        .join(Resource, Resource.id == ResourceTransfer.resource_id)
        .where(
            ResourceTransfer.school_id == school_id,
            ResourceTransfer.status.in_(["approved", "in_transit"]),
        )
    ).all()
    pending_co2e = sum((r.co2e_per_unit_kg or 0) * q for q, r in pending_rows)

    return {
        "verified": {
            "events": int(verified[0]),
            "units_reused": int(verified[1]),
            "weight_kg": round(float(verified[2]), 2),
            "co2e_kg_avoided": round(float(verified[3]), 2),
            "value_usd": round(float(verified[4]), 2),
            "transfers_completed": int(completed_transfers or 0),
        },
        "estimated": {
            "transfers_in_flight": int(pending_transfers or 0),
            "co2e_kg_projected": round(pending_co2e, 2),
            "note": "Projected impact of approved/in-transit transfers. Not counted as realised.",
        },
        "inventory": {
            "units_held": int(total_stock or 0),
            "units_needed": int(total_needed or 0),
            "shortage_lines": int(shortages or 0),
            "utilisation_rate": round(utilisation, 4) if utilisation is not None else None,
        },
        "as_supplier": {
            "transfers_completed": int(redistributed[0]),
            "units_redistributed": int(redistributed[1]),
            "note": "Units this school sent to other schools. Derived from completed transfers.",
        },
    }


