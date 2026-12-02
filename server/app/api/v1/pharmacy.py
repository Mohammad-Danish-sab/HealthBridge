from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.pharmacy import Medicine, Order, OrderItem, OrderStatus
from app.models.medical_record import Prescription
from app.schemas.pharmacy import (
    MedicineCreate,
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
    query = select(Medicine).where(Medicine.is_active == True)
    if search:
        query = query.where(Medicine.name.ilike(f"%{search}%"))
    result = await db.execute(query)
    return result.scalars().all()

@router.post("/medicines", response_model=MedicineResponse, status_code=status.HTTP_201_CREATED)
async def add_medicine(
    med_in: MedicineCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin)
):
    medicine = Medicine(**med_in.dict())
    db.add(medicine)
    await db.commit()
    await db.refresh(medicine)

    await log_action(
        db, current_user.id, "CREATE_MEDICINE", "Medicine", medicine.id, f"Added {medicine.name}"
    )
    return medicine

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
            current_medicine = await db.execute(
                select(
                    Medicine.name,
                    Medicine.stock_quantity,
                    Medicine.is_active,
                ).where(Medicine.id == item.medicine_id)
            )
            current_medicine = current_medicine.one_or_none()
            await db.rollback()
            if current_medicine is None or not current_medicine.is_active:
                raise HTTPException(
                    status_code=404,
                    detail=f"Medicine ID {item.medicine_id} not available.",
                )
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Insufficient stock for {current_medicine.name}. "
                    f"Available: {current_medicine.stock_quantity}"
                ),
            )

        line_total = medicine.unit_price * item.quantity
        total_amount += line_total

        order_items_to_create.append({
            "medicine_id": medicine.id,
            "quantity": item.quantity,
            "unit_price": medicine.unit_price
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
        db.add(OrderItem(order_id=order.id, **item_data))

    await db.commit()

    await log_action(
        db, current_user.id, "PLACE_ORDER", "Order", order.id, f"Order placed for ${total_amount}"
    )

    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.patient),
            selectinload(Order.items).selectinload(OrderItem.medicine),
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
        selectinload(Order.items).selectinload(OrderItem.medicine),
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
        .options(selectinload(Order.items))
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
            selectinload(Order.items).selectinload(OrderItem.medicine),
        )
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return updated_order.scalars().first()