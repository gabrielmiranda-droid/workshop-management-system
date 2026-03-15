from functools import wraps

from flask import flash, redirect, session, url_for


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "admin_id" not in session:
            flash("Faca login para acessar o sistema.", "erro")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view
