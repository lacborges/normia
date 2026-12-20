import os
import sys

import pytest

from normia.core.models import Article, Section, Standard

if sys.platform == "linux":  # on Windows and macOS the hidden mode has no fonts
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


@pytest.fixture(autouse=True)
def own_settings(tmp_path_factory, monkeypatch):
    """Tests must not touch the settings of the person who runs them."""
    monkeypatch.setenv("NORMIA_CONFIG_DIR", str(tmp_path_factory.mktemp("settings")))
