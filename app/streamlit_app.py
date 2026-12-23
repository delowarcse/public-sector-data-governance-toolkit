"""Entry point for the hosted demo (Streamlit Community Cloud) and for local runs:

    streamlit run app/streamlit_app.py

The first visit lays out the demo catalogue in a temporary folder and runs
every check on it (about 20 seconds); later visits reuse the results.
"""

from govkit.app import main

main()
