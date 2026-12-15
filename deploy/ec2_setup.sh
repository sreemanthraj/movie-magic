#!/usr/bin/env bash
# EC2 deployment script for Movie Magic (Ubuntu 22.04 / 24.04)
set -euo pipefail

APP_DIR="/opt/movie-magic"
CURRENT_USER="$(whoami)"

echo "==> Installing system dependencies (Python, venv, Nginx)..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip nginx

echo "==> Preparing application directory at ${APP_DIR}..."
sudo mkdir -p "${APP_DIR}"
sudo cp -r . "${APP_DIR}/"
sudo chown -R "${CURRENT_USER}:www-data" "${APP_DIR}"

echo "==> Creating Python virtual environment and installing requirements..."
python3 -m venv "${APP_DIR}/venv"
"${APP_DIR}/venv/bin/pip" install --upgrade pip
"${APP_DIR}/venv/bin/pip" install -r "${APP_DIR}/requirements.txt"

if [ ! -f "${APP_DIR}/.env" ]; then
  echo "==> Creating .env from .env.example (update SNS_TOPIC_ARN and SECRET_KEY!)..."
  cp "${APP_DIR}/.env.example" "${APP_DIR}/.env"
  sed -i 's/STORAGE_BACKEND=local/STORAGE_BACKEND=aws/' "${APP_DIR}/.env"
  sed -i 's/FLASK_ENV=development/FLASK_ENV=production/' "${APP_DIR}/.env"
fi

echo "==> Configuring Gunicorn systemd service..."
sudo sed "s/User=ubuntu/User=${CURRENT_USER}/" "${APP_DIR}/deploy/gunicorn.service" | sudo tee /etc/systemd/system/movie-magic.service > /dev/null
sudo touch /var/log/movie-magic-access.log /var/log/movie-magic-error.log
sudo chown "${CURRENT_USER}:www-data" /var/log/movie-magic-access.log /var/log/movie-magic-error.log

sudo systemctl daemon-reload
sudo systemctl enable movie-magic
sudo systemctl restart movie-magic

echo "==> Configuring Nginx reverse proxy..."
sudo cp "${APP_DIR}/deploy/nginx_movie_magic.conf" /etc/nginx/sites-available/movie-magic
sudo ln -sf /etc/nginx/sites-available/movie-magic /etc/nginx/sites-enabled/movie-magic
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "==> Done! Verify health at: curl -i http://localhost/health"
