from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_bcrypt import Bcrypt
from pymongo import MongoClient
from models import find_matches_for_user

app = Flask(__name__)
app.secret_key = "supersecretkey"  # Change in production
bcrypt = Bcrypt(app)

# MongoDB setup
client = MongoClient("mongodb://localhost:27017/")
db = client["roommate_match"]
users = db["users"]
profiles = db["profiles"]
likes = db["likes"]

# ---------- Home ----------
@app.route("/")
def home():
    if "user" in session:
        return redirect(url_for("dashboard"))
    return render_template("landing.html")

# ---------- Register ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if "user" in session:  # already logged in
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if users.find_one({"username": username}):
            flash("Username already exists")
            return redirect(url_for("register"))

        users.insert_one({"username": username, "password": password})
        flash("Registration successful. Please log in.")
        return redirect(url_for("login"))

    return render_template("register.html")


# ---------- Login ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if "user" in session:  # already logged in
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        user = users.find_one({"username": username, "password": password})
        if user:
            session["user"] = {"user_id": str(user["_id"]), "username": username}
            flash("Welcome back, " + username + "!")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid username or password")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("Logged out")
    return redirect(url_for("login"))

# ---------- Dashboard ----------
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))
    user_id = session["user"]["user_id"]
    profile = profiles.find_one({"user_id": user_id}) or {}
    return render_template("profile.html", profile=profile)

# ---------- Profile ----------
@app.route("/profile/edit", methods=["GET", "POST"])
def edit_profile():
    if "user" not in session:
        return redirect(url_for("login"))

    user_id = session["user"]["user_id"]
    if request.method == "POST":
        data = {
            "user_id": user_id,
            "about": request.form.get("about", ""),
            "location": request.form.get("location", ""),
            "budget": request.form.get("budget", ""),
            "cleanliness": request.form.get("cleanliness", ""),
            "sleep_schedule": request.form.get("sleep_schedule", ""),
            "study_habits": request.form.get("study_habits", ""),
            "languages": [
                x.strip() for x in request.form.get("languages", "").split(",") if x.strip()
            ],
        }
        profiles.update_one({"user_id": user_id}, {"$set": data}, upsert=True)
        flash("Profile updated")
        return redirect(url_for("dashboard"))

    profile = profiles.find_one({"user_id": user_id}) or {}
    return render_template("edit_profile.html", profile=profile)

# ---------- Matching ----------
@app.route("/matches")
def matches():
    if "user" not in session:
        return redirect(url_for("login"))
    user_id = session["user"]["user_id"]
    recs = find_matches_for_user(user_id, top_k=20)
    return render_template("matches.html", recs=recs)

@app.route("/like/<other_id>", methods=["POST"])
def like(other_id):
    if "user" not in session:
        return redirect(url_for("login"))
    user_id = session["user"]["user_id"]
    likes.update_one(
        {"from": user_id, "to": other_id},
        {"$set": {"from": user_id, "to": other_id}},
        upsert=True,
    )
    flash("Liked")
    return redirect(url_for("matches"))

# ---------- Dev Seed ----------
@app.route("/seed")
def seed():
    from seed_data import seed_profiles
    seed_profiles()
    return "Seeded"

# ---------- Run ----------
if __name__ == "__main__":
    app.run(debug=True)
