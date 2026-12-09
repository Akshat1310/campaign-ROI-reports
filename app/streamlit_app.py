"""Campaign measurement decision app: streamlit run app/streamlit_app.py"""

import streamlit as st

st.set_page_config(page_title="Campaign measurement", page_icon="📊", layout="wide")

pages = [
    st.Page("views/readout.py", title="Did the SMS work?", default=True),
    st.Page("views/benchmark.py", title="How wrong are the usual methods?"),
    st.Page("views/targeting.py", title="Who should get the next SMS?"),
]
st.navigation(pages).run()
