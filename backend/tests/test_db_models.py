"""Test that all SQLAlchemy DB models can be imported and have correct table names."""
from app.db_models import Base, Investigation, Company, Person, NewsItem, Finding


def test_investigation_table_name():
    assert Investigation.__tablename__ == "investigations"


def test_company_table_name():
    assert Company.__tablename__ == "companies"


def test_person_table_name():
    assert Person.__tablename__ == "persons"


def test_news_item_table_name():
    assert NewsItem.__tablename__ == "news_items"


def test_finding_table_name():
    assert Finding.__tablename__ == "findings"


def test_all_models_registered():
    table_names = {t.name for t in Base.metadata.sorted_tables}
    assert table_names == {"investigations", "companies", "persons", "news_items", "findings"}
