"""Render a deployable CloudFormation template. No private proposal data in site assets."""
import json
from pathlib import Path

HERE = Path(__file__).parent
def ref(name): return {"Ref": name}
def attr(name, key="Arn"): return {"Fn::GetAtt": [name, key]}
def sub(value): return {"Fn::Sub": value}
def grant(actions, resources): return {"Effect":"Allow", "Action":actions, "Resource":resources}
def loggroup(name):
    return add(name+"Log","AWS::Logs::LogGroup",LogGroupName=sub("/aws/lambda/"+name+"-${AWS::StackName}"),RetentionInDays=14)
resources = {}
def add(name, kind, **props):
    resources[name] = {"Type":kind,"Properties":props}
    return ref(name)
ORIGIN="https://adamrayalcala.net"
PAGE=ORIGIN+"/proposals/index.html"
def key(name, role): return {"AttributeName":name,"KeyType":role}
def table(name, fields, keys, **extra):
    add(name,"AWS::DynamoDB::Table",BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName":f,"AttributeType":"S"} for f in fields],
        KeySchema=keys,TimeToLiveSpecification={"Enabled":True,"AttributeName":"expiresAt"}, **extra)

table("Entries",["owner","id","queueKey","created"],[key("owner","HASH"),key("id","RANGE")],
    PointInTimeRecoverySpecification={"PointInTimeRecoveryEnabled":True},
    GlobalSecondaryIndexes=[{"IndexName":"queue","KeySchema":[key("queueKey","HASH"),key("created","RANGE")],
                             "Projection":{"ProjectionType":"INCLUDE","NonKeyAttributes":["title","released"]}}])
resources["Entries"].update(DeletionPolicy="Retain",UpdateReplacePolicy="Retain")
table("Jobs",["job"],[key("job","HASH")])
add("Pool","AWS::Cognito::UserPool",UserPoolName=sub("${AWS::StackName}-accounts"),
    UsernameAttributes=["email"], AutoVerifiedAttributes=["email"], UserPoolTier="LITE",
    UsernameConfiguration={"CaseSensitive":False}, MfaConfiguration="ON", EnabledMfas=["SOFTWARE_TOKEN_MFA"],
    AccountRecoverySetting={"RecoveryMechanisms":[{"Name":"verified_email","Priority":1}]},
    UserAttributeUpdateSettings={"AttributesRequireVerificationBeforeUpdate":["email"]},
    Policies={"PasswordPolicy":{"MinimumLength":12,"RequireUppercase":True,"RequireLowercase":True,
                                "RequireNumbers":True,"RequireSymbols":True}},
    VerificationMessageTemplate={"DefaultEmailOption":"CONFIRM_WITH_CODE"})
resources["Pool"].update(DeletionPolicy="Retain",UpdateReplacePolicy="Retain")
prefix=sub("alcala-proposals-${AWS::AccountId}")
add("LoginDomain","AWS::Cognito::UserPoolDomain",UserPoolId=ref("Pool"),Domain=prefix)
add("Client","AWS::Cognito::UserPoolClient",UserPoolId=ref("Pool"),GenerateSecret=False,
    PreventUserExistenceErrors="ENABLED", AllowedOAuthFlowsUserPoolClient=True,
    AllowedOAuthFlows=["code"],AllowedOAuthScopes=["openid","email","aws.cognito.signin.user.admin"],
    CallbackURLs=[PAGE],LogoutURLs=[PAGE],SupportedIdentityProviders=["COGNITO"],
    ExplicitAuthFlows=["ALLOW_REFRESH_TOKEN_AUTH"],ReadAttributes=["email","email_verified"],
    WriteAttributes=["email"],AccessTokenValidity=15,IdTokenValidity=15,RefreshTokenValidity=1,
    TokenValidityUnits={"AccessToken":"minutes","IdToken":"minutes","RefreshToken":"days"})
add("ReviewerGroup","AWS::Cognito::UserPoolGroup",UserPoolId=ref("Pool"),GroupName="reviewers")
add("Alerts","AWS::SNS::Topic",Subscription=[{"Protocol":"email","Endpoint":ref("ReviewerEmail")}])
def function(name, source, statements, env, timeout):
    loggroup(name)
    add(name+"Role","AWS::IAM::Role",AssumeRolePolicyDocument={"Version":"2012-10-17","Statement":[
        {"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]},
        Policies=[{"PolicyName":"PortalAccess","PolicyDocument":{"Version":"2012-10-17","Statement":[
        grant(["logs:CreateLogStream","logs:PutLogEvents"],attr(name+"Log")), *statements]}}])
    add(name,"AWS::Lambda::Function",FunctionName=sub(name+"-${AWS::StackName}"), Handler="index.handler",
        Role=attr(name+"Role"),Runtime="python3.13",MemorySize=256,Timeout=timeout,
        Environment={"Variables":env},Code={"ZipFile":(HERE/source).read_text(encoding="utf-8")})
model="amazon.nova-lite-v1:0"
function("Draft","worker.py",[grant("dynamodb:PutItem",attr("Jobs")),
    grant("bedrock:InvokeModel",sub("arn:${AWS::Partition}:bedrock:${AWS::Region}::foundation-model/"+model))],
    {"JOBS":ref("Jobs"),"MODEL":model},85)
add("Retries","AWS::Lambda::EventInvokeConfig",FunctionName=ref("Draft"),Qualifier="$LATEST",
    MaximumRetryAttempts=0,MaximumEventAgeInSeconds=120)
function("Portal","api.py",[grant(["dynamodb:GetItem","dynamodb:PutItem","dynamodb:UpdateItem","dynamodb:Query"],
    attr("Entries")),grant("dynamodb:Query",sub("${Entries.Arn}/index/queue")),grant("dynamodb:GetItem",attr("Jobs")),
    grant("sns:Publish",ref("Alerts")),grant("lambda:InvokeFunction",attr("Draft"))],
    {"ENTRIES":ref("Entries"),"WORKER":ref("Draft"),"JOBS":ref("Jobs"),"TOPIC":ref("Alerts")},15)
add("Api","AWS::ApiGatewayV2::Api",Name=sub("${AWS::StackName}-api"),ProtocolType="HTTP",
    CorsConfiguration={"AllowOrigins":[ORIGIN],"AllowMethods":["GET","POST","OPTIONS"],
    "AllowHeaders":["Authorization","Content-Type"],"MaxAge":300})
add("Stage","AWS::ApiGatewayV2::Stage",ApiId=ref("Api"),StageName="$default",AutoDeploy=True,
    DefaultRouteSettings={"ThrottlingBurstLimit":20,"ThrottlingRateLimit":8})
add("Auth","AWS::ApiGatewayV2::Authorizer",ApiId=ref("Api"),Name="CognitoAccess",AuthorizerType="JWT",
    IdentitySource=["$request.header.Authorization"],JwtConfiguration={"Audience":[ref("Client")],
    "Issuer":sub("https://cognito-idp.${AWS::Region}.amazonaws.com/${Pool}")})
add("Integration","AWS::ApiGatewayV2::Integration",ApiId=ref("Api"),IntegrationType="AWS_PROXY",
    IntegrationUri=attr("Portal"),PayloadFormatVersion="2.0")
for i, route in enumerate(["GET /entries","POST /entries","GET /entries/{owner}/{id}","POST /entries/{owner}/{id}"]):
    add("Route"+str(i),"AWS::ApiGatewayV2::Route",RouteKey=route,ApiId=ref("Api"),
        AuthorizationType="JWT",AuthorizerId=ref("Auth"),AuthorizationScopes=["aws.cognito.signin.user.admin"],
        Target=sub("integrations/${Integration}"))
add("Permit","AWS::Lambda::Permission",FunctionName=ref("Portal"),Action="lambda:InvokeFunction",
    Principal="apigateway.amazonaws.com",SourceArn=sub("arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${Api}/*/*/entries*"))
outputs={"api":attr("Api","ApiEndpoint"),"client":ref("Client"),"pool":ref("Pool"),
    "login":sub("https://alcala-proposals-${AWS::AccountId}.auth.${AWS::Region}.amazoncognito.com")}
if __name__ == "__main__":
    print(json.dumps({"AWSTemplateFormatVersion":"2010-09-09","Description":"Private portfolio proposal portal",
        "Parameters":{"ReviewerEmail":{"Type":"String","NoEcho":True}},"Resources":resources,
        "Outputs":{k:{"Value":v} for k,v in outputs.items()}}))
