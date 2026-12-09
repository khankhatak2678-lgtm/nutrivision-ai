# NutriVision AI

Streamlit + Gemini vision nutrition education app. Estimates only. Not medical advice.

## Structure
app.py (UI) · ai_engine.py (Gemini, safety, allergy filter) · db.py (SQLite/PostgreSQL) · education.py · tests/

## Local setup
    pip install -r requirements.txt
    cp .env.example .env      # add GEMINI_API_KEY (free key: aistudio.google.com)
    streamlit run app.py

## Google Colab
    !unzip nutrivision.zip -d nutrivision && cd nutrivision && pip install -q -r requirements.txt
    from google.colab import userdata; import os
    os.environ["GEMINI_API_KEY"] = userdata.get("GEMINI_API_KEY")   # add it under the Colab key icon
    !npm install -g localtunnel
    !streamlit run app.py &>/dev/null &
    !curl https://loca.lt/mytunnelpassword   # tunnel password = this IP
    !npx localtunnel --port 8501             # open the printed URL

## Deployment
- Streamlit Community Cloud: push to GitHub (never commit .env), set GEMINI_API_KEY in app Secrets.
- Production DB: set DATABASE_URL=postgresql://... (tables are created automatically). Use HTTPS, and a managed Postgres with backups.
- Docker/Cloud Run: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`.

## Tests
    pytest -q
Covers allergy filtering, minor calorie hiding, EXIF stripping, account deletion. Manually test: a clear meal, a non-food photo (expect a clarification), no API key (expect a friendly error).
