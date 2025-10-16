from flask import Flask, render_template, request, redirect, url_for, session, flash
from pymongo import MongoClient
from models import find_matches_for_user

# ---------- Flask App ----------
app = Flask(__name__)
app.secret_key = "supersecretkey"  # replace with a real secret key in production

# ---------- MongoDB Setup ----------
client = MongoClient("mongodb://localhost:27017/")
db = client["roommate_match"]
users = db["users"]
profiles = db["profiles"]
likes = db["likes"]


# ---------- Routes ----------
@app.route("/")
def home():
    if "user" not in session:
        return redirect(url_for("login"))
    user_id = session["user"]["user_id"]
    profile = profiles.find_one({"user_id": user_id}) or {}
    return render_template("profile.html", profile=profile)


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
                x.strip()
                for x in request.form.get("languages", "").split(",")
                if x.strip()
            ],
        }
        profiles.update_one({"user_id": user_id}, {"$set": data}, upsert=True)
        flash("Profile updated")
        return redirect(url_for("home"))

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


@app.route("/seed")
def seed():
    # quick dev-only seed trigger
    from seed_data import seed_profiles

    seed_profiles()
    return "Seeded"


# ---------- Run ----------
if __name__ == "__main__":
    app.run(debug=True)
