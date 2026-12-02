from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.pharmacy import (
    Medicine,
    MedicineBatch,
    Order,
    OrderItem,
    OrderItemBatch,
    OrderStatus,
)
from app.models.medical_record import Prescription
from app.schemas.pharmacy import (
    MedicineCreate,
    MedicineBatchCreate,
    MedicineBatchResponse,
    MedicineBatchUpdate,
    MedicineResponse,
    OrderCreate,
    OrderResponse,
    OrderStatusUpdate
)
from app.services.audit import log_action
from app.api.deps import get_current_user, RoleChecker

router = APIRouter(prefix="/pharmacy", tags=["Pharmacy"])

ORDER_STATUS_TRANSITIONS = {
    OrderStatus.PLACED: {OrderStatus.PROCESSING, OrderStatus.CANCELLED},
    OrderStatus.PROCESSING: {OrderStatus.DISPATCHED, OrderStatus.CANCELLED},
    OrderStatus.DISPATCHED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

allow_admin = RoleChecker([UserRole.ADMIN])
allow_patient = RoleChecker([UserRole.PATIENT])
allow_all = RoleChecker([UserRole.PATIENT, UserRole.DOCTOR, UserRole.ADMIN])

@router.get("/medicines", response_model=List[MedicineResponse])
async def list_medicines(
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    query = (
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(Medicine.is_active.is_(True))
        .execution_options(populate_existing=True)
    )
    if search and search.strip():
        search_term = search.strip()
        query = query.where(
            or_(
                Medicine.name.ilike(f"%{search_term}%"),
                Medicine.barcode.ilike(f"%{search_term}%"),
            )
        )
    result = await db.scalars(query.order_by(Medicine.name))
    return list(result.all())

@router.post("/medicines", response_model=MedicineResponse, status_code=status.HTTP_201_CREATED)
async def add_medicine(
    med_in: MedicineCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin)
):
    medicine_data = med_in.model_dump(exclude={"initial_batch"})
    batch_data = med_in.initial_batch.model_dump()
    medicine = Medicine(
        **medicine_data,
        stock_quantity=batch_data["quantity"],
    )
    db.add(medicine)
    db.add(MedicineBatch(medicine=medicine, **batch_data))
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That medicine barcode is already assigned to another medicine.",
        ) from exc
    result = await db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(Medicine.id == medicine.id)
    )
    if result is None:
        raise HTTPException(status_code=500, detail="The medicine could not be loaded.")

    await log_action(
        db, current_user.id, "CREATE_MEDICINE", "Medicine", result.id, f"Added {result.name}"
    )
    return result


@router.get(
    "/medicines/{medicine_id}/batches",
    response_model=List[MedicineBatchResponse],
)
async def list_medicine_batches(
    medicine_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin),
):
    if await db.get(Medicine, medicine_id) is None:
        raise HTTPException(status_code=404, detail="Medicine not found.")
    result = await db.scalars(
        select(MedicineBatch)
        .where(MedicineBatch.medicine_id == medicine_id)
        .order_by(MedicineBatch.expiry_date, MedicineBatch.id)
    )
    return list(result.all())


@router.post(
    "/medicines/{medicine_id}/batches",
    response_model=MedicineBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_medicine_batch(
    medicine_id: int,
    batch_in: MedicineBatchCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin),
):
    medicine = await db.get(Medicine, medicine_id)
    if medicine is None:
        raise HTTPException(status_code=404, detail="Medicine not found.")

    batch = MedicineBatch(medicine_id=medicine_id, **batch_in.model_dump())
    db.add(batch)
    await db.execute(
        update(Medicine)
        .where(Medicine.id == medicine_id)
        .values(stock_quantity=Medicine.stock_quantity + batch_in.quantity)
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That batch number already exists for this medicine.",
        ) from exc
    await db.refresh(batch)
    await log_action(
        db,
        current_user.id,
        "ADD_MEDICINE_BATCH",
        "MedicineBatch",
        batch.id,
        f"Added {batch.quantity} units to medicine {medicine_id}",
    )
    return batch


@router.patch(
    "/medicines/{medicine_id}/batches/{batch_id}",
    response_model=MedicineBatchResponse,
)
async def update_medicine_batch(
    medicine_id: int,
    batch_id: int,
    batch_in: MedicineBatchUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin),
):
    batch = await db.scalar(
        select(MedicineBatch).where(
            MedicineBatch.id == batch_id,
            MedicineBatch.medicine_id == medicine_id,
        )
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Medicine batch not found.")

    changes = batch_in.model_dump(exclude_unset=True)
    manufacturing_date = changes.get(
        "manufacturing_date",
        batch.manufacturing_date,
    )
    expiry_date = changes.get("expiry_date", batch.expiry_date)
    if (
        manufacturing_date is not None
        and manufacturing_date > date.today()
    ):
        raise HTTPException(
            status_code=422,
            detail="Manufacturing date cannot be in the future.",
        )
    if (
        manufacturing_date is not None
        and expiry_date is not None
        and expiry_date <= manufacturing_date
    ):
        raise HTTPException(
            status_code=422,
            detail="Expiry date must be after the manufacturing date.",
        )

    for field, value in changes.items():
        setattr(batch, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That batch number already exists for this medicine.",
        ) from exc
    await db.refresh(batch)
    await log_action(
        db,
        current_user.id,
        "UPDATE_MEDICINE_BATCH",
        "MedicineBatch",
        batch.id,
        "Updated medicine batch details",
    )
    return batch

@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    order_in: OrderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient)
):
    if not order_in.items:
        raise HTTPException(status_code=400, detail="Order items list cannot be empty.")

    prescription = None
    prescription_medicine_names = set()
    if order_in.prescription_id is not None:
        prescription = await db.scalar(
            select(Prescription)
            .options(selectinload(Prescription.items))
            .where(
                Prescription.id == order_in.prescription_id,
                Prescription.patient_id == current_user.id,
            )
        )
        if prescription is None:
            raise HTTPException(status_code=404, detail="Prescription not found.")
        prescription_medicine_names = {
            item.medicine_name.strip().casefold()
            for item in prescription.items
        }

    total_amount = 0.0
    order_items_to_create = []

    for item in order_in.items:
        med_res = await db.execute(
            select(
                Medicine.id,
                Medicine.name,
                Medicine.unit_price,
                Medicine.requires_prescription,
            ).where(
                Medicine.id == item.medicine_id,
                Medicine.is_active.is_(True),
            )
        )
        medicine = med_res.one_or_none()
        if medicine is None:
            await db.rollback()
            raise HTTPException(status_code=404, detail=f"Medicine ID {item.medicine_id} not available.")

        if medicine.requires_prescription:
            if prescription is None:
                await db.rollback()
                raise HTTPException(
                    status_code=400,
                    detail=f"A valid prescription is required for {medicine.name}.",
                )
            if medicine.name.strip().casefold() not in prescription_medicine_names:
                await db.rollback()
                raise HTTPException(
                    status_code=400,
                    detail=f"The selected prescription does not include {medicine.name}.",
                )

        eligible_batches = list(
            (
                await db.scalars(
                    select(MedicineBatch)
                    .where(
                        MedicineBatch.medicine_id == item.medicine_id,
                        MedicineBatch.quantity > 0,
                        MedicineBatch.manufacturing_date <= date.today(),
                        MedicineBatch.expiry_date >= date.today(),
                    )
                    .order_by(MedicineBatch.expiry_date, MedicineBatch.id)
                    .with_for_update()
                )
            ).all()
        )
        eligible_quantity = sum(batch.quantity for batch in eligible_batches)
        if eligible_quantity < item.quantity:
            await db.rollback()
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Insufficient unexpired stock for {medicine.name}. "
                    f"Available: {eligible_quantity}"
                ),
            )

        quantity_to_reserve = item.quantity
        batch_allocations = []
        for batch in eligible_batches:
            allocated = min(batch.quantity, quantity_to_reserve)
            if allocated == 0:
                continue
            batch.quantity -= allocated
            batch_allocations.append((batch.id, allocated))
            quantity_to_reserve -= allocated
            if quantity_to_reserve == 0:
                break

        reservation = await db.execute(
            update(Medicine)
            .where(
                Medicine.id == item.medicine_id,
                Medicine.is_active.is_(True),
                Medicine.stock_quantity >= item.quantity,
            )
            .values(stock_quantity=Medicine.stock_quantity - item.quantity)
        )
        if reservation.rowcount != 1:
            await db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Medicine inventory changed while placing the order. Please retry.",
            )

        line_total = medicine.unit_price * item.quantity
        total_amount += line_total

        order_items_to_create.append({
            "medicine_id": medicine.id,
            "quantity": item.quantity,
            "unit_price": medicine.unit_price,
            "batch_allocations": batch_allocations,
        })

    order = Order(
        patient_id=current_user.id,
        prescription_id=order_in.prescription_id,
        shipping_address=order_in.shipping_address,
        total_amount=total_amount,
        status=OrderStatus.PLACED
    )
    db.add(order)
    await db.flush()

    for item_data in order_items_to_create:
        batch_allocations = item_data.pop("batch_allocations")
        order_item = OrderItem(order_id=order.id, **item_data)
        db.add(order_item)
        await db.flush()
        db.add_all(
            [
                OrderItemBatch(
                    order_item_id=order_item.id,
                    batch_id=batch_id,
                    quantity=quantity,
                )
                for batch_id, quantity in batch_allocations
            ]
        )

    await db.commit()

    await log_action(
        db, current_user.id, "PLACE_ORDER", "Order", order.id, f"Order placed for ${total_amount}"
    )

    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.patient),
            selectinload(Order.items)
            .selectinload(OrderItem.medicine)
            .selectinload(Medicine.batches),
        )
        .where(Order.id == order.id)
    )
    return result.scalars().first()

@router.get("/orders/my-orders", response_model=List[OrderResponse])
async def get_my_orders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role not in (UserRole.PATIENT, UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    query = select(Order).options(
        selectinload(Order.patient),
        selectinload(Order.items)
        .selectinload(OrderItem.medicine)
        .selectinload(Medicine.batches),
    )
    if current_user.role == UserRole.PATIENT:
        query = query.where(Order.patient_id == current_user.id)
    
    query = query.order_by(Order.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()

@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    status_in: OrderStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin)
):
    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.batch_allocations)
        )
        .where(Order.id == order_id)
    )
    order = result.scalars().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    if status_in.status not in ORDER_STATUS_TRANSITIONS[order.status]:
        raise HTTPException(
            status_code=409,
            detail=f"Order cannot transition from {order.status.value} to {status_in.status.value}.",
        )

    previous_status = order.status
    transition = await db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status == previous_status)
        .values(status=status_in.status)
        .execution_options(synchronize_session=False)
    )
    if transition.rowcount != 1:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Order status changed concurrently. Refresh and try again.",
        )

    if status_in.status == OrderStatus.CANCELLED:
        for item in order.items:
            if item.batch_allocations:
                for allocation in item.batch_allocations:
                    await db.execute(
                        update(MedicineBatch)
                        .where(MedicineBatch.id == allocation.batch_id)
                        .values(
                            quantity=MedicineBatch.quantity + allocation.quantity
                        )
                    )
            else:
                legacy_batch = await db.scalar(
                    select(MedicineBatch)
                    .where(
                        MedicineBatch.medicine_id == item.medicine_id,
                        MedicineBatch.manufacturing_date.is_(None),
                        MedicineBatch.expiry_date.is_(None),
                    )
                    .order_by(MedicineBatch.id)
                    .limit(1)
                    .with_for_update()
                )
                if legacy_batch is None:
                    db.add(
                        MedicineBatch(
                            medicine_id=item.medicine_id,
                            batch_number=f"LEGACY-RESTORE-{item.id}",
                            quantity=item.quantity,
                        )
                    )
                else:
                    legacy_batch.quantity += item.quantity
            await db.execute(
                update(Medicine)
                .where(Medicine.id == item.medicine_id)
                .values(stock_quantity=Medicine.stock_quantity + item.quantity)
            )

    await db.commit()

    await log_action(
        db,
        current_user.id,
        "UPDATE_ORDER_STATUS",
        "Order",
        order_id,
        f"Updated to {status_in.status.value}",
    )
    updated_order = await db.execute(
        select(Order)
        .options(
            selectinload(Order.patient),
            selectinload(Order.items)
            .selectinload(OrderItem.medicine)
            .selectinload(Medicine.batches),
        )
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return updated_order.scalars().first()