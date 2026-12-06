"""Creates a token for a profile: python -m llm_gateway.tokens PROFILE [--write CONFIG]

Prints the token once. Only its SHA-256 goes into the config, so the config never holds a secret.
With --write, the profile's token_sha256 in CONFIG is replaced (the old token stops working).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
import tempfile


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="llm_gateway.tokens", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile")
    parser.add_argument("--write", metavar="CONFIG")
    args = parser.parse_args(argv)

    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    if args.write:
        with open(args.write, encoding="utf-8") as f:
            data = json.load(f)
        profiles = data.get("profiles", {})
        if args.profile not in profiles:
            print(f"profile '{args.profile}' not found in {args.write}", file=sys.stderr)
            return 2
        profiles[args.profile]["token_sha256"] = digest
        folder = os.path.dirname(os.path.abspath(args.write))
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".config.")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        st = os.stat(args.write)
        os.chmod(tmp, st.st_mode & 0o777)
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except PermissionError:
            pass
        os.replace(tmp, args.write)
        print(f"token_sha256 of '{args.profile}' updated in {args.write}; restart the gateway.",
              file=sys.stderr)
    else:
        print(f"token_sha256: {digest}", file=sys.stderr)
    print(f"Token for '{args.profile}' (shown once, keep it in that project's .env):", file=sys.stderr)
    print(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
