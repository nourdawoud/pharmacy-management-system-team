from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash
from app.db import get_connection
from auth_db import setup_database

app = Flask(__name__)
app.secret_key = "pharmacy-auth-dashboard-secret"
setup_database()


def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_connection() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login"))


# @app.route("/")
# @login_required
# def dashboard():
#     return f"Logged in as {session['username']} (Shared DB active). Ready for dashboard next!"

@app.route("/")
@login_required
def dashboard():
    return f"""
        <p>Logged in as <strong>{session['username']}</strong> (Shared DB active). Ready for dashboard next!</p>
        <form method="POST" action="{url_for('logout')}">
            <button type="submit">Logout</button>
        </form>
    """

if __name__ == "__main__":
    app.run(debug=True)