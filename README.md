# Climate & Anomaly Explorer

An interactive Python and Streamlit dashboard for exploring historical weather baselines and temperature/precipitation anomalies across multiple global cities.

## Features
- **Live City Search:** Search and add any global location via the Open-Meteo Geocoding API.
- **Multi-Location Anomaly Map:** Interactive PyDeck map plotting cities on a diverging blue-to-red anomaly color scale.
- **Configurable Baseline Window:** Adjust the climatological reference period (default: `1991–2020`).
- **Station Drill-Down:** Inspect monthly anomaly timelines (`1991–2025`), seasonal baseline comparisons, and extreme monthly deviations.

## Project Structure
```text
climate-anomaly-explorer/
├── app.py              # Main Streamlit application
├── requirements.txt    # Python dependencies
├── .gitignore          # Standard Python/Streamlit ignore rules
└── README.md           # Project setup and deployment instructions
```

## Local Setup & Run
1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Launch the Streamlit app:**
   ```bash
   streamlit run app.py
   ```

## Deploy on Streamlit Community Cloud
1. Push all files in this folder to a GitHub repository.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app**, choose your repository and branch, set the main file path to `app.py`, and click **Deploy**.

## Data Source
Historical daily weather observations and geocoding data are powered by the free [Open-Meteo API](https://open-meteo.com/).
