from pydantic import BaseModel
from typing import Optional, List
from app.schemas.product_price import ProductPrice

class ProductBase(BaseModel):
    barcode: str
    name: str
    image_path: Optional[str] = None

class ProductCreate(ProductBase):
    image_url: Optional[str] = None

class ProductUpdate(BaseModel):
    barcode: Optional[str] = None
    name: Optional[str] = None
    image_path: Optional[str] = None

class Product(ProductBase):
    id: int
    prices: List[ProductPrice] = []

    class Config:
        from_attributes = True

class ProductLookupResult(BaseModel):
    found: bool
    barcode: str
    source: Optional[str] = None
    suggested_name: Optional[str] = None
    brand: Optional[str] = None
    product_name: Optional[str] = None
    quantity: Optional[str] = None
    image_url: Optional[str] = None

class ProductEnrichRequest(BaseModel):
    update_name: bool = True
    update_image: bool = True
    only_missing: bool = False
    name: Optional[str] = None
    image_url: Optional[str] = None

class ProductEnrichResponse(BaseModel):
    found: bool
    updated: bool
    skipped: bool = False
    source: Optional[str] = None
    product: Product