from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from typing import List
from app.db.session import get_db
from app.models.product import Product as ProductModel
from app.schemas.product import (
    Product,
    ProductCreate,
    ProductEnrichRequest,
    ProductEnrichResponse,
    ProductLookupResult,
    ProductUpdate,
)
from app.api.deps import get_current_user
from app.models.user import User as UserModel
from app.services.barcode_lookup import (
    MAX_IMAGE_BYTES,
    delete_local_product_image,
    download_and_save_product_image,
    lookup_product_by_barcode,
    save_product_image_bytes,
)

router = APIRouter()

@router.post("/", response_model=Product)
def create_product(product_in: ProductCreate, db: Session = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    # Check if barcode already exists
    existing = db.query(ProductModel).filter(ProductModel.barcode == product_in.barcode).first()
    if existing:
        raise HTTPException(status_code=400, detail="Product with this barcode already exists")

    image_url = product_in.image_url
    product_data = product_in.model_dump(exclude={"image_url"})

    if image_url and not product_data.get("image_path"):
        saved_path = download_and_save_product_image(image_url, product_in.barcode)
        if saved_path:
            product_data["image_path"] = saved_path

    new_product = ProductModel(**product_data)
    db.add(new_product)
    db.commit()
    db.refresh(new_product)
    return new_product

@router.get("/", response_model=List[Product])
def get_all_products(db: Session = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    return db.query(ProductModel).all()

@router.get("/search", response_model=List[Product])
def search_products(q: str, db: Session = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    """
    Search products by name or barcode for quick adding.
    """
    if not q:
        return []
    # 1. Tratamos o termo para o formato de busca (adicionando :* para busca parcial)
    # Transformamos "feijao preto" em "feijao:* & preto:*"
    search_query = " & ".join([f"{word}:*" for word in q.split()])

    products = db.query(ProductModel).filter(
        or_(
            # Busca FTS usando a função imutável
            func.to_tsvector('portuguese', func.unaccent_immutable(ProductModel.name)).bool_op('@@')(
                func.to_tsquery('portuguese', func.unaccent_immutable(search_query))
            ),
            # Busca por código de barras (mantida como fallback)
            ProductModel.barcode.ilike(f"%{q}%")
        )
    ).limit(15).all()

    return products

@router.get("/lookup/{barcode}", response_model=ProductLookupResult)
def lookup_barcode_open_db(
    barcode: str,
    current_user: UserModel = Depends(get_current_user),
):
    """
    Look up product information in open barcode databases (Open Food Facts family).
    """
    return lookup_product_by_barcode(barcode)

@router.get("/barcode/{barcode}", response_model=Product)
def get_product_by_barcode(barcode: str, db: Session = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    """
    Search for a product using its barcode string.
    """
    product = db.query(ProductModel).filter(ProductModel.barcode == barcode).first()
    
    if not product:
        # Returning 404 triggers the "New Product" logic in the frontend
        raise HTTPException(status_code=404, detail="Product not found")
        
    return product

@router.post("/{product_id}/enrich", response_model=ProductEnrichResponse)
def enrich_product(
    product_id: int,
    body: ProductEnrichRequest,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    db_product = db.query(ProductModel).filter(ProductModel.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    if body.only_missing and not body.update_name and body.update_image and db_product.image_path:
        return ProductEnrichResponse(
            found=False,
            updated=False,
            skipped=True,
            source=None,
            product=db_product,
        )

    if body.name is not None or body.image_url is not None:
        source = None
        candidate_name = body.name
        candidate_image_url = body.image_url
    else:
        lookup = lookup_product_by_barcode(db_product.barcode)
        if not lookup.get("found"):
            return ProductEnrichResponse(
                found=False,
                updated=False,
                skipped=False,
                source=None,
                product=db_product,
            )
        source = lookup.get("source")
        candidate_name = lookup.get("suggested_name")
        candidate_image_url = lookup.get("image_url")

    updated = False
    old_image_path = None
    new_image_path = None

    if body.update_name and candidate_name:
        cleaned_name = candidate_name.strip()
        if cleaned_name and (not body.only_missing or not db_product.name):
            if db_product.name != cleaned_name:
                db_product.name = cleaned_name
                updated = True

    if body.update_image and candidate_image_url:
        if not body.only_missing or not db_product.image_path:
            saved_path = download_and_save_product_image(candidate_image_url, db_product.barcode)
            if saved_path:
                old_image_path = db_product.image_path
                new_image_path = saved_path
                db_product.image_path = saved_path
                updated = True

    if updated:
        db.commit()
        db.refresh(db_product)
        if old_image_path and old_image_path != new_image_path:
            delete_local_product_image(old_image_path)

    return ProductEnrichResponse(
        found=True,
        updated=updated,
        skipped=False,
        source=source,
        product=db_product,
    )

@router.post("/{product_id}/image", response_model=Product)
async def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    db_product = db.query(ProductModel).filter(ProductModel.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Image file is empty")
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image file exceeds maximum allowed size (5 MB)")

    try:
        new_path = save_product_image_bytes(content, db_product.barcode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    old_image_path = db_product.image_path
    db_product.image_path = new_path
    db.commit()
    db.refresh(db_product)
    if old_image_path and old_image_path != new_path:
        delete_local_product_image(old_image_path)

    return db_product

@router.delete("/{product_id}/image", response_model=Product)
def delete_product_image(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    db_product = db.query(ProductModel).filter(ProductModel.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    old_image_path = db_product.image_path
    db_product.image_path = None
    db.commit()
    db.refresh(db_product)
    delete_local_product_image(old_image_path)

    return db_product

@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    """
    Permanently removes a product from the database.
    """
    db_product = db.query(ProductModel).filter(ProductModel.id == product_id).first()
    
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    old_image_path = db_product.image_path
    
    try:
        db.delete(db_product)
        db.commit()
        delete_local_product_image(old_image_path)
        return {"message": f"Product {product_id} deleted successfully"}
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=400, 
            detail="Cannot delete product."
        )

@router.put("/{product_id}", response_model=Product)
def update_product(
    product_id: int, 
    product_in: ProductUpdate, 
    db: Session = Depends(get_db), 
    current_user: UserModel = Depends(get_current_user)
):
    # CORREÇÃO: Usar ProductModel (SQLAlchemy) e não Product (Schema)
    db_product = db.query(ProductModel).filter(ProductModel.id == product_id).first()
    
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # CORREÇÃO: Usar model_dump para Pydantic v2
    update_data = product_in.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        setattr(db_product, field, value)
    
    db.commit()
    db.refresh(db_product)
    return db_product