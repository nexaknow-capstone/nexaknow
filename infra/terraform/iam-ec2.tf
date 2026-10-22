# The EC2's badge (EC2-র ব্যাজ): what the server itself may do in AWS
resource "aws_iam_role" "ec2" {
  name        = "nexaknow-ec2-role"
  description = "EC2 - SSM access + ECR pull"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

# The wrapper EC2 needs to wear the role
resource "aws_iam_instance_profile" "ec2" {
  name = "nexaknow-ec2-role"
  role = aws_iam_role.ec2.name
}

# AWS-managed: be reachable by SSM (no SSH), pull images from ECR
resource "aws_iam_role_policy_attachment" "ec2_ssm" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
resource "aws_iam_role_policy_attachment" "ec2_ecr_read" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

# Secrets from Parameter Store + app document storage (+ one leftover test rule, see below)
resource "aws_iam_role_policy" "ec2_params_s3" {
  name = "nexaknow-ec2-params-s3"
  role = aws_iam_role.ec2.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ReadNexaknowParams"
        Effect = "Allow"
        Action = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
        Resource = [
          "arn:aws:ssm:ap-southeast-2:663505294237:parameter/nexaknow/pilot",
          "arn:aws:ssm:ap-southeast-2:663505294237:parameter/nexaknow/pilot/*",
        ]
      },
      {
        Sid       = "DecryptOnlyViaSSM"
        Effect    = "Allow"
        Action    = "kms:Decrypt"
        Resource  = "*"
        Condition = { StringEquals = { "kms:ViaService" = "ssm.ap-southeast-2.amazonaws.com" } }
      },
      {
        Sid      = "ListOurBuckets"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = [aws_s3_bucket.backups.arn, aws_s3_bucket.documents.arn]
      },
      {
        Sid      = "BackupsWriteNoDelete"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = "${aws_s3_bucket.backups.arn}/*"
      },
      {
        Sid      = "DocumentsReadWriteDelete"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.documents.arn}/*"
      },
      {
        # LEFTOVER from early testing: lets the EC2 push images. To be removed.
        Sid      = "TempEcrPushForTesting"
        Effect   = "Allow"
        Action   = ["ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchCheckLayerAvailability"]
        Resource = aws_ecr_repository.backend.arn
      },
    ]
  })
}

# Nightly backup: write and read under postgres/, never delete
resource "aws_iam_role_policy" "ec2_backup_write" {
  name = "s3-backup-write"
  role = aws_iam_role.ec2.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "WriteAndReadBackups"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = ["${aws_s3_bucket.backups.arn}/postgres/*", "${aws_s3_bucket.backups.arn}/nightly/*"]
      },
      {
        Sid       = "ListBackups"
        Effect    = "Allow"
        Action    = "s3:ListBucket"
        Resource  = aws_s3_bucket.backups.arn
        Condition = { StringLike = { "s3:prefix" = ["postgres/*", "nightly/*"] } }
      },
    ]
  })
}

# Deploy: read the files Deploy prod uploaded
resource "aws_iam_role_policy" "ec2_deploy_read" {
  name = "s3-deploy-read"
  role = aws_iam_role.ec2.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListDeployBucket"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.deploy.arn
      },
      {
        Sid      = "GetDeployFiles"
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.deploy.arn}/*"
      },
    ]
  })
}

# Grafana alerts and backup failures: publish to the alerts topic only
resource "aws_iam_role_policy" "ec2_sns_publish" {
  name = "sns-alerts-publish"
  role = aws_iam_role.ec2.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "PublishAlerts"
      Effect   = "Allow"
      Action   = "sns:Publish"
      Resource = aws_sns_topic.alerts.arn
    }]
  })
}
