"""Uploader configuration bridge — delegates to unified root config.py (no hardcoded secrets)."""

import os
from os import environ

import config

API_ID = config.API_ID
API_HASH = config.API_HASH
BOT_TOKEN = config.BOT_TOKEN

OWNER = config.OWNER_ID
OWNER_ID = config.OWNER_ID
OWNER_ID2 = config.OWNER_ID2
ADMINS = list(config.ADMINS)

CREDIT = config.CREDIT
CREDIT_LINK = config.CREDIT_LINK
cookies_file_path = config.COOKIES_FILE_PATH

MONGO_URL = config.MONGO_URL
DATABASE_NAME = config.DATABASE_NAME

# Optional third-party API / token overrides (configure via .env or /settings)
api_url = environ.get("MASTER_API_URL", "http://master-api-v3.vercel.app/").strip()
api_token = environ.get("MASTER_API_TOKEN", "").strip()
token_cp = environ.get("CP_TOKEN", "").strip()
adda_token = environ.get("ADDA_TOKEN", "").strip()

_default_photo = config.BOT_PHOTO_URL
photologo = environ.get("PHOTOLOGO", _default_photo).strip()
photoyt = environ.get("PHOTOYT", _default_photo).strip()
photocp = environ.get("PHOTOCP", _default_photo).strip()
photozip = environ.get("PHOTOZIP", _default_photo).strip()

AUTH_MESSAGES = {
    "subscription_active": (
        "<b>🎉 Subscription Activated!</b>\n\n"
        "<blockquote>Your subscription has been activated and will expire on {expiry_date}.\n"
        "You can now use all uploader & extractor features!</blockquote>\n\n"
        "Type /start to begin."
    ),
    "subscription_expired": (
        "<b>⚠️ Your Subscription Has Ended</b>\n\n"
        "<blockquote>Your access to the bot has been revoked as your subscription period has expired.\n"
        "Please contact the admin to renew your subscription.</blockquote>"
    ),
    "user_added": (
        "<b>✅ User Added Successfully!</b>\n\n"
        "<blockquote>👤 Name : {name}\n"
        "🆔 USER ID : {user_id}\n"
        "📅 EXPIRY : {expiry_date}</blockquote>"
    ),
    "user_removed": (
        "<b>✅ User Removed Successfully!</b>\n\n"
        "<blockquote>User ID {user_id} has been removed from authorized users.</blockquote>"
    ),
    "access_denied": (
        "<b>⚠️ Access Denied!</b>\n\n"
        "<blockquote>You are not authorized to use this feature.\n"
        "Please contact the admin to get access.</blockquote>"
    ),
    "not_admin": "⚠️ You are not authorized to use this command!",
    "invalid_format": "❌ <b>Invalid Format!</b>\n\n<blockquote>Use format: {format}</blockquote>",
}

# Start/welcome picture (optional, from env; falls back to bot photo)
START_PIC = environ.get("START_PIC", config.BOT_PHOTO_URL).strip()
