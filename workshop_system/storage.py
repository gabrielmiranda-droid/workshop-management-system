import json
import re
import sqlite3
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

try:
    from .client import Client
    from .parts import Part
    from .service import Service
    from .vehicle import Vehicle
except ImportError:
    from client import Client
    from parts import Part
    from service import Service
    from vehicle import Vehicle


class StorageManager:
    """Centraliza a persistencia em SQLite e os fluxos de negocio."""

    def __init__(self, db_path: Path | None = None) -> None:
        base_dir = Path(__file__).resolve().parent
        self.data_dir = base_dir / "data"
        self.db_path = db_path or (self.data_dir / "workshop.db")
        self.clients_file = self.data_dir / "clients.json"
        self.vehicles_file = self.data_dir / "vehicles.json"
        self.services_file = self.data_dir / "services.json"
        self._ensure_database()

    @property
    def clients(self) -> list[Client]:
        return self.list_clients()

    @property
    def vehicles(self) -> list[Vehicle]:
        return self.list_vehicles()

    @property
    def services(self) -> list[Service]:
        return self.list_services()

    @property
    def parts(self) -> list[Part]:
        return self.list_parts()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _ensure_database(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS admins (
                    admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS clients (
                    client_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    email TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS vehicles (
                    vehicle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER NOT NULL,
                    brand TEXT NOT NULL,
                    model TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    plate TEXT NOT NULL UNIQUE,
                    FOREIGN KEY(client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS services (
                    service_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vehicle_id INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    labor_hours REAL NOT NULL,
                    hourly_rate REAL NOT NULL,
                    parts_cost REAL NOT NULL DEFAULT 0,
                    labor_cost REAL NOT NULL DEFAULT 0,
                    budget_total REAL NOT NULL DEFAULT 0,
                    date TEXT NOT NULL,
                    FOREIGN KEY(vehicle_id) REFERENCES vehicles(vehicle_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS parts (
                    part_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome_da_peca TEXT NOT NULL,
                    categoria TEXT NOT NULL,
                    preco_unitario REAL NOT NULL,
                    quantidade_estoque INTEGER NOT NULL,
                    estoque_minimo INTEGER NOT NULL,
                    fornecedor TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS service_parts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service_id INTEGER NOT NULL,
                    part_id INTEGER NOT NULL,
                    quantidade INTEGER NOT NULL,
                    preco_unitario_no_momento REAL NOT NULL,
                    FOREIGN KEY(service_id) REFERENCES services(service_id) ON DELETE CASCADE,
                    FOREIGN KEY(part_id) REFERENCES parts(part_id) ON DELETE RESTRICT
                );
                CREATE TABLE IF NOT EXISTS orcamentos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cliente_id INTEGER NOT NULL,
                    veiculo_id INTEGER NOT NULL,
                    descricao TEXT NOT NULL,
                    valor_mao_de_obra REAL NOT NULL,
                    valor_total REAL NOT NULL,
                    data_criacao TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'em_aberto',
                    observacoes TEXT DEFAULT '',
                    service_id INTEGER,
                    FOREIGN KEY(cliente_id) REFERENCES clients(client_id) ON DELETE CASCADE,
                    FOREIGN KEY(veiculo_id) REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
                    FOREIGN KEY(service_id) REFERENCES services(service_id) ON DELETE SET NULL
                );
                CREATE TABLE IF NOT EXISTS orcamento_pecas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    orcamento_id INTEGER NOT NULL,
                    part_id INTEGER NOT NULL,
                    quantidade INTEGER NOT NULL,
                    preco_unitario_no_momento REAL NOT NULL,
                    subtotal REAL NOT NULL,
                    FOREIGN KEY(orcamento_id) REFERENCES orcamentos(id) ON DELETE CASCADE,
                    FOREIGN KEY(part_id) REFERENCES parts(part_id) ON DELETE RESTRICT
                );
                """
            )
            self._ensure_service_columns(connection)
            self._ensure_default_admin(connection)
            self._migrate_json_if_needed(connection)

    def _ensure_service_columns(self, connection: sqlite3.Connection) -> None:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(services)").fetchall()}
        if "labor_cost" not in columns:
            connection.execute("ALTER TABLE services ADD COLUMN labor_cost REAL NOT NULL DEFAULT 0")
        if "budget_total" not in columns:
            connection.execute("ALTER TABLE services ADD COLUMN budget_total REAL NOT NULL DEFAULT 0")
        connection.execute(
            """
            UPDATE services
            SET labor_cost = labor_hours * hourly_rate,
                budget_total = parts_cost + (labor_hours * hourly_rate)
            WHERE labor_cost = 0 OR budget_total = 0
            """
        )
        connection.commit()

    def _ensure_default_admin(self, connection: sqlite3.Connection) -> None:
        row = connection.execute("SELECT admin_id FROM admins WHERE username = ?", ("admin",)).fetchone()
        if row is None:
            connection.execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                ("admin", generate_password_hash("admin123")),
            )
            connection.commit()

    def _migrate_json_if_needed(self, connection: sqlite3.Connection) -> None:
        counts = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM clients) AS clients_count,
                (SELECT COUNT(*) FROM vehicles) AS vehicles_count,
                (SELECT COUNT(*) FROM services) AS services_count
            """
        ).fetchone()
        if counts["clients_count"] or counts["vehicles_count"] or counts["services_count"]:
            return

        clients_data = self._read_json_file(self.clients_file)
        vehicles_data = self._read_json_file(self.vehicles_file)
        services_data = self._read_json_file(self.services_file)

        if clients_data:
            connection.executemany(
                "INSERT INTO clients (client_id, name, phone, email) VALUES (:client_id, :name, :phone, :email)",
                clients_data,
            )
        if vehicles_data:
            connection.executemany(
                """
                INSERT INTO vehicles (vehicle_id, client_id, brand, model, year, plate)
                VALUES (:vehicle_id, :client_id, :brand, :model, :year, :plate)
                """,
                [
                    {
                        "vehicle_id": item["vehicle_id"],
                        "client_id": item["client_id"],
                        "brand": item["brand"],
                        "model": item["model"],
                        "year": item["year"],
                        "plate": self._normalize_plate(item["plate"]),
                    }
                    for item in vehicles_data
                ],
            )
        if services_data:
            connection.executemany(
                """
                INSERT INTO services (
                    service_id, vehicle_id, description, labor_hours, hourly_rate,
                    parts_cost, labor_cost, budget_total, date
                ) VALUES (
                    :service_id, :vehicle_id, :description, :labor_hours, :hourly_rate,
                    :parts_cost, :labor_cost, :budget_total, :date
                )
                """,
                [
                    {
                        "service_id": item["service_id"],
                        "vehicle_id": item["vehicle_id"],
                        "description": item["description"],
                        "labor_hours": item["labor_hours"],
                        "hourly_rate": item["hourly_rate"],
                        "parts_cost": item["parts_cost"],
                        "labor_cost": float(item["labor_hours"]) * float(item["hourly_rate"]),
                        "budget_total": float(item["parts_cost"]) + float(item["labor_hours"]) * float(item["hourly_rate"]),
                        "date": item["date"],
                    }
                    for item in services_data
                ],
            )
        if clients_data or vehicles_data or services_data:
            connection.commit()

    def _read_json_file(self, file_path: Path) -> list[dict]:
        if not file_path.exists():
            return []
        try:
            return json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []

    def _normalize_plate(self, plate: str) -> str:
        return re.sub(r"[^A-Za-z0-9]", "", plate).upper()

    def _service_from_row(self, row: sqlite3.Row) -> Service:
        return Service.from_dict(
            {
                "service_id": row["service_id"],
                "vehicle_id": row["vehicle_id"],
                "description": row["description"],
                "labor_hours": row["labor_hours"],
                "hourly_rate": row["hourly_rate"],
                "parts_cost": row["parts_cost"],
                "date": row["date"],
            }
        )

    def authenticate_admin(self, username: str, password: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT admin_id, username, password_hash FROM admins WHERE username = ?",
                (username,),
            ).fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            return None
        return {"admin_id": row["admin_id"], "username": row["username"]}

    def list_clients(self) -> list[Client]:
        with self._connect() as connection:
            rows = connection.execute("SELECT client_id, name, phone, email FROM clients ORDER BY name").fetchall()
        return [Client.from_dict(dict(row)) for row in rows]

    def list_vehicles(self) -> list[Vehicle]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT vehicle_id, client_id, brand, model, year, plate FROM vehicles ORDER BY brand, model, plate"
            ).fetchall()
        return [Vehicle.from_dict(dict(row)) for row in rows]

    def list_services(self) -> list[Service]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT service_id, vehicle_id, description, labor_hours, hourly_rate, parts_cost, date FROM services ORDER BY date DESC, service_id DESC"
            ).fetchall()
        return [self._service_from_row(row) for row in rows]

    def list_parts(self, search_term: str = "") -> list[Part]:
        query = """
            SELECT part_id, nome_da_peca, categoria, preco_unitario,
                   quantidade_estoque, estoque_minimo, fornecedor
            FROM parts
        """
        params: tuple = ()
        if search_term.strip():
            query += " WHERE LOWER(nome_da_peca) LIKE ?"
            params = (f"%{search_term.strip().lower()}%",)
        query += " ORDER BY nome_da_peca"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [Part.from_dict(dict(row)) for row in rows]

    def add_client(self, name: str, phone: str, email: str) -> Client:
        with self._connect() as connection:
            cursor = connection.execute("INSERT INTO clients (name, phone, email) VALUES (?, ?, ?)", (name, phone, email))
            connection.commit()
        return Client(client_id=cursor.lastrowid, name=name, phone=phone, email=email)

    def update_client(self, client_id: int, name: str, phone: str, email: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE clients SET name = ?, phone = ?, email = ? WHERE client_id = ?",
                (name, phone, email, client_id),
            )
            connection.commit()
        return cursor.rowcount > 0

    def delete_client(self, client_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM clients WHERE client_id = ?", (client_id,))
            connection.commit()
        return cursor.rowcount > 0

    def add_vehicle(self, client_id: int, brand: str, model: str, year: int, plate: str) -> Vehicle:
        normalized_plate = self._normalize_plate(plate)
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO vehicles (client_id, brand, model, year, plate) VALUES (?, ?, ?, ?, ?)",
                (client_id, brand, model, year, normalized_plate),
            )
            connection.commit()
        return Vehicle(cursor.lastrowid, client_id, brand, model, year, normalized_plate)

    def update_vehicle(self, vehicle_id: int, client_id: int, brand: str, model: str, year: int, plate: str) -> bool:
        normalized_plate = self._normalize_plate(plate)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE vehicles SET client_id = ?, brand = ?, model = ?, year = ?, plate = ? WHERE vehicle_id = ?",
                (client_id, brand, model, year, normalized_plate, vehicle_id),
            )
            connection.commit()
        return cursor.rowcount > 0

    def delete_vehicle(self, vehicle_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM vehicles WHERE vehicle_id = ?", (vehicle_id,))
            connection.commit()
        return cursor.rowcount > 0

    def add_part(
        self,
        nome_da_peca: str,
        categoria: str,
        preco_unitario: float,
        quantidade_estoque: int,
        estoque_minimo: int,
        fornecedor: str,
    ) -> Part:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO parts (
                    nome_da_peca, categoria, preco_unitario, quantidade_estoque, estoque_minimo, fornecedor
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (nome_da_peca, categoria, preco_unitario, quantidade_estoque, estoque_minimo, fornecedor),
            )
            connection.commit()
        return Part(cursor.lastrowid, nome_da_peca, categoria, preco_unitario, quantidade_estoque, estoque_minimo, fornecedor)

    def update_part(
        self,
        part_id: int,
        nome_da_peca: str,
        categoria: str,
        preco_unitario: float,
        quantidade_estoque: int,
        estoque_minimo: int,
        fornecedor: str,
    ) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE parts
                SET nome_da_peca = ?, categoria = ?, preco_unitario = ?,
                    quantidade_estoque = ?, estoque_minimo = ?, fornecedor = ?
                WHERE part_id = ?
                """,
                (nome_da_peca, categoria, preco_unitario, quantidade_estoque, estoque_minimo, fornecedor, part_id),
            )
            connection.commit()
        return cursor.rowcount > 0

    def delete_part(self, part_id: int) -> tuple[bool, str | None]:
        try:
            with self._connect() as connection:
                cursor = connection.execute("DELETE FROM parts WHERE part_id = ?", (part_id,))
                connection.commit()
            return cursor.rowcount > 0, None
        except sqlite3.IntegrityError:
            return False, "Nao e possivel excluir esta peca porque ela ja foi utilizada em servicos."

    def find_client_by_id(self, client_id: int) -> Client | None:
        with self._connect() as connection:
            row = connection.execute("SELECT client_id, name, phone, email FROM clients WHERE client_id = ?", (client_id,)).fetchone()
        return Client.from_dict(dict(row)) if row else None

    def find_vehicle_by_id(self, vehicle_id: int) -> Vehicle | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT vehicle_id, client_id, brand, model, year, plate FROM vehicles WHERE vehicle_id = ?",
                (vehicle_id,),
            ).fetchone()
        return Vehicle.from_dict(dict(row)) if row else None

    def find_service_by_id(self, service_id: int) -> Service | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT service_id, vehicle_id, description, labor_hours, hourly_rate, parts_cost, date FROM services WHERE service_id = ?",
                (service_id,),
            ).fetchone()
        return self._service_from_row(row) if row else None

    def find_vehicle_by_plate(self, plate: str) -> Vehicle | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT vehicle_id, client_id, brand, model, year, plate FROM vehicles WHERE plate = ?",
                (self._normalize_plate(plate),),
            ).fetchone()
        return Vehicle.from_dict(dict(row)) if row else None

    def find_part_by_id(self, part_id: int) -> Part | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT part_id, nome_da_peca, categoria, preco_unitario,
                       quantidade_estoque, estoque_minimo, fornecedor
                FROM parts WHERE part_id = ?
                """,
                (part_id,),
            ).fetchone()
        return Part.from_dict(dict(row)) if row else None

    def search_clients_by_name(self, search_term: str) -> list[Client]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT client_id, name, phone, email FROM clients WHERE LOWER(name) LIKE ? ORDER BY name",
                (f"%{search_term.strip().lower()}%",),
            ).fetchall()
        return [Client.from_dict(dict(row)) for row in rows]

    def search_parts_by_name(self, search_term: str) -> list[Part]:
        return self.list_parts(search_term)

    def get_services_by_vehicle(self, vehicle_id: int) -> list[Service]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT service_id, vehicle_id, description, labor_hours, hourly_rate, parts_cost, date FROM services WHERE vehicle_id = ? ORDER BY date DESC, service_id DESC",
                (vehicle_id,),
            ).fetchall()
        return [self._service_from_row(row) for row in rows]

    def get_service_parts(self, service_id: int) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT service_parts.part_id, service_parts.quantidade, service_parts.preco_unitario_no_momento,
                       parts.nome_da_peca, parts.categoria
                FROM service_parts
                INNER JOIN parts ON parts.part_id = service_parts.part_id
                WHERE service_parts.service_id = ?
                ORDER BY parts.nome_da_peca
                """,
                (service_id,),
            ).fetchall()
        return [
            {
                "part_id": row["part_id"],
                "nome_da_peca": row["nome_da_peca"],
                "categoria": row["categoria"],
                "quantidade": row["quantidade"],
                "preco_unitario": float(row["preco_unitario_no_momento"]),
                "subtotal": float(row["preco_unitario_no_momento"]) * row["quantidade"],
            }
            for row in rows
        ]

    def get_selected_parts_for_service(self, service_id: int) -> dict[int, int]:
        with self._connect() as connection:
            rows = connection.execute("SELECT part_id, quantidade FROM service_parts WHERE service_id = ?", (service_id,)).fetchall()
        return {row["part_id"]: row["quantidade"] for row in rows}

    def _normalize_part_items(self, part_items: list[dict]) -> list[dict]:
        normalized = []
        for item in part_items:
            quantity = int(item["quantidade"])
            if quantity <= 0:
                continue
            part = self.find_part_by_id(int(item["part_id"]))
            if part is None:
                raise ValueError("Uma das pecas selecionadas nao foi encontrada.")
            normalized.append({"part_id": part.part_id, "quantidade": quantity, "part": part})
        return normalized

    def _normalize_quote_part_items(self, part_items: list[dict]) -> list[dict]:
        normalized = []
        for item in part_items:
            quantity = int(item["quantidade"])
            if quantity <= 0:
                continue
            part = self.find_part_by_id(int(item["part_id"]))
            if part is None:
                raise ValueError("Uma das pecas selecionadas nao foi encontrada.")
            subtotal = part.preco_unitario * quantity
            normalized.append(
                {
                    "part_id": part.part_id,
                    "quantidade": quantity,
                    "part": part,
                    "subtotal": subtotal,
                }
            )
        return normalized

    def build_service_quote(
        self,
        vehicle_id: int,
        description: str,
        labor_hours: float,
        hourly_rate: float,
        date: str,
        part_items: list[dict],
        service_id: int | None = None,
    ) -> dict:
        vehicle = self.find_vehicle_by_id(vehicle_id)
        if vehicle is None:
            raise ValueError("Veiculo nao encontrado.")
        client = self.find_client_by_id(vehicle.client_id)
        normalized_items = self._normalize_part_items(part_items)
        existing_quantities = self.get_selected_parts_for_service(service_id) if service_id else {}
        quote_parts = []
        for item in normalized_items:
            part = item["part"]
            available_stock = part.quantidade_estoque + existing_quantities.get(part.part_id, 0)
            if item["quantidade"] > available_stock:
                raise ValueError(
                    f"Estoque insuficiente para a peca '{part.nome_da_peca}'. Disponivel: {available_stock}."
                )
            subtotal = part.preco_unitario * item["quantidade"]
            quote_parts.append(
                {
                    "part_id": part.part_id,
                    "nome_da_peca": part.nome_da_peca,
                    "categoria": part.categoria,
                    "quantidade": item["quantidade"],
                    "preco_unitario": part.preco_unitario,
                    "subtotal": subtotal,
                }
            )
        parts_total = sum(item["subtotal"] for item in quote_parts)
        labor_cost = labor_hours * hourly_rate
        return {
            "service_id": service_id,
            "vehicle": vehicle,
            "client": client,
            "description": description,
            "labor_hours": labor_hours,
            "hourly_rate": hourly_rate,
            "labor_cost": labor_cost,
            "parts": quote_parts,
            "parts_total": parts_total,
            "budget_total": parts_total + labor_cost,
            "date": date,
        }

    def build_orcamento(
        self,
        cliente_id: int,
        veiculo_id: int,
        descricao: str,
        valor_mao_de_obra: float,
        part_items: list[dict],
        observacoes: str = "",
        orcamento_id: int | None = None,
    ) -> dict:
        client = self.find_client_by_id(cliente_id)
        if client is None:
            raise ValueError("Cliente nao encontrado.")
        vehicle = self.find_vehicle_by_id(veiculo_id)
        if vehicle is None or vehicle.client_id != cliente_id:
            raise ValueError("Veiculo nao encontrado para o cliente selecionado.")

        normalized_items = self._normalize_quote_part_items(part_items)
        parts_total = sum(item["subtotal"] for item in normalized_items)
        return {
            "id": orcamento_id,
            "client": client,
            "vehicle": vehicle,
            "descricao": descricao,
            "valor_mao_de_obra": valor_mao_de_obra,
            "parts": [
                {
                    "part_id": item["part"].part_id,
                    "nome_da_peca": item["part"].nome_da_peca,
                    "categoria": item["part"].categoria,
                    "quantidade": item["quantidade"],
                    "preco_unitario": item["part"].preco_unitario,
                    "subtotal": item["subtotal"],
                }
                for item in normalized_items
            ],
            "parts_total": parts_total,
            "valor_total": parts_total + valor_mao_de_obra,
            "observacoes": observacoes.strip(),
        }

    def create_service_with_parts(
        self,
        vehicle_id: int,
        description: str,
        labor_hours: float,
        hourly_rate: float,
        date: str,
        part_items: list[dict],
    ) -> Service:
        quote = self.build_service_quote(vehicle_id, description, labor_hours, hourly_rate, date, part_items)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO services (
                    vehicle_id, description, labor_hours, hourly_rate, parts_cost, labor_cost, budget_total, date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vehicle_id,
                    description,
                    labor_hours,
                    hourly_rate,
                    quote["parts_total"],
                    quote["labor_cost"],
                    quote["budget_total"],
                    date,
                ),
            )
            service_id = cursor.lastrowid
            for part in quote["parts"]:
                connection.execute(
                    "INSERT INTO service_parts (service_id, part_id, quantidade, preco_unitario_no_momento) VALUES (?, ?, ?, ?)",
                    (service_id, part["part_id"], part["quantidade"], part["preco_unitario"]),
                )
                connection.execute(
                    "UPDATE parts SET quantidade_estoque = quantidade_estoque - ? WHERE part_id = ?",
                    (part["quantidade"], part["part_id"]),
                )
            connection.commit()
        return Service(service_id, vehicle_id, description, labor_hours, hourly_rate, quote["parts_total"], date)

    def update_service_with_parts(
        self,
        service_id: int,
        vehicle_id: int,
        description: str,
        labor_hours: float,
        hourly_rate: float,
        date: str,
        part_items: list[dict],
    ) -> bool:
        if self.find_service_by_id(service_id) is None:
            return False
        quote = self.build_service_quote(vehicle_id, description, labor_hours, hourly_rate, date, part_items, service_id)
        existing_parts = self.get_service_parts(service_id)
        with self._connect() as connection:
            for item in existing_parts:
                connection.execute(
                    "UPDATE parts SET quantidade_estoque = quantidade_estoque + ? WHERE part_id = ?",
                    (item["quantidade"], item["part_id"]),
                )
            connection.execute("DELETE FROM service_parts WHERE service_id = ?", (service_id,))
            for part in quote["parts"]:
                connection.execute(
                    "INSERT INTO service_parts (service_id, part_id, quantidade, preco_unitario_no_momento) VALUES (?, ?, ?, ?)",
                    (service_id, part["part_id"], part["quantidade"], part["preco_unitario"]),
                )
                connection.execute(
                    "UPDATE parts SET quantidade_estoque = quantidade_estoque - ? WHERE part_id = ?",
                    (part["quantidade"], part["part_id"]),
                )
            cursor = connection.execute(
                """
                UPDATE services
                SET vehicle_id = ?, description = ?, labor_hours = ?, hourly_rate = ?,
                    parts_cost = ?, labor_cost = ?, budget_total = ?, date = ?
                WHERE service_id = ?
                """,
                (
                    vehicle_id,
                    description,
                    labor_hours,
                    hourly_rate,
                    quote["parts_total"],
                    quote["labor_cost"],
                    quote["budget_total"],
                    date,
                    service_id,
                ),
            )
            connection.commit()
        return cursor.rowcount > 0

    def delete_service(self, service_id: int) -> bool:
        service_parts = self.get_service_parts(service_id)
        with self._connect() as connection:
            for item in service_parts:
                connection.execute(
                    "UPDATE parts SET quantidade_estoque = quantidade_estoque + ? WHERE part_id = ?",
                    (item["quantidade"], item["part_id"]),
                )
            cursor = connection.execute("DELETE FROM services WHERE service_id = ?", (service_id,))
            connection.commit()
        return cursor.rowcount > 0

    def get_low_stock_parts(self) -> list[Part]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT part_id, nome_da_peca, categoria, preco_unitario,
                       quantidade_estoque, estoque_minimo, fornecedor
                FROM parts
                WHERE quantidade_estoque <= estoque_minimo
                ORDER BY quantidade_estoque ASC, nome_da_peca
                """
            ).fetchall()
        return [Part.from_dict(dict(row)) for row in rows]

    def get_total_services(self) -> int:
        with self._connect() as connection:
            return connection.execute("SELECT COUNT(*) FROM services").fetchone()[0]

    def get_total_revenue(self) -> float:
        with self._connect() as connection:
            value = connection.execute("SELECT COALESCE(SUM(budget_total), 0) FROM services").fetchone()[0]
        return float(value or 0)

    def get_total_parts(self) -> int:
        with self._connect() as connection:
            return connection.execute("SELECT COUNT(*) FROM parts").fetchone()[0]

    def get_inventory_total_value(self) -> float:
        with self._connect() as connection:
            value = connection.execute("SELECT COALESCE(SUM(preco_unitario * quantidade_estoque), 0) FROM parts").fetchone()[0]
        return float(value or 0)

    def get_dashboard_stats(self) -> dict:
        with self._connect() as connection:
            totals = connection.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM clients) AS total_clients,
                    (SELECT COUNT(*) FROM vehicles) AS total_vehicles,
                    (SELECT COUNT(*) FROM services) AS total_services,
                    (SELECT COUNT(*) FROM parts) AS total_parts,
                    (SELECT COUNT(*) FROM orcamentos WHERE status = 'em_aberto') AS orcamentos_em_aberto,
                    (SELECT COUNT(*) FROM orcamentos WHERE status = 'aprovado') AS orcamentos_aprovados,
                    (SELECT COUNT(*) FROM orcamentos WHERE status = 'recusado') AS orcamentos_recusados,
                    (SELECT COUNT(*) FROM orcamentos WHERE status = 'convertido_em_servico') AS orcamentos_convertidos,
                    (SELECT COALESCE(SUM(budget_total), 0) FROM services) AS total_revenue,
                    (SELECT COALESCE(SUM(preco_unitario * quantidade_estoque), 0) FROM parts) AS inventory_total_value
                """
            ).fetchone()
        return {
            "total_clients": totals["total_clients"],
            "total_vehicles": totals["total_vehicles"],
            "total_services": totals["total_services"],
            "total_parts": totals["total_parts"],
            "orcamentos_em_aberto": totals["orcamentos_em_aberto"],
            "orcamentos_aprovados": totals["orcamentos_aprovados"],
            "orcamentos_recusados": totals["orcamentos_recusados"],
            "orcamentos_convertidos": totals["orcamentos_convertidos"],
            "total_revenue": float(totals["total_revenue"] or 0),
            "inventory_total_value": float(totals["inventory_total_value"] or 0),
        }

    def get_vehicle_service_report(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT vehicles.vehicle_id, vehicles.client_id, vehicles.brand, vehicles.model, vehicles.year, vehicles.plate,
                       clients.name AS owner_name, COUNT(services.service_id) AS services_count,
                       COALESCE(SUM(services.budget_total), 0) AS revenue
                FROM vehicles
                INNER JOIN clients ON clients.client_id = vehicles.client_id
                LEFT JOIN services ON services.vehicle_id = vehicles.vehicle_id
                GROUP BY vehicles.vehicle_id
                ORDER BY revenue DESC, vehicles.brand, vehicles.model
                """
            ).fetchall()
        return [
            {
                "vehicle": Vehicle(row["vehicle_id"], row["client_id"], row["brand"], row["model"], row["year"], row["plate"]),
                "owner_name": row["owner_name"],
                "services_count": row["services_count"],
                "revenue": float(row["revenue"] or 0),
            }
            for row in rows
        ]

    def get_top_used_parts(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT parts.part_id, parts.nome_da_peca, COALESCE(SUM(service_parts.quantidade), 0) AS total_utilizado
                FROM parts
                LEFT JOIN service_parts ON service_parts.part_id = parts.part_id
                GROUP BY parts.part_id
                HAVING total_utilizado > 0
                ORDER BY total_utilizado DESC, parts.nome_da_peca
                LIMIT 10
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_budget_report_by_service(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT services.service_id, services.date, services.description, services.parts_cost, services.labor_cost,
                       services.budget_total, vehicles.brand, vehicles.model, vehicles.plate, clients.name AS client_name
                FROM services
                INNER JOIN vehicles ON vehicles.vehicle_id = services.vehicle_id
                INNER JOIN clients ON clients.client_id = vehicles.client_id
                ORDER BY services.date DESC, services.service_id DESC
                """
            ).fetchall()
        return [
            {
                "service_id": row["service_id"],
                "date": row["date"],
                "description": row["description"],
                "parts_cost": float(row["parts_cost"]),
                "labor_cost": float(row["labor_cost"]),
                "budget_total": float(row["budget_total"]),
                "vehicle_label": f'{row["brand"]} {row["model"]} - {row["plate"]}',
                "client_name": row["client_name"],
            }
            for row in rows
        ]

    def get_service_budget(self, service_id: int) -> dict | None:
        service = self.find_service_by_id(service_id)
        if service is None:
            return None
        vehicle = self.find_vehicle_by_id(service.vehicle_id)
        if vehicle is None:
            return None
        client = self.find_client_by_id(vehicle.client_id)
        parts = self.get_service_parts(service_id)
        labor_cost = service.labor_hours * service.hourly_rate
        return {
            "service": service,
            "vehicle": vehicle,
            "client": client,
            "parts": parts,
            "parts_total": service.parts_cost,
            "labor_cost": labor_cost,
            "budget_total": labor_cost + service.parts_cost,
        }

    def list_orcamentos(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    orcamentos.id,
                    orcamentos.cliente_id,
                    orcamentos.veiculo_id,
                    orcamentos.descricao,
                    orcamentos.valor_mao_de_obra,
                    orcamentos.valor_total,
                    orcamentos.data_criacao,
                    orcamentos.status,
                    orcamentos.observacoes,
                    orcamentos.service_id,
                    clients.name AS client_name,
                    vehicles.brand,
                    vehicles.model,
                    vehicles.plate
                FROM orcamentos
                INNER JOIN clients ON clients.client_id = orcamentos.cliente_id
                INNER JOIN vehicles ON vehicles.vehicle_id = orcamentos.veiculo_id
                ORDER BY orcamentos.data_criacao DESC, orcamentos.id DESC
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "cliente_id": row["cliente_id"],
                "veiculo_id": row["veiculo_id"],
                "descricao": row["descricao"],
                "valor_mao_de_obra": float(row["valor_mao_de_obra"]),
                "valor_total": float(row["valor_total"]),
                "data_criacao": row["data_criacao"],
                "status": row["status"],
                "observacoes": row["observacoes"] or "",
                "service_id": row["service_id"],
                "client_name": row["client_name"],
                "vehicle_label": f'{row["brand"]} {row["model"]} - {row["plate"]}',
            }
            for row in rows
        ]

    def get_orcamento_parts(self, orcamento_id: int) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    orcamento_pecas.part_id,
                    orcamento_pecas.quantidade,
                    orcamento_pecas.preco_unitario_no_momento,
                    orcamento_pecas.subtotal,
                    parts.nome_da_peca,
                    parts.categoria
                FROM orcamento_pecas
                INNER JOIN parts ON parts.part_id = orcamento_pecas.part_id
                WHERE orcamento_pecas.orcamento_id = ?
                ORDER BY parts.nome_da_peca
                """,
                (orcamento_id,),
            ).fetchall()
        return [
            {
                "part_id": row["part_id"],
                "nome_da_peca": row["nome_da_peca"],
                "categoria": row["categoria"],
                "quantidade": row["quantidade"],
                "preco_unitario": float(row["preco_unitario_no_momento"]),
                "subtotal": float(row["subtotal"]),
            }
            for row in rows
        ]

    def find_orcamento_by_id(self, orcamento_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    orcamentos.id,
                    orcamentos.cliente_id,
                    orcamentos.veiculo_id,
                    orcamentos.descricao,
                    orcamentos.valor_mao_de_obra,
                    orcamentos.valor_total,
                    orcamentos.data_criacao,
                    orcamentos.status,
                    orcamentos.observacoes,
                    orcamentos.service_id,
                    clients.name AS client_name,
                    clients.phone AS client_phone,
                    clients.email AS client_email,
                    vehicles.brand,
                    vehicles.model,
                    vehicles.year,
                    vehicles.plate
                FROM orcamentos
                INNER JOIN clients ON clients.client_id = orcamentos.cliente_id
                INNER JOIN vehicles ON vehicles.vehicle_id = orcamentos.veiculo_id
                WHERE orcamentos.id = ?
                """,
                (orcamento_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "cliente_id": row["cliente_id"],
            "veiculo_id": row["veiculo_id"],
            "descricao": row["descricao"],
            "valor_mao_de_obra": float(row["valor_mao_de_obra"]),
            "valor_total": float(row["valor_total"]),
            "data_criacao": row["data_criacao"],
            "status": row["status"],
            "observacoes": row["observacoes"] or "",
            "service_id": row["service_id"],
            "client": Client(row["cliente_id"], row["client_name"], row["client_phone"], row["client_email"]),
            "vehicle": Vehicle(row["veiculo_id"], row["cliente_id"], row["brand"], row["model"], row["year"], row["plate"]),
            "parts": self.get_orcamento_parts(orcamento_id),
        }

    def create_orcamento(
        self,
        cliente_id: int,
        veiculo_id: int,
        descricao: str,
        valor_mao_de_obra: float,
        part_items: list[dict],
        data_criacao: str,
        observacoes: str = "",
    ) -> dict:
        quote = self.build_orcamento(cliente_id, veiculo_id, descricao, valor_mao_de_obra, part_items, observacoes)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO orcamentos (
                    cliente_id, veiculo_id, descricao, valor_mao_de_obra,
                    valor_total, data_criacao, status, observacoes
                ) VALUES (?, ?, ?, ?, ?, ?, 'em_aberto', ?)
                """,
                (
                    cliente_id,
                    veiculo_id,
                    descricao,
                    valor_mao_de_obra,
                    quote["valor_total"],
                    data_criacao,
                    observacoes.strip(),
                ),
            )
            orcamento_id = cursor.lastrowid
            for part in quote["parts"]:
                connection.execute(
                    """
                    INSERT INTO orcamento_pecas (
                        orcamento_id, part_id, quantidade, preco_unitario_no_momento, subtotal
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        orcamento_id,
                        part["part_id"],
                        part["quantidade"],
                        part["preco_unitario"],
                        part["subtotal"],
                    ),
                )
            connection.commit()
        return self.find_orcamento_by_id(orcamento_id)

    def update_orcamento(
        self,
        orcamento_id: int,
        cliente_id: int,
        veiculo_id: int,
        descricao: str,
        valor_mao_de_obra: float,
        part_items: list[dict],
        observacoes: str,
    ) -> bool:
        current = self.find_orcamento_by_id(orcamento_id)
        if current is None or current["status"] == "convertido_em_servico":
            return False
        quote = self.build_orcamento(cliente_id, veiculo_id, descricao, valor_mao_de_obra, part_items, observacoes, orcamento_id)
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE orcamentos
                SET cliente_id = ?, veiculo_id = ?, descricao = ?, valor_mao_de_obra = ?,
                    valor_total = ?, observacoes = ?
                WHERE id = ?
                """,
                (
                    cliente_id,
                    veiculo_id,
                    descricao,
                    valor_mao_de_obra,
                    quote["valor_total"],
                    observacoes.strip(),
                    orcamento_id,
                ),
            )
            connection.execute("DELETE FROM orcamento_pecas WHERE orcamento_id = ?", (orcamento_id,))
            for part in quote["parts"]:
                connection.execute(
                    """
                    INSERT INTO orcamento_pecas (
                        orcamento_id, part_id, quantidade, preco_unitario_no_momento, subtotal
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        orcamento_id,
                        part["part_id"],
                        part["quantidade"],
                        part["preco_unitario"],
                        part["subtotal"],
                    ),
                )
            connection.commit()
        return True

    def update_orcamento_status(self, orcamento_id: int, status: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE orcamentos SET status = ? WHERE id = ?",
                (status, orcamento_id),
            )
            connection.commit()
        return cursor.rowcount > 0

    def delete_orcamento(self, orcamento_id: int) -> bool:
        orcamento = self.find_orcamento_by_id(orcamento_id)
        if orcamento is None or orcamento["service_id"] is not None:
            return False
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM orcamentos WHERE id = ?", (orcamento_id,))
            connection.commit()
        return cursor.rowcount > 0

    def convert_orcamento_to_service(self, orcamento_id: int, service_date: str) -> int:
        orcamento = self.find_orcamento_by_id(orcamento_id)
        if orcamento is None:
            raise ValueError("Orcamento nao encontrado.")
        if orcamento["status"] == "convertido_em_servico" and orcamento["service_id"]:
            return int(orcamento["service_id"])
        if orcamento["status"] == "recusado":
            raise ValueError("Nao e possivel converter um orcamento recusado em servico.")

        part_items = [
            {"part_id": part["part_id"], "quantidade": part["quantidade"]}
            for part in orcamento["parts"]
        ]
        quote = self.build_service_quote(
            orcamento["veiculo_id"],
            orcamento["descricao"],
            1.0,
            float(orcamento["valor_mao_de_obra"]),
            service_date,
            part_items,
        )
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO services (
                    vehicle_id, description, labor_hours, hourly_rate, parts_cost, labor_cost, budget_total, date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    orcamento["veiculo_id"],
                    orcamento["descricao"],
                    1.0,
                    float(orcamento["valor_mao_de_obra"]),
                    quote["parts_total"],
                    quote["labor_cost"],
                    quote["budget_total"],
                    service_date,
                ),
            )
            service_id = cursor.lastrowid
            for part in quote["parts"]:
                connection.execute(
                    "INSERT INTO service_parts (service_id, part_id, quantidade, preco_unitario_no_momento) VALUES (?, ?, ?, ?)",
                    (service_id, part["part_id"], part["quantidade"], part["preco_unitario"]),
                )
                connection.execute(
                    "UPDATE parts SET quantidade_estoque = quantidade_estoque - ? WHERE part_id = ?",
                    (part["quantidade"], part["part_id"]),
                )
            connection.execute(
                "UPDATE orcamentos SET status = 'convertido_em_servico', service_id = ? WHERE id = ?",
                (service_id, orcamento_id),
            )
            connection.commit()
        return int(service_id)

    def get_quote_status_counts(self) -> dict:
        counts = {"em_aberto": 0, "aprovado": 0, "recusado": 0, "convertido_em_servico": 0}
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM orcamentos GROUP BY status"
            ).fetchall()
        for row in rows:
            counts[row["status"]] = row["total"]
        return counts

    def get_recent_open_quotes(self, limit: int = 5) -> list[dict]:
        return [quote for quote in self.list_orcamentos() if quote["status"] == "em_aberto"][:limit]

    def get_quote_metrics(self) -> dict:
        counts = self.get_quote_status_counts()
        with self._connect() as connection:
            totals = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_orcamentos,
                    COALESCE(SUM(valor_total), 0) AS valor_total_orcado
                FROM orcamentos
                """
            ).fetchone()
        total_orcamentos = totals["total_orcamentos"]
        converted = counts["convertido_em_servico"]
        conversion_rate = (converted / total_orcamentos * 100) if total_orcamentos else 0
        return {
            "total_orcamentos": total_orcamentos,
            "valor_total_orcado": float(totals["valor_total_orcado"] or 0),
            "orcamentos_em_aberto": counts["em_aberto"],
            "orcamentos_aprovados": counts["aprovado"],
            "orcamentos_recusados": counts["recusado"],
            "orcamentos_convertidos": counts["convertido_em_servico"],
            "taxa_conversao": conversion_rate,
        }
