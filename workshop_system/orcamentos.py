from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from .auth import login_required


def _extract_quote_parts(form_data, available_parts: list) -> tuple[list[dict], dict[int, int]]:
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


def register_orcamento_routes(app, storage) -> None:
    @app.route("/orcamentos")
    @login_required
    def listar_orcamentos():
        return render_template("orcamentos.html", orcamentos=storage.list_orcamentos())

    @app.route("/orcamentos/novo", methods=["GET", "POST"])
    @login_required
    def novo_orcamento():
        clients = storage.list_clients()
        vehicles = storage.list_vehicles()
        parts = storage.list_parts()
        quote_preview = None
        selected_quantities: dict[int, int] = {}

        if request.method == "POST":
            cliente_id_raw = request.form.get("cliente_id", "").strip()
            veiculo_id_raw = request.form.get("veiculo_id", "").strip()
            descricao = request.form.get("descricao", "").strip()
            valor_mao_de_obra_raw = request.form.get("valor_mao_de_obra", "").strip()
            observacoes = request.form.get("observacoes", "").strip()
            action = request.form.get("action", "preview")

            if not cliente_id_raw.isdigit():
                flash("Selecione um cliente valido.", "erro")
            elif not veiculo_id_raw.isdigit():
                flash("Selecione um veiculo valido.", "erro")
            elif not descricao:
                flash("A descricao do servico nao pode ficar vazia.", "erro")
            else:
                try:
                    valor_mao_de_obra = float(valor_mao_de_obra_raw)
                except ValueError:
                    flash("Digite um valor valido de mao de obra.", "erro")
                else:
                    part_items, selected_quantities = _extract_quote_parts(request.form, parts)
                    try:
                        quote_preview = storage.build_orcamento(
                            int(cliente_id_raw),
                            int(veiculo_id_raw),
                            descricao,
                            valor_mao_de_obra,
                            part_items,
                            observacoes,
                        )
                    except ValueError as exc:
                        flash(str(exc), "erro")
                    else:
                        if action == "save":
                            orcamento = storage.create_orcamento(
                                int(cliente_id_raw),
                                int(veiculo_id_raw),
                                descricao,
                                valor_mao_de_obra,
                                part_items,
                                datetime.today().strftime("%Y-%m-%d"),
                                observacoes,
                            )
                            flash("Orcamento criado com sucesso. Orcamento aguardando retorno do cliente.", "sucesso")
                            return redirect(url_for("visualizar_orcamento", id=orcamento["id"]))

        return render_template(
            "novo_orcamento.html",
            clients=clients,
            vehicles=vehicles,
            parts=parts,
            quote_preview=quote_preview,
            selected_quantities=selected_quantities,
            editing_orcamento=None,
        )

    @app.route("/orcamentos/<int:id>")
    @login_required
    def visualizar_orcamento(id: int):
        orcamento = storage.find_orcamento_by_id(id)
        if orcamento is None:
            flash("Orcamento nao encontrado.", "erro")
            return redirect(url_for("listar_orcamentos"))
        return render_template("visualizar_orcamento.html", orcamento=orcamento)

    @app.route("/orcamentos/<int:id>/editar", methods=["GET", "POST"])
    @login_required
    def editar_orcamento(id: int):
        orcamento = storage.find_orcamento_by_id(id)
        if orcamento is None:
            flash("Orcamento nao encontrado.", "erro")
            return redirect(url_for("listar_orcamentos"))
        if orcamento["status"] == "convertido_em_servico":
            flash("Nao e possivel editar um orcamento que ja foi convertido em servico.", "erro")
            return redirect(url_for("visualizar_orcamento", id=id))

        clients = storage.list_clients()
        vehicles = storage.list_vehicles()
        parts = storage.list_parts()
        selected_quantities = {item["part_id"]: item["quantidade"] for item in orcamento["parts"]}
        quote_preview = None

        if request.method == "POST":
            cliente_id_raw = request.form.get("cliente_id", "").strip()
            veiculo_id_raw = request.form.get("veiculo_id", "").strip()
            descricao = request.form.get("descricao", "").strip()
            valor_mao_de_obra_raw = request.form.get("valor_mao_de_obra", "").strip()
            observacoes = request.form.get("observacoes", "").strip()
            action = request.form.get("action", "preview")

            if not cliente_id_raw.isdigit():
                flash("Selecione um cliente valido.", "erro")
            elif not veiculo_id_raw.isdigit():
                flash("Selecione um veiculo valido.", "erro")
            elif not descricao:
                flash("A descricao do servico nao pode ficar vazia.", "erro")
            else:
                try:
                    valor_mao_de_obra = float(valor_mao_de_obra_raw)
                except ValueError:
                    flash("Digite um valor valido de mao de obra.", "erro")
                else:
                    part_items, selected_quantities = _extract_quote_parts(request.form, parts)
                    try:
                        quote_preview = storage.build_orcamento(
                            int(cliente_id_raw),
                            int(veiculo_id_raw),
                            descricao,
                            valor_mao_de_obra,
                            part_items,
                            observacoes,
                            orcamento_id=id,
                        )
                    except ValueError as exc:
                        flash(str(exc), "erro")
                    else:
                        if action == "save":
                            storage.update_orcamento(
                                id,
                                int(cliente_id_raw),
                                int(veiculo_id_raw),
                                descricao,
                                valor_mao_de_obra,
                                part_items,
                                observacoes,
                            )
                            flash("Orcamento atualizado com sucesso.", "sucesso")
                            return redirect(url_for("visualizar_orcamento", id=id))

        return render_template(
            "novo_orcamento.html",
            clients=clients,
            vehicles=vehicles,
            parts=parts,
            quote_preview=quote_preview,
            selected_quantities=selected_quantities,
            editing_orcamento=orcamento,
        )

    @app.route("/orcamentos/<int:id>/aprovar", methods=["POST"])
    @login_required
    def aprovar_orcamento(id: int):
        current = storage.find_orcamento_by_id(id)
        if current and current["status"] != "convertido_em_servico" and storage.update_orcamento_status(id, "aprovado"):
            flash("Orcamento aprovado.", "sucesso")
        else:
            flash("Orcamento nao encontrado.", "erro")
        return redirect(url_for("visualizar_orcamento", id=id))

    @app.route("/orcamentos/<int:id>/recusar", methods=["POST"])
    @login_required
    def recusar_orcamento(id: int):
        current = storage.find_orcamento_by_id(id)
        if current and current["status"] != "convertido_em_servico" and storage.update_orcamento_status(id, "recusado"):
            flash("Orcamento recusado.", "sucesso")
        else:
            flash("Orcamento nao encontrado.", "erro")
        return redirect(url_for("visualizar_orcamento", id=id))

    @app.route("/orcamentos/<int:id>/converter", methods=["POST"])
    @login_required
    def converter_orcamento(id: int):
        try:
            service_id = storage.convert_orcamento_to_service(id, datetime.today().strftime("%Y-%m-%d"))
        except ValueError as exc:
            message = str(exc)
            if "Estoque insuficiente" in message:
                flash("Estoque insuficiente para converter este orcamento em servico.", "erro")
            else:
                flash(message, "erro")
            return redirect(url_for("visualizar_orcamento", id=id))
        flash("Orcamento convertido em servico.", "sucesso")
        return redirect(url_for("editar_servico", service_id=service_id))

    @app.route("/orcamentos/<int:id>/excluir", methods=["POST"])
    @login_required
    def excluir_orcamento(id: int):
        if storage.delete_orcamento(id):
            flash("Orcamento excluido com sucesso.", "sucesso")
        else:
            flash("Nao foi possivel excluir este orcamento.", "erro")
        return redirect(url_for("listar_orcamentos"))
