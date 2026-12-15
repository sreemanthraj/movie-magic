"""Default catalog seed data for Movie Magic."""

from copy import deepcopy


def _build_shows(prefix, city_theaters, base_price=240, fmt="2D"):
    """Generate realistic multi-slot Today & Tomorrow showtimes for a movie."""
    slots = [
        ("0", "08:45 AM", "4K DOLBY ATMOS", "Today", base_price - 30, ["C4", "C5"]),
        ("1", "12:15 PM", "LASER IMAX", "Today", base_price, ["B4", "B5", "C4", "C5", "D5"]),
        ("2", "03:45 PM", "4K DOLBY 7.1", "Today", base_price, ["C3", "C4", "D4"]),
        ("3", "06:30 PM", "LASER IMAX", "Today", base_price + 40, ["C4", "C5", "C6", "D5"]),
        (
            "4",
            "09:45 PM",
            "DOLBY ATMOS",
            "Today",
            base_price + 60,
            ["B3", "B4", "B5", "C3", "C4", "C5", "C6", "D4", "D5", "D6", "E4", "E5", "E6"],
        ),
        ("5", "07:15 PM", "LASER IMAX", "Tomorrow", base_price + 20, []),
    ]
    shows = {}
    for idx, (city_code, city, theater) in enumerate(city_theaters):
        for suffix, show_time, screen, show_date, price, booked in slots:
            # First city gets all 6 slots; other cities get 3-4 varied slots
            if idx > 0 and suffix in ("0", "2"):
                continue
            show_id = f"sh-{prefix}-{city_code}-{suffix}"
            # Keep deterministic compatibility ID sh-001-hyd-1 for mov-001 tests
            if prefix == "001" and city_code == "hyd" and suffix == "3":
                show_id = "sh-001-hyd-1"
            shows[show_id] = {
                "show_id": show_id,
                "city": city,
                "theater": theater,
                "screen": screen,
                "format": fmt,
                "show_date": show_date,
                "show_time": show_time,
                "price": price,
                "booked_seats": list(booked),
                "version": 1,
            }
    return shows


SEED_MOVIES = [
    {
        "movie_id": "mov-001",
        "title": "Interstellar",
        "genre": "Sci-Fi",
        "language": "English",
        "duration": "2h 49m",
        "rating": "9.4",
        "certificate": "UA",
        "release_year": "2026",
        "poster_url": "/static/img/posters/interstellar.jpg",
        "poster_gradient": "linear-gradient(135deg, #090d16 0%, #1e293b 55%, #b45309 100%)",
        "tagline": "Mankind was born on Earth. It was never meant to die here.",
        "description": (
            "A team of explorers journeys through a newly discovered wormhole beyond Saturn "
            "to ensure humanity's survival across distant worlds."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Mumbai", "Delhi"],
        "shows": _build_shows(
            "001",
            [
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("blr", "Bengaluru", "PVR Vega City, Bannerghatta"),
                ("bom", "Mumbai", "INOX Megaplex, Malad"),
                ("del", "Delhi", "PVR Director's Cut, Vasant Kunj"),
            ],
            base_price=260,
            fmt="IMAX 2D",
        ),
    },
    {
        "movie_id": "mov-002",
        "title": "Salaar: Part 1 – Ceasefire",
        "genre": "Action",
        "language": "Telugu",
        "duration": "2h 55m",
        "rating": "9.1",
        "certificate": "A",
        "release_year": "2023",
        "poster_url": "/static/img/posters/salaar.jpg",
        "poster_gradient": "linear-gradient(135deg, #18181b 0%, #3f3f46 50%, #09090b 100%)",
        "tagline": "The most violent men called one man the most violent.",
        "description": (
            "In the dystopian city-state of Khansaar, a reluctant exiled warrior returns "
            "to keep a lifelong promise to his friend amid a ruthless battle for the throne."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Chennai", "Mumbai"],
        "shows": _build_shows(
            "002",
            [
                ("hyd", "Hyderabad", "Prasads Multiplex, Necklace Road"),
                ("blr", "Bengaluru", "PVR Orion Mall, Rajajinagar"),
                ("maa", "Chennai", "Sathyam Cinemas, Royapettah"),
                ("bom", "Mumbai", "PVR Phoenix, Lower Parel"),
            ],
            base_price=260,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-003",
        "title": "Avengers: Doomsday",
        "display_order": 3,
        "genre": "Action",
        "language": "English",
        "duration": "2h 35m",
        "rating": "9.3",
        "certificate": "UA13+",
        "release_year": "2026",
        "poster_url": "/static/img/posters/avengers-doomsday.webp",
        "poster_gradient": "linear-gradient(135deg, #052e16 0%, #065f46 50%, #09090b 100%)",
        "tagline": "Every universe faces its reckoning.",
        "description": (
            "As fractured timelines collide across the multiverse, Earth's mightiest heroes "
            "unite against Doctor Doom in a battle for existence itself."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Mumbai", "Delhi", "Chennai"],
        "shows": _build_shows(
            "003",
            [
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("blr", "Bengaluru", "PVR Forum Rex, Koramangala"),
                ("bom", "Mumbai", "PVR Jio World Drive, BKC"),
                ("del", "Delhi", "PVR Select Citywalk, Saket"),
                ("maa", "Chennai", "PVR Palazzo, Vadapalani"),
            ],
            base_price=300,
            fmt="IMAX 3D",
        ),
    },
    {
        "movie_id": "mov-004",
        "title": "Dune: Part Three",
        "genre": "Sci-Fi",
        "language": "English",
        "duration": "2h 50m",
        "rating": "9.1",
        "certificate": "UA",
        "release_year": "2026",
        "poster_url": "/static/img/posters/dune-part3.jpg",
        "poster_gradient": "linear-gradient(135deg, #451a03 0%, #b45309 50%, #0c0a09 100%)",
        "tagline": "Power demands a price across the sands.",
        "description": (
            "Twelve years into his reign as Emperor, Paul Atreides confronts shifting prophecies, "
            "desert rebellions, and the weight of destiny on Arrakis."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Mumbai", "Delhi"],
        "shows": _build_shows(
            "004",
            [
                ("hyd", "Hyderabad", "PVR Icon, Hitech City"),
                ("blr", "Bengaluru", "INOX Garuda Mall, MG Road"),
                ("bom", "Mumbai", "INOX Megaplex, Malad"),
                ("del", "Delhi", "INOX Nehru Place"),
            ],
            base_price=280,
            fmt="IMAX 2D",
        ),
    },
    {
        "movie_id": "mov-005",
        "title": "Varanasi",
        "display_order": 2,
        "genre": "Adventure",
        "language": "Telugu",
        "duration": "2h 55m",
        "rating": "9.2",
        "certificate": "UA",
        "release_year": "2026",
        "poster_url": "/static/img/posters/varanasi.webp",
        "poster_gradient": "linear-gradient(135deg, #27150a 0%, #9a3412 50%, #09090b 100%)",
        "tagline": "Ancient myth. Global odyssey.",
        "description": (
            "From the timeless ghats of Varanasi to uncharted continents, an explorer uncovers "
            "an ancient secret that binds myth, power, and survival."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Chennai", "Mumbai"],
        "shows": _build_shows(
            "005",
            [
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("blr", "Bengaluru", "PVR Orion Mall, Rajajinagar"),
                ("maa", "Chennai", "Sathyam Cinemas, Royapettah"),
                ("bom", "Mumbai", "Cinepolis, Andheri West"),
            ],
            base_price=260,
            fmt="IMAX 2D",
        ),
    },
    {
        "movie_id": "mov-006",
        "title": "Dhurandhar: The Revenge",
        "genre": "Thriller",
        "language": "Hindi",
        "duration": "2h 32m",
        "rating": "8.8",
        "certificate": "UA",
        "release_year": "2026",
        "poster_url": "/static/img/posters/dhurandhar.jpg",
        "poster_gradient": "linear-gradient(135deg, #09090b 0%, #7f1d1d 55%, #18181b 100%)",
        "tagline": "In the shadows, loyalty is the sharpest weapon.",
        "description": (
            "A covert intelligence operative goes deep undercover inside a ruthless cross-border "
            "syndicate where one wrong move erases every trace."
        ),
        "cities": ["Mumbai", "Delhi", "Hyderabad", "Bengaluru"],
        "shows": _build_shows(
            "006",
            [
                ("bom", "Mumbai", "PVR Phoenix, Lower Parel"),
                ("del", "Delhi", "INOX Epicuria, Nehru Place"),
                ("hyd", "Hyderabad", "INOX GVK One, Banjara Hills"),
                ("blr", "Bengaluru", "PVR Rex Walk, Brigade Road"),
            ],
            base_price=250,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-007",
        "title": "Your Name",
        "display_order": 1,
        "genre": "Animation",
        "language": "Japanese",
        "duration": "1h 47m",
        "rating": "9.0",
        "certificate": "U",
        "release_year": "2026",
        "poster_url": "/static/img/posters/your-name.webp",
        "poster_gradient": "linear-gradient(135deg, #1e1b4b 0%, #db2777 50%, #38bdf8 100%)",
        "tagline": "A comet-lit bond across time and sky.",
        "description": (
            "Two teenagers living worlds apart mysteriously swap bodies and race against a "
            "celestial comet event to meet across space and time."
        ),
        "cities": ["Bengaluru", "Mumbai", "Hyderabad", "Delhi"],
        "shows": _build_shows(
            "007",
            [
                ("blr", "Bengaluru", "PVR Forum Rex, Koramangala"),
                ("bom", "Mumbai", "INOX Nariman Point"),
                ("hyd", "Hyderabad", "PVR Next Galleria, Panjagutta"),
                ("del", "Delhi", "PVR Select Citywalk, Saket"),
            ],
            base_price=220,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-008",
        "title": "Raanjhanaa",
        "genre": "Drama",
        "language": "Hindi",
        "duration": "2h 20m",
        "rating": "8.7",
        "certificate": "UA",
        "release_year": "2026",
        "poster_url": "/static/img/posters/raanjhanaa.jpg",
        "poster_gradient": "linear-gradient(135deg, #431407 0%, #b91c1c 50%, #d97706 100%)",
        "tagline": "Devotion carved into the streets of Banaras.",
        "description": (
            "Growing up along the vibrant lanes and ghats of Varanasi, a spirited young man's "
            "unyielding love collides with ambition, politics, and destiny."
        ),
        "cities": ["Delhi", "Mumbai", "Hyderabad", "Bengaluru"],
        "shows": _build_shows(
            "008",
            [
                ("del", "Delhi", "INOX Nehru Place"),
                ("bom", "Mumbai", "Cinepolis, Andheri West"),
                ("hyd", "Hyderabad", "Prasads Multiplex, Necklace Road"),
                ("blr", "Bengaluru", "INOX Garuda Mall, MG Road"),
            ],
            base_price=200,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-009",
        "title": "Premalu",
        "genre": "Comedy",
        "language": "Malayalam",
        "duration": "2h 36m",
        "rating": "8.9",
        "certificate": "U",
        "release_year": "2026",
        "poster_url": "/static/img/posters/premalu.jpg",
        "poster_gradient": "linear-gradient(135deg, #4c0519 0%, #be185d 50%, #0f766e 100%)",
        "tagline": "Chaos, chai, and unexpected romance in Hyderabad.",
        "description": (
            "A recent graduate heads to Hyderabad for GATE coaching and finds himself tangled "
            "in chaotic flatmates, tech-park friendships, and a whirlwind crush."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Chennai", "Mumbai"],
        "shows": _build_shows(
            "009",
            [
                ("hyd", "Hyderabad", "PVR Icon, Hitech City"),
                ("blr", "Bengaluru", "PVR Orion Mall, Rajajinagar"),
                ("maa", "Chennai", "AGS Cinemas, T. Nagar"),
                ("bom", "Mumbai", "INOX Megaplex, Malad"),
            ],
            base_price=210,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-010",
        "title": "Surya S/O Krishnan",
        "display_order": 4,
        "genre": "Drama",
        "language": "Telugu",
        "duration": "2h 48m",
        "rating": "9.1",
        "certificate": "U",
        "release_year": "2026",
        "poster_url": "/static/img/posters/surya-son-of-krishnan.webp",
        "poster_gradient": "linear-gradient(135deg, #042f2e 0%, #0f766e 50%, #ca8a04 100%)",
        "tagline": "A father's warmth. A son's journey.",
        "description": (
            "Guided by his father's unwavering spirit, a young man journeys from carefree "
            "college romance and heartbreak to redemption and purpose."
        ),
        "cities": ["Hyderabad", "Chennai", "Bengaluru"],
        "shows": _build_shows(
            "010",
            [
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("maa", "Chennai", "PVR VR Mall, Anna Nagar"),
                ("blr", "Bengaluru", "PVR Vega City, Bannerghatta"),
            ],
            base_price=210,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-011",
        "title": "Mayabazar",
        "genre": "Fantasy",
        "language": "Telugu",
        "duration": "3h 12m",
        "rating": "9.5",
        "certificate": "U",
        "release_year": "1957",
        "poster_url": "/static/img/posters/mayabazar.jpg",
        "poster_gradient": "linear-gradient(135deg, #422006 0%, #854d0e 50%, #09090b 100%)",
        "tagline": "Timeless magic, wit, and epic folklore.",
        "description": (
            "In this beloved Telugu classic, Ghatotkacha and Lord Krishna weave miraculous "
            "illusions to unite Abhimanyu and Sasirekha against greedy schemers."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Chennai"],
        "shows": _build_shows(
            "011",
            [
                ("hyd", "Hyderabad", "Prasads Multiplex, Necklace Road"),
                ("blr", "Bengaluru", "PVR Orion Mall, Rajajinagar"),
                ("maa", "Chennai", "Sathyam Cinemas, Royapettah"),
            ],
            base_price=180,
            fmt="4K Remastered",
        ),
    },
    {
        "movie_id": "mov-012",
        "title": "A",
        "genre": "Thriller",
        "language": "Kannada",
        "duration": "2h 30m",
        "rating": "8.7",
        "certificate": "A",
        "release_year": "1998",
        "poster_url": "/static/img/posters/a-movie.jpg",
        "poster_gradient": "linear-gradient(135deg, #090d16 0%, #1d4ed8 50%, #ca8a04 100%)",
        "tagline": "Nothing is what it seems behind the lens.",
        "description": (
            "A bold, nonlinear psychological drama following an intense filmmaker whose "
            "obsession and past collide in Upendra's cult Kannada classic."
        ),
        "cities": ["Bengaluru", "Hyderabad", "Chennai"],
        "shows": _build_shows(
            "012",
            [
                ("blr", "Bengaluru", "PVR Orion Mall, Rajajinagar"),
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("maa", "Chennai", "PVR Palazzo, Vadapalani"),
            ],
            base_price=200,
            fmt="2D",
        ),
    },
    {
        "movie_id": "mov-013",
        "title": "Hi Nanna",
        "genre": "Drama",
        "language": "Telugu",
        "duration": "2h 35m",
        "rating": "8.9",
        "certificate": "U",
        "release_year": "2023",
        "poster_url": "/static/img/posters/hi-nanna.jpg",
        "poster_gradient": "linear-gradient(135deg, #27150a 0%, #854d0e 50%, #09090b 100%)",
        "tagline": "Every story of love begins with a heartbeat.",
        "description": (
            "A single father and his six-year-old daughter find their quiet world "
            "transformed when a mysterious woman steps into their lives."
        ),
        "cities": ["Hyderabad", "Bengaluru", "Chennai", "Mumbai"],
        "shows": _build_shows(
            "013",
            [
                ("hyd", "Hyderabad", "AMB Cinemas, Gachibowli"),
                ("blr", "Bengaluru", "PVR Vega City, Bannerghatta"),
                ("maa", "Chennai", "Sathyam Cinemas, Royapettah"),
                ("bom", "Mumbai", "INOX Megaplex, Malad"),
            ],
            base_price=220,
            fmt="2D",
        ),
    },
]


def get_seed_movies():
    """Return a fresh deep copy of the seed movie catalog."""
    return deepcopy(SEED_MOVIES)
