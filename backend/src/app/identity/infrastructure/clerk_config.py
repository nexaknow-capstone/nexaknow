import os

from clerk_backend_api import AuthenticateRequestOptions


class ClerkConfigurationError(Exception):
    pass


# builds Clerk's verification options from server-side environment
# variables; values are never logged or returned in errors
def get_clerk_options() -> AuthenticateRequestOptions:
    secret_key = os.environ.get("CLERK_SECRET_KEY")
    authorized_parties = os.environ.get("CLERK_AUTHORIZED_PARTIES")
    if not secret_key or not authorized_parties:
        raise ClerkConfigurationError(
            "CLERK_SECRET_KEY and CLERK_AUTHORIZED_PARTIES must be set"
        )
    return AuthenticateRequestOptions(
        secret_key=secret_key,
        # optional PEM public key: verifies tokens locally, without calling Clerk
        jwt_key=os.environ.get("CLERK_JWT_KEY") or None,
        # only tokens issued for our own frontend origins are accepted (CSRF)
        authorized_parties=[p.strip() for p in authorized_parties.split(",")],
        accepts_token=["session_token"],
    )
