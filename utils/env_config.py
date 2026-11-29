import os
import configparser

invalid_config = (None, '', "None")

SETTINGS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'settings.ini')

_APP_CREDENTIAL_SOURCES = (
    ('client_id', 'REDDIT_CLIENT_ID'),
    ('client_secret', 'REDDIT_CLIENT_SECRET'),
)
_PASSWORD_CREDENTIAL_SOURCES = (
    ('username', 'REDDIT_USERNAME'),
    ('password', 'REDDIT_PASSWORD'),
)


class MissingCredentialsError(Exception):
    """Reddit API credentials are in neither settings.ini nor the environment."""


def load_settings() -> configparser.ConfigParser:
    """Parse the repo-root settings.ini, wherever the process was started; a missing file gives an empty config."""
    config_parser = configparser.ConfigParser()
    config_parser.read(SETTINGS_PATH)
    return config_parser


def load_reddit_credentials() -> dict[str, str | None]:
    """Load PRAW credentials for the configured login method."""
    config_parser = load_settings()
    refresh_token = os.getenv('REDDIT_REFRESH_TOKEN', '').strip()
    use_refresh_token = refresh_token not in invalid_config

    sources = _APP_CREDENTIAL_SOURCES
    if not use_refresh_token:
        sources += _PASSWORD_CREDENTIAL_SOURCES

    credentials: dict[str, str | None] = {}
    missing = []
    for key, env_name in sources:
        value = config_parser.get('Configuration', key, fallback=None)
        credentials[key] = value if value not in invalid_config else os.getenv(env_name)
        if credentials[key] in invalid_config:
            missing.append(env_name)

    if missing:
        msg = (
            f"Missing Reddit API credentials: {', '.join(missing)}\n\n"
            "Reddit has closed new requests for public Data API access.\n"
            "If you still have access, set your existing credentials via environment variables\n"
            "(REDDIT_CLIENT_ID, etc.) or in settings.ini.\n\n"
            "Alternative: Set process_api=false and process_gdpr=true in settings.ini\n"
            "to process your Reddit GDPR export data without API credentials."
        )
        raise MissingCredentialsError(msg)

    if use_refresh_token:
        # Explicitly clear password credentials so PRAW cannot load them from its own settings.
        credentials.update(refresh_token=refresh_token, username=None, password=None)
    return credentials
