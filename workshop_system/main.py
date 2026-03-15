from flask import Flask, flash, redirect, render_template, request, session, url_for

from .auth import login_required
from .orcamentos import register_orcamento_routes
from .storage import StorageManager
from .validators import validate_client, validate_part, validate_service, validate_vehicle


def _extract_part_items(form_data, available_parts: list) -> tuple[list[dict], dict[int, int]]:
    items = []
    selected_quantities: dict[int, int] = {}
    for part in available_parts:
        raw_value = form_data.get(f"part_{part.part_id}", "").strip()
        if not raw_value:
            continue
        try:
            quantity = int(raw_value)
        except ValueError:
            continue
        if quantity <= 0:
            continue
        items.append({"part_id": part.part_id, "quantidade": quantity})
        selected_quantities[part.part_id] = quantity
    return items, selected_quantities


def _build_hidden_service_payload(form_data, selected_quantities: dict[int, int]) -> dict:
    payload = {
        "vehicle_id": form_data.get("vehicle_id", "").strip(),
        "description": form_data.get("description", "").strip(),
        "labor_hours": form_data.get("labor_hours", "").strip(),
        "hourly_rate": form_data.get("hourly_rate", "").strip(),
        "date": form_data.get("date", "").strip(),
    }
    for part_id, quantity in selected_quantities.items():
        payload[f"part_{part_id}"] = str(quantity)
    return payload


def register_routes(app: Flask) -> None:
    storage = StorageManager()
    register_orcamento_routes(app, storage)

    @app.context_processor
    def inject_globals() -> dict:
        return {
            "admin_username": session.get("admin_username"),
            "authenticated": "admin_id" in session,
        }

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if "admin_id" in session:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            admin = storage.authenticate_admin(username, password)
            if admin is None:
                flash("Usuario ou senha invalidos.", "erro")
            else:
                session.clear()
                session["admin_id"] = admin["admin_id"]
                session["admin_username"] = admin["username"]
                flash("Login realizado com sucesso.", "sucesso")
                return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        session.clear()
        flash("Sessao encerrada com sucesso.", "sucesso")
        return redirect(url_for("login"))

    @app.route("/")
    @login_required
    def dashboard():
        client_query = request.args.get("cliente", "").strip()
        plate_query = request.args.get("placa", "").strip()
        stats = storage.get_dashboard_stats()
        clients = storage.search_clients_by_name(client_query) if client_query else storage.list_clients()[:5]
        if plate_query:
            vehicle = storage.find_vehicle_by_plate(plate_query)
            vehicles = [vehicle] if vehicle else []
        else:
            vehicles = storage.list_vehicles()[:5]
        return render_template(
            "dashboard.html",
            clients=clients,
            vehicles=vehicles,
            services=storage.list_services()[:6],
            low_stock_parts=storage.get_low_stock_parts()[:5],
            recent_open_quotes=storage.get_recent_open_quotes(),
            client_query=client_query,
            plate_query=plate_query,
            **stats,
        )

    @app.route("/clientes", methods=["GET", "POST"])
    @app.route("/clientes/novo", methods=["GET", "POST"])
    @login_required
    def cadastrar_cliente():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            email = request.form.get("email", "").strip()
            error = validate_client(name, phone, email)
            if error:
                flash(error, "erro")
            else:
                client = storage.add_client(name, phone, email)
                flash(f"Cliente cadastrado com sucesso com ID {client.client_id}.", "sucesso")
                return redirect(url_for("cadastrar_cliente"))
        return render_template("clientes.html", clients=storage.list_clients(), editing_client=None)

    @app.route("/clientes/<int:client_id>/editar", methods=["GET", "POST"])
    @login_required
    def editar_cliente(client_id: int):
        client = storage.find_client_by_id(client_id)
        if client is None:
            flash("Cliente nao encontrado.", "erro")
            return redirect(url_for("cadastrar_cliente"))
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            email = request.form.get("email", "").strip()
            error = validate_client(name, phone, email)
            if error:
                flash(error, "erro")
            else:
                storage.update_client(client_id, name, phone, email)
                flash("Cliente atualizado com sucesso.", "sucesso")
                return redirect(url_for("cadastrar_cliente"))
        return render_template("clientes.html", clients=storage.list_clients(), editing_client=client)

    @app.route("/clientes/<int:client_id>/excluir", methods=["POST"])
    @login_required
    def excluir_cliente(client_id: int):
        if storage.delete_client(client_id):
            flash("Cliente excluido com sucesso.", "sucesso")
        else:
            flash("Cliente nao encontrado.", "erro")
        return redirect(url_for("cadastrar_cliente"))

    @app.route("/veiculos", methods=["GET", "POST"])
    @app.route("/veiculos/novo", methods=["GET", "POST"])
    @login_required
    def cadastrar_veiculo():
        clients = storage.list_clients()
        if not clients:
            flash("Cadastre um cliente antes de adicionar um veiculo.", "erro")
            return redirect(url_for("cadastrar_cliente"))
        if request.method == "POST":
            error, client_id, year, normalized_plate = validate_vehicle(
                storage,
                request.form.get("client_id", "").strip(),
                request.form.get("brand", "").strip(),
                request.form.get("model", "").strip(),
                request.form.get("year", "").strip(),
                request.form.get("plate", "").strip(),
            )
            if error:
                flash(error, "erro")
            else:
                vehicle = storage.add_vehicle(client_id, request.form.get("brand", "").strip(), request.form.get("model", "").strip(), year, normalized_plate)
                flash(f"Veiculo cadastrado com sucesso com ID {vehicle.vehicle_id}.", "sucesso")
                return redirect(url_for("cadastrar_veiculo"))
        return render_template("veiculos.html", clients=clients, vehicles=storage.list_vehicles(), editing_vehicle=None, storage=storage)

    @app.route("/veiculos/<int:vehicle_id>/editar", methods=["GET", "POST"])
    @login_required
    def editar_veiculo(vehicle_id: int):
        vehicle = storage.find_vehicle_by_id(vehicle_id)
        if vehicle is None:
            flash("Veiculo nao encontrado.", "erro")
            return redirect(url_for("cadastrar_veiculo"))
        if request.method == "POST":
            error, client_id, year, normalized_plate = validate_vehicle(
                storage,
                request.form.get("client_id", "").strip(),
                request.form.get("brand", "").strip(),
                request.form.get("model", "").strip(),
                request.form.get("year", "").strip(),
                request.form.get("plate", "").strip(),
                current_vehicle_id=vehicle_id,
            )
            if error:
                flash(error, "erro")
            else:
                storage.update_vehicle(vehicle_id, client_id, request.form.get("brand", "").strip(), request.form.get("model", "").strip(), year, normalized_plate)
                flash("Veiculo atualizado com sucesso.", "sucesso")
                return redirect(url_for("cadastrar_veiculo"))
        return render_template("veiculos.html", clients=storage.list_clients(), vehicles=storage.list_vehicles(), editing_vehicle=vehicle, storage=storage)

    @app.route("/veiculos/<int:vehicle_id>/excluir", methods=["POST"])
    @login_required
    def excluir_veiculo(vehicle_id: int):
        if storage.delete_vehicle(vehicle_id):
            flash("Veiculo excluido com sucesso.", "sucesso")
        else:
            flash("Veiculo nao encontrado.", "erro")
        return redirect(url_for("cadastrar_veiculo"))

    @app.route("/pecas", methods=["GET", "POST"])
    @login_required
    def pecas():
        search_term = request.args.get("busca", "").strip()
        if request.method == "POST":
            error, preco_unitario, quantidade_estoque, estoque_minimo = validate_part(
                request.form.get("nome_da_peca", "").strip(),
                request.form.get("categoria", "").strip(),
                request.form.get("preco_unitario", "").strip(),
                request.form.get("quantidade_estoque", "").strip(),
                request.form.get("estoque_minimo", "").strip(),
            )
            if error:
                flash(error, "erro")
            else:
                part = storage.add_part(
                    request.form.get("nome_da_peca", "").strip(),
                    request.form.get("categoria", "").strip(),
                    preco_unitario,
                    quantidade_estoque,
                    estoque_minimo,
                    request.form.get("fornecedor", "").strip(),
                )
                flash(f"Peca cadastrada com sucesso com ID {part.part_id}.", "sucesso")
                return redirect(url_for("pecas"))
        return render_template("pecas.html", parts=storage.search_parts_by_name(search_term) if search_term else storage.list_parts(), editing_part=None, search_term=search_term)

    @app.route("/pecas/<int:part_id>/editar", methods=["GET", "POST"])
    @login_required
    def editar_peca(part_id: int):
        part = storage.find_part_by_id(part_id)
        if part is None:
            flash("Peca nao encontrada.", "erro")
            return redirect(url_for("pecas"))
        if request.method == "POST":
            error, preco_unitario, quantidade_estoque, estoque_minimo = validate_part(
                request.form.get("nome_da_peca", "").strip(),
                request.form.get("categoria", "").strip(),
                request.form.get("preco_unitario", "").strip(),
                request.form.get("quantidade_estoque", "").strip(),
                request.form.get("estoque_minimo", "").strip(),
            )
            if error:
                flash(error, "erro")
            else:
                storage.update_part(
                    part_id,
                    request.form.get("nome_da_peca", "").strip(),
                    request.form.get("categoria", "").strip(),
                    preco_unitario,
                    quantidade_estoque,
                    estoque_minimo,
                    request.form.get("fornecedor", "").strip(),
                )
                flash("Peca atualizada com sucesso.", "sucesso")
                return redirect(url_for("pecas"))
        return render_template("pecas.html", parts=storage.list_parts(), editing_part=part, search_term="")

    @app.route("/pecas/<int:part_id>/excluir", methods=["POST"])
    @login_required
    def excluir_peca(part_id: int):
        deleted, message = storage.delete_part(part_id)
        if deleted:
            flash("Peca excluida com sucesso.", "sucesso")
        else:
            flash(message or "Peca nao encontrada.", "erro")
        return redirect(url_for("pecas"))

    @app.route("/estoque")
    @login_required
    def estoque():
        search_term = request.args.get("busca", "").strip()
        parts = storage.search_parts_by_name(search_term) if search_term else storage.list_parts()
        return render_template(
            "estoque.html",
            parts=parts,
            low_stock_parts=storage.get_low_stock_parts(),
            total_parts=storage.get_total_parts(),
            inventory_total_value=storage.get_inventory_total_value(),
            search_term=search_term,
        )

    @app.route("/servicos", methods=["GET", "POST"])
    @app.route("/servicos/novo", methods=["GET", "POST"])
    @login_required
    def registrar_servico():
        vehicles = storage.list_vehicles()
        parts = storage.list_parts()
        if not vehicles:
            flash("Cadastre um veiculo antes de registrar um servico.", "erro")
            return redirect(url_for("cadastrar_veiculo"))

        quote_preview = None
        hidden_payload = {}
        selected_quantities: dict[int, int] = {}

        if request.method == "POST":
            action = request.form.get("action", "preview")
            error, vehicle_id, labor_hours, hourly_rate, service_date = validate_service(
                storage,
                request.form.get("vehicle_id", "").strip(),
                request.form.get("description", "").strip(),
                request.form.get("labor_hours", "").strip(),
                request.form.get("hourly_rate", "").strip(),
                request.form.get("date", "").strip(),
            )
            part_items, selected_quantities = _extract_part_items(request.form, parts)
            if error:
                flash(error, "erro")
            else:
                try:
                    quote_preview = storage.build_service_quote(
                        vehicle_id,
                        request.form.get("description", "").strip(),
                        labor_hours,
                        hourly_rate,
                        service_date,
                        part_items,
                    )
                except ValueError as exc:
                    flash(str(exc), "erro")
                else:
                    hidden_payload = _build_hidden_service_payload(request.form, selected_quantities)
                    if action == "confirm":
                        service = storage.create_service_with_parts(
                            vehicle_id,
                            request.form.get("description", "").strip(),
                            labor_hours,
                            hourly_rate,
                            service_date,
                            part_items,
                        )
                        flash(
                            f"Servico registrado com sucesso com custo total de R$ {service.total_cost:.2f}.",
                            "sucesso",
                        )
                        return redirect(url_for("ver_orcamento_servico", service_id=service.service_id))

        return render_template(
            "servicos.html",
            vehicles=vehicles,
            parts=parts,
            services=storage.list_services(),
            editing_service=None,
            editing_part_quantities={},
            quote_preview=quote_preview,
            hidden_payload=hidden_payload,
            selected_quantities=selected_quantities,
            storage=storage,
        )

    @app.route("/servicos/<int:service_id>/editar", methods=["GET", "POST"])
    @login_required
    def editar_servico(service_id: int):
        service = storage.find_service_by_id(service_id)
        if service is None:
            flash("Servico nao encontrado.", "erro")
            return redirect(url_for("registrar_servico"))

        vehicles = storage.list_vehicles()
        parts = storage.list_parts()
        existing_quantities = storage.get_selected_parts_for_service(service_id)
        quote_preview = None
        hidden_payload = {}
        selected_quantities = dict(existing_quantities)

        if request.method == "POST":
            action = request.form.get("action", "preview")
            error, vehicle_id, labor_hours, hourly_rate, service_date = validate_service(
                storage,
                request.form.get("vehicle_id", "").strip(),
                request.form.get("description", "").strip(),
                request.form.get("labor_hours", "").strip(),
                request.form.get("hourly_rate", "").strip(),
                request.form.get("date", "").strip(),
            )
            part_items, selected_quantities = _extract_part_items(request.form, parts)
            if error:
                flash(error, "erro")
            else:
                try:
                    quote_preview = storage.build_service_quote(
                        vehicle_id,
                        request.form.get("description", "").strip(),
                        labor_hours,
                        hourly_rate,
                        service_date,
                        part_items,
                        service_id=service_id,
                    )
                except ValueError as exc:
                    flash(str(exc), "erro")
                else:
                    hidden_payload = _build_hidden_service_payload(request.form, selected_quantities)
                    if action == "confirm":
                        storage.update_service_with_parts(
                            service_id,
                            vehicle_id,
                            request.form.get("description", "").strip(),
                            labor_hours,
                            hourly_rate,
                            service_date,
                            part_items,
                        )
                        flash("Servico atualizado com sucesso.", "sucesso")
                        return redirect(url_for("ver_orcamento_servico", service_id=service_id))

        return render_template(
            "servicos.html",
            vehicles=vehicles,
            parts=parts,
            services=storage.list_services(),
            editing_service=service,
            editing_part_quantities=existing_quantities,
            quote_preview=quote_preview,
            hidden_payload=hidden_payload,
            selected_quantities=selected_quantities,
            storage=storage,
        )

    @app.route("/servicos/<int:service_id>/excluir", methods=["POST"])
    @login_required
    def excluir_servico(service_id: int):
        if storage.delete_service(service_id):
            flash("Servico excluido com sucesso.", "sucesso")
        else:
            flash("Servico nao encontrado.", "erro")
        return redirect(url_for("registrar_servico"))

    @app.route("/servicos/<int:service_id>/orcamento")
    @login_required
    def ver_orcamento_servico(service_id: int):
        budget = storage.get_service_budget(service_id)
        if budget is None:
            flash("Orcamento nao encontrado.", "erro")
            return redirect(url_for("registrar_servico"))
        return render_template("orcamento.html", budget=budget)

    @app.route("/historico-servicos")
    @login_required
    def historico_servicos():
        vehicle_id_raw = request.args.get("vehicle_id", "").strip()
        plate_query = request.args.get("placa", "").strip()
        selected_vehicle = None
        services = storage.list_services()
        if vehicle_id_raw:
            try:
                vehicle_id = int(vehicle_id_raw)
            except ValueError:
                flash("Selecione um veiculo valido.", "erro")
            else:
                selected_vehicle = storage.find_vehicle_by_id(vehicle_id)
                services = storage.get_services_by_vehicle(vehicle_id) if selected_vehicle else []
                if selected_vehicle is None:
                    flash("Veiculo nao encontrado.", "erro")
        elif plate_query:
            selected_vehicle = storage.find_vehicle_by_plate(plate_query)
            if selected_vehicle is None:
                flash("Nenhum veiculo encontrado com essa placa.", "erro")
                services = []
            else:
                services = storage.get_services_by_vehicle(selected_vehicle.vehicle_id)
        return render_template(
            "historico_servicos.html",
            vehicles=storage.list_vehicles(),
            selected_vehicle=selected_vehicle,
            services=services,
            plate_query=plate_query,
            storage=storage,
        )

    @app.route("/relatorios")
    @login_required
    def relatorios():
        stats = storage.get_dashboard_stats()
        return render_template(
            "relatorios.html",
            vehicles_with_services=storage.get_vehicle_service_report(),
            top_used_parts=storage.get_top_used_parts(),
            low_stock_parts=storage.get_low_stock_parts(),
            budget_report=storage.get_budget_report_by_service(),
            quote_metrics=storage.get_quote_metrics(),
            **stats,
        )
