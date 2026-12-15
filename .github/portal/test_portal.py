"""Authorization and release regressions. Run with Python and boto3 installed."""
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.update(ENTRIES="entries", JOBS="jobs", AWS_DEFAULT_REGION="us-east-1",
                  AWS_EC2_METADATA_DISABLED="true")
import api

OWNER="00000000-0000-4000-8000-000000000001"
OTHER="00000000-0000-4000-8000-000000000002"
PID="p-"+OTHER

def event(sub, method="GET", groups="", body="{}", token_use="access"):
    return {"rawPath":f"/entries/{OWNER}/{PID}","body":body,"requestContext":{
        "http":{"method":method},"authorizer":{"jwt":{"claims":{
            "token_use":token_use,"sub":sub,"cognito:groups":groups}}}}}

class AccessTests(unittest.TestCase):
    def setUp(self):
        self.table=MagicMock()
        self.item={"owner":OWNER,"id":PID,"title":"Example","revision":4,"brief":{"title":"Example"},
                   "draft":"next version","published":"approved version","allowAI":False,"email":"private"}
        self.table.get_item.return_value={"Item":self.item}
        self.patch=patch.object(api,"entries",self.table)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_other_customer_and_similar_group_denied_before_read(self):
        for groups in ("","[non-reviewers]"):
            self.assertEqual(api.handler(event(OTHER,groups=groups),None)["statusCode"],404)
        self.table.get_item.assert_not_called()

    def test_private_fields_excluded_from_customer_response(self):
        result=api.handle(event(OWNER))
        self.assertEqual(set(result),{"id","title","published","brief"})
        self.assertEqual(result["published"],"approved version")
        del self.item["published"]
        self.assertNotIn("published",api.handle(event(OWNER)))

    def test_customer_cannot_publish_or_impersonate_reviewer_in_body(self):
        request=event(OWNER,"POST",body='{"action":"publish","revision":4,"reviewer":true}')
        self.assertEqual(api.handler(request,None)["statusCode"],403)
        self.table.update_item.assert_not_called()

    def test_stale_publish_and_ai_without_consent(self):
        for body,status in [('{"action":"publish","revision":2}',409),('{"action":"suggest","revision":4}',400)]:
            response=api.handler(event(OTHER,"POST","[reviewers]",body),None)
            self.assertEqual(response["statusCode"],status)
        self.table.update_item.assert_not_called()

    def test_publish_uses_stored_draft_and_atomic_version_check(self):
        api.handle(event(OTHER,"POST","[reviewers]",'{"action":"publish","revision":4,"draft":"client supplied"}'))
        kwargs=self.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["ExpressionAttributeValues"][":snapshot"],"next version")
        self.assertEqual(kwargs["ConditionExpression"],"revision=:v")

    def test_id_token_denied(self):
        self.assertEqual(api.handler(event(OTHER,token_use="id"),None)["statusCode"],401)
