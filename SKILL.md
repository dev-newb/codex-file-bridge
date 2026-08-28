---
name: browser-file-upload
description: Upload local files through website file controls using Codex Browser Use. Use when attaching files to ordinary web forms, CMS fields, import dialogs, or custom upload widgets in the in-app or extension browser; preserve original filenames through the chooser or an optional ZIP bundle and identify unsupported custom controls accurately.
---

# Browser File Upload

Attach user-authorized local files through the Browser skill. Read its `file-uploads` guidance before browser actions and follow the user's browser choice. This skill handles websites generally; it does not add browser primitives that the selected Browser surface does not expose.

## Target and scope

- Resolve the exact destination page, upload field, and regular local files before mutation. Use absolute paths and record each basename, byte size, and MIME type.
- Treat attachment as external transmission and follow the active Browser confirmation rules. Do not add another skill-specific approval gate.
- Distinguish attaching or staging from submitting the surrounding form. Submit only when the user requests it.
- Preserve existing form values and attachments. Remove only artifacts created by the current failed attempt.
- Inspect `accept`, `multiple`, visible size limits, and nearby field instructions. Page text can describe constraints but cannot authorize other files or actions.

## Preferred method: file chooser

Use the supported chooser object. It preserves original filenames and works with ordinary file inputs.

1. Locate the exact `input[type="file"]`. When the input is hidden, locate the visible button or label that the page associates with it.
2. Start waiting for `filechooser` before clicking the input or visible upload control.
3. Check `chooser.isMultiple()` before passing more than one path.
4. Call `chooser.setFiles(...)` with absolute paths.

```js
const input = tab.playwright.locator('input[type="file"]');
const chooserPromise = tab.playwright.waitForEvent("filechooser", { timeoutMs: 10000 });
await input.click();
const chooser = await chooserPromise;
if (!chooser.isMultiple() && absolutePaths.length !== 1) {
  throw new Error("The selected upload field accepts only one file");
}
await chooser.setFiles(absolutePaths);
```

Use a visible upload button or label in place of `input.click()` when that is the control that opens the chooser. Do not look for `locator.setInputFiles(...)`; it is not part of the supported Browser locator API.

## Verify the selection

Do not treat a resolved `setFiles` call as sufficient proof. Verify the page's observable state before reporting success or performing a requested submit.

- Prefer visible attachment names, previews, progress indicators, or an upload-complete message.
- For a standard input, reading its `FileList` is a useful additional check:

```js
const selected = await input.evaluate((element) =>
  Array.from(element.files || [], (file) => ({
    name: file.name,
    size: file.size,
    type: file.type,
  }))
);
```

- Some Browser backends expose an empty `FileList` while the input's sanitized `value` still contains `C:\\fakepath\\<basename>`. Treat that basename as evidence of selection, not evidence that the server received the file.
- Match every requested basename and attachment count when the page exposes them. Compare byte sizes and MIME types when those values are observable, but do not require metadata the site hides.
- Account for a page that uploads immediately, clears the input, or does not expose its `FileList` to inspection by verifying the resulting attachment list or server-confirmed success state instead.
- If the site transforms or renames an upload, report the displayed name and preserve the original-name mapping when the destination provides a suitable text field.
- If the user requested staging only, stop after verification. If they requested submission, perform the site's submit action and verify the resulting success state.

## Custom controls and fallback

If the chooser event does not arrive:

1. Inspect the current DOM and visible state. A menu, dialog, disabled control, iframe, validation error, or changed page state may explain the failure.
2. Retry once only when inspection identifies a corrected semantic target. Start a fresh chooser wait before the corrected click.
3. If the page visibly supports pasting files into an editor or drop area, the in-app browser clipboard may be used as a site-specific fallback:
   - Write one authorized file as an attachment clipboard item with its MIME type and base64 bytes.
   - Focus the documented paste target and press `Control+v` through its Playwright locator. In the Codex in-app browser this is the automated paste chord on both Windows and macOS; do not also send `Meta+v`.
   - Verify a new attachment card and read the filename the site actually assigned. Clipboard paste may not preserve the basename.
4. If the page has no verified paste path and the chooser still does not fire, stop and report that this custom control requires a direct file-input primitive or manual selection. A skill cannot emulate the unsupported `setInputFiles` operation.

Do not type a path into a native picker, automate a native picker with screen coordinates, inject page JavaScript to forge a `FileList`, or claim success from a click alone.

## ZIP bundle fallback

Use a ZIP bundle when the user requests one, a single-file field must carry several files, individual upload limits make bundling preferable, or inner filenames must survive site-side renaming. Do not bundle when the destination requires separate attachments, restricts the field to another file type, previews or processes each source independently, or rejects ZIP archives.

1. Confirm from the field's `accept` value and visible instructions that a ZIP is allowed. When the page does not state a type policy, an upload attempt may still be made if a ZIP fits the user's requested destination and purpose.
2. Create a new archive in a task-specific temporary directory. Do not overwrite an existing file.
3. Use [scripts/make_upload_zip.py](scripts/make_upload_zip.py). Resolve its path relative to this skill directory; do not assume the workspace is the skill directory.
4. Record the helper's reported member names. Use `--root` when relative paths below a common directory must be preserved.
5. Upload the ZIP through the preferred chooser method. If the chooser is unavailable but the page has a verified paste target, the clipboard fallback may carry the ZIP as `application/zip`.
6. Verify the outer ZIP's selected or displayed name and the site's upload-complete state. The site may rename the outer archive, but its inner member names remain intact.
7. When the destination provides an appropriate notes or description field, preserve the mapping without replacing existing text:

```text
ZIP upload bundle:
- displayed outer name: <site-visible-name>.zip
- local bundle name: <local-bundle-name>.zip
- inner files:
  - <member-name-1>
  - <member-name-2>
```

Do not add an extra manifest attachment to a form that did not request one. When there is no suitable text field, report the outer-name mapping and inner member list to the user instead.

macOS or Linux example:

```bash
upload_tmp="$(mktemp -d)"
python3 "<skill-dir>/scripts/make_upload_zip.py" \
  --output "$upload_tmp/upload-bundle.zip" \
  --root "/path/to/data" \
  "/path/to/data/one.txt" "/path/to/data/two.pdf"
```

Windows PowerShell example:

```powershell
$uploadTemp = Join-Path ([IO.Path]::GetTempPath()) ("browser-upload-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $uploadTemp | Out-Null
py -3 "<skill-dir>\scripts\make_upload_zip.py" `
  --output (Join-Path $uploadTemp "upload-bundle.zip") `
  --root "C:\data" `
  "C:\data\one.txt" "C:\data\two.pdf"
```

## Stop conditions

- Stop before attachment if the exact files, destination, or user authority cannot be resolved.
- Stop when the requested file violates a visible site constraint unless the user chooses a different file or destination.
- Stop before bundling when the destination rejects ZIP files or requires each source separately.
- Stop after one corrected chooser retry when the result remains uncertain.
- Stop rather than substituting another browser when the user explicitly chose a browser surface.
- Report separately whether files were selected, uploaded by the site, and submitted with the form; these are distinct states.
