import os

import pytest

from normia.core.models import Article, Section, Standard

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def standard() -> Standard:
    """Invented text: real standards are copyrighted and must not enter the repository."""
    return Standard(
        code="XX 1000-1",
        title="Design of garden sheds",
        sections=[
            Section(
                number="1",
                title="Scope",
                articles=[Article(number="1", body="This document applies to sheds.")],
            ),
            Section(
                number="2",
                title="Roofs",
                sections=[
                    Section(
                        number="2.1",
                        title="Snow",
                        articles=[
                            Article(number="1", body="Roofs shall carry snow.", tags=["loads"]),
                            Article(number="2", body="The slope should exceed $5°$."),
                        ],
                    )
                ],
            ),
        ],
    )
