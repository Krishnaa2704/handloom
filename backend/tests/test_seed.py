"""The sample-data loader must keep working as the schema evolves."""
from sqlalchemy import func, select

from app.models import Enquiry, Product, ProductImage
from app.seed import seed


def test_seed_loads_into_current_schema(db):
    seed(db, do_reset=False)
    assert db.scalar(select(func.count(Product.id))) > 20
    refs = db.scalars(select(Enquiry.reference)).all()
    assert refs and all(r.startswith("HL-") for r in refs)
    assert db.scalar(select(func.count(Enquiry.id)).where(Enquiry.enquiry_type == "wholesale")) == 1
    # Every sample saree has a full-length photo and a close-up.
    missing = db.scalar(
        select(func.count(Product.id)).where(~Product.id.in_(select(ProductImage.product_id).group_by(ProductImage.product_id)
                                                             .having(func.count(ProductImage.id) >= 2)))
    )
    assert missing == 0
    # Website defaults: every homepage section, a sample announcement.
    from app.models import HomepageSection, SiteSettings
    assert db.scalar(select(func.count(HomepageSection.id))) == 13
    assert db.scalar(select(SiteSettings.announcement_text))
    seed(db, do_reset=False)  # idempotent on an existing catalogue
    assert db.scalar(select(func.count(HomepageSection.id))) == 13


def test_seed_loads_sample_stock_in_every_state(db, client):
    seed(db, do_reset=False)
    states = {i["availability_state"] for i in client.get("/products?page_size=60").json()["items"]}
    assert {"available", "limited", "confirm", "sold_out"} <= states


def test_reference_data_loads_lists_only_and_is_idempotent(db, client):
    from app.models import Category, Color, Location, Material, Product, User
    from app.reference_data import load

    db.add(Category(name="Kanjivaram Silk", slug="kanjivaram-silk", description="owner's own text"))
    db.commit()
    first = load(db)
    assert first["weaves"] == 8 and first["fabrics"] == 7 and first["colours"] == 18 and first["locations"] == 2
    assert db.scalar(select(Category.description).where(Category.slug == "kanjivaram-silk")) == "owner's own text"
    assert db.scalar(select(func.count(Product.id))) == 0 and db.scalar(select(func.count(User.id))) == 0
    assert load(db) == {"weaves": 0, "fabrics": 0, "colours": 0, "locations": 0}
    assert db.scalar(select(func.count(Material.id))) == 7 and db.scalar(select(func.count(Color.id))) == 18
    assert db.scalar(select(func.count(Location.id))) == 2
    assert client.get("/homepage").status_code == 200
