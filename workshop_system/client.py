from dataclasses import dataclass


@dataclass
class Client:
    """Represents a workshop customer."""

    client_id: int
    name: str
    phone: str
    email: str

    def to_dict(self) -> dict:
        return {
            "client_id": self.client_id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Client":
        return cls(
            client_id=data["client_id"],
            name=data["name"],
            phone=data["phone"],
            email=data["email"],
        )
