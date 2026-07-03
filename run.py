"""
TerraPulse — project-root launcher.
Run this file from the TerraPulse/ directory:

    python run.py

This sets the working directory correctly so all `backend.*` imports resolve.
"""
import sys
import os

# Ensure the project root is on sys.path so `backend.*` imports work
sys.path.insert(0, os.path.dirname(__file__))

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
