"""Role-based access control: each role can only reach its own pages."""
import pytest

from tests.conftest import login

DASHBOARDS = {"employee": "/employee/dashboard", "hr": "/hr/dashboard", "admin": "/admin/dashboard"}


@pytest.mark.parametrize("url", list(DASHBOARDS.values()))
def test_anonymous_user_redirected_to_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize(
    "role, url",
    [(role, url) for role in DASHBOARDS for owner, url in DASHBOARDS.items() if owner != role],
)
def test_cross_role_access_forbidden(client, role, url):
    """employee->HR, employee->admin, HR->admin, HR->employee, admin->HR, admin->employee."""
    login(client, role)
    response = client.get(url)
    assert response.status_code == 403
    assert b"Access denied" in response.data


@pytest.mark.parametrize("role, url", DASHBOARDS.items())
def test_own_dashboard_allowed(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("role", DASHBOARDS)
def test_root_redirects_to_own_dashboard(client, role):
    login(client, role)
    response = client.get("/")
    assert response.headers["Location"].endswith(DASHBOARDS[role])


def test_root_redirects_anonymous_to_login(client):
    assert client.get("/").headers["Location"].endswith("/login")


def test_404_page(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert b"Page not found" in response.data


def test_sidebar_shows_only_own_role_links(client):
    login(client, "hr")
    page = client.get("/hr/dashboard").data
    assert b'href="/hr/dashboard"' in page
    assert b'href="/admin/dashboard"' not in page
    assert b'href="/employee/dashboard"' not in page


def test_employee_dashboard_shows_only_own_profile(client):
    login(client, "employee")
    page = client.get("/employee/dashboard").data
    assert b"EMP-0001" in page
    assert b"EMP-0002" not in page and b"New Starter" not in page
