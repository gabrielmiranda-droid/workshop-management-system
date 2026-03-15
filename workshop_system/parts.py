from dataclasses import dataclass


@dataclass
class Part:
    """Representa uma peca cadastrada no estoque."""

    part_id: int
    nome_da_peca: str
    categoria: str
    preco_unitario: float
    quantidade_estoque: int
    estoque_minimo: int
    fornecedor: str

    @property
    def estoque_baixo(self) -> bool:
        return self.quantidade_estoque <= self.estoque_minimo

    def to_dict(self) -> dict:
        return {
            "part_id": self.part_id,
            "nome_da_peca": self.nome_da_peca,
            "categoria": self.categoria,
            "preco_unitario": self.preco_unitario,
            "quantidade_estoque": self.quantidade_estoque,
            "estoque_minimo": self.estoque_minimo,
            "fornecedor": self.fornecedor,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Part":
        return cls(
            part_id=data["part_id"],
            nome_da_peca=data["nome_da_peca"],
            categoria=data["categoria"],
            preco_unitario=data["preco_unitario"],
            quantidade_estoque=data["quantidade_estoque"],
            estoque_minimo=data["estoque_minimo"],
            fornecedor=data.get("fornecedor", ""),
        )
