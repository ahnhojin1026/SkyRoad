from app.main import app


def test_expected_api_paths_are_published():
    paths = set(app.openapi()["paths"])
    assert "/health" in paths
    assert "/operations" in paths
    assert "/operations/{operation_id}/airline-candidates" in paths
    assert "/scheduled-services" in paths
    assert "/scheduled-services/{service_id}/capacity" in paths
    assert "/scheduled-services/{service_id}/legs" in paths
    assert "/scheduled-services/{service_id}/flights" in paths
    assert "/cabin-configurations" in paths
    assert "/cabin-configurations/{configuration_id}/approve" in paths
    assert "/airline-identity-reviews/{review_id}/approve" in paths
    assert "/airline-identity-reviews/{review_id}/reject" in paths


def test_admin_header_is_part_of_approval_contract():
    operation = app.openapi()["paths"]["/airline-identity-reviews/{review_id}/approve"]["post"]
    parameter_names = {parameter["name"] for parameter in operation["parameters"]}
    assert "x-admin-token" in parameter_names
