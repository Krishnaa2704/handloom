"""One-time Firebase setup for two-step login with an authenticator app (TOTP).

Run once from the owner's computer with the Firebase service account (the same settings as
the API: FIREBASE_PROJECT_ID plus FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_FILE),
after upgrading the project to "Firebase Authentication with Identity Platform" (free on Spark):

    python -m app.auth_setup enable-totp     # turn on TOTP second factors
    python -m app.auth_setup status          # show the project's MFA configuration

Firebase has no console switch for TOTP; it is enabled through the project configuration REST
endpoint, which this command calls. Running enable-totp again is safe.
"""
import argparse
import logging
import sys

from .core.identity_toolkit import IdentityToolkitClient, IdentityToolkitError, describe_mfa_config


def main(argv: list[str] | None = None, *, client: IdentityToolkitClient | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Firebase two-step login (TOTP) setup")
    sub = parser.add_subparsers(dest="command", required=True)
    enable = sub.add_parser("enable-totp", help="Enable authenticator-app (TOTP) second factors")
    enable.add_argument("--adjacent-intervals", type=int, default=5,
                        help="Accepted 30-second windows either side of now (0-10, default 5)")
    sub.add_parser("status", help="Show the project's MFA configuration")
    args = parser.parse_args(argv)
    try:
        client = client or IdentityToolkitClient.from_settings()
        if args.command == "enable-totp":
            mfa = client.enable_totp(args.adjacent_intervals)
            print(f"TOTP two-step login enabled for project {client.project_id}.")
        else:
            mfa = client.get_mfa_config()
            print(f"Project {client.project_id}")
        print(describe_mfa_config(mfa))
    except IdentityToolkitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
