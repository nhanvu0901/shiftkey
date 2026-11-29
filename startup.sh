#!/bin/bash
cd "$(dirname "$0")"
[ -d antenv ] && source antenv/bin/activate
(cd be && python -m uvicorn app.main:app --host 127.0.0.1 --port 8001) &
cd fe && exec python -m streamlit run streamlit_app.py \
  --server.port 8000 --server.address 0.0.0.0 \
  --server.headless true --browser.gatherUsageStats false
