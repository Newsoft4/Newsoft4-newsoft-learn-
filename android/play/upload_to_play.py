#!/usr/bin/env python3
"""Send a new version of Learn App to Google Play (Play Developer API v3).

The first version must be uploaded by hand in Play Console; Google does not
accept it from the API. After that:

  pip install -r requirements.txt
  export PLAY_SERVICE_ACCOUNT_JSON="$(cat service-account.json)"
  python upload_to_play.py app-release.aab --track internal

A release is left as a draft unless --release is given, so a person presses
the final button in Play Console.
"""
import argparse
import json
import os
import sys

PACKAGE = "net.newsoftplc.learnapp"


def publish(service, bundle_media, track, release, notes, package=PACKAGE):
    edits = service.edits()
    edit = edits.insert(packageName=package, body={}).execute()["id"]
    try:
        code = (
            edits.bundles()
            .upload(packageName=package, editId=edit, media_body=bundle_media)
            .execute()["versionCode"]
        )
        edits.tracks().update(
            packageName=package,
            editId=edit,
            track=track,
            body={
                "track": track,
                "releases": [
                    {
                        "versionCodes": [str(code)],
                        "status": "completed" if release else "draft",
                        "releaseNotes": [{"language": "en-GB", "text": notes}],
                    }
                ],
            },
        ).execute()
        edits.commit(packageName=package, editId=edit).execute()
    except Exception:
        # Nothing reaches Google Play unless every step worked.
        try:
            edits.delete(packageName=package, editId=edit).execute()
        except Exception:
            pass
        raise
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("bundle", help="path of the signed .aab file")
    p.add_argument("--track", default="internal",
                   choices=["internal", "alpha", "beta", "production"])
    p.add_argument("--release", action="store_true",
                   help="release at once instead of leaving a draft")
    p.add_argument("--notes", default="Improvements and corrections.")
    a = p.parse_args()
    if len(a.notes) > 500:
        sys.exit("Release notes may be 500 characters at most.")
    secret = os.environ.get("PLAY_SERVICE_ACCOUNT_JSON", "")
    if not secret:
        sys.exit("PLAY_SERVICE_ACCOUNT_JSON is not set.")

    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    account = service_account.Credentials.from_service_account_info(
        json.loads(secret),
        scopes=["https://www.googleapis.com/auth/androidpublisher"],
    )
    service = build("androidpublisher", "v3", credentials=account, cache_discovery=False)
    media = MediaFileUpload(a.bundle, mimetype="application/octet-stream", resumable=True)
    code = publish(service, media, a.track, a.release, a.notes)
    print("Version code %s is on the %s track (%s)."
          % (code, a.track, "released" if a.release else "draft"))


if __name__ == "__main__":
    main()
