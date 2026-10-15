# GitHub Actions -> AWS without stored keys (OIDC). Used by CI (push images) and Deploy prod.
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["ab9d0263244dd0326eb67015705a667e79cfe998"]
}

# Only the main branch and the prod environment of this repo may use the role
# (শুধু main branch আর prod environment এই ব্যাজ পরতে পারে)
resource "aws_iam_role" "github_actions" {
  name = "github-actions-ecr-push"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = [
            "repo:nexaknow-capstone@333966147/nexaknow@1388163190:ref:refs/heads/main",
            "repo:nexaknow-capstone@333966147/nexaknow@1388163190:environment:prod",
          ]
        }
      }
    }]
  })
}

# CI: push images to the two app repos (image গুদামে পাঠানো)
resource "aws_iam_role_policy" "github_ecr_push" {
  name = "ecr-push-policy"
  role = aws_iam_role.github_actions.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "GetAuthToken"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Sid    = "PushToAppRepos"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:PutImage",
        ]
        Resource = [aws_ecr_repository.backend.arn, aws_ecr_repository.frontend.arn]
      },
    ]
  })
}

# Deploy prod: upload deploy/ to S3, tell the tagged EC2 to run it, watch the result
resource "aws_iam_role_policy" "github_deploy" {
  name = "deploy-s3-ssm"
  role = aws_iam_role.github_actions.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "PutDeployFiles"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.deploy.arn}/*"
      },
      {
        # Tag condition in its own statement: documents have no tags
        Sid       = "SendToTaggedInstances"
        Effect    = "Allow"
        Action    = "ssm:SendCommand"
        Resource  = "arn:aws:ec2:ap-southeast-2:663505294237:instance/*"
        Condition = { StringEquals = { "aws:ResourceTag/Project" = "nexaknow" } }
      },
      {
        Sid      = "SendWithRunShellScript"
        Effect   = "Allow"
        Action   = "ssm:SendCommand"
        Resource = "arn:aws:ssm:ap-southeast-2::document/AWS-RunShellScript"
      },
      {
        Sid      = "WatchDeployAndCheckInstances"
        Effect   = "Allow"
        Action   = ["ssm:GetCommandInvocation", "ssm:ListCommandInvocations", "ssm:DescribeInstanceInformation"]
        Resource = "*"
      },
      {
        Sid      = "CheckImagesExist"
        Effect   = "Allow"
        Action   = "ecr:DescribeImages"
        Resource = [aws_ecr_repository.backend.arn, aws_ecr_repository.frontend.arn]
      },
    ]
  })
}
