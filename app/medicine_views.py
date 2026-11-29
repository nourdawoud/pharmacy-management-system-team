"""Flask pages for medicine management. Registered in app/__init__.py."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app import medicines as service


def create_medicines_blueprint():
    bp = Blueprint("medicines", __name__, template_folder="templates")

    @bp.get("/medicines")
    def list_page():
        query = request.args.get("q", "").strip()
        show = request.args.get("show", "active")
        if show not in ("active", "inactive"):
            show = "active"
        items = service.search_medicines(query, status=show)
        return render_template("medicines/list.html", medicines=items, q=query, show=show)

    @bp.route("/medicines/new", methods=["GET", "POST"])
    def create_page():
        if request.method == "POST":
            form = request.form.to_dict()
            try:
                service.add_medicine(form)
            except service.ValidationError as exc:
                return render_template(
                    "medicines/form.html", mode="create", form=form, errors=exc.errors
                ), 400
            flash(f"Added {form['name'].strip()}.", "success")
            return redirect(url_for("medicines.list_page"))
        return render_template("medicines/form.html", mode="create", form={}, errors={})

    @bp.route("/medicines/<int:medicine_id>/edit", methods=["GET", "POST"])
    def edit_page(medicine_id):
        medicine = service.get_medicine(medicine_id)
        if medicine is None:
            abort(404)
        if request.method == "POST":
            form = request.form.to_dict()
            try:
                service.update_medicine(medicine_id, form)
            except service.MedicineNotFoundError:
                abort(404)
            except service.ValidationError as exc:
                # keep the read-only fields so the page can still show them
                shown = {**medicine, **form}
                return render_template(
                    "medicines/form.html", mode="edit", medicine=medicine,
                    form=shown, errors=exc.errors,
                ), 400
            flash(f"Saved changes to {form.get('name', medicine['name']).strip()}.", "success")
            return redirect(url_for("medicines.list_page"))
        return render_template(
            "medicines/form.html", mode="edit", medicine=medicine, form=medicine, errors={}
        )

    @bp.post("/medicines/<int:medicine_id>/deactivate")
    def deactivate(medicine_id):
        medicine = service.get_medicine(medicine_id)
        if medicine is None:
            abort(404)
        service.deactivate_medicine(medicine_id)
        flash(f"Deactivated {medicine['name']}. You can restore it from the deactivated list.",
              "success")
        return redirect(url_for("medicines.list_page"))

    @bp.post("/medicines/<int:medicine_id>/reactivate")
    def reactivate(medicine_id):
        medicine = service.get_medicine(medicine_id, include_inactive=True)
        if medicine is None or medicine["is_active"]:
            abort(404)
        service.reactivate_medicine(medicine_id)
        flash(f"Restored {medicine['name']}.", "success")
        return redirect(url_for("medicines.list_page", show="inactive"))

    return bp
