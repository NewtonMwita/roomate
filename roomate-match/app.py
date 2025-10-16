from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_bcrypt import Bcrypt
from flask_socketio import SocketIO
from pymongo import MongoClient
from datetime import datetime
from bson import ObjectId

# ---------------- App setup ----------------
app = Flask(__name__)
app.secret_key = "supersecretkey"
bcrypt = Bcrypt(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# ---------- MongoDB Setup ----------
client = MongoClient("mongodb://localhost:27017/")
db = client["roommate_match"]
users = db["users"]
profiles = db["profiles"]
reviews = db["reviews"]
reports = db["reports"]
chats = db["chats"]
blocks = db["blocks"]
matches_collection = db["matches"]

# ---------- Helpers ----------
def current_user_id():
    return session.get("user_id")

def current_username():
    return session.get("username")

def safe_objectid(val):
    try:
        return ObjectId(val)
    except Exception:
        return None

# ---------------- Landing / Home ----------------
@app.route("/")
def home():
    return render_template("landing.html")



@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------- Register ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("Please fill all fields.", "danger")
            return redirect(url_for("register"))

        if users.find_one({"$or": [{"username": username}, {"email": email}]}):
            flash("Username or email already exists.", "danger")
            return redirect(url_for("register"))

        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        result = users.insert_one({
            "username": username,
            "email": email,
            "password": hashed_pw,
            "created_at": datetime.utcnow(),
            "blocked_users": []
        })
        user_id = str(result.inserted_id)

        profiles.insert_one({
            "user_id": user_id,
            "username": username,
            "about": "",
            "location": "",
            "budget": "",
            "cleanliness": "",
            "interests": ""
        })

        session["user_id"] = user_id
        session["username"] = username
        flash("Registration successful!", "success")
        return redirect(url_for("dashboard"))

    return render_template("register.html")

# ---------------- Login ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email_or_username = (request.form.get("username") or request.form.get("email") or "").strip()
        password = request.form.get("password", "")

        if not email_or_username or not password:
            flash("Please enter both username/email and password.", "danger")
            return redirect(url_for("login"))

        user = users.find_one({
            "$or": [
                {"username": email_or_username},
                {"email": email_or_username.lower()}
            ]
        })

        if user and bcrypt.check_password_hash(user["password"], password):
            session["user_id"] = str(user["_id"])
            session["username"] = user["username"]
            flash("Login successful!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid credentials.", "danger")
            return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    user_id = current_user_id()
    if not user_id:
        return redirect(url_for("login"))

    profile = profiles.find_one({"user_id": user_id}) or {}
    user_reviews = list(reviews.find({"to_user": user_id}).sort("created_at", -1))
    avg_rating = round(sum(r.get("rating", 0) for r in user_reviews) / len(user_reviews), 1) if user_reviews else None

    all_users = []
    try:
        oid = safe_objectid(user_id)
        if oid:
            all_users = list(users.find({"_id": {"$ne": oid}}, {"password": 0}))
        else:
            all_users = list(users.find({}, {"password": 0}))
    except Exception:
        all_users = []

    return render_template(
        "dashboard.html",
        profile=profile,
        reviews=user_reviews,
        username=current_username(),
        avg_rating=avg_rating,
        all_users=all_users
    )

# ---------------- Edit Profile ----------------
@app.route("/edit_profile", methods=["GET", "POST"])
def edit_profile():
    user_id = current_user_id()
    if not user_id:
        return redirect(url_for("login"))

    profile = profiles.find_one({"user_id": user_id}) or {}
    if request.method == "POST":
        data = {
            "about": request.form.get("about", "").strip(),
            "location": request.form.get("location", "").strip(),
            "budget": request.form.get("budget", "").strip(),
            "cleanliness": request.form.get("cleanliness", "").strip(),
            "interests": request.form.get("interests", "").strip().lower()
        }
        if "username" in session:
            data["username"] = session["username"]
        profiles.update_one({"user_id": user_id}, {"$set": data}, upsert=True)
        flash("Profile updated!", "success")
        return redirect(url_for("dashboard"))

    return render_template("edit_profile.html", profile=profile)

# ---------------- View Profiles ----------------
@app.route("/profiles", methods=["GET", "POST"])
@app.route("/view_profiles", methods=["GET", "POST"])
def view_profiles():
    user_id = current_user_id()
    if not user_id:
        return redirect(url_for("login"))

    filters = {"user_id": {"$ne": user_id}}
    if request.method == "POST":
        location = request.form.get("location")
        budget = request.form.get("budget")
        if location:
            filters["location"] = {"$regex": location, "$options": "i"}
        if budget:
            try:
                filters["budget"] = {"$lte": int(budget)}
            except ValueError:
                pass

    all_profiles = list(profiles.find(filters))
    return render_template("profiles.html", profiles=all_profiles)

# ---------------- Matches ----------------
@app.route("/matches")
def matches():
    if "username" not in session:
        return redirect(url_for("login"))

    current_user = users.find_one({"username": session["username"]})
    if not current_user:
        flash("User not found.", "danger")
        return redirect(url_for("dashboard"))

    current_profile = profiles.find_one({"user_id": str(current_user["_id"])})
    if not current_profile:
        return render_template("matches.html", matches=[], no_profile_message="Please complete your profile to find matches.")

    user_location = current_profile.get("location", "").strip()
    user_budget = current_profile.get("budget", "").strip()
    user_cleanliness = current_profile.get("cleanliness", "").strip()
    user_interests = current_profile.get("interests", "").strip().lower()

    query_clauses = []
    if user_location:
        query_clauses.append({"location": user_location})
    if user_budget:
        query_clauses.append({"budget": user_budget})
    if user_cleanliness:
        query_clauses.append({"cleanliness": user_cleanliness})
    if user_interests:
        query_clauses.append({"interests": {"$regex": user_interests, "$options": "i"}})

    if not query_clauses:
        return render_template("matches.html", matches=[], no_profile_message="Your profile has no matching criteria yet. Please update it to find matches.")

    blocked_ids = current_user.get("blocked_users", [])
    blocked_ids = [str(b) for b in blocked_ids]

    compatible_users = list(profiles.find({
        "user_id": {"$ne": str(current_user["_id"]), "$nin": blocked_ids},
        "$or": query_clauses
    }))

    return render_template("matches.html", matches=compatible_users, no_profile_message=None)

# ---------------- View Single Profile ----------------
@app.route("/profile/<user_id>")
def view_profile(user_id):
    if "username" not in session:
        return redirect(url_for("login"))

    profile_doc = profiles.find_one({"user_id": user_id})
    user_doc = None
    try:
        user_doc = users.find_one({"_id": ObjectId(user_id)})
    except Exception:
        user_doc = users.find_one({"_id": user_id})

    if not profile_doc and not user_doc:
        flash("Profile not found.", "danger")
        return redirect(url_for("matches"))

    display = {}
    if profile_doc:
        display.update(profile_doc)
    if user_doc:
        display.setdefault("username", user_doc.get("username"))
        display.setdefault("email", user_doc.get("email"))

    profile_reviews = list(reviews.find({"to_user": user_id}).sort("created_at", -1))

    return render_template("profile_view.html", profile=display, reviews=profile_reviews)

# ---------------- Chat ----------------
@app.route("/chat/<user_id>", methods=["GET", "POST"])
def chat(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    current_user_id_session = session["user_id"]

    if request.method == "POST":
        message = request.form.get("message")
        if message:
            chats.insert_one({
                "sender_id": current_user_id_session,
                "receiver_id": user_id,
                "message": message,
                "timestamp": datetime.now()
            })

    chat_history = list(chats.find({
        "$or": [
            {"sender_id": current_user_id_session, "receiver_id": user_id},
            {"sender_id": user_id, "receiver_id": current_user_id_session}
        ]
    }).sort("timestamp", 1))

    receiver_profile = profiles.find_one({"user_id": user_id})
    return render_template("chat.html", chat_history=chat_history, receiver=receiver_profile)

# ---------------- Block User ----------------
@app.route("/block_user/<blocked_id>", methods=["POST"])
def block_user(blocked_id):
    if "username" not in session:
        return redirect(url_for("login"))

    current_user = users.find_one({"username": session["username"]})
    if not current_user:
        return redirect(url_for("dashboard"))

    users.update_one(
        {"_id": current_user["_id"]},
        {"$addToSet": {"blocked_users": blocked_id}}
    )

    flash("User has been blocked successfully.", "success")
    return redirect(url_for("dashboard"))

# ---------------- Report User ----------------
@app.route("/report_user/<to_user>", methods=["POST"])
def report_user(to_user):
    if "username" not in session:
        return redirect(url_for("login"))

    from_user = users.find_one({"username": session["username"]})
    if not from_user:
        return redirect(url_for("dashboard"))

    reason = request.form.get("reason", "No reason provided")
    timestamp = datetime.utcnow()

    reports.insert_one({
        "from_user": str(from_user["_id"]),
        "to_user": to_user,
        "reason": reason,
        "timestamp": timestamp
    })

    flash("User has been reported successfully.", "warning")
    return redirect(url_for("dashboard"))

# ---------------- Send Match Request ----------------
@app.route("/send_match_request/<user_id>")
def send_match_request(user_id):
    if "username" not in session:
        return redirect(url_for("login"))

    current_username_session = session["username"]
    user_to_match = None
    try:
        user_to_match = users.find_one({"_id": ObjectId(user_id)})
    except Exception:
        user_to_match = users.find_one({"_id": user_id})

    if not user_to_match:
        flash("User not found.", "danger")
        return redirect(url_for("matches"))

    matches_collection.insert_one({
        "from": current_username_session,
        "to": user_to_match.get("username") or str(user_to_match.get("_id")),
        "created_at": datetime.utcnow()
    })

    flash(f"You’ve matched with {user_to_match.get('username', 'that user')}!", "success")
    return redirect(url_for("matches"))

# ---------------- Review ----------------
@app.route('/review/<to_user>', methods=['POST'])
def review(to_user):
    if 'username' not in session:
        return redirect(url_for('login'))

    from_user = session['username']
    review_text = request.form.get('review_text', '').strip()
    rating = request.form.get('rating', '').strip()

    if not review_text or not rating:
        flash("Please provide both a review and a rating.", "danger")
        return redirect(url_for('view_profile', user_id=to_user))

    try:
        rating_int = int(rating)
        if rating_int < 1 or rating_int > 5:
            raise ValueError
    except ValueError:
        flash("Rating must be between 1 and 5.", "warning")
        return redirect(url_for('view_profile', user_id=to_user))

    reviews.insert_one({
        "to_user": to_user,
        "from_user": from_user,
        "review_text": review_text,
        "rating": rating_int,
        "created_at": datetime.utcnow()
    })

    flash("Your review has been submitted successfully!", "success")
    return redirect(url_for('view_profile', user_id=to_user))

# ---------------- Run ----------------
if __name__ == "__main__":
    socketio.run(app, debug=True)
