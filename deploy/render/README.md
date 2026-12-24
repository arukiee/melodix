# Melodix password-protected Render preview

This package is for a disposable preview with synthetic accounts only. It uses one free web service and one free PostgreSQL database. The URL is internet-facing. A generated password is required before either React or FastAPI will respond with app content. Melodix sign-in still applies. One process keeps the secure eight-hour preview cookie valid until restart. Anyone holding the password can reach account registration.

Use a new private repository containing only the extracted preview files, with no prior Git history or local environment files. Choose a Render Blueprint with path `deploy/render/render.yaml`. Review the plan before creation. Stop if either resource is paid, if Render proposes upgrading an existing service, or if the free database slot is unavailable. Use the generated PREVIEW_PASSWORD from Render's private Environment settings. Do not commit it, copy it into chat or reuse any development secrets.

Automatic deploys are off. The service runs the current migration chain and seeds the course and song library on startup. Keep the database dedicated to this preview. Render free PostgreSQL expires after 30 days. Web storage is temporary. Audio transcription and assignment recording uploads are disabled in this preview. There is no dedicated worker, recording bucket, public Google sign-in configuration or hosted AI model. Use the 25-unit course, on-screen piano and seeded song practice for the smoke test. Do not use real student records.

After deployment, verify with a new private browser that /course, /backend/docs and /backend/health/live all prompt for access. Unlock, register a synthetic learner, complete onboarding, then return to /course. Confirm /backend/health/ready returns a healthy database. Remove the temporary services when the trial ends.

See [Render free limitations](https://render.com/docs/free) and [Blueprint settings](https://render.com/docs/blueprint-spec).
