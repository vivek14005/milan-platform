from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File
)
from sqlalchemy.orm import Session
from pathlib import Path
import shutil
import uuid
from datetime import datetime, timezone
from app.models.vendor_subscription import VendorSubscription
from app.db.database import get_db
from app.models.vendor import Vendor
from app.models.vendor_media import VendorMedia
from app.models.user import User
from app.schemas.vendor import VendorCreate
from app.core.security import get_current_user
from typing import Annotated
from pydantic import WithJsonSchema


PortfolioUploadFile = Annotated[
    UploadFile,
    WithJsonSchema({
        "type": "string",
        "format": "binary"
    })
]

router = APIRouter(
    prefix="/vendors",
    tags=["Vendors"]
)


# =========================================================
# UPLOAD SETTINGS
# =========================================================

UPLOAD_ROOT = Path("uploads")
VENDOR_UPLOAD_ROOT = UPLOAD_ROOT / "vendors"

VENDOR_UPLOAD_ROOT.mkdir(
    parents=True,
    exist_ok=True
)


ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp"
}

ALLOWED_VIDEO_TYPES = {
    "video/mp4",
    "video/webm",
    "video/quicktime"
}


# =========================================================
# CREATE VENDOR PROFILE
# =========================================================

@router.post("")
def create_vendor(
    vendor: VendorCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):

    user_id = int(current_user.get("sub"))

    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    existing_vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if existing_vendor:
        raise HTTPException(
            status_code=400,
            detail="Vendor profile already exists"
        )

    new_vendor = Vendor(
        user_id=user_id,
        business_name=vendor.business_name.strip(),
        category=vendor.category.strip(),
        phone=vendor.phone.strip(),

        address=(
            vendor.address.strip()
            if vendor.address
            else None
        ),

        state=(
            vendor.state.strip()
            if vendor.state
            else None
        ),

        district=(
            vendor.district.strip()
            if vendor.district
            else None
        ),

        area=(
            vendor.area.strip()
            if vendor.area
            else None
        ),

        pincode=(
            vendor.pincode.strip()
            if vendor.pincode
            else None
        ),

        description=(
            vendor.description.strip()
            if vendor.description
            else None
        ),

        profile_views=0
    )

    db.add(new_vendor)
    db.commit()
    db.refresh(new_vendor)

    return {
        "message": "Vendor profile created successfully",
        "vendor": {
            "id": new_vendor.id,
            "user_id": new_vendor.user_id,
            "business_name": new_vendor.business_name,
            "category": new_vendor.category,
            "phone": new_vendor.phone,
            "address": new_vendor.address,
            "state": new_vendor.state,
            "district": new_vendor.district,
            "area": new_vendor.area,
            "pincode": new_vendor.pincode,
            "description": new_vendor.description,
            "is_verified": new_vendor.is_verified,
            "profile_views": new_vendor.profile_views
        }
    }


# =========================================================
# GET ALL VENDORS + FILTERS
# =========================================================

@router.get("")
def get_vendors(
    state: str | None = None,
    district: str | None = None,
    area: str | None = None,
    category: str | None = None,
    db: Session = Depends(get_db)
):

    query = db.query(Vendor)

    if state:
        query = query.filter(
            Vendor.state.ilike(state.strip())
        )

    if district:
        query = query.filter(
            Vendor.district.ilike(district.strip())
        )

    if area:
        query = query.filter(
            Vendor.area.ilike(area.strip())
        )

    if category:
        query = query.filter(
            Vendor.category.ilike(category.strip())
        )

    vendors = query.all()

    return {
        "count": len(vendors),

        "vendors": [
            {
                "id": vendor.id,
                "user_id": vendor.user_id,
                "business_name": vendor.business_name,
                "category": vendor.category,
                "phone": vendor.phone,
                "address": vendor.address,
                "state": vendor.state,
                "district": vendor.district,
                "area": vendor.area,
                "pincode": vendor.pincode,
                "description": vendor.description,
                "is_verified": vendor.is_verified,
                "profile_views": vendor.profile_views
            }
            for vendor in vendors
        ]
    }


# =========================================================
# GET LOGGED-IN VENDOR PROFILE
# IMPORTANT: KEEP ABOVE /{vendor_id}
# =========================================================

@router.get("/me")
def get_my_vendor_profile(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):

    user_id = int(current_user.get("sub"))

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )

    return {
        "vendor": {
            "id": vendor.id,
            "user_id": vendor.user_id,
            "business_name": vendor.business_name,
            "category": vendor.category,
            "phone": vendor.phone,
            "address": vendor.address,
            "state": vendor.state,
            "district": vendor.district,
            "area": vendor.area,
            "pincode": vendor.pincode,
            "description": vendor.description,
            "is_verified": vendor.is_verified,
            "profile_views": vendor.profile_views
        }
    }
# =========================================================
# UPDATE LOGGED-IN VENDOR PROFILE
# PUT /vendors/me
# IMPORTANT: KEEP ABOVE /{vendor_id}
# =========================================================

@router.put("/me")
def update_my_vendor_profile(
    vendor_data: VendorCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user_id = int(current_user.get("sub"))

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )

    vendor.business_name = vendor_data.business_name.strip()
    vendor.category = vendor_data.category.strip()
    vendor.phone = vendor_data.phone.strip()

    vendor.address = (
        vendor_data.address.strip()
        if vendor_data.address
        else None
    )

    vendor.state = (
        vendor_data.state.strip()
        if vendor_data.state
        else None
    )

    vendor.district = (
        vendor_data.district.strip()
        if vendor_data.district
        else None
    )

    vendor.area = (
        vendor_data.area.strip()
        if vendor_data.area
        else None
    )

    vendor.pincode = (
        vendor_data.pincode.strip()
        if vendor_data.pincode
        else None
    )

    vendor.description = (
        vendor_data.description.strip()
        if vendor_data.description
        else None
    )

    # is_verified और profile_views को यहाँ change नहीं करना है.

    db.commit()
    db.refresh(vendor)

    return {
        "message": "Vendor profile updated successfully",
        "vendor": {
            "id": vendor.id,
            "user_id": vendor.user_id,
            "business_name": vendor.business_name,
            "category": vendor.category,
            "phone": vendor.phone,
            "address": vendor.address,
            "state": vendor.state,
            "district": vendor.district,
            "area": vendor.area,
            "pincode": vendor.pincode,
            "description": vendor.description,
            "is_verified": vendor.is_verified,
            "profile_views": vendor.profile_views
        }
    }

@router.post("/portfolio/upload")
def upload_vendor_portfolio(
    files: list[PortfolioUploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    user_id = int(current_user.get("sub"))

    vendor = db.query(Vendor).filter(
        Vendor.user_id == user_id
    ).first()

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Please select at least one file"
        )

    # Check active subscription
    now = datetime.now(timezone.utc)

    active_subscription = db.query(VendorSubscription).filter(
        VendorSubscription.vendor_id == vendor.id,
        VendorSubscription.status == "active",
        VendorSubscription.expires_at > now
    ).order_by(
        VendorSubscription.expires_at.desc()
    ).first()

    is_premium = active_subscription is not None

    # Plan restrictions temporarily disabled
    plan_name = "premium" if is_premium else "free"

    # Validate every file before saving anything
    validated_files = []

    for file in files:
        content_type = (file.content_type or "").lower()

        if content_type in ALLOWED_IMAGE_TYPES:
            media_type = "image"

        elif content_type in ALLOWED_VIDEO_TYPES:
            media_type = "video"

        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {file.filename}"
            )

        file.file.seek(0)

        validated_files.append((file, media_type))

    vendor_folder = VENDOR_UPLOAD_ROOT / str(vendor.id)
    vendor_folder.mkdir(parents=True, exist_ok=True)

    uploaded_media = []
    saved_paths = []

    try:
        for file, media_type in validated_files:
            original_filename = file.filename or "media"
            extension = Path(original_filename).suffix.lower()

            unique_filename = f"{uuid.uuid4().hex}{extension}"
            file_path = vendor_folder / unique_filename

            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

            saved_paths.append(file_path)

            file_url = (
                f"/uploads/vendors/{vendor.id}/{unique_filename}"
            )

            new_media = VendorMedia(
                vendor_id=vendor.id,
                media_type=media_type,
                file_url=file_url
            )

            db.add(new_media)
            db.flush()

            uploaded_media.append({
                "id": new_media.id,
                "vendor_id": vendor.id,
                "media_type": media_type,
                "file_url": file_url
            })

        db.commit()

    except Exception:
        db.rollback()

        for path in saved_paths:
            if path.exists():
                path.unlink()

        raise HTTPException(
            status_code=500,
            detail="Portfolio upload failed. Please try again."
        )

    finally:
        for file in files:
            file.file.close()

    return {
        "message": "Portfolio media uploaded successfully",
        "count": len(uploaded_media),
        "media": uploaded_media,
        "plan": plan_name,
        "limits": {
            "max_images": None,
            "max_videos": None,
            "max_image_size_mb": None,
            "max_video_size_mb": None
        }
    }

# =========================================================
# GET MY PORTFOLIO
#
# GET /vendors/portfolio/me
# =========================================================

@router.get("/portfolio/me")
def get_my_vendor_portfolio(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):

    user_id = int(current_user.get("sub"))

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )

    media = (
        db.query(VendorMedia)
        .filter(
            VendorMedia.vendor_id
            == vendor.id
        )
        .order_by(
            VendorMedia.id.desc()
        )
        .all()
    )

    return {
        "count": len(media),
        "vendor_id": vendor.id,

        "media": [
            {
                "id": item.id,
                "vendor_id": item.vendor_id,
                "media_type": item.media_type,
                "file_url": item.file_url,
                "created_at": item.created_at
            }
            for item in media
        ]
    }


# =========================================================
# DELETE PORTFOLIO MEDIA
#
# DELETE /vendors/portfolio/{media_id}
# =========================================================

@router.delete("/portfolio/{media_id}")
def delete_vendor_portfolio_media(
    media_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):

    user_id = int(current_user.get("sub"))

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )

    media = (
        db.query(VendorMedia)
        .filter(
            VendorMedia.id == media_id,
            VendorMedia.vendor_id == vendor.id
        )
        .first()
    )

    if not media:
        raise HTTPException(
            status_code=404,
            detail="Media not found"
        )

    # -----------------------------------------
    # Delete physical file
    # -----------------------------------------

    relative_path = (
        media.file_url
        .replace(
            "/uploads/",
            ""
        )
    )

    physical_path = (
        UPLOAD_ROOT /
        relative_path
    )

    if physical_path.exists():

        try:
            physical_path.unlink()

        except Exception:
            pass

    # -----------------------------------------
    # Delete database row
    # -----------------------------------------

    db.delete(media)
    db.commit()

    return {
        "message": "Portfolio media deleted successfully",
        "media_id": media_id
    }


# =========================================================
# GET PUBLIC VENDOR PORTFOLIO
#
# GET /vendors/{vendor_id}/media
# =========================================================


@router.get("/{vendor_id}/media")
def get_vendor_portfolio(
    vendor_id: int,
    db: Session = Depends(get_db)
):
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor not found"
        )

    # Check whether Premium subscription is active
    now = datetime.now(timezone.utc)

    active_subscription = (
        db.query(VendorSubscription)
        .filter(
            VendorSubscription.vendor_id == vendor.id,
            VendorSubscription.status == "active",
            VendorSubscription.expires_at > now
        )
        .order_by(
            VendorSubscription.expires_at.desc()
        )
        .first()
    )

    is_premium = active_subscription is not None

    # Public portfolio restrictions temporarily disabled
    plan_name = "premium" if is_premium else "free"

    # Fetch all media, newest first
    all_media = (
        db.query(VendorMedia)
        .filter(
            VendorMedia.vendor_id == vendor.id
        )
        .order_by(
            VendorMedia.id.desc()
        )
        .all()
    )

    visible_media = []

    for item in all_media:
        if item.media_type not in ("image", "video"):
            continue

        visible_media.append({
            "id": item.id,
            "vendor_id": item.vendor_id,
            "media_type": item.media_type,
            "file_url": item.file_url,
            "created_at": item.created_at
        })

    return {
        "vendor_id": vendor.id,
        "plan": plan_name,
        "count": len(visible_media),
        "total_uploaded": len(all_media),
        "hidden_count": len(all_media) - len(visible_media),
        "limits": {
            "max_images": None,
            "max_videos": None
        },
        "media": visible_media
    }


# =========================================================
# INCREASE PROFILE VIEW
#
# POST /vendors/{vendor_id}/view
# =========================================================

@router.post("/{vendor_id}/view")
def register_vendor_profile_view(
    vendor_id: int,
    db: Session = Depends(get_db)
):

    vendor = (
        db.query(Vendor)
        .filter(
            Vendor.id == vendor_id
        )
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor not found"
        )

    vendor.profile_views = (
        vendor.profile_views or 0
    ) + 1

    db.commit()
    db.refresh(vendor)

    return {
        "message": "Profile view registered successfully",
        "vendor_id": vendor.id,
        "profile_views": vendor.profile_views
    }


# =========================================================
# GET SINGLE VENDOR BY ID
# =========================================================

@router.get("/{vendor_id}")
def get_vendor_by_id(
    vendor_id: int,
    db: Session = Depends(get_db)
):

    vendor = (
        db.query(Vendor)
        .filter(
            Vendor.id == vendor_id
        )
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor not found"
        )

    return {
        "vendor": {
            "id": vendor.id,
            "user_id": vendor.user_id,
            "business_name": vendor.business_name,
            "category": vendor.category,
            "phone": vendor.phone,
            "address": vendor.address,
            "state": vendor.state,
            "district": vendor.district,
            "area": vendor.area,
            "pincode": vendor.pincode,
            "description": vendor.description,
            "is_verified": vendor.is_verified,
            "profile_views": vendor.profile_views
        }
    }