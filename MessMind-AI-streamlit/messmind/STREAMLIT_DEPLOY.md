# Deploying MessMind AI on Streamlit

The original project is **FastAPI + React** (needs Node + a Python web server) - Streamlit cannot run that.
`streamlit_app.py` is a Streamlit front end that reuses the same `backend/app` logic (services, ML, SQLite).

## Run locally
```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```
First start builds the DB + simulated data + trains models (~30-90 s, spinner shown).

## Deploy on Streamlit Community Cloud
1. Push this folder to GitHub so that `streamlit_app.py`, `requirements.txt`, `backend/`, `data/` are at the **repo root**
   (if your repo has an extra `messmind/` parent folder, set *Main file path* to `messmind/streamlit_app.py`).
2. share.streamlit.io -> New app -> pick repo/branch -> Main file: `streamlit_app.py` -> Deploy.
3. Optional: App settings -> Secrets (see `.streamlit/secrets.toml.example`).

## Notes
* Storage on Streamlit Cloud is **ephemeral**: the SQLite DB is rebuilt (simulated data) after every reboot/redeploy.
  For persistent real records use a VM/Docker host with a volume (`Dockerfile` = original FastAPI stack).
* Models are re-trained on first start (never committed: pickles depend on the scikit-learn version).
* Demo passwords are public - change them in Admin -> Users.
