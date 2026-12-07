# flake8: noqa

import logging
import os

from ...constants import AuthProvider

from .dev import *

DEBUG = True

# remove toolbar for integration tests
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "debug_toolbar"]
MIDDLEWARE = [middleware for middleware in MIDDLEWARE if "debug_toolbar" not in middleware]

AUTH_PROVIDERS = {AuthProvider.django, AuthProvider.external}

HAWC_FLAVOR = "PRIME"
ANYONE_CAN_CREATE_ASSESSMENTS = True

# default database name; this is used when managing fixtures
DATABASES["default"]["NAME"] = "hawc-fixture"
# default test database name; this is used when the test suite is ran
DATABASES["default"]["TEST"] = {"NAME": "hawc-test"}

IS_TESTING = True

# pytest-xdist workers each use their own database, so they must not share a cache (e.g., redis)
if worker_id := os.environ.get("PYTEST_XDIST_WORKER"):
    CACHES["default"]["KEY_PREFIX"] = worker_id

PRIVATE_DATA_ROOT = PROJECT_ROOT / "tests/data/private-data"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_DATA_ROOT},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

PASSWORD_HASHERS = ("django.contrib.auth.hashers.MD5PasswordHasher",)

ANYONE_CAN_CREATE_ASSESSMENTS = True
PM_CAN_MAKE_PUBLIC = True
ACCEPT_LICENSE_REQUIRED = True

EXTERNAL_CONTACT_US = None
EXTERNAL_ABOUT = None
EXTERNAL_RESOURCES = None

if HERO_API_KEY is None:
    HERO_API_KEY = "secret"

logging.disable(logging.CRITICAL)
