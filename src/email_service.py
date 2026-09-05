import argparse
import json
import logging
import urllib.request
import urllib.error
import urllib.parse
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "https://script.google.com/macros/s/YOUR_GMAIL_READ_DEPLOYMENT_ID_V1/exec"
DEFAULT_TOKEN = "YOUR_BEARER_TOKEN"


class EmailService:
    """
    Retrieves full raw emails via Google Apps Script without any restrictive type-filtering.
    Delivers complete email bodies (plain text, HTML, subject, sender, timestamp)
    directly to autonomous agents, allowing them to decide the appropriate action.
    """

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        bearer_token: Optional[str] = DEFAULT_TOKEN
    ):
        self.endpoint = endpoint
        self.bearer_token = bearer_token

    def fetch_recent_emails(self, seconds: int = 300) -> List[Dict[str, Any]]:
        """
        Fetch all emails received within the last N seconds.
        Follows 302 redirects automatically via urllib.
        Returns a list of dictionaries with keys:
        ['id', 'threadId', 'from', 'to', 'subject', 'date', 'plainBody', 'htmlBody']
        """
        # 1. Primary Fast Path: Direct GET request (follows 302 redirects cleanly)
        params: Dict[str, Any] = {"seconds": seconds}
        if self.bearer_token:
            params["authorization"] = f"Bearer {self.bearer_token}"

        sep = "&" if "?" in self.endpoint else "?"
        get_url = f"{self.endpoint}{sep}{urllib.parse.urlencode(params)}"

        headers = {"User-Agent": "JobApplicationAgent/2.0"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"

        req = urllib.request.Request(get_url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                raw = response.read().decode("utf-8")
                data = json.loads(raw)

                # Case A: Direct JSON list returned by doGet
                if isinstance(data, list):
                    return data

                # Case B: JSON-RPC response format returned by doGet
                if isinstance(data, dict):
                    if "result" in data:
                        content_items = data.get("result", {}).get("content", [])
                        for item in content_items:
                            if item.get("type") == "text":
                                return json.loads(item.get("text", "[]"))
                    if "error" in data:
                        logger.warning("GET returned error: %s. Trying fallback...", data["error"])
        except Exception as e:
            logger.info("Direct GET notice (%s). Trying JSON-RPC POST fallback...", e)

        # 2. Fallback Path: Standard JSON-RPC POST
        payload = {
            "jsonrpc": "2.0",
            "id": "email-fetch",
            "method": "tools/call",
            "params": {
                "name": "get_recent_emails",
                "arguments": {"seconds": seconds}
            }
        }
        data = json.dumps(payload).encode("utf-8")

        target_url = self.endpoint
        if self.bearer_token and "authorization=" not in target_url:
            sep = "&" if "?" in target_url else "?"
            target_url += sep + urllib.parse.urlencode({"authorization": f"Bearer {self.bearer_token}"})

        post_headers = {
            "Content-Type": "application/json",
            "User-Agent": "JobApplicationAgent/2.0"
        }
        if self.bearer_token:
            post_headers["Authorization"] = f"Bearer {self.bearer_token}"

        post_req = urllib.request.Request(target_url, data=data, headers=post_headers)

        try:
            with urllib.request.urlopen(post_req, timeout=25) as response:
                body = json.loads(response.read().decode("utf-8"))
                if "error" in body:
                    logger.error("Error from Apps Script: %s", body["error"])
                    return []

                content_items = body.get("result", {}).get("content", [])
                for item in content_items:
                    if item.get("type") == "text":
                        raw_text = item.get("text", "[]")
                        try:
                            return json.loads(raw_text)
                        except json.JSONDecodeError:
                            logger.warning("Could not parse emails JSON: %s", raw_text)
                return []
        except Exception as e:
            logger.error("Failed to fetch emails: %s", e)
            return []


def main():
    """CLI utility for agents or human debugging to view recent emails."""
    parser = argparse.ArgumentParser(description="Fetch recent raw emails from Gmail.")
    parser.add_argument("--seconds", type=int, default=300, help="Lookback window in seconds (default: 300).")
    parser.add_argument("--limit", type=int, default=5, help="Max emails to display (default: 5).")
    args = parser.parse_args()

    service = EmailService()
    emails = service.fetch_recent_emails(seconds=args.seconds)

    if not emails:
        print(f"No emails received in the last {args.seconds} seconds.")
        return

    # Print raw emails formatted for LLM agent comprehension
    output_data = emails[:args.limit]
    print(json.dumps(output_data, indent=2))


if __name__ == "__main__":
    main()
