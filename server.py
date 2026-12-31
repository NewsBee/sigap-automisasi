"""Entrypoint ASGI. Satu proses memegang sesi, pratinjau dan penguncian arsip."""
import os

import app
from bii.web import create_api

api = create_api(app,os.environ.get('BII_ORIGIN','http://127.0.0.1:8080'))
