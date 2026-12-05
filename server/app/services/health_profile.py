import uuid


def generate_health_id() -> str:
    return f"HB-{uuid.uuid4().hex[:16].upper()}"
