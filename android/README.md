# Learn App for Android: from code to Google Play

The app opens https://www.learn.newsoftplc.net full screen as a Trusted Web Activity. Accounts, courses, live classes, offline copies and TalkBack support are the platform's own, so a platform update needs no new app version.

- Package name: `net.newsoftplc.learn` (**permanent after the first upload**; change it in `app/build.gradle`, in the Java folder and package line, and in `ANDROID_PACKAGE` on the server, before that)
- Targets Android 16 (API 36); runs on Android 7 and later
- Asks for no device permissions

## 1. Make the website ready

1. Give both `www.learn.newsoftplc.net` and `learn.newsoftplc.net` a valid certificate. The app shows an error page until this is done.
2. Put this release on GitHub and update the server (`deploy/update.sh`).
3. The Apache settings need one new line. In each `newsoft-learn.conf` under `/etc/apache2/conf.d/userdata/`, add this **above** `ProxyPass /.well-known/ !`, with the port already used in that file:

       ProxyPass /.well-known/assetlinks.json http://127.0.0.1:PORT/.well-known/assetlinks.json

   Then run `/usr/local/cpanel/scripts/rebuildhttpdconf` and restart Apache. A new installation already has the line.
4. Check without signing in that `/privacy/`, `/account-deletion/` and `/.well-known/assetlinks.json` open.

## 2. Make the upload key (once)

Run `bash make-upload-key.sh` on your own computer. Keep the key and password in two safe places. **This repository is public: never commit the key.**

## 3. Build

**On GitHub:** add the secrets `UPLOAD_KEYSTORE_BASE64` and `UPLOAD_KEYSTORE_PASSWORD`, then Actions, *Android app*, *Run workflow*. Download `Learn_App_google_play_bundle` (for Google Play) and `Learn_App_test_apk` (to try on a phone).

**Or in Android Studio:** open this folder, then Build, *Generate Signed App Bundle*. Raise `versionCode` for each upload.

## 4. First upload (by hand, Google requires this)

1. In Play Console create the app: Learn App, English, App, Free.
2. Complete the store listing and App content from `store/listing.md`.
3. Testing, *Internal testing*: create a release, accept Play App Signing and upload `app-release.aab`.
4. Copy the **SHA-256 fingerprint of the app signing key certificate** (not only the upload key) from the app signing page.
5. On the server add it to `/srv/newsoft-learn/.env` as `ANDROID_CERT_SHA256=AA:BB:...` and restart the service. Until then the app shows a browser address bar.
6. Install from the internal test link. Check sign-in, an invitation link, a reading aloud, a live class and TalkBack, then promote to production.

## 5. Later versions through the API

1. In Google Cloud, enable the *Google Play Android Developer API* and create a service account with a JSON key.
2. In Play Console, Users and permissions, invite the service account's email with permission to release this app to testing tracks.
3. Save the JSON as the GitHub secret `PLAY_SERVICE_ACCOUNT_JSON`.
4. Run the workflow with *Send to Google Play* ticked. The release is left as a draft for a person to approve.

`play/upload_to_play.py` does the same from a computer.

## Settle before asking Google for review

- **Messages and discussions.** Google requires terms of use that people accept before posting, a way to report content and people, and a way to block people. Learn App has none of these yet, so expect a rejection until they are added.
- **Reviewer accounts.** The platform is invitation-only, so the review fails without working test accounts.
- **Deletion wording.** `/account-deletion/` says requests are completed within about 30 days and that institutions may keep academic records. Newsoft must confirm this and be able to do it.
