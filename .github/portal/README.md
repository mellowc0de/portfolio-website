# Proposal portal operations
The static UI at /proposals/index.html and /proposals/ uses Cognito authorization code with PKCE and a 15-minute access token in memory. Reloading requires sign-in again. The Classic hosted UI handles account verification and authenticator-app MFA. Public client IDs and endpoints belong in proposals/config.json. Customer and proposal data belong in DynamoDB; the website deploy excludes .github/.

## Reviewer workflow
Open the portal and sign in with the email invitation's temporary password. Choose a personal password and enroll an authenticator. Confirm the separate AWS SNS subscription to receive generic new-brief notifications. Refresh the queue, open a submission, and write a draft. If the customer permits AI, optionally enter revision instructions and request a suggestion. Check its status, adopt or edit it, and save. Publish copies the saved text to the customer's account. Use the release-email link to send the customer a sign-in link from your own mailbox. Publication is immediately visible when the customer refreshes their list. The release email is manual. The SNS confirmation is needed for alerts only.

## Deploy and maintain
The production stack is alcala-proposals in us-east-1. CloudFormation owns the user pool, group, HTTP API, private tables, Lambda functions, and scoped execution roles. Frontend changes deploy with the portfolio through source. For backend changes, render the template outside the website tree and deploy with the authenticated AWS CLI:

    python .github/portal/stack.py > ../portal-stack.json
    aws cloudformation deploy --region us-east-1 --stack-name alcala-proposals --template-file ../portal-stack.json --capabilities CAPABILITY_IAM

For a new stack also supply the ReviewerEmail parameter. On Windows use UTF-8 without BOM when redirecting. Pool, API, login-domain and client outputs identify the deployment. Never grant reviewers by a self-reported email or by a browser flag. The initial reviewer was explicitly invited and placed in the reviewers group using AWS IAM. Group changes take effect on new access tokens. For a reviewer offboarding, remove group membership, disable the account, and allow outstanding short-lived tokens to expire.

Increment portal script/style filenames when their content changes, update index.html and keep previous versions while pages may be cached. Serve the public HTML with revalidation. Cache invalidation paths for this portal are /proposals/, /proposals/index.html and / if the homepage changed. Authenticated API requests go directly to HTTP API and have private, no-store responses.

## Data and cost
Each account can submit five briefs per UTC day. Retries with the same submission ID reuse the stored brief. API throttles and per-proposal AI cooldowns limit ordinary traffic. They are not spending caps. The worker uses regional Amazon Nova Lite with bounded input and output; it receives one brief and has only temporary-result write permission. Review the model's retention terms before collecting regulated data. Working suggestions expire after a day (DynamoDB TTL cleanup is asynchronous). Published snapshots and submissions persist until deliberately removed. Logs omit brief and draft text; log groups expire after 14 days. The primary table has point-in-time recovery. The user pool and primary table are retained on stack deletion. For a deletion request, verify the customer, remove their proposal items and related suggestion records, then remove the Cognito account as applicable. Backups age out independently.
