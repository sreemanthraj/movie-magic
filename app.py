"""Movie Magic - Smart Movie Ticket Booking System (Flask Application)."""

from functools import wraps
import re

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from services.errors import ConflictError, NotFoundError, ValidationError
from services.repository import create_store

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _valid_seat_codes():
    """Return the set of all valid seat identifiers (e.g., A1..F10)."""
    return {
        f"{row}{num}"
        for row in Config.SEAT_ROWS
        for num in range(1, Config.SEATS_PER_ROW + 1)
    }


def _calculate_total(base_price, seats):
    """Compute authoritative ticket total using server-side row pricing."""
    total = 0
    for seat in seats:
        row = seat[0].upper()
        total += int(base_price) + (
            Config.VIP_SURCHARGE if row in Config.VIP_ROWS else 0
        )
    return total


def create_app(store=None):
    """Application factory for Movie Magic."""
    app = Flask(__name__)
    app.config.from_object(Config)
    app.secret_key = Config.SECRET_KEY

    app.store = store or create_store()
    valid_seats = _valid_seat_codes()
    total_capacity = len(Config.SEAT_ROWS) * Config.SEATS_PER_ROW

    def get_current_user():
        email = session.get("user_email")
        if not email:
            return None
        user = app.store.get_user(email)
        if not user:
            session.pop("user_email", None)
            session.pop("user_name", None)
            return None
        return user

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not get_current_user():
                flash("Please log in to continue with your booking.", "warning")
                return redirect(url_for("login", next=request.full_path))
            return view(*args, **kwargs)

        return wrapped

    @app.context_processor
    def inject_globals():
        filters = app.store.get_filters()
        return {
            "current_user": get_current_user(),
            "backend_mode": app.store.backend_name,
            "all_cities": filters["cities"],
            "all_genres": filters["genres"],
            "total_capacity": total_capacity,
        }

    @app.route("/health")
    def health():
        return jsonify({"status": "ok", "backend": app.store.backend_name})

    @app.route("/")
    def index():
        city = request.args.get("city", "").strip()
        genre = request.args.get("genre", "").strip()
        query = request.args.get("q", "").strip()
        movies = app.store.list_movies(city=city, genre=genre, query=query)
        return render_template(
            "index.html",
            movies=movies,
            selected_city=city,
            selected_genre=genre,
            search_query=query,
        )

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if get_current_user():
            return redirect(url_for("index"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            city = request.form.get("city", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if len(name) < 2:
                flash("Please enter your full name (at least 2 characters).", "error")
                return render_template("register.html", form=request.form), 400
            if not EMAIL_RE.match(email):
                flash("Please enter a valid email address.", "error")
                return render_template("register.html", form=request.form), 400
            if len(password) < 6:
                flash("Password must be at least 6 characters long.", "error")
                return render_template("register.html", form=request.form), 400
            if password != confirm_password:
                flash("Passwords do not match.", "error")
                return render_template("register.html", form=request.form), 400

            try:
                user = app.store.create_user(
                    {
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "city": city,
                        "password_hash": generate_password_hash(password),
                    }
                )
            except ConflictError as exc:
                flash(str(exc), "error")
                return render_template("register.html", form=request.form), 409

            session["user_email"] = user["email"]
            session["user_name"] = user["name"]

            if user.get("sns_subscription") == "PENDING_EMAIL_CONFIRMATION":
                flash(
                    "Account created! Check your inbox to confirm your Amazon SNS email subscription for instant ticket alerts.",
                    "success",
                )
            else:
                flash("Welcome to Movie Magic! Your account is ready.", "success")
            return redirect(url_for("index"))

        return render_template("register.html", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if get_current_user():
            return redirect(url_for("index"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            display_name = request.form.get("name", "").strip()
            next_url = request.args.get("next") or request.form.get("next") or ""

            if not EMAIL_RE.match(email):
                flash("Please enter a valid email address.", "error")
                return render_template("login.html", email=email, next_url=next_url), 400
            if len(password) < 6:
                flash("Password must be at least 6 characters long.", "error")
                return render_template("login.html", email=email, next_url=next_url), 400

            user = app.store.get_user(email)
            if user:
                if not check_password_hash(user["password_hash"], password):
                    flash("Invalid email or password.", "error")
                    return render_template("login.html", email=email, next_url=next_url), 401
                flash(f"Welcome back, {user['name']}!", "success")
            else:
                inferred_name = (
                    display_name
                    if len(display_name) >= 2
                    else email.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
                )
                user = app.store.create_user(
                    {
                        "name": inferred_name,
                        "email": email,
                        "phone": "",
                        "city": "",
                        "password_hash": generate_password_hash(password),
                    }
                )
                if user.get("sns_subscription") == "PENDING_EMAIL_CONFIRMATION":
                    flash(
                        f"Signed in as {user['name']}! Check your inbox to confirm your Amazon SNS email subscription.",
                        "success",
                    )
                else:
                    flash(f"Signed in as {user['name']}! You're ready to book.", "success")

            session["user_email"] = user["email"]
            session["user_name"] = user["name"]

            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("index"))

        return render_template(
            "login.html",
            email="",
            next_url=request.args.get("next", ""),
        )

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    def _parse_time_minutes(time_str):
        try:
            parts = time_str.strip().split()
            hh, mm = [int(x) for x in parts[0].split(":")]
            ampm = parts[1].upper() if len(parts) > 1 else "AM"
            if ampm == "PM" and hh != 12:
                hh += 12
            if ampm == "AM" and hh == 12:
                hh = 0
            return hh * 60 + mm
        except (ValueError, IndexError):
            return 0

    @app.route("/movie/<movie_id>")
    def movie_detail(movie_id):
        movie = app.store.get_movie(movie_id)
        if not movie:
            abort(404)

        selected_city = request.args.get("city", "").strip()
        all_shows = list(movie.get("shows", {}).values())
        available_dates = []
        for candidate in ("Today", "Tomorrow"):
            if any(s.get("show_date") == candidate for s in all_shows):
                available_dates.append(candidate)

        requested_date = request.args.get("date", "").strip()
        if requested_date == "all":
            selected_date = "all"
        elif requested_date in available_dates:
            selected_date = requested_date
        elif "Today" in available_dates:
            selected_date = "Today"
        else:
            selected_date = "all"

        selected_slot = request.args.get("slot", "").strip()

        filtered = []
        for s in all_shows:
            if selected_city and s.get("city", "").lower() != selected_city.lower():
                continue
            if selected_date != "all" and s.get("show_date") != selected_date:
                continue
            mins = _parse_time_minutes(s.get("show_time", ""))
            if selected_slot == "morning" and mins >= 12 * 60:
                continue
            if selected_slot == "after5" and mins < 17 * 60:
                continue
            filtered.append(s)

        grouped = {}
        for show in filtered:
            key = (show.get("theater", ""), show.get("city", ""))
            if key not in grouped:
                words = [w[0].upper() for w in show.get("theater", "MM").split()[:2] if w]
                grouped[key] = {
                    "theater": show.get("theater", ""),
                    "city": show.get("city", ""),
                    "badge": "".join(words) or "MM",
                    "shows": [],
                }
            booked_count = len(show.get("booked_seats", []))
            available = total_capacity - booked_count
            mins = _parse_time_minutes(show.get("show_time", ""))
            if available <= 0:
                status = "sold_out"
            elif available <= 48:
                status = "almost_full"
            elif available <= 55:
                status = "filling_fast"
            elif mins < 10 * 60:
                status = "early_morning"
            else:
                status = "available"

            enriched = dict(show)
            enriched["available_count"] = available
            enriched["slot_status"] = status
            enriched["is_early_morning"] = mins < 10 * 60
            enriched["_sort_mins"] = mins
            grouped[key]["shows"].append(enriched)

        theater_groups = sorted(grouped.values(), key=lambda g: (g["city"], g["theater"]))
        for group in theater_groups:
            group["shows"].sort(key=lambda s: (s.get("show_date", ""), s["_sort_mins"]))

        return render_template(
            "movie_detail.html",
            movie=movie,
            theater_groups=theater_groups,
            available_dates=available_dates,
            selected_city=selected_city,
            selected_date=selected_date,
            selected_slot=selected_slot,
        )

    @app.route("/book/<movie_id>/<show_id>", methods=["GET", "POST"])
    def book_show(movie_id, show_id):
        movie = app.store.get_movie(movie_id)
        if not movie:
            abort(404)
        show = movie.get("shows", {}).get(show_id)
        if not show:
            abort(404)

        if request.method == "POST":
            user = get_current_user()
            if not user:
                flash("Please log in to complete your ticket booking.", "warning")
                return redirect(url_for("login", next=url_for("book_show", movie_id=movie_id, show_id=show_id)))

            raw_seats = request.form.get("selected_seats", "")
            seats = sorted(
                {s.strip().upper() for s in raw_seats.split(",") if s.strip()}
            )
            if not seats:
                flash("Please select at least one seat from the seat map.", "error")
                return redirect(url_for("book_show", movie_id=movie_id, show_id=show_id))

            invalid = [s for s in seats if s not in valid_seats]
            if invalid:
                flash(f"Invalid seat selection: {', '.join(invalid)}", "error")
                return redirect(url_for("book_show", movie_id=movie_id, show_id=show_id))

            if len(seats) > 8:
                flash("You can book up to 8 seats in a single transaction.", "error")
                return redirect(url_for("book_show", movie_id=movie_id, show_id=show_id))

            total_amount = _calculate_total(show["price"], seats)
            try:
                booking = app.store.book_seats(
                    user=user,
                    movie_id=movie_id,
                    show_id=show_id,
                    seats=seats,
                    total_amount=total_amount,
                )
            except (ConflictError, ValidationError, NotFoundError) as exc:
                flash(str(exc), "error")
                return redirect(url_for("book_show", movie_id=movie_id, show_id=show_id))

            flash(
                f"Booking {booking['booking_id']} confirmed! Confirmation sent via Amazon SNS.",
                "success",
            )
            return redirect(url_for("booking_confirmation", booking_id=booking["booking_id"]))

        return render_template(
            "seat_selection.html",
            movie=movie,
            show=show,
            seat_rows=Config.SEAT_ROWS,
            seats_per_row=Config.SEATS_PER_ROW,
            vip_rows=Config.VIP_ROWS,
            vip_surcharge=Config.VIP_SURCHARGE,
        )

    @app.route("/booking/<booking_id>")
    @login_required
    def booking_confirmation(booking_id):
        booking = app.store.get_booking(booking_id)
        if not booking or booking.get("user_email") != session.get("user_email"):
            abort(404)
        movie = app.store.get_movie(booking.get("movie_id", ""))
        return render_template("booking_confirmation.html", booking=booking, movie=movie)

    @app.route("/my-bookings")
    @login_required
    def my_bookings():
        bookings = app.store.get_user_bookings(session["user_email"])
        return render_template("my_bookings.html", bookings=bookings)

    @app.route("/booking/<booking_id>/cancel", methods=["POST"])
    @login_required
    def cancel_booking(booking_id):
        try:
            app.store.cancel_booking(booking_id, session["user_email"])
            flash(f"Booking {booking_id} has been cancelled and seats released.", "info")
        except NotFoundError:
            flash("Booking not found.", "error")
        return redirect(url_for("my_bookings"))

    @app.route("/api/movies")
    def api_movies():
        city = request.args.get("city", "").strip()
        genre = request.args.get("genre", "").strip()
        query = request.args.get("q", "").strip()
        movies = app.store.list_movies(city=city, genre=genre, query=query)
        return jsonify({"count": len(movies), "movies": movies})

    @app.route("/api/shows/<movie_id>/<show_id>/seats")
    def api_show_seats(movie_id, show_id):
        movie = app.store.get_movie(movie_id)
        if not movie or show_id not in movie.get("shows", {}):
            return jsonify({"error": "Show not found"}), 404
        show = movie["shows"][show_id]
        booked = show.get("booked_seats", [])
        return jsonify(
            {
                "movie_id": movie_id,
                "show_id": show_id,
                "booked_seats": booked,
                "available_count": total_capacity - len(booked),
                "total_capacity": total_capacity,
            }
        )

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Page not found."), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
