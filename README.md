# Movie Magic – Smart Movie Ticket Booking System

A cloud-based movie ticket booking web application built with **Flask** and **boto3**, backed by **Amazon DynamoDB** and **Amazon SNS**, and designed for deployment on **Amazon EC2** with **Gunicorn** and **Nginx** using a least-privilege **IAM Role**.

---

## Features

- **User Registration & Authentication**: Secure registration and login with PBKDF2/Werkzeug password hashing and Flask sessions.
- **City, Genre & Keyword Search**: Filter movies by city (`Hyderabad`, `Bengaluru`, `Mumbai`, `Delhi`, `Chennai`), genre (`Sci-Fi`, `Action`, `Drama`, `Comedy`, `Thriller`, `Animation`), or search keywords.
- **Interactive Seat Map**: Real-time seat availability across 6 rows (`A`–`F`, 60 seats per show) with Classic (`A`–`D`) and Executive (`E`–`F`) pricing, live seat refresh API, and server-side price validation.
- **Concurrency-Safe Ticket Booking**: Uses optimistic concurrency (`version` attribute + DynamoDB `ConditionExpression`) to prevent double-booking during peak releases.
- **Instant Email Confirmation via Amazon SNS**: Subscribes registered users (with per-recipient SNS `FilterPolicy`) and publishes booking and cancellation confirmations to the SNS topic.
- **Digital E-Ticket & My Bookings**: View printable e-tickets, track booking history, and cancel bookings to release seats back into inventory.
- **Dual Backend Mode**: Run locally with zero AWS setup (`STORAGE_BACKEND=local`) or in production on AWS (`STORAGE_BACKEND=aws` / `auto`).

---

## Project Structure

```text
Movie Magic/
├── app.py                        # Flask application factory & routes
├── wsgi.py                       # Gunicorn WSGI entrypoint
├── config.py                     # Environment configuration
├── requirements.txt              # Python dependencies
├── .env.example                  # Sample environment variables
├── services/
│   ├── errors.py                 # Domain exceptions
│   ├── seed_data.py              # Initial movie & showtime catalog
│   ├── local_store.py            # Local JSON store + simulated SNS log
│   ├── aws_store.py              # Amazon DynamoDB + Amazon SNS backend
│   └── repository.py             # Backend selector (local / aws / auto)
├── templates/                    # Jinja2 HTML templates
├── static/
│   ├── css/style.css             # Cinema UI styles
│   └── js/seats.js               # Interactive seat selection & live refresh
├── aws/
│   ├── iam_policy.json           # Least-privilege IAM policy for EC2 role
│   └── setup_aws.py              # Creates DynamoDB tables, seeds movies, creates SNS topic
├── deploy/
│   ├── gunicorn.service          # Systemd unit for Gunicorn
│   ├── nginx_movie_magic.conf    # Nginx reverse proxy config
│   └── ec2_setup.sh              # Automated EC2 deployment script
└── tests/
    └── test_app.py               # Unit & end-to-end tests
```

---

## 1. Run Locally (Development / Demo Mode)

```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Linux / macOS:
# source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open `http://127.0.0.1:5000` in your browser.
In local mode, data is stored in `data/local_db.json` and simulated SNS emails are written to `logs/sns_notifications.log`.

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

---

## 2. AWS Infrastructure Setup & EC2 Deployment

### Step 1: Create Least-Privilege IAM Role for EC2
1. Open **AWS Console -> IAM -> Policies -> Create policy -> JSON**.
2. Paste the contents of [`aws/iam_policy.json`](aws/iam_policy.json) and name it `MovieMagicEC2Policy`.
3. Go to **IAM -> Roles -> Create role -> AWS service -> EC2**, attach `MovieMagicEC2Policy`, and name the role `MovieMagicEC2Role`.

### Step 2: Launch EC2 Instance
1. Launch an **Ubuntu 22.04 / 24.04** EC2 instance (`t2.micro` or `t3.micro`).
2. Under **Advanced details -> IAM instance profile**, attach `MovieMagicEC2Role`.
3. Configure the **Security Group** inbound rules:
   - `SSH (22)` from your IP
   - `HTTP (80)` from `0.0.0.0/0`

### Step 3: Provision DynamoDB Tables, Seed Data & SNS Topic
SSH into the EC2 instance (or run locally with configured AWS CLI credentials):

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python aws/setup_aws.py --region us-east-1 --subscribe-email your-email@example.com
```

This script creates:
- `MovieMagic_Users` (Partition Key: `email`)
- `MovieMagic_Movies` (Partition Key: `movie_id`) and seeds 6 movies across multiple cities
- `MovieMagic_Bookings` (Partition Key: `booking_id`, GSI: `user_email-index`)
- SNS Topic `MovieMagicBookingTopic` and prints the `SNS_TOPIC_ARN` for your `.env`

> **Important:** Confirm the AWS SNS subscription email sent to your inbox so Amazon SNS can deliver booking confirmation emails.

### Step 4: Deploy with Gunicorn and Nginx on EC2
On your EC2 instance inside the project directory:

```bash
cp .env.example .env
# Edit .env: set STORAGE_BACKEND=aws, FLASK_ENV=production, FLASK_SECRET_KEY, and SNS_TOPIC_ARN
chmod +x deploy/ec2_setup.sh
./deploy/ec2_setup.sh
```

Verify the service:

```bash
sudo systemctl status movie-magic
sudo systemctl status nginx
curl -i http://localhost/health
```

Then visit `http://<YOUR-EC2-PUBLIC-IP>` in your browser and test end-to-end:
1. Register a user and confirm the Amazon SNS email subscription in your inbox.
2. Filter movies by city/genre and open a showtime.
3. Select seats, submit booking, verify the Digital E-Ticket page, and verify the confirmation email arrives via SNS.
4. Confirm booked seats appear disabled in the seat map and cannot be double-booked.
