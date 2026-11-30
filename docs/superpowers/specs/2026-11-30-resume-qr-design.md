# First-page portfolio QR

The user approved adding the supplied website QR image, building both resume formats,
and pushing the result. Preserve the original PNG, its white border, all resume wording,
body typography, and the default profile's two-page limit.

## Approach

Use an optional profile-relative `qr_code` image path. Both existing profiles enable
it. The stock template has a separate first-page header with a `{{ qr_code }}`
placeholder; later pages retain the ordinary header. A 0.9-inch floating image at the
top right avoids moving body text. First-page page numbering remains visible.

Putting an inline image beside the name would change header height and pagination.
Patching the PDF alone would leave the editable DOCX inconsistent. Embed the supplied
image in Word and convert that same document to PDF instead.

## Verification

Test optional configuration, missing/invalid assets, first-page-only image placement,
preserved header/footer links, and image input hashes. Inspect every rendered page
of both profiles, compare body layout with the previous PDFs, and decode the QR from
the exported PDF. Push to main and verify the build and public Pages deployment.
