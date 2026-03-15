import re
from datetime import datetime

from .storage import StorageManager


def validate_client(name: str, phone: str, email: str) -> str | None:
    if not name:
        return "O nome do cliente nao pode ficar vazio."

    phone_digits = re.sub(r"\D", "", phone)
    if len(phone_digits) < 8:
        return "Digite um telefone valido com pelo menos 8 digitos."

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "Digite um e-mail valido."

    return None


def validate_vehicle(
    storage: StorageManager,
    client_id_raw: str,
    brand: str,
    model: str,
    year_raw: str,
    plate: str,
    current_vehicle_id: int | None = None,
) -> tuple[str | None, int, int, str]:
    if not client_id_raw.isdigit():
        return "Selecione um cliente valido.", 0, 0, ""

    client_id = int(client_id_raw)
    if storage.find_client_by_id(client_id) is None:
        return "Cliente nao encontrado.", 0, 0, ""

    if not brand:
        return "A marca nao pode ficar vazia.", 0, 0, ""

    if not model:
        return "O modelo nao pode ficar vazio.", 0, 0, ""

    try:
        year = int(year_raw)
    except ValueError:
        return "Digite um ano valido.", 0, 0, ""

    current_year = datetime.today().year + 1
    if year < 1900 or year > current_year:
        return f"Digite um ano valido entre 1900 e {current_year}.", 0, 0, ""

    normalized_plate = re.sub(r"[^A-Za-z0-9]", "", plate).upper()
    if len(normalized_plate) != 7:
        return "Digite uma placa valida com 7 caracteres alfanumericos.", 0, 0, ""

    existing_vehicle = storage.find_vehicle_by_plate(normalized_plate)
    if existing_vehicle and existing_vehicle.vehicle_id != current_vehicle_id:
        return "Ja existe um veiculo cadastrado com essa placa.", 0, 0, ""

    return None, client_id, year, normalized_plate


def validate_service(
    storage: StorageManager,
    vehicle_id_raw: str,
    description: str,
    labor_hours_raw: str,
    hourly_rate_raw: str,
    date: str,
) -> tuple[str | None, int, float, float, str]:
    if not vehicle_id_raw.isdigit():
        return "Selecione um veiculo valido.", 0, 0.0, 0.0, ""

    vehicle_id = int(vehicle_id_raw)
    if storage.find_vehicle_by_id(vehicle_id) is None:
        return "Veiculo nao encontrado.", 0, 0.0, 0.0, ""

    if not description:
        return "A descricao do servico nao pode ficar vazia.", 0, 0.0, 0.0, ""

    try:
        labor_hours = float(labor_hours_raw)
        hourly_rate = float(hourly_rate_raw)
    except ValueError:
        return "Preencha os valores numericos do servico corretamente.", 0, 0.0, 0.0, ""

    if labor_hours < 0 or hourly_rate < 0:
        return "Os valores do servico devem ser maiores ou iguais a zero.", 0, 0.0, 0.0, ""

    service_date = date or datetime.today().strftime("%Y-%m-%d")
    try:
        datetime.strptime(service_date, "%Y-%m-%d")
    except ValueError:
        return "Digite uma data valida no formato AAAA-MM-DD.", 0, 0.0, 0.0, ""

    return None, vehicle_id, labor_hours, hourly_rate, service_date


def validate_part(
    nome_da_peca: str,
    categoria: str,
    preco_unitario_raw: str,
    quantidade_estoque_raw: str,
    estoque_minimo_raw: str,
) -> tuple[str | None, float, int, int]:
    if not nome_da_peca:
        return "O nome da peca nao pode ficar vazio.", 0.0, 0, 0
    if not categoria:
        return "A categoria da peca nao pode ficar vazia.", 0.0, 0, 0

    try:
        preco_unitario = float(preco_unitario_raw)
        quantidade_estoque = int(quantidade_estoque_raw)
        estoque_minimo = int(estoque_minimo_raw)
    except ValueError:
        return "Preencha os campos numericos da peca corretamente.", 0.0, 0, 0

    if preco_unitario < 0 or quantidade_estoque < 0 or estoque_minimo < 0:
        return "Os valores da peca devem ser maiores ou iguais a zero.", 0.0, 0, 0

    return None, preco_unitario, quantidade_estoque, estoque_minimo
