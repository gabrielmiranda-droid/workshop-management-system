from dataclasses import dataclass


@dataclass
class Vehicle:
    """Represents a vehicle associated with a client."""

    vehicle_id: int
    client_id: int
    brand: str
    model: str
    year: int
    plate: str

    def to_dict(self) -> dict:
        return {
            "vehicle_id": self.vehicle_id,
            "client_id": self.client_id,
            "brand": self.brand,
            "model": self.model,
            "year": self.year,
            "plate": self.plate,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Vehicle":
        return cls(
            vehicle_id=data["vehicle_id"],
            client_id=data["client_id"],
            brand=data["brand"],
            model=data["model"],
            year=data["year"],
            plate=data["plate"],
        )
