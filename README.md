DEI JD Bias Detector - Project (MVP)
===================================

Files:
- app.py                 : Flask backend (analyze endpoint & frontend)
- templates/index.html   : Simple UI (paste JD, choose industry, analyze)
- lexicons/              : CSV lexicon files (masculine, feminine, exclusionary, industry_*.csv)
- requirements.txt       : Python requirements (Flask + gunicorn)
- Procfile               : For Render or Heroku deployment
- .gitignore             : Typical ignores
- IIMR_NSGC_AI-Assignment_Guidelines.pdf : (attached assignment brief copied into folder)

Run locally (recommended):
1. python3 -m venv venv
2. source venv/bin/activate
3. pip install -r requirements.txt
4. export FLASK_APP=app.py
5. flask run   (or: gunicorn app:app)

Notes:
- This is a rule-based, explainable MVP. Lexicons and weights are small and intentionally conservative.
- See app.py for scoring formulas and parameters. Tune lexicons in the lexicons/ folder as needed.