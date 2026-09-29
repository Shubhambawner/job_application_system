import argparse
import json
from .client import ResumeCustomizerClient

def main():
    parser = argparse.ArgumentParser(description="Google Docs Resume Customizer CLI")
    parser.add_argument("--list", action="store_true", help="List templates and documents")
    parser.add_argument("--id", help="Apps Script deployment ID or URL override")
    args = parser.parse_args()

    client = ResumeCustomizerClient(deployment_id_or_url=args.id)
    if args.list:
        docs = client.list_documents()
        print(json.dumps(docs, indent=2))
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
