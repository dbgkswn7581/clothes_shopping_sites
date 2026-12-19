from config.settings import *

INSTALLED_APPS = [*INSTALLED_APPS, "market"]
ROOT_URLCONF = "market.urls"
WSGI_APPLICATION = "market.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "learning.sqlite3", "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 10}}}
LANGUAGE_CODE = "ko"
TIME_ZONE = "Asia/Seoul"
LOGIN_URL = "/login/"
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

