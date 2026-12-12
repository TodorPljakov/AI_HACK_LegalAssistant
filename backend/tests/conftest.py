"""Test configuration: force deterministic, offline runs.

Environment variables take precedence over the .env file, so the suite never
calls the VEZILKA gateway and never builds network embedding caches.
"""

import os

os.environ["OPENAI_API_KEY"] = ""
os.environ["EMBEDDING_API_KEY"] = ""
os.environ["EMBEDDING_MODEL"] = ""
os.environ["EMBEDDING_BASE_URL"] = ""
