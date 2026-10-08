# Deploying NexaKnow (pilot)

Everything here runs on the pilot EC2. Deploys are manual and take ~1 minute.

## How to deploy

1. GitHub → **Actions** tab
2. Left list → **"Deploy prod"**
3. **Run workflow** → in *Backend image tag*, type the 7-char commit SHA
   of the image you want (copy it from the green CI run that built it).
   Leaving it empty uses the latest main commit — only works if that
   commit actually built an image (i.e. it touched `backend/`).
4. Green **Run workflow** button. Wait ~1 minute.
5. Green tick = live. Open the last step *"Wait for EC2 result"* —
   it should end with `{"status":"ok"}`.
   Red = not deployed; open the failed step and share it in the group.

## Rollback

Run the workflow again with the previous tag. That's it.

## What happens under the hood

GitHub Actions (OIDC, no stored keys) writes the tag into
`image-tags.env`, uploads this `deploy/` folder to S3, then tells the
EC2 via SSM to pull the folder and run `start.sh`. The EC2 reads
secrets from Parameter Store (nothing on disk), pulls the image from
ECR and restarts only what changed. The workflow then checks
`/health` and fails loudly if the app is not healthy.

## Files in this folder

| File | Purpose |
| --- | --- |
| `docker-compose.yml` | which containers run, in what order, which ports |
| `start.sh` | reads secrets, logs in to ECR, starts the stack (`sudo ./start.sh`) |
| `dc.sh` | look around: `sudo ./dc.sh ps` / `logs backend` (refuses to start things) |
| `image-tags.env` | which image version runs — written by the deploy workflow |
