from dataclasses import dataclass


@dataclass
class Service:
    """Represents work performed on a vehicle."""

    service_id: int
    vehicle_id: int
    description: str
    labor_hours: float
    hourly_rate: float
    parts_cost: float
    date: str

    @property
    def total_cost(self) -> float:
        return (self.labor_hours * self.hourly_rate) + self.parts_cost

    def to_dict(self) -> dict:
        return {
            "service_id": self.service_id,
            "vehicle_id": self.vehicle_id,
            "description": self.description,
            "labor_hours": self.labor_hours,
            "hourly_rate": self.hourly_rate,
            "parts_cost": self.parts_cost,
            "date": self.date,
            "total_cost": self.total_cost,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Service":
        return cls(
            service_id=data["service_id"],
            vehicle_id=data["vehicle_id"],
            description=data["description"],
            labor_hours=data["labor_hours"],
            hourly_rate=data["hourly_rate"],
            parts_cost=data["parts_cost"],
            date=data["date"],
        )
