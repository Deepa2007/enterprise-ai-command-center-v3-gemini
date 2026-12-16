"""Approved external actions. Credentials are read only from environment configuration."""
import smtplib
from email.message import EmailMessage
import httpx
from app.config import settings


def execute_action(action_type: str, payload: dict) -> dict:
    if action_type == "email.send":
        required = [settings.smtp_host, settings.smtp_from, payload.get("to"), payload.get("subject"), payload.get("body")]
        if not all(required):
            raise ValueError("SMTP host/from and email to/subject/body are required")
        msg = EmailMessage()
        msg["From"] = settings.smtp_from
        msg["To"] = payload["to"]
        msg["Subject"] = payload["subject"]
        msg.set_content(payload["body"])
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password or "")
            server.send_message(msg)
        return {"status": "sent", "to": payload["to"]}

    if action_type == "slack.post":
        if not settings.slack_webhook_url:
            raise ValueError("SLACK_WEBHOOK_URL is not configured")
        response = httpx.post(settings.slack_webhook_url, json={"text": payload["text"]}, timeout=20)
        response.raise_for_status()
        return {"status": "sent", "http_status": response.status_code}

    if action_type == "github.pull_request":
        if not settings.github_token:
            raise ValueError("GITHUB_TOKEN is not configured")
        owner, repo = payload["owner"], payload["repo"]
        branch, base = payload["branch"], payload.get("base", "main")
        title, body = payload["title"], payload.get("body", "Created by Enterprise AI Command Center")
        headers = {"Authorization": f"Bearer {settings.github_token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        root = settings.github_api_url.rstrip("/")
        with httpx.Client(base_url=root, headers=headers, timeout=30) as client:
            ref = client.get(f"/repos/{owner}/{repo}/git/ref/heads/{base}"); ref.raise_for_status()
            base_sha = ref.json()["object"]["sha"]
            commit = client.get(f"/repos/{owner}/{repo}/git/commits/{base_sha}"); commit.raise_for_status()
            tree_sha = commit.json()["tree"]["sha"]
            created_tree = client.post(f"/repos/{owner}/{repo}/git/trees", json={"base_tree": tree_sha, "tree": payload["files"]}); created_tree.raise_for_status()
            new_commit = client.post(f"/repos/{owner}/{repo}/git/commits", json={"message": title, "tree": created_tree.json()["sha"], "parents": [base_sha]}); new_commit.raise_for_status()
            created_ref = client.post(f"/repos/{owner}/{repo}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": new_commit.json()["sha"]}); created_ref.raise_for_status()
            pr = client.post(f"/repos/{owner}/{repo}/pulls", json={"title": title, "head": branch, "base": base, "body": body}); pr.raise_for_status()
            return {"status": "created", "number": pr.json()["number"], "url": pr.json()["html_url"]}

    raise ValueError(f"Unsupported action type: {action_type}")
