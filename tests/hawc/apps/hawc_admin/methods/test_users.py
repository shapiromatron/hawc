from datetime import UTC, datetime, timedelta

import pytest
from model_bakery import baker
from plotly.graph_objs import Figure

from hawc.apps.hawc_admin.methods import last_login, user_active, user_growth
from hawc.apps.myuser.models import HAWCUser


@pytest.fixture
def users(db):
    """Active users with different domains and dates, and an inactive user."""
    # the fixture database has users as well
    HAWCUser.objects.update(is_active=False)
    # `user_active` is relative to the end of 2021
    reference = datetime(2021, 12, 30, 12, tzinfo=UTC)
    spec = [
        ("a@example.com", 0),
        ("b@example.com", 3),
        ("c@example.com", 20),
        ("d@other.org", 100),
    ]
    users = [
        baker.make(
            "myuser.HAWCUser",
            email=email,
            is_active=True,
            date_joined=reference - timedelta(days=days + 30),
            last_login=reference - timedelta(days=days),
        )
        for email, days in spec
    ]
    baker.make(
        "myuser.HAWCUser",
        email="inactive@example.com",
        is_active=False,
        date_joined=datetime(2021, 1, 1, tzinfo=UTC),
        last_login=datetime(2021, 1, 1, tzinfo=UTC),
    )
    return users


@pytest.mark.django_db
class TestUserActive:
    def test_figure(self, users):
        fig = user_active()
        assert isinstance(fig, Figure)
        assert fig.layout.title.text == "# of users since last login"

    def test_counts(self, users):
        fig = user_active()
        bar = fig.data[0]
        counts = dict(zip(bar.y, bar.x, strict=True))
        # users are counted relative to 2021-12-31; the inactive user is not included
        assert counts["1"] == 1
        assert counts["7"] == 2
        assert counts["30"] == 3
        assert counts["365"] == 4
        assert list(bar.y)[0] == "365"
        assert bar.text[0] == "4/4 (100%)"


@pytest.mark.django_db
class TestUserGrowth:
    def test_figures(self, users):
        fig1, fig2 = user_growth()
        assert isinstance(fig1, Figure)
        assert isinstance(fig2, Figure)
        assert fig1.layout.title.text == "Users joined per month"
        assert fig2.layout.title.text == "Top 20 most frequently used domains"

    def test_content(self, users):
        fig1, fig2 = user_growth()
        # active users only
        assert sum(fig1.data[0].y) == 4
        domains = dict(zip(fig2.data[0].y, fig2.data[0].x, strict=True))
        assert domains == {"example.com": 3, "other.org": 1}


@pytest.mark.django_db
class TestLastLogin:
    def test_figures(self, users):
        fig1, fig2 = last_login()
        assert isinstance(fig1, Figure)
        assert isinstance(fig2, Figure)
        assert fig1.layout.title.text == "Days since last login"
        assert fig2.layout.title.text == "Number of days since last login"

    def test_content(self, users):
        fig1, fig2 = last_login()
        assert len(fig1.data[0].x) == 4
        assert len(fig2.data[0].x) == 4
        # days since joined is always greater than days since last login
        assert all(
            joined > login for joined, login in zip(fig1.data[0].x, fig1.data[0].y, strict=True)
        )
