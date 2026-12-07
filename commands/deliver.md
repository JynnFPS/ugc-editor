---
description: Upload a campaign's finished edits to the client's Google Drive folder (asks before uploading)
argument-hint: <Campaign> [approved] [YYYY-MM-DD]
---

Deliver for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. Run `$UGC deliver <Campaign>` (add `--approved` if they said "approved" or the edits were reviewed in /review;
   `--day <date>` for another day). It prints each file's path, size, sha256, review verdict and whether it was
   delivered before.
2. **Where to:** `drive_folder` from the output. If it's empty, ask for the client's Drive folder (a link or
   name; search Drive for a name), and save it as `[deliver] drive_folder = "<id>"` in `<Campaign>/client.toml`.
3. **Ask first, every time:** list the files (name, MB, verdict, "already delivered" where true) and the folder, and
   ask them to confirm the upload. Don't upload without a clear yes. Skip already delivered files unless they say so.
4. Upload each file with the Google Drive connector's `create_file`: `title` = the file name, `parentId` = the folder
   id, `contentMimeType` = its mime, `disableConversionToGoogleType` = true, and `base64Content` =
   `sha256:<sha256>:<path>` (a file reference: the app reads the file, so its content never goes through the chat).
   If the connector isn't connected or refuses a file, say so, and don't try another way of sending it.
5. After each successful upload, `$UGC deliver <Campaign> --done <file>`. Reply with the Drive links.
   Upload only: never share the files or message the client unless they ask.
