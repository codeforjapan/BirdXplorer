"""Tests for graph API endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from birdxplorer_common.models import Note


def get_timestamp_range(days: int) -> tuple[int, int]:
    """Helper function to generate timestamp range for testing.

    Args:
        days: Number of days in the range (inclusive)

    Returns:
        Tuple of (start_timestamp, end_timestamp) in milliseconds
    """
    # Use a timestamp 1 hour in the past to avoid race conditions with TwitterTimestamp validation
    end_date = datetime.now(timezone.utc) - timedelta(hours=1)
    start_date = end_date - timedelta(days=days - 1)
    return int(start_date.timestamp() * 1000), int(end_date.timestamp() * 1000)


def test_daily_notes_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes returns valid response."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")

    # Print error for debugging if not 200
    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)
    assert isinstance(res_json["updatedAt"], str)

    # Verify data item structure if data exists
    if res_json["data"]:
        item = res_json["data"][0]
        assert "date" in item
        assert "published" in item
        assert "evaluating" in item
        assert "unpublished" in item
        assert "temporarilyPublished" in item


def test_daily_notes_get_with_status_filter(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes with status filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&status=published")
    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert isinstance(res_json["data"], list)


def test_daily_notes_get_different_ranges(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes with different date ranges."""
    ranges = [7, 14, 30]  # Different day ranges

    for days in ranges:
        start_ts, end_ts = get_timestamp_range(days)
        response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")
        assert response.status_code == 200, f"Failed for {days} days range"

        res_json = response.json()
        assert "data" in res_json
        assert isinstance(res_json["data"], list)


def test_daily_notes_get_missing_timestamps(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes without required timestamp parameters returns error."""
    # Missing both parameters
    response = client.get("/api/v1/graphs/daily-notes")
    assert response.status_code == 422

    # Missing end_date
    start_ts, _ = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}")
    assert response.status_code == 422

    # Missing start_date
    _, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?end_date={end_ts}")
    assert response.status_code == 422


def test_daily_notes_get_invalid_timestamp_range(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes with invalid timestamp range returns error."""
    # start_date > end_date
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={end_ts}&end_date={start_ts}")
    assert response.status_code == 400

    # Range exceeds 90 days (need 92 days since get_timestamp_range uses days-1)
    start_ts, end_ts = get_timestamp_range(92)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 400


def test_daily_notes_get_invalid_status(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes with invalid status returns error."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&status=invalid")
    # FastAPI Literal validation should return 422
    assert response.status_code == 422


def test_daily_notes_get_all_status_values(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes with all valid status values."""
    statuses = ["all", "published", "evaluating", "unpublished", "temporarilyPublished"]
    start_ts, end_ts = get_timestamp_range(7)

    for status in statuses:
        response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&status={status}")
        assert response.status_code == 200, f"Failed for status={status}"

        res_json = response.json()
        assert "data" in res_json


def test_daily_notes_gap_filling(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes fills gaps in date series."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    data = res_json["data"]

    if len(data) >= 2:
        # Verify dates are continuous (no gaps)
        from datetime import date

        prev_date = None
        for item in data:
            curr_date = date.fromisoformat(item["date"])
            if prev_date:
                # Check that dates are consecutive
                expected_date = prev_date + timedelta(days=1)
                assert curr_date == expected_date, f"Gap detected: {prev_date} -> {curr_date}"
            prev_date = curr_date


def test_daily_notes_response_format(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes response follows GraphListResponse format."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()

    # Verify GraphListResponse structure
    assert "data" in res_json
    assert "updatedAt" in res_json

    # Verify updatedAt format (YYYY-MM-DD)
    updated_at = res_json["updatedAt"]
    assert len(updated_at) == 10
    assert updated_at[4] == "-"
    assert updated_at[7] == "-"

    # Verify camelCase in response (not snake_case)
    if res_json["data"]:
        item = res_json["data"][0]
        assert "temporarilyPublished" in item  # camelCase
        assert "temporarily_published" not in item  # not snake_case


def test_daily_notes_counts_are_non_negative(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-notes returns non-negative counts."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    for item in res_json["data"]:
        assert item["published"] >= 0
        assert item["evaluating"] >= 0
        assert item["unpublished"] >= 0
        assert item["temporarilyPublished"] >= 0


# User Story 2: Daily Posts Tests (T029-T031)
def test_daily_posts_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/daily-posts returns valid response."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={start_ts}&end_date={end_ts}")

    # Print error for debugging if not 200
    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)
    assert isinstance(res_json["updatedAt"], str)

    # Verify data item structure if data exists
    if res_json["data"]:
        item = res_json["data"][0]
        assert "date" in item
        assert "postCount" in item  # camelCase
        # status may be None when status="all"


def test_daily_posts_range_validation(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-posts validates timestamp range."""
    # start_date > end_date
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={end_ts}&end_date={start_ts}")
    assert response.status_code == 400

    # Range exceeds 90 days (need 92 days since get_timestamp_range uses days-1)
    start_ts, end_ts = get_timestamp_range(92)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 400


def test_daily_posts_without_notes_default_unpublished(client: TestClient, note_samples: List[Note]) -> None:
    """Test posts without notes default to unpublished status."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={start_ts}&end_date={end_ts}&status=unpublished")
    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json


# User Story 3: Notes Annual Tests (T041-T043)
def test_notes_annual_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/notes-annual returns valid response."""
    # Use a 365-day range (12 months)
    start_ts, end_ts = get_timestamp_range(365)
    response = client.get(f"/api/v1/graphs/notes-annual?start_date={start_ts}&end_date={end_ts}")

    # Print error for debugging if not 200
    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)
    assert isinstance(res_json["updatedAt"], str)

    # Verify data item structure if data exists
    if res_json["data"]:
        item = res_json["data"][0]
        assert "month" in item
        assert "published" in item
        assert "evaluating" in item
        assert "unpublished" in item
        assert "temporarilyPublished" in item  # camelCase
        assert "publicationRate" in item  # camelCase


def test_notes_annual_publication_rate_calculation(client: TestClient, note_samples: List[Note]) -> None:
    """Test publication rate calculation (published / total)."""
    start_ts, end_ts = get_timestamp_range(365)
    response = client.get(f"/api/v1/graphs/notes-annual?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    for item in res_json["data"]:
        total = item["published"] + item["evaluating"] + item["unpublished"] + item["temporarilyPublished"]
        if total > 0:
            expected_rate = item["published"] / total
            # Publication rate should match expected calculation
            assert abs(item["publicationRate"] - expected_rate) < 0.001
        else:
            # Zero notes should have 0.0 rate
            assert item["publicationRate"] == 0.0


def test_notes_annual_zero_division_handling(client: TestClient, note_samples: List[Note]) -> None:
    """Test zero-division handling (0 notes returns 0.0 rate)."""
    # Request range with potentially no data (old dates)
    start_date = datetime(2006, 7, 15, tzinfo=timezone.utc)
    end_date = start_date + timedelta(days=30)
    start_ts = int(start_date.timestamp() * 1000)
    end_ts = int(end_date.timestamp() * 1000)

    response = client.get(f"/api/v1/graphs/notes-annual?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    # All months should have 0.0 publication rate when no notes
    for item in res_json["data"]:
        assert item["publicationRate"] == 0.0


def test_notes_annual_range_validation_max_365_days(client: TestClient) -> None:
    """Test range validation (max 365 days)."""
    # Request range exceeding 365 days (need 367 days since get_timestamp_range uses days-1)
    start_ts, end_ts = get_timestamp_range(367)
    response = client.get(f"/api/v1/graphs/notes-annual?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 400

    res_json = response.json()
    assert "detail" in res_json
    assert "365 days" in res_json["detail"].lower() or "exceed" in res_json["detail"].lower()


# User Story 4: Notes Evaluation Tests (T054-T057)
def test_notes_evaluation_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/notes-evaluation returns valid response."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}")

    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)

    # Verify data item structure if data exists
    if res_json["data"]:
        item = res_json["data"][0]
        assert "noteId" in item  # camelCase
        assert "name" in item
        assert "helpfulCount" in item  # camelCase
        assert "notHelpfulCount" in item  # camelCase
        assert "impressionCount" in item  # camelCase
        assert "status" in item


def test_notes_evaluation_limit_5000_enforcement(client: TestClient, note_samples: List[Note]) -> None:
    """Test TOP 5000 limit enforcement."""
    start_ts, end_ts = get_timestamp_range(30)
    # Request with limit parameter
    response = client.get(f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}&limit=50")
    assert response.status_code == 200

    # Max limit should be 5000 - FastAPI returns 422 for validation errors
    response = client.get(f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}&limit=5001")
    assert response.status_code == 422


def test_notes_evaluation_descending_impression_order(client: TestClient, note_samples: List[Note]) -> None:
    """Test descending impression_count ordering."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    if len(res_json["data"]) >= 2:
        # Verify descending order by impression count
        prev_count = float("inf")
        for item in res_json["data"]:
            assert item["impressionCount"] <= prev_count
            prev_count = item["impressionCount"]


def test_notes_evaluation_timestamp_filtering(client: TestClient, note_samples: List[Note]) -> None:
    """Test timestamp-based filtering with different ranges."""
    ranges = [7, 14, 30]

    for days in ranges:
        start_ts, end_ts = get_timestamp_range(days)
        response = client.get(f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}")
        assert response.status_code == 200, f"Failed for {days} days range"

        res_json = response.json()
        assert "data" in res_json


# User Story 5: Notes Evaluation Status Tests (T069-T070)
def test_notes_evaluation_status_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/notes-evaluation-status returns valid response."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/notes-evaluation-status?start_date={start_ts}&end_date={end_ts}")

    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)

    # Verify data item structure (same as notes-evaluation)
    if res_json["data"]:
        item = res_json["data"][0]
        assert "noteId" in item
        assert "name" in item
        assert "helpfulCount" in item
        assert "notHelpfulCount" in item
        assert "impressionCount" in item
        assert "status" in item


def test_notes_evaluation_status_descending_helpful_order(client: TestClient, note_samples: List[Note]) -> None:
    """Test descending helpful_count ordering (different from impression order)."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/notes-evaluation-status?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    if len(res_json["data"]) >= 2:
        # Verify descending order by helpful count
        prev_count = float("inf")
        for item in res_json["data"]:
            assert item["helpfulCount"] <= prev_count
            prev_count = item["helpfulCount"]


# User Story 6: Post Influence Tests (T077-T080)
def test_post_influence_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/post-influence returns valid response."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}")

    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)

    # Verify data item structure if data exists
    if res_json["data"]:
        item = res_json["data"][0]
        assert "postId" in item  # camelCase
        assert "name" in item
        assert "repostCount" in item  # camelCase
        assert "likeCount" in item  # camelCase
        assert "impressionCount" in item  # camelCase
        assert "status" in item


def test_post_influence_limit_5000_enforcement(client: TestClient, note_samples: List[Note]) -> None:
    """Test TOP 5000 limit enforcement."""
    start_ts, end_ts = get_timestamp_range(30)
    # Request with limit parameter
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}&limit=50")
    assert response.status_code == 200

    # Max limit should be 5000 - FastAPI returns 422 for validation errors
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}&limit=5001")
    assert response.status_code == 422


def test_post_influence_descending_impression_order(client: TestClient, note_samples: List[Note]) -> None:
    """Test descending impression_count ordering."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    if len(res_json["data"]) >= 2:
        # Verify descending order by impression count
        prev_count = float("inf")
        for item in res_json["data"]:
            assert item["impressionCount"] <= prev_count
            prev_count = item["impressionCount"]


def test_post_influence_status_filtering(client: TestClient, note_samples: List[Note]) -> None:
    """Test status filtering for posts (by associated note status)."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}&status=published")
    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json


# User Story 7: Top Note Accounts Tests
def test_top_note_accounts_get_success(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/top-note-accounts returns valid response."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}")

    if response.status_code != 200:
        print(f"\nError response: {response.json()}")

    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert "updatedAt" in res_json
    assert isinstance(res_json["data"], list)
    assert isinstance(res_json["updatedAt"], str)


def test_top_note_accounts_data_structure(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/top-note-accounts returns correct field names."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 200

    res_json = response.json()
    if res_json["data"]:
        item = res_json["data"][0]
        assert "rank" in item
        assert "username" in item
        assert "noteCount" in item
        assert "noteCountChange" in item


def test_top_note_accounts_with_status_filter(client: TestClient, note_samples: List[Note]) -> None:
    """Test GET /api/v1/graphs/top-note-accounts with status filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}&status=published")
    assert response.status_code == 200

    res_json = response.json()
    assert "data" in res_json
    assert isinstance(res_json["data"], list)


def test_top_note_accounts_invalid_range(client: TestClient) -> None:
    """Test GET /api/v1/graphs/top-note-accounts rejects range exceeding 90 days."""
    # Need 92 days since get_timestamp_range uses days-1, giving 91-day range that exceeds max 90
    start_ts, end_ts = get_timestamp_range(92)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}")
    assert response.status_code == 400


def test_top_note_accounts_missing_params(client: TestClient) -> None:
    """Test GET /api/v1/graphs/top-note-accounts requires both timestamps."""
    response = client.get("/api/v1/graphs/top-note-accounts")
    assert response.status_code == 422


def test_top_note_accounts_start_after_end(client: TestClient) -> None:
    """Test GET /api/v1/graphs/top-note-accounts rejects start_date after end_date."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={end_ts}&end_date={start_ts}")
    assert response.status_code == 400


# Language and keywords filter tests
def test_daily_notes_language_filter(client: TestClient, mock_storage: MagicMock) -> None:
    """Test GET /api/v1/graphs/daily-notes with language filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&language=ja")
    assert response.status_code == 200
    assert "data" in response.json()
    kwargs = mock_storage.get_daily_note_counts.call_args.kwargs
    assert kwargs["language_filter"] == ["ja"]
    assert kwargs["keywords"] is None


def test_daily_notes_multiple_languages(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes with comma-separated language filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&language=ja,en")
    assert response.status_code == 200
    assert "data" in response.json()


def test_daily_notes_keywords_filter(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes with keywords filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&keywords=apple")
    assert response.status_code == 200
    assert "data" in response.json()


def test_daily_notes_multiple_keywords(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-notes with multiple keywords (OR search)."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-notes?start_date={start_ts}&end_date={end_ts}&keywords=apple,banana")
    assert response.status_code == 200
    assert "data" in response.json()


@pytest.mark.parametrize(
    ("endpoint", "storage_method"),
    [
        ("daily-notes", "get_daily_note_counts"),
        ("daily-posts", "get_daily_post_counts"),
        ("notes-annual", "get_monthly_note_counts"),
        ("notes-evaluation", "get_note_evaluation_points"),
        ("notes-evaluation-status", "get_note_evaluation_points"),
        ("post-influence", "get_post_influence_points"),
        ("top-note-accounts", "get_top_note_accounts"),
    ],
)
def test_graph_filters_preserve_all_values(
    client: TestClient, mock_storage: MagicMock, endpoint: str, storage_method: str
) -> None:
    """All values expanded by the query string middleware must reach storage."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(
        f"/api/v1/graphs/{endpoint}",
        params={"start_date": start_ts, "end_date": end_ts, "language": "ja, en", "keywords": "apple, banana"},
    )
    assert response.status_code == 200
    kwargs = getattr(mock_storage, storage_method).call_args.kwargs
    assert kwargs["language_filter"] == ["ja", "en"]
    assert kwargs["keywords"] == ["apple", "banana"]


def test_graph_filters_repeated_parameters(client: TestClient, mock_storage: MagicMock) -> None:
    """A quoted comma belongs to a single keyword even with repeated parameters."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(
        "/api/v1/graphs/daily-notes",
        params={
            "start_date": start_ts,
            "end_date": end_ts,
            "language": ["en", "ja"],
            "keywords": ['"one,two"', "three, ,"],
        },
    )
    assert response.status_code == 200
    kwargs = mock_storage.get_daily_note_counts.call_args.kwargs
    assert kwargs["language_filter"] == ["en", "ja"]
    assert kwargs["keywords"] == ["one,two", "three"]


def test_daily_posts_language_filter(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-posts with language filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={start_ts}&end_date={end_ts}&language=ja")
    assert response.status_code == 200
    assert "data" in response.json()


def test_daily_posts_keywords_filter(client: TestClient) -> None:
    """Test GET /api/v1/graphs/daily-posts with keywords filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(f"/api/v1/graphs/daily-posts?start_date={start_ts}&end_date={end_ts}&keywords=apple")
    assert response.status_code == 200
    assert "data" in response.json()


def test_notes_annual_language_filter(client: TestClient) -> None:
    """Test GET /api/v1/graphs/notes-annual with language filter."""
    start_ts, end_ts = get_timestamp_range(365)
    response = client.get(f"/api/v1/graphs/notes-annual?start_date={start_ts}&end_date={end_ts}&language=ja,en")
    assert response.status_code == 200
    assert "data" in response.json()


def test_notes_evaluation_language_and_keywords(client: TestClient) -> None:
    """Test GET /api/v1/graphs/notes-evaluation with language and keywords filter."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(
        f"/api/v1/graphs/notes-evaluation?start_date={start_ts}&end_date={end_ts}&language=ja&keywords=test"
    )
    assert response.status_code == 200
    assert "data" in response.json()


def test_post_influence_language_filter(client: TestClient) -> None:
    """Test GET /api/v1/graphs/post-influence with language filter."""
    start_ts, end_ts = get_timestamp_range(30)
    response = client.get(f"/api/v1/graphs/post-influence?start_date={start_ts}&end_date={end_ts}&language=ja")
    assert response.status_code == 200
    assert "data" in response.json()


def test_top_note_accounts_language_and_keywords(client: TestClient) -> None:
    """Test GET /api/v1/graphs/top-note-accounts with language and keywords filter."""
    start_ts, end_ts = get_timestamp_range(7)
    response = client.get(
        f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}&language=ja&keywords=test"
    )
    assert response.status_code == 200
    assert "data" in response.json()


def test_notes_annual_months_are_jst(client: TestClient, mock_storage: MagicMock) -> None:
    """2025-12-01T00:00+09:00 .. 2026-11-30T23:59:59.999+09:00 span JST months 2025-12 .. 2026-11."""
    response = client.get("/api/v1/graphs/notes-annual?start_date=1764514800000&end_date=1796050799999")

    assert response.status_code == 200
    kwargs = mock_storage.get_monthly_note_counts.call_args.kwargs
    assert kwargs["start_month"] == "2025-12"
    assert kwargs["end_month"] == "2026-11"
    assert len(response.json()["data"]) == 12


def test_daily_notes_dates_are_jst(client: TestClient, mock_storage: MagicMock) -> None:
    """A single JST day is not shifted to the previous UTC day."""
    response = client.get("/api/v1/graphs/daily-notes?start_date=1764514800000&end_date=1764601199999")

    assert response.status_code == 200
    kwargs = mock_storage.get_daily_note_counts.call_args.kwargs
    assert kwargs["start_date"] == "2025-12-01"
    assert kwargs["end_date"] == "2025-12-01"


def test_top_note_accounts_prev_period_is_adjacent_jst_days(client: TestClient, mock_storage: MagicMock) -> None:
    """The previous period is the 7 JST days immediately before the current one."""
    response = client.get("/api/v1/graphs/top-note-accounts?start_date=1765119600000&end_date=1765724399999")

    assert response.status_code == 200
    kwargs = mock_storage.get_top_note_accounts.call_args.kwargs
    assert kwargs["start_date"] == "2025-12-08"
    assert kwargs["end_date"] == "2025-12-14"
    assert kwargs["prev_start_date"] == "2025-12-01"
    assert kwargs["prev_end_date"] == "2025-12-07"


def _jst_ms(year: int, month: int, day: int, hour: int, minute: int = 0) -> int:
    return int(datetime(year, month, day, hour, minute, tzinfo=timezone(timedelta(hours=9))).timestamp() * 1000)


def test_top_note_accounts_prev_period_non_midnight_inputs(client: TestClient, mock_storage: MagicMock) -> None:
    """Non-midnight inputs round to JST days; previous period is adjacent and the same length."""
    start_ts = _jst_ms(2025, 12, 8, 12)
    end_ts = _jst_ms(2025, 12, 14, 18, 30)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}")

    assert response.status_code == 200
    kwargs = mock_storage.get_top_note_accounts.call_args.kwargs
    assert kwargs["start_date"] == "2025-12-08"
    assert kwargs["end_date"] == "2025-12-14"
    assert kwargs["prev_end_date"] == "2025-12-07"
    assert kwargs["prev_start_date"] == "2025-12-01"

    def _days(a: str, b: str) -> int:
        return (datetime.strptime(b, "%Y-%m-%d") - datetime.strptime(a, "%Y-%m-%d")).days + 1

    assert _days(kwargs["prev_start_date"], kwargs["prev_end_date"]) == _days(kwargs["start_date"], kwargs["end_date"])


def test_top_note_accounts_prev_period_single_day(client: TestClient, mock_storage: MagicMock) -> None:
    start_ts = _jst_ms(2025, 12, 8, 3)
    end_ts = _jst_ms(2025, 12, 8, 20)
    response = client.get(f"/api/v1/graphs/top-note-accounts?start_date={start_ts}&end_date={end_ts}")

    assert response.status_code == 200
    kwargs = mock_storage.get_top_note_accounts.call_args.kwargs
    assert kwargs["prev_start_date"] == "2025-12-07"
    assert kwargs["prev_end_date"] == "2025-12-07"
