# LinkedIn Auto-Poster (GitHub Actions)

Automatically publishes one LinkedIn post every 2 days from `posts.csv` using the official LinkedIn Posts API (`/rest/posts`) and GitHub Actions—with zero external Python dependencies and zero paid scheduling tools.

## Setup Instructions

### 1. Create a LinkedIn Developer App
1. Go to the [LinkedIn Developer Portal](https://www.linkedin.com/developers/apps) and click **Create app**.
2. Link it to a LinkedIn Page (required by LinkedIn to create an app; it does not need to be active) and upload a placeholder logo.
3. Open the **Products** tab in your new app and request access to:
   - **Share on LinkedIn** (grants `w_member_social`)
   - **Sign In with LinkedIn using OpenID Connect** (grants `openid`, `profile`)

### 2. Generate Your Access Token
1. Open LinkedIn's [OAuth 2.0 Token Generator](https://www.linkedin.com/developers/tools/oauth/token-generator).
2. Select your app, check the scopes:
   - `openid`
   - `profile`
   - `w_member_social`
3. Click **Request access token**, authorize your LinkedIn account, and copy the generated token.

> **Note:** Standard LinkedIn member access tokens expire after **60 days**. Set a calendar reminder to regenerate the token and update your GitHub secret every ~55–60 days.

### 3. Push This Folder to a Private GitHub Repository
Create a new **private** repository on GitHub (e.g., `linkedin-auto-poster`), then run:

```bash
cd linkedin-auto-poster
git init
git add .
git commit -m "Initial LinkedIn auto-poster setup"
git branch -M main
git remote add origin https://github.com/<your-username>/linkedin-auto-poster.git
git push -u origin main
```

### 4. Add GitHub Actions Secrets
In your GitHub repository, go to **Settings → Secrets and variables → Actions → New repository secret**:
- **Required:** `LINKEDIN_ACCESS_TOKEN` = your generated OAuth 2.0 access token.
- **Optional:** `LINKEDIN_PERSON_URN` = your `urn:li:person:...` ID. You can leave this unset; `post_to_linkedin.py` automatically fetches it from `/v2/userinfo` using your token.

### 5. Test Before Waiting for the Schedule
1. In GitHub, go to **Actions → LinkedIn Auto-Poster → Run workflow**.
2. Leave **Preview next post without publishing** checked (`dry_run: true`) and click **Run workflow**.
3. Check the job logs to verify Post 1 renders cleanly.
4. Run it again with `dry_run: false` if you want to publish your first post immediately, or let the cron schedule (`0 16 */2 * *`, every 2 days at 16:00 UTC / 9:00 AM MST) take over.

## Adding More Posts
Append new rows to `posts.csv` at any time. `state.json` tracks `next_index` automatically and advances after each successful post.
