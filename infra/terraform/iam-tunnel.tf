# Grafana tunnel user: from the Mac, port-forward to the tagged EC2, nothing else
# (শুধু সুড়ঙ্গ খোলার চাবি)
resource "aws_iam_user" "tunnel" {
  name = "nexaknow-tunnel"
}

resource "aws_iam_user_policy" "tunnel" {
  name = "grafana-tunnel-only"
  user = aws_iam_user.tunnel.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "TunnelOnlyToTaggedInstance"
        Effect   = "Allow"
        Action   = "ssm:StartSession"
        Resource = "arn:aws:ec2:ap-southeast-2:663505294237:instance/*"
        Condition = {
          BoolIfExists = { "ssm:SessionDocumentAccessCheck" = "true" }
          StringEquals = { "aws:ResourceTag/Project" = "nexaknow" }
        }
      },
      {
        Sid      = "OnlyPortForwardDocument"
        Effect   = "Allow"
        Action   = "ssm:StartSession"
        Resource = "arn:aws:ssm:ap-southeast-2::document/AWS-StartPortForwardingSession"
      },
      {
        Sid      = "EndOwnSessions"
        Effect   = "Allow"
        Action   = ["ssm:TerminateSession", "ssm:ResumeSession"]
        Resource = "arn:aws:ssm:*:*:session/$${aws:username}-*"
      },
    ]
  })
}
