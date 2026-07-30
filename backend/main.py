# main.py
from fastapi import FastAPI
from api.routes import quiz_router

app = FastAPI(title="Quiz API", version="1.0.0")

# Mount the router cleanly under a versioned path
app.include_router(quiz_router, prefix="/api/v1")

@app.get("/")
def health_check():
    return {"status": "Backend is running"}