# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Dronolab: the only password rule is a minimum of 5 characters."""

import uuid
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance


@pytest.fixture(autouse=True)
def _reset_auth_throttle_cache():
    cache.delete_pattern("throttle_authentication_*")
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def setup_instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def django_client():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


@pytest.mark.contract
@pytest.mark.parametrize("url_name", ["sign-up", "space-sign-up"])
@pytest.mark.parametrize("password", ["abcde", "12345", "password", "Xk9#mQ2$vL7@pR4!" * 20])
@patch("plane.authentication.adapter.base.user_activation_email")
def test_sign_up_accepts_any_password_of_min_length(_mock_email, password, url_name, django_client, setup_instance):
    django_client.post(reverse(url_name), {"email": "ok@etsmtl.ca", "password": password})

    assert User.objects.get(email="ok@etsmtl.ca").check_password(password)


@pytest.mark.contract
@pytest.mark.parametrize("url_name", ["sign-up", "space-sign-up"])
def test_sign_up_rejects_short_password(url_name, django_client, setup_instance):
    response = django_client.post(reverse(url_name), {"email": "short@etsmtl.ca", "password": "aB3$"})

    assert "PASSWORD_TOO_WEAK" in response.url
    assert not User.objects.filter(email="short@etsmtl.ca").exists()
