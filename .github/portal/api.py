"""Proposal API. API Gateway validates the access token before invocation."""
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

db = boto3.resource("dynamodb")
entries = db.Table(os.environ["ENTRIES"])
jobs = db.Table(os.environ["JOBS"])
ID = re.compile(r"[a-f0-9-]{36}")
FIELDS = ("title", "problem", "users", "outcome", "scope", "systems", "constraints")
BRIEF_LIMIT = 2500
DRAFT_LIMIT = 20000


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def reply(status, payload):
    return {"statusCode": status, "headers": {"Content-Type": "application/json",
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
            "body": json.dumps(payload, default=int)}


def string(data, field, limit, optional=False):
    value = data.get(field)
    # HTML maxlength and the browser counter both use UTF-16 code units.
    if (not isinstance(value, str) or len(value.encode("utf-16-le")) // 2 > limit
            or (not optional and not value.strip())):
        raise Problem(400, f"Check the {field} field. Maximum {limit:,} characters.")
    return value.strip()


def customer_view(item):
    fields = ("id", "title", "created", "published", "released")
    return {k: item[k] for k in fields if k in item}


def listing(owner, reviewer, cursor):
    query = ({"IndexName": "queue", "KeyConditionExpression": Key("queueKey").eq("proposals")}
             if reviewer else {"KeyConditionExpression": Key("owner").eq(owner) & Key("id").begins_with("p-")})
    if cursor:
        # Only opaque pagination positions; DynamoDB still enforces the selected partition.
        position = json.loads(cursor)
        expected = {"owner", "id", "queueKey", "created"} if reviewer else {"owner", "id"}
        if not isinstance(position, dict) or set(position) != expected or not all(
                isinstance(v, str) and len(v) <= 80 for v in position.values()):
            raise Problem(400, "Invalid page cursor.")
        if not reviewer and position["owner"] != owner:
            raise Problem(400, "Invalid page cursor.")
        query["ExclusiveStartKey"] = position
    page = entries.query(**query, Limit=25, ScanIndexForward=False)
    rows = [{k: item[k] for k in ("title", "id", "created", "released", "owner") if k in item}
            for item in page["Items"]]
    return {"items": rows, "next": page.get("LastEvaluatedKey"), "reviewer": reviewer}


def create(owner, data, access):
    brief = {name: string(data, name, BRIEF_LIMIT) for name in FIELDS}
    if type(data.get("allowAI")) is not bool or not ID.fullmatch(str(data.get("requestId", ""))):
        raise Problem(400, "Invalid submission.")
    key = {"owner": owner, "id": "p-" + data["requestId"]}
    if entries.get_item(Key=key, ConsistentRead=True).get("Item"):
        return {"id": key["id"]}
    attrs = boto3.client("cognito-idp").get_user(AccessToken=access)["UserAttributes"]
    profile = {a["Name"]: a["Value"] for a in attrs}
    if profile.get("email_verified") != "true" or profile.get("sub") != owner:
        raise Problem(403, "Verify your email before submitting.")
    now = datetime.now(timezone.utc).isoformat()
    record = dict(key, brief=brief, title=brief["title"], allowAI=data["allowAI"],
                  email=profile["email"], created=now, queueKey="proposals", revision=1)
    # Atomically cap daily submissions and avoid duplicate packages on retries.
    from boto3.dynamodb.types import TypeSerializer
    encode = TypeSerializer().serialize
    client = boto3.client("dynamodb")
    try:
        client.transact_write_items(TransactItems=[
            {"Put": {"TableName": entries.name, "Item": {k: encode(v) for k,v in record.items()},
                     "ConditionExpression": "attribute_not_exists(id)"}},
            {"Update": {"TableName": entries.name, "Key": {"owner": encode(owner), "id": encode("quota-"+now[:10])},
                        "UpdateExpression": "SET expiresAt=:ttl ADD uses :one",
                        "ConditionExpression": "attribute_not_exists(uses) OR uses < :limit",
                        "ExpressionAttributeValues": {":one": encode(1), ":limit": encode(5),
                                                       ":ttl": encode(int(time.time())+172800)}}}])
    except client.exceptions.TransactionCanceledException:
        if entries.get_item(Key=key, ConsistentRead=True).get("Item"):
            return {"id": key["id"]}
        raise Problem(429, "Submission limit reached or another submission is in progress.")
    try:
        boto3.client("sns").publish(TopicArn=os.environ["TOPIC"], Subject="New portfolio brief",
            Message="A project brief is waiting in your reviewer queue. Sign in at https://adamrayalcala.net/proposals/index.html")
    except ClientError:
        print("Reviewer notification failed after successful submission")
    return {"id": key["id"]}


def edit(key, item, data):
    revision = data.get("revision")
    if type(revision) is not int or revision != item["revision"]:
        raise Problem(409, "The proposal has changed. Reopen it before editing.")
    action = data.get("action")
    values = {":v": revision, ":one": 1}
    if action == "save":
        values[":draft"] = string(data, "draft", DRAFT_LIMIT)
        change = "draft=:draft"
    elif action == "publish" and item.get("draft"):
        values.update({":snapshot": item["draft"], ":now": datetime.now(timezone.utc).isoformat()})
        change = "published=:snapshot, released=:now"
    elif action == "suggest" and item["allowAI"]:
        guidance = string(data, "guidance", BRIEF_LIMIT, optional=True) if "guidance" in data else ""
        now = int(time.time())
        if item.get("aiAfter", 0) > now:
            raise Problem(429, "Wait before requesting another suggestion.")
        values.update({":job": str(uuid.uuid4()), ":after": now + 120})
        change = "jobId=:job, aiAfter=:after"
    else:
        raise Problem(400, "That action is unavailable.")
    entries.update_item(Key=key, ConditionExpression="revision=:v",
        UpdateExpression="SET "+change+", revision=revision+:one", ExpressionAttributeValues=values)
    if action == "suggest":
        boto3.client("lambda").invoke(FunctionName=os.environ["WORKER"], InvocationType="Event",
            Payload=json.dumps({"job": values[":job"], "brief": item["brief"],
                                "draft": item.get("draft", ""), "guidance": guidance}).encode())
    return {"saved": True}


def handle(event):
    ctx = event["requestContext"]
    claims = ctx.get("authorizer", {}).get("jwt", {}).get("claims", {})
    owner = claims.get("sub", "")
    if claims.get("token_use") != "access" or not ID.fullmatch(owner):
        raise Problem(401, "Sign in to continue.")
    groups = re.findall(r"[\w-]+", str(claims.get("cognito:groups", "")))
    reviewer = "reviewers" in groups
    method, path = ctx["http"]["method"], event["rawPath"]
    body = event.get("body") or "{}"
    # Includes a full draft with every character JSON-escaped as six ASCII bytes.
    if len(body.encode()) > 128 * 1024 or event.get("isBase64Encoded"):
        raise Problem(413, "Request too large.")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise Problem(400, "Invalid request.")
    if path == "/entries" and method == "GET":
        return listing(owner, reviewer, (event.get("queryStringParameters") or {}).get("cursor"))
    if path == "/entries" and method == "POST":
        return create(owner, data, event["headers"].get("authorization","").split(" ")[-1])
    match = re.fullmatch(r"/entries/([a-f0-9-]{36})/(p-[a-f0-9-]{36})", path)
    if not match or (owner != match[1] and not reviewer):
        raise Problem(404, "Proposal unavailable.")
    key = {"owner": match[1], "id": match[2]}
    item = entries.get_item(Key=key, ConsistentRead=True).get("Item")
    if not item:
        raise Problem(404, "Proposal unavailable.")
    if method == "GET":
        if not reviewer:
            return dict(customer_view(item), brief=item["brief"])
        if item.get("jobId"):
            job = jobs.get_item(Key={"job": item["jobId"]}, ConsistentRead=True).get("Item", {})
            item["suggestion"] = job.get("suggestion")
            item["aiState"] = job.get("state", "waiting" if item["aiAfter"] > time.time() else "expired")
        return item
    if method == "POST" and reviewer:
        return edit(key, item, data)
    raise Problem(403, "Reviewer access required.")


def handler(event, context):
    try:
        return reply(200, handle(event))
    except Problem as exc:
        return reply(exc.status, {"error": exc.message})
    except (ValueError, TypeError):
        return reply(400, {"error": "Invalid request."})
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code == "ConditionalCheckFailedException":
            return reply(409, {"error": "Another edit was saved. Reopen the proposal."})
        print("AWS request failed:", code)
        return reply(503, {"error": "Service unavailable. Refresh and try again."})
