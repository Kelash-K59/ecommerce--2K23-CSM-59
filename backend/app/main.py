from fastapi import FastAPI

from app.errors import install_error_handlers
from app.routers import auth, categories, products, skus

app = FastAPI(title="E-Commerce API - Sprint 2: Catalog Data Foundation", version="0.2.0")
install_error_handlers(app)

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(skus.router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
