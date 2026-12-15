"""WSGI entry point for Gunicorn in production on Amazon EC2."""

from app import app

if __name__ == "__main__":
    app.run()
